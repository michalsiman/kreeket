# KREEKET - bezpečné aktualizace z GitHub Releases
# Copyright (C) 2026 OK1SIM
# Licence: GPLv3 (viz COPYING). Fork projektu CHIRP (KK7DS a přispěvatelé).

"""Kontrola, stažení a instalace nové verze KREEKETu.

Zdroj: GitHub Releases repozitáře :data:`REPO`. Stabilní verze jsou běžná
vydání, beta verze jsou vydání označená jako *pre-release* (nabízejí se jen
se zapnutou volbou „Nabízet i beta verze").

Bezpečnost – proč aktualizaci nejde podstrčit
---------------------------------------------
Každé vydání nese malý manifest ``kreeket-update.json`` (verze, a pro každou
platformu název, velikost a SHA-256 balíčku) a jeho podpis
``kreeket-update.json.sig`` (Ed25519). Manifest podepisuje vydavatel
**lokálně** soukromým klíčem, který nikdy neopouští jeho počítač (není na
GitHubu ani v CI). Aplikace má zabudované veřejné klíče (:data:`TRUSTED_KEYS`)
a před instalací ověří:

1. podpis manifestu jedním z důvěryhodných klíčů – jinak vydání ignoruje,
2. že verze v podepsaném manifestu odpovídá vydání a je novější než běžící
   (žádný návrat ke starší, třeba zranitelné verzi),
3. velikost a SHA-256 staženého balíčku podle podepsaného manifestu,
4. bezpečné rozbalení (žádné cesty mimo cílový adresář, žádné absolutní
   cesty ani odkazy ven).

Kdo by ovládl účet na GitHubu, CI nebo síť, může nanejvýš nabídnout
nepodepsané vydání – to aplikace odmítne. Stahuje se jen přes HTTPS
z adres GitHubu (:data:`ALLOWED_HOSTS`) s ověřením certifikátu.
"""

from __future__ import annotations

import base64
import hashlib
import json
import logging
import os
import platform
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import time
import zipfile
from dataclasses import dataclass, field
from typing import Callable, Optional
from urllib.parse import urlparse

from chirp.okui import APP_VERSION

LOG = logging.getLogger(__name__)

REPO = "michalsiman/kreeket"
RELEASES_PAGE = f"https://github.com/{REPO}/releases"
# jen pro testy (lokální server); podpis se ověřuje vždy stejně
API_BASE = os.environ.get("KREEKET_UPDATE_API", "https://api.github.com")

MANIFEST_NAME = "kreeket-update.json"
SIG_NAME = MANIFEST_NAME + ".sig"
MANIFEST_FORMAT = "kreeket-update"
MANIFEST_SCHEMA = 1

# Veřejné klíče vydavatele (Ed25519, raw 32 B v base64). Soukromé klíče jsou
# jen u vydavatele offline; „backup" slouží pro případ ztráty hlavního klíče.
TRUSTED_KEYS = {
    "primary": "AbSYle/iWrPc51cB+NBLPnROmR4sDmjV8vNAtsUlwT4=",
    "backup": "oav4aaRmt/slMuoi7kmtdHRB+Lhd6EhoyfDnbTF2Asc=",
}

ALLOWED_HOSTS = {
    "api.github.com",
    "github.com",
    "objects.githubusercontent.com",
    "release-assets.githubusercontent.com",
    "github-releases.githubusercontent.com",
}

TIMEOUT = 10
MAX_MANIFEST_BYTES = 64 * 1024
MAX_ASSET_BYTES = 800 * 1024 * 1024

# horní adresář v archivu podle platformy a spustitelný soubor v něm
_BUNDLE = {
    "linux": ("kreeket", "kreeket"),
    "windows": ("kreeket", "kreeket.exe"),
    "macos": ("KREEKET.app", os.path.join("Contents", "MacOS", "kreeket")),
}


class UpdateError(Exception):
    """Chyba aktualizace; ``code`` slouží pro přeložitelnou hlášku v GUI."""

    def __init__(self, code: str, detail: str = ""):
        super().__init__(detail or code)
        self.code = code
        self.detail = detail


@dataclass
class UpdateInfo:
    version: str
    tag: str = ""
    notes: str = ""
    is_beta: bool = False
    page_url: str = RELEASES_PAGE
    asset_name: str = ""
    asset_url: str = ""
    size: int = 0
    sha256: str = ""
    published: str = ""


