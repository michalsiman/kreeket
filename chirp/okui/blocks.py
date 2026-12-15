# KREEKET – knihovna bloků kanálů (stahování z GitHubu, cache, hledání)
# Copyright (C) 2026 OK1SIM
# Licence: GPLv3 (viz COPYING). Fork projektu CHIRP (KK7DS a přispěvatelé).

"""Bloky kanálů (PMR446, CB, sdílené kanály, námořní VHF, letiště…).

Bloky NEJSOU součástí aplikace. Leží ve veřejném repozitáři
``github.com/michalsiman/kreeket-blocks`` (každý blok = jeden JSON soubor ve
složce ``blocks/``, formát viz :mod:`chirp.okui.blockformat`). Aplikace je
stáhne až na pokyn uživatele (tlačítko „Aktualizovat bloky") jako jeden ZIP
archiv repozitáře, zvaliduje a uloží do lokální cache. Po čerstvé instalaci
tedy žádné bloky nejsou.
"""

from __future__ import annotations

import io
import json
import logging
import os
import time
import zipfile
from dataclasses import dataclass, field
from typing import Callable, Optional

from chirp.okui import blockformat as bf

LOG = logging.getLogger(__name__)

REPO = "michalsiman/kreeket-blocks"
BRANCH = "main"
REPO_URL = f"https://github.com/{REPO}"
ZIP_URL = f"{REPO_URL}/archive/refs/heads/{BRANCH}.zip"
HOWTO_URL = f"{REPO_URL}#how-to-add-a-block"

CACHE_NAME = "kreeket_blocks_cache.json"
CACHE_SCHEMA = 1
_TIMEOUT = 25
_MAX_ZIP = 20 * 1024 * 1024          # max velikost staženého ZIPu
_MAX_FILE = 1024 * 1024              # max velikost jednoho bloku
_MAX_TOTAL = 40 * 1024 * 1024        # max rozbalený objem (ochrana)


@dataclass
class Library:
    """Načtené bloky + informace o tom, odkud a kdy jsou."""
    blocks: list = field(default_factory=list)
    fetched_at: float = 0.0
    source: str = ""
    errors: list = field(default_factory=list)   # (cesta, text chyby)

    @property
    def empty(self) -> bool:
        return not self.blocks

    def countries(self) -> list[str]:
        """Konkrétní země (ISO kódy), které se v blocích vyskytují."""
        out = set()
        for b in self.blocks:
            for c in b.countries:
                if c == "all":
                    continue
                out.update(bf.REGIONS.get(c, (c,)))
        return sorted(out)

    def search(self, query: str = "", country: str = "",
               category: str = "") -> list:
        res = [b for b in self.blocks
               if b.applies_to(country)
               and (not category or b.category == category)
               and b.matches(query)]
        return res


# --- cache ----------------------------------------------------------------
def _cache_path() -> Optional[str]:
    try:
        from chirp import platform as chirp_platform
        return chirp_platform.get_platform().config_file(CACHE_NAME)
    except Exception:
        return None


def _parse_files(files: dict) -> Library:
    lib = Library()
    seen = {}
    for path in sorted(files):
        try:
            block = bf.parse_block(files[path], path=path, strict=False)
        except bf.BlockError as exc:
            LOG.warning("blok %s je neplatný: %s", path, exc)
            lib.errors.append((path, "; ".join(exc.errors[:3])))
            continue
        if block.id in seen:
            lib.errors.append((path, f"duplicate id '{block.id}'"))
            continue
        seen[block.id] = path
        lib.blocks.append(block)
    lib.blocks.sort(key=lambda b: (b.category, bf.fold(b.name)))
    return lib


def load_cached(path: Optional[str] = None) -> Library:
    """Načte bloky z lokální cache (žádná síť). Bez cache = prázdná knihovna."""
    path = path or _cache_path()
    if not path or not os.path.exists(path):
        return Library()
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if data.get("schema") != CACHE_SCHEMA:
            return Library()
        lib = _parse_files(data.get("files") or {})
        lib.fetched_at = float(data.get("fetched_at") or 0)
        lib.source = data.get("source") or ""
        return lib
    except Exception as exc:
        LOG.warning("cache bloků nelze načíst (%s): %s", path, exc)
        return Library()


def save_cache(files: dict, source: str, path: Optional[str] = None,
               fetched_at: Optional[float] = None) -> None:
    path = path or _cache_path()
    if not path:
        return
    data = {"schema": CACHE_SCHEMA, "source": source,
            "fetched_at": fetched_at or time.time(), "files": files}
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    os.replace(tmp, path)