@dataclass
class CheckResult:
    info: Optional[UpdateInfo] = None
    # novější vydání, která byla odmítnuta (verze, důvod) – např. bez podpisu
    rejected: list = field(default_factory=list)


# ---- volba "nabízet beta verze" (ukládá se do konfigurace) -------------

def _beta_cfg_path():
    try:
        from chirp import platform as chirp_platform
        return chirp_platform.get_platform().config_file("kreeket_beta")
    except Exception:
        return None


def beta_enabled() -> bool:
    p = _beta_cfg_path()
    if p and os.path.exists(p):
        try:
            with open(p, "r", encoding="utf-8") as f:
                return f.read().strip() == "1"
        except Exception:
            return False
    return False


def set_beta_enabled(on: bool) -> None:
    p = _beta_cfg_path()
    if p:
        try:
            with open(p, "w", encoding="utf-8") as f:
                f.write("1" if on else "0")
        except Exception:
            pass


# ---- platforma a verze -------------------------------------------------

def os_key() -> str:
    s = platform.system().lower()
    if s.startswith("win"):
        return "windows"
    if s == "darwin":
        return "macos"
    return "linux"


def platform_key() -> str:
    """Klíč balíčku v manifestu, např. ``linux-x86_64`` / ``macos-arm64``."""
    m = platform.machine().lower()
    arch = {"amd64": "x86_64", "x64": "x86_64", "aarch64": "arm64"}.get(m, m)
    return f"{os_key()}-{arch}"


_PRE_RANK = {"dev": 0, "alpha": 1, "a": 1, "beta": 2, "b": 2, "rc": 3}


def version_key(v: str) -> tuple:
    """Porovnatelný klíč verze: ``0.2.0-beta.1`` < ``0.2.0-rc.1`` < ``0.2.0``.

    Předvydání (cokoli za ``-``) je vždy nižší než stejná finální verze;
    identifikátory dev < alpha < beta < rc, čísla se porovnávají číselně.
    """
    v = (v or "").strip().lstrip("vV")
    m = re.match(r"^(\d+(?:\.\d+)*)(?:[-.]?(.*))?$", v)
    if not m:
        return ((0, 0, 0), 0, ())
    nums = tuple(int(x) for x in m.group(1).split("."))
    nums = (nums + (0, 0, 0))[:max(3, len(nums))]
    pre = (m.group(2) or "").strip()
    if not pre:
        return (nums, 1, ())
    parts = []
    for p in re.split(r"[.\-+]", pre):
        if not p:
            continue
        if p.isdigit():
            parts.append((1, int(p), ""))
        else:
            word = re.match(r"([a-zA-Z]+)(\d*)", p)
            if word:
                w = word.group(1).lower()
                parts.append((0, _PRE_RANK.get(w, -1), w))
                if word.group(2):
                    parts.append((1, int(word.group(2)), ""))
            else:
                parts.append((0, -1, p))
    return (nums, 0, tuple(parts))


def is_newer(candidate: str, current: str) -> bool:
    return version_key(candidate) > version_key(current)


# ---- síť ---------------------------------------------------------------

def _test_mode_url_ok(u) -> bool:
    """Lokální testovací server (jen když je nastaven KREEKET_UPDATE_API)."""
    return ("KREEKET_UPDATE_API" in os.environ and u.scheme in ("http", "https")
            and u.hostname in ("127.0.0.1", "localhost"))


def _check_url(url: str) -> None:
    u = urlparse(url)
    if _test_mode_url_ok(u):
        return
    if u.scheme != "https" or (u.hostname or "").lower() not in ALLOWED_HOSTS:
        raise UpdateError("bad_host", url)


def _session():
    import requests
    s = requests.Session()
    s.headers["User-Agent"] = f"KREEKET/{APP_VERSION} (+{RELEASES_PAGE})"
    try:
        import certifi
        s.verify = certifi.where()
    except Exception:
        pass
    return s


def _get(session, url: str, max_bytes: int, accept: str = "",
         progress: Optional[Callable[[int, int], None]] = None,
         total: int = 0, out=None, cancel: Optional[Callable[[], bool]] = None):
    """Stáhne URL (jen povolené hostitele i po přesměrování) s limitem
    velikosti. S ``out`` zapisuje do souboru a vrací počet bajtů, jinak vrací
    obsah jako bytes."""
    _check_url(url)
    headers = {"Accept": accept} if accept else {}
    try:
        r = session.get(url, stream=True, timeout=TIMEOUT, headers=headers,
                        allow_redirects=True)
    except Exception as exc:
        raise UpdateError("network", str(exc)) from exc
    with r:
        for hop in list(r.history) + [r]:
            _check_url(hop.url)
        if r.status_code == 403 and "rate limit" in r.text.lower():
            raise UpdateError("rate_limit", r.text[:200])
        if r.status_code != 200:
            raise UpdateError("network", f"HTTP {r.status_code} {url}")
        got = 0
        buf = bytearray()
        try:
            for chunk in r.iter_content(chunk_size=65536):
                if cancel is not None and cancel():
                    raise UpdateError("cancelled")
                if not chunk:
                    continue
                got += len(chunk)
                if got > max_bytes:
                    raise UpdateError("too_big", f"{got} > {max_bytes}")
                if out is not None:
                    out.write(chunk)
                else:
                    buf += chunk
                if progress is not None:
                    progress(got, total)
        except UpdateError:
            raise
        except Exception as exc:
            raise UpdateError("network", str(exc)) from exc
    return got if out is not None else bytes(buf)


# ---- podpis a manifest -------------------------------------------------

def _public_keys():
    from cryptography.hazmat.primitives.asymmetric.ed25519 import (
        Ed25519PublicKey)
    keys = []
    for name, b64 in TRUSTED_KEYS.items():
        keys.append((name, Ed25519PublicKey.from_public_bytes(
            base64.b64decode(b64))))
    return keys


def verify_signature(data: bytes, sig: bytes) -> str:
    """Ověří podpis (base64 text nebo 64 B raw). Vrátí jméno klíče, jinak
    vyhodí UpdateError('bad_signature')."""
    from cryptography.exceptions import InvalidSignature
    raw = sig.strip()
    if len(raw) != 64:
        try:
            raw = base64.b64decode(raw, validate=True)
        except Exception as exc:
            raise UpdateError("bad_signature", "signature encoding") from exc
    if len(raw) != 64:
        raise UpdateError("bad_signature", "signature length")
    for name, key in _public_keys():
        try:
            key.verify(raw, data)
            return name
        except InvalidSignature:
            continue
    raise UpdateError("bad_signature", "no trusted key matches")


def parse_manifest(data: bytes) -> dict:
    """Zkontroluje strukturu (už podepsaného) manifestu."""
    try:
        m = json.loads(data.decode("utf-8"))
    except Exception as exc:
        raise UpdateError("bad_manifest", str(exc)) from exc
    if not isinstance(m, dict) or m.get("format") != MANIFEST_FORMAT:
        raise UpdateError("bad_manifest", "format")
    if m.get("schema") != MANIFEST_SCHEMA:
        raise UpdateError("bad_manifest", "schema")
    if not isinstance(m.get("version"), str) or not m["version"]:
        raise UpdateError("bad_manifest", "version")
    assets = m.get("assets")
    if not isinstance(assets, dict) or not assets:
        raise UpdateError("bad_manifest", "assets")
    for key, a in assets.items():
        if not (isinstance(a, dict) and isinstance(a.get("name"), str)
                and re.fullmatch(r"[A-Za-z0-9._\-]+", a["name"])
                and isinstance(a.get("size"), int) and 0 < a["size"]
                <= MAX_ASSET_BYTES
                and isinstance(a.get("sha256"), str)
                and re.fullmatch(r"[0-9a-f]{64}", a["sha256"])):
            raise UpdateError("bad_manifest", f"asset {key}")
    return m


def load_verified_manifest(data: bytes, sig: bytes) -> dict:
    key = verify_signature(data, sig)
    m = parse_manifest(data)
    LOG.info("Manifest %s ověřen klíčem %s", m.get("version"), key)
    return m


# ---- kontrola aktualizací ----------------------------------------------