def clear_cache(path: Optional[str] = None) -> None:
    path = path or _cache_path()
    if path and os.path.exists(path):
        os.remove(path)


# --- stažení --------------------------------------------------------------
def files_from_zip(blob: bytes) -> dict:
    """Z archivu repozitáře vytáhne texty všech ``blocks/**/*.json``.

    Klíč = cesta relativně ke kořeni repozitáře (``blocks/cz/x.json``).
    Nic se nerozbaluje na disk; hlídá se velikost (ochrana proti zip bombě).
    """
    out: dict[str, str] = {}
    total = 0
    with zipfile.ZipFile(io.BytesIO(blob)) as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            parts = info.filename.split("/")
            # první složka = "<repo>-<branch>/"
            rel = "/".join(parts[1:]) if len(parts) > 1 else parts[0]
            if not rel.startswith("blocks/") or not rel.endswith(".json"):
                continue
            if ".." in parts or rel.split("/")[-1].startswith("_"):
                continue                 # _šablony apod. se nenačítají
            if info.file_size > _MAX_FILE:
                LOG.warning("blok %s je příliš velký, přeskočen", rel)
                continue
            total += info.file_size
            if total > _MAX_TOTAL:
                raise ValueError("archive too large")
            with zf.open(info) as fh:
                data = fh.read(_MAX_FILE + 1)
            if len(data) > _MAX_FILE:
                continue
            out[rel] = data.decode("utf-8-sig", errors="replace")
    return out


def _ssl_context():
    """TLS kontext s certifikáty z balíčku certifi (je přibalený i ve
    zmražených buildech, kde systémové úložiště nemusí být k nalezení)."""
    import ssl
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl.create_default_context()


def download(url: str = ZIP_URL,
             progress: Optional[Callable[[int], None]] = None) -> bytes:
    import urllib.request
    req = urllib.request.Request(url, headers={
        "User-Agent": "KREEKET-blocks", "Accept": "application/zip"})
    with urllib.request.urlopen(req, timeout=_TIMEOUT,
                                context=_ssl_context()) as resp:
        size = int(resp.headers.get("Content-Length") or 0)
        buf = bytearray()
        while True:
            chunk = resp.read(64 * 1024)
            if not chunk:
                break
            buf.extend(chunk)
            if len(buf) > _MAX_ZIP:
                raise ValueError("download too large")
            if progress and size:
                progress(min(99, int(len(buf) * 100 / size)))
    return bytes(buf)


def update(url: str = ZIP_URL, cache_path: Optional[str] = None,
           progress: Optional[Callable[[int], None]] = None) -> Library:
    """Stáhne aktuální bloky z GitHubu, uloží do cache a vrátí knihovnu.

    Při chybě sítě vyhodí výjimku a stávající cache zůstane beze změny.
    """
    blob = download(url, progress)
    files = files_from_zip(blob)
    if not files:
        raise ValueError("no blocks found in the repository")
    now = time.time()
    lib = _parse_files(files)
    # do cache jen platné bloky (neplatné by se stejně zahodily)
    good = {b.path: files[b.path] for b in lib.blocks}
    save_cache(good, url, cache_path, fetched_at=now)
    lib.fetched_at = now
    lib.source = url
    return lib


def load_file(path: str) -> "bf.Block":
    """Načte blok z lokálního souboru (pro autory bloků – vyzkoušení)."""
    with open(path, "rb") as f:
        return bf.parse_block(f.read(), path=os.path.basename(path),
                              strict=False)


# --- převod na kanály aplikace --------------------------------------------
_CROSS = {  # (tx, rx) druh tónu → CHIRP cross_mode
    ("C", "C"): "Tone->Tone", ("C", "D"): "Tone->DTCS",
    ("D", "C"): "DTCS->Tone", ("D", "D"): "DTCS->DTCS",
    ("D", ""): "DTCS->", ("", "C"): "->Tone", ("", "D"): "->DTCS",
}