def check(current: str = APP_VERSION, allow_beta: Optional[bool] = None,
          api: Optional[str] = None, plat: Optional[str] = None,
          session=None) -> CheckResult:
    """Najde nejnovější **podepsané** vydání novější než ``current``.

    Vyhazuje UpdateError při chybě sítě (volající rozhodne, zda ji ukázat).
    """
    if allow_beta is None:
        allow_beta = beta_enabled()
    api = (api or API_BASE).rstrip("/")
    plat = plat or platform_key()
    s = session or _session()
    raw = _get(s, f"{api}/repos/{REPO}/releases?per_page=100", 4 * 1024 * 1024,
               accept="application/vnd.github+json")
    try:
        releases = json.loads(raw.decode("utf-8"))
    except Exception as exc:
        raise UpdateError("network", "invalid JSON from GitHub") from exc
    if not isinstance(releases, list):
        raise UpdateError("network", "unexpected GitHub response")

    cands = []
    for rel in releases:
        if not isinstance(rel, dict) or rel.get("draft"):
            continue
        pre = bool(rel.get("prerelease"))
        if pre and not allow_beta:
            continue
        tag = str(rel.get("tag_name") or "")
        # vydání aplikace pro Android (android-v…) nejsou pro počítač
        if not tag[:1] in ("v", "V"):
            continue
        ver = tag.lstrip("vV")
        if not ver or not is_newer(ver, current):
            continue
        cands.append((version_key(ver), ver, rel))
    cands.sort(key=lambda c: c[0], reverse=True)

    result = CheckResult()
    for _k, ver, rel in cands:
        assets = {a.get("name"): a for a in rel.get("assets") or []
                  if isinstance(a, dict)}
        if MANIFEST_NAME not in assets or SIG_NAME not in assets:
            result.rejected.append((ver, "unsigned"))
            LOG.warning("Vydání %s nemá podepsaný manifest – přeskočeno", ver)
            continue
        try:
            data = _get(s, assets[MANIFEST_NAME]["browser_download_url"],
                        MAX_MANIFEST_BYTES)
            sig = _get(s, assets[SIG_NAME]["browser_download_url"], 1024)
            m = load_verified_manifest(data, sig)
        except UpdateError as exc:
            if exc.code in ("network", "rate_limit"):
                raise
            result.rejected.append((ver, exc.code))
            LOG.warning("Vydání %s odmítnuto: %s %s", ver, exc.code,
                        exc.detail)
            continue
        if m["version"].lstrip("vV") != ver or \
                bool(m.get("prerelease")) != bool(rel.get("prerelease")):
            result.rejected.append((ver, "mismatch"))
            LOG.warning("Vydání %s: manifest nesouhlasí s vydáním", ver)
            continue
        a = m["assets"].get(plat)
        if not a:
            result.rejected.append((ver, "no_platform"))
            LOG.info("Vydání %s nemá balíček pro %s", ver, plat)
            continue
        rasset = assets.get(a["name"])
        if not rasset:
            result.rejected.append((ver, "missing_asset"))
            continue
        result.info = UpdateInfo(
            version=ver, tag=str(rel.get("tag_name") or ""),
            notes=str(rel.get("body") or ""),
            is_beta=bool(rel.get("prerelease")),
            page_url=str(rel.get("html_url") or RELEASES_PAGE),
            asset_name=a["name"],
            asset_url=str(rasset.get("browser_download_url") or ""),
            size=a["size"], sha256=a["sha256"],
            published=str(rel.get("published_at") or "")[:10])
        break
    return result


def check_for_update(current: str = APP_VERSION,
                     allow_beta: Optional[bool] = None) -> Optional[UpdateInfo]:
    """Zjednodušená kontrola: UpdateInfo, nebo None (i při chybě sítě)."""
    try:
        return check(current, allow_beta).info
    except UpdateError as exc:
        LOG.info("Kontrola aktualizací selhala: %s %s", exc.code, exc.detail)
        return None


# ---- stažení -----------------------------------------------------------

def download(info: UpdateInfo, dest_dir: str,
             progress: Optional[Callable[[int, int], None]] = None,
             cancel: Optional[Callable[[], bool]] = None,
             session=None) -> str:
    """Stáhne balíček a ověří velikost i SHA-256 podle podepsaného manifestu."""
    if not info.asset_url or not info.sha256 or info.size <= 0:
        raise UpdateError("no_platform")
    os.makedirs(dest_dir, exist_ok=True)
    dest = os.path.join(dest_dir, info.asset_name)
    s = session or _session()
    h = hashlib.sha256()

    class _HashWriter:
        def __init__(self, f):
            self.f = f

        def write(self, chunk):
            h.update(chunk)
            self.f.write(chunk)

    try:
        with open(dest, "wb") as f:
            got = _get(s, info.asset_url, info.size, progress=progress,
                       total=info.size, out=_HashWriter(f), cancel=cancel)
        if got != info.size:
            raise UpdateError("bad_hash", f"size {got} != {info.size}")
        if h.hexdigest() != info.sha256:
            raise UpdateError("bad_hash", "sha256 mismatch")
    except BaseException:
        try:
            os.remove(dest)
        except OSError:
            pass
        raise
    return dest


# ---- instalace ---------------------------------------------------------

def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def install_root(executable: Optional[str] = None) -> Optional[str]:
    """Adresář nainstalované aplikace (onedir složka / ``KREEKET.app``).
    None, když KREEKET běží ze zdrojových kódů."""
    if executable is None:
        if not is_frozen():
            return None
        executable = sys.executable
    exe = os.path.abspath(executable)
    if os_key() == "macos":
        p = exe
        while p and p != os.path.dirname(p):
            if p.endswith(".app"):
                return p
            p = os.path.dirname(p)
        return None
    return os.path.dirname(exe)


def self_update_blocker(root: Optional[str]) -> Optional[str]:
    """Důvod, proč se aplikace nemůže aktualizovat sama (kód), nebo None."""
    if root is None:
        return "source"
    if "/AppTranslocation/" in root:
        return "translocated"
    parent = os.path.dirname(root)
    if not os.access(parent, os.W_OK) or not os.access(root, os.W_OK):
        return "readonly"
    return None


def _safe_member_path(base: str, name: str) -> str:
    if not name or name.startswith(("/", "\\")) or re.match(r"^[A-Za-z]:", name):
        raise UpdateError("bad_archive", f"absolute path {name!r}")
    target = os.path.realpath(os.path.join(base, name))
    if target != base and not target.startswith(base + os.sep):
        raise UpdateError("bad_archive", f"path outside {name!r}")
    return target


def extract(archive: str, dest: str) -> None:
    """Bezpečně rozbalí .tar.gz/.zip do ``dest`` (nic mimo, žádné odkazy ven)."""
    base = os.path.realpath(dest)
    os.makedirs(base, exist_ok=True)
    if archive.endswith((".tar.gz", ".tgz")):
        with tarfile.open(archive, "r:gz") as tf:
            members = tf.getmembers()
            for mem in members:
                _safe_member_path(base, mem.name)
                if mem.issym() or mem.islnk():
                    link_base = os.path.dirname(os.path.join(base, mem.name)) \
                        if mem.issym() else base
                    _safe_member_path(base, os.path.relpath(
                        os.path.join(link_base, mem.linkname), base))
                elif not (mem.isfile() or mem.isdir()):
                    raise UpdateError("bad_archive", f"special {mem.name!r}")
            try:
                tf.extractall(base, members=members, filter="data")
            except TypeError:                   # Python bez filtrů
                tf.extractall(base, members=members)
    elif archive.endswith(".zip"):
        with zipfile.ZipFile(archive) as zf:
            for info in zf.infolist():
                name = info.filename.replace("\\", "/")
                target = _safe_member_path(base, name)
                mode = (info.external_attr >> 16) & 0o170000
                if mode == stat.S_IFLNK:
                    raise UpdateError("bad_archive", f"symlink {name!r}")
                if name.endswith("/"):
                    os.makedirs(target, exist_ok=True)
                    continue
                os.makedirs(os.path.dirname(target), exist_ok=True)
                with zf.open(info) as src, open(target, "wb") as out:
                    shutil.copyfileobj(src, out)
                perm = (info.external_attr >> 16) & 0o777
                if perm and os.name != "nt":
                    os.chmod(target, perm)
    else:
        raise UpdateError("bad_archive", archive)


def prepare(archive: str, root: str, version: str) -> str:
    """Rozbalí balíček vedle instalace a vrátí cestu k nové složce/aplikaci."""
    top, exe_rel = _BUNDLE[os_key()]
    parent = os.path.dirname(os.path.abspath(root))
    staging = os.path.join(parent, f".kreeket-update-{_safe_tag(version)}")
    shutil.rmtree(staging, ignore_errors=True)
    extract(archive, staging)
    new_top = os.path.join(staging, top)
    exe = os.path.join(new_top, exe_rel)
    if not os.path.isfile(exe):
        shutil.rmtree(staging, ignore_errors=True)
        raise UpdateError("bad_archive", f"missing {top}/{exe_rel}")
    if os.name != "nt":
        os.chmod(exe, os.stat(exe).st_mode | 0o111)
    return new_top


def _safe_tag(v: str) -> str:
    return re.sub(r"[^A-Za-z0-9._\-]", "_", v)[:40]


def _ps_quote(s: str) -> str:
    return "'" + s.replace("'", "''") + "'"