def _tones(ch) -> dict:
    """Tóny bloku → pole kanálu (tmode, rtone, ctone, dtcs, …)."""
    tx, rx = ch.tone_tx, ch.tone_rx
    out = {"tmode": "", "rtone": 88.5, "ctone": 88.5, "dtcs": 23,
           "rx_dtcs": 23, "dtcs_polarity": "NN", "cross_mode": ""}
    if tx is None and rx is None:
        return out
    pol = ("R" if tx is not None and tx.is_dcs and tx.polarity == "I"
           else "N") + ("R" if rx is not None and rx.is_dcs
                        and rx.polarity == "I" else "N")
    out["dtcs_polarity"] = pol
    if tx is not None and not tx.is_dcs:
        out["rtone"] = tx.hz
    if rx is not None and not rx.is_dcs:
        out["ctone"] = rx.hz
    if tx is not None and tx.is_dcs:
        out["dtcs"] = tx.dcs
    if rx is not None and rx.is_dcs:
        out["rx_dtcs"] = rx.dcs
    kt = "" if tx is None else ("D" if tx.is_dcs else "C")
    kr = "" if rx is None else ("D" if rx.is_dcs else "C")
    if kt == "C" and kr == "":
        out["tmode"] = "Tone"
    elif kt == "C" and kr == "C" and tx.hz == rx.hz:
        out["tmode"] = "TSQL"
    elif kt == "D" and kr == "D" and tx.dcs == rx.dcs:
        out["tmode"] = "DTCS"
        out["rx_dtcs"] = tx.dcs
    else:
        out["tmode"] = "Cross"
        out["cross_mode"] = _CROSS[(kt, kr)]
    return out


def _duplex(ch) -> tuple[str, int]:
    if ch.rx_only:
        return "off", 0
    if ch.tx_hz is None or ch.tx_hz == ch.rx_hz:
        return "", 0
    diff = ch.tx_hz - ch.rx_hz
    if abs(diff) > 50_000_000:            # jiné pásmo → split (offset = TX)
        return "split", ch.tx_hz
    return ("+" if diff > 0 else "-"), abs(diff)


def to_channels(block, lang: str = "en", start: int = 0) -> list:
    """Převede blok na seznam :class:`backend.Channel` (pro dočasný seznam)."""
    from chirp.okui import backend
    out = []
    for i, ch in enumerate(block.channels):
        dup, off = _duplex(ch)
        tones = _tones(ch)
        out.append(backend.Channel(
            number=start + i, name=ch.name, freq=ch.rx_hz, duplex=dup,
            offset=off, mode=ch.effective_mode, power=ch.power,
            comment=ch.comment_for(lang),
            tmode=tones["tmode"], rtone=tones["rtone"], ctone=tones["ctone"],
            dtcs=tones["dtcs"], rx_dtcs=tones["rx_dtcs"],
            dtcs_polarity=tones["dtcs_polarity"],
            cross_mode=tones["cross_mode"],
            lat=ch.lat, lon=ch.lon, location=ch.location))
    return out


def tone_text(ch) -> str:
    """Čitelný popis tónů kanálu bloku (pro náhled)."""
    tx, rx = ch.tone_tx, ch.tone_rx
    if tx is None and rx is None:
        return ""
    if tx is not None and rx is not None and str(tx) == str(rx):
        return f"⇄ {tx}"
    parts = []
    if tx is not None:
        parts.append(f"TX {tx}")
    if rx is not None:
        parts.append(f"RX {rx}")
    return " / ".join(parts)


# --- online bloky (zabudovaní poskytovatelé) -------------------------------
class ProviderError(RuntimeError):
    """Poskytovatel online bloku selhal. ``code`` = důvod pro UI."""

    def __init__(self, msg, code="failed"):
        super().__init__(msg)
        self.code = code


def fetch_dynamic(block, context: Optional[dict] = None,
                  progress: Optional[Callable[[str, int], None]] = None):
    """Stáhne kanály online bloku od zabudovaného poskytovatele.

    context: hodnoty z nastavení aplikace (``rb_token``, ``rb_contact``).
    Vrací seznam :class:`backend.Channel`; při chybě :class:`ProviderError`.
    """
    from chirp.okui import repeaters
    context = context or {}
    dyn = block.dynamic or {}
    prov = dyn.get("provider")
    params = dyn.get("params") or {}
    if prov not in bf.PROVIDERS:
        raise ProviderError(f"unknown provider '{prov}'", "unsupported")
    if prov == "smoce-cz-repeaters":
        res = repeaters.fetch_czech_repeaters(progress=progress)
    elif prov == "repeaterbook":
        token = (context.get("rb_token") or "").strip()
        if not token:
            raise ProviderError("RepeaterBook token missing", "need_rb_token")
        res = repeaters.fetch_repeaterbook(
            token, context.get("rb_contact") or "",
            country=params["country"], progress=progress)
    else:                                    # pragma: no cover (registr)
        raise ProviderError(f"provider '{prov}' not implemented",
                            "unsupported")
    if not res.ok:
        raise ProviderError(res.error)
    return res.channels