def windows_script(pid: int, root: str, new_top: str, launch: bool,
                   args: list, log_path: str) -> str:
    """PowerShell skript: počká na ukončení KREEKETu, vymění složky
    (s návratem při chybě) a spustí novou verzi."""
    old = root + f".old-{int(time.time())}"
    exe = os.path.join(root, "kreeket.exe")
    arglist = ",".join(_ps_quote(a) for a in args) or "@()"
    fail_args = _ps_quote("--update-failed")
    return f"""$ErrorActionPreference = 'Stop'
$root = {_ps_quote(root)}
$new = {_ps_quote(new_top)}
$old = {_ps_quote(old)}
$exe = {_ps_quote(exe)}
$log = {_ps_quote(log_path)}
try {{ Wait-Process -Id {int(pid)} -Timeout 90 -ErrorAction SilentlyContinue }} catch {{}}
$ok = $false
for ($i = 0; $i -lt 40; $i++) {{
  try {{ Move-Item -LiteralPath $root -Destination $old; $ok = $true; break }}
  catch {{ Start-Sleep -Milliseconds 500 }}
}}
if ($ok) {{
  try {{ Move-Item -LiteralPath $new -Destination $root }}
  catch {{ Move-Item -LiteralPath $old -Destination $root; $ok = $false }}
}}
"ok=$ok" | Out-File -FilePath $log -Encoding utf8
if ({'$true' if launch else '$false'}) {{
  if ($ok) {{ Start-Process -FilePath $exe -ArgumentList {arglist} }}
  else {{ Start-Process -FilePath $exe -ArgumentList {fail_args} }}
}}
if ($ok) {{ Remove-Item -LiteralPath $old -Recurse -Force -ErrorAction SilentlyContinue }}
"""


def apply(new_top: str, root: str, relaunch_args: list,
          launch: bool = True) -> None:
    """Nahradí instalaci ``root`` novou verzí ``new_top`` a (volitelně)
    spustí novou verzi. Volající pak aplikaci ukončí."""
    pid = os.getpid()
    args = ["--wait-for-pid", str(pid)] + list(relaunch_args)
    if os_key() == "windows":
        log_path = os.path.join(os.path.dirname(new_top), "update-result.txt")
        script = os.path.join(tempfile.gettempdir(),
                              f"kreeket-update-{pid}.ps1")
        with open(script, "w", encoding="utf-8-sig") as f:
            f.write(windows_script(pid, root, new_top, launch, args,
                                   log_path))
        flags = 0x00000008 | 0x00000200 | 0x08000000  # DETACHED|NEWGROUP|NOWIN
        subprocess.Popen(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
             "-WindowStyle", "Hidden", "-File", script],
            creationflags=flags, close_fds=True)
        return
    old = root + f".old-{int(time.time())}"
    os.rename(root, old)
    try:
        os.rename(new_top, root)
    except Exception:
        os.rename(old, root)
        raise
    shutil.rmtree(os.path.dirname(new_top), ignore_errors=True)
    if not launch:
        return
    if os_key() == "macos":
        cmd = ["open", "-n", root, "--args"] + args
    else:
        cmd = [os.path.join(root, _BUNDLE["linux"][1])] + args
    subprocess.Popen(cmd, start_new_session=True, close_fds=True,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL)


def cleanup_leftovers(root: Optional[str] = None) -> None:
    """Smaže zbytky po minulé aktualizaci (``*.old-*``, staging)."""
    root = root or install_root()
    if not root:
        return
    parent = os.path.dirname(os.path.abspath(root))
    base = os.path.basename(root)
    try:
        names = os.listdir(parent)
    except OSError:
        return
    for name in names:
        if name.startswith(base + ".old-") or name.startswith(
                ".kreeket-update-"):
            shutil.rmtree(os.path.join(parent, name), ignore_errors=True)


def wait_for_pid(pid: int, timeout: float = 60.0) -> None:
    """Počká, až skončí proces ``pid`` (stará verze po aktualizaci)."""
    deadline = time.time() + timeout
    if os.name == "nt":
        try:
            import ctypes
            k32 = ctypes.windll.kernel32
            h = k32.OpenProcess(0x00100000, False, int(pid))  # SYNCHRONIZE
            if h:
                k32.WaitForSingleObject(h, int(timeout * 1000))
                k32.CloseHandle(h)
        except Exception:
            pass
        return
    while time.time() < deadline:
        try:
            os.kill(int(pid), 0)
        except OSError:
            return
        time.sleep(0.2)
