# KREEKET - testy bezpečných aktualizací (běží na Linuxu, Windows i macOS)
# SPDX-License-Identifier: GPL-3.0-or-later
import base64
import hashlib
import http.server
import io
import json
import os
import subprocess
import sys
import tarfile
import threading
import zipfile

import pytest

pytest.importorskip("cryptography")
from cryptography.hazmat.primitives import serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric.ed25519 import (  # noqa: E402
    Ed25519PrivateKey)

from chirp.okui import updater  # noqa: E402

PLAT = updater.platform_key()
TOP, EXE_REL = updater._BUNDLE[updater.os_key()]
EXT = ".zip" if updater.os_key() == "windows" else ".tar.gz"


def _pub(key):
    return base64.b64encode(key.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw)).decode()


@pytest.fixture
def keys(monkeypatch):
    good, backup, evil = (Ed25519PrivateKey.generate() for _ in range(3))
    monkeypatch.setattr(updater, "TRUSTED_KEYS",
                        {"primary": _pub(good), "backup": _pub(backup)})
    return good, backup, evil


def _sign(key, data):
    return base64.b64encode(key.sign(data))


def _manifest(version, assets, prerelease=False):
    return (json.dumps({"format": "kreeket-update", "schema": 1,
                        "version": version, "prerelease": prerelease,
                        "assets": assets}) + "\n").encode()


def _bundle_archive(marker: str) -> bytes:
    """Archiv s instalací pro aktuální OS (obsah = ``marker``)."""
    buf = io.BytesIO()
    if EXT == ".zip":
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr(f"{TOP}/{EXE_REL.replace(os.sep, '/')}", marker)
            zf.writestr(f"{TOP}/_internal/data.txt", marker)
    else:
        with tarfile.open(fileobj=buf, mode="w:gz") as tf:
            for name in (f"{TOP}/{EXE_REL}", f"{TOP}/_internal/data.txt"):
                data = marker.encode()
                ti = tarfile.TarInfo(name)
                ti.size = len(data)
                ti.mode = 0o755
                tf.addfile(ti, io.BytesIO(data))
    return buf.getvalue()


# ------------------------------------------------------------------ verze

def test_version_order():
    order = ["0.1.0-dev", "0.2.0-dev", "0.2.0-alpha.1", "0.2.0-beta.1",
             "0.2.0-beta.2", "0.2.0-beta.10", "0.2.0-rc.1", "0.2.0", "0.2.1",
             "0.10.0", "1.0.0"]
    keys = [updater.version_key(v) for v in order]
    assert keys == sorted(keys)
    assert updater.is_newer("v0.2.0", "0.2.0-beta.3")
    assert not updater.is_newer("0.1.9", "0.2.0-dev")
    assert updater.version_key("0.2") == updater.version_key("0.2.0")


# ----------------------------------------------------------------- podpisy

def test_signature_good_backup_bad(keys):
    good, backup, evil = keys
    data = b"manifest"
    assert updater.verify_signature(data, _sign(good, data)) == "primary"
    assert updater.verify_signature(data, _sign(backup, data)) == "backup"
    for sig in (_sign(evil, data), _sign(good, data + b"x"), b"garbage",
                b""):
        with pytest.raises(updater.UpdateError) as e:
            updater.verify_signature(data, sig)
        assert e.value.code == "bad_signature"


def test_embedded_keys_are_valid():
    assert len(updater._public_keys()) == 2


@pytest.mark.parametrize("asset", [
    {"name": "../evil.zip", "size": 1, "sha256": "0" * 64},
    {"name": "a.zip", "size": 0, "sha256": "0" * 64},
    {"name": "a.zip", "size": 1, "sha256": "XYZ"},
    {"name": "a b.zip", "size": 1, "sha256": "0" * 64},
])
def test_manifest_rejects_bad_assets(asset):
    with pytest.raises(updater.UpdateError):
        updater.parse_manifest(_manifest("1.0.0", {PLAT: asset}))


def test_url_allowlist(monkeypatch):
    monkeypatch.delenv("KREEKET_UPDATE_API", raising=False)
    updater._check_url("https://github.com/michalsiman/kreeket/releases/x")
    updater._check_url("https://release-assets.githubusercontent.com/a")
    for bad in ("http://github.com/x", "https://evil.example/x",
                "https://github.com.evil.example/x",
                "http://127.0.0.1:8000/x", "file:///etc/passwd"):
        with pytest.raises(updater.UpdateError):
            updater._check_url(bad)


# --------------------------------------------------- falešný GitHub (HTTP)

class _Server:
    def __init__(self):
        self.files = {}
        self.releases = []
        srv = self

        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                path = self.path.split("?")[0]
                if path.endswith("/releases"):
                    body = json.dumps(srv.releases).encode()
                elif path in srv.files:
                    body = srv.files[path]
                else:
                    self.send_response(404)
                    self.end_headers()
                    return
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        self.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.httpd.server_port}"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def add_release(self, tag, assets, prerelease=False, draft=False):
        rel = {"tag_name": tag, "prerelease": prerelease, "draft": draft,
               "body": f"notes {tag}", "html_url": f"{self.url}/r/{tag}",
               "published_at": "2026-12-15T10:00:00Z", "assets": []}
        for name, data in assets.items():
            path = f"/dl/{tag}/{name}"
            self.files[path] = data
            rel["assets"].append({"name": name,
                                  "browser_download_url": self.url + path})
        self.releases.append(rel)

    def signed_release(self, key, tag, payload: bytes, prerelease=False,
                       manifest_version=None, draft=False):
        name = f"kreeket-{PLAT}{EXT}"
        man = _manifest(manifest_version or tag.lstrip("v"), {
            PLAT: {"name": name, "size": len(payload),
                   "sha256": hashlib.sha256(payload).hexdigest()}},
            prerelease)
        self.add_release(tag, {name: payload, updater.MANIFEST_NAME: man,
                               updater.SIG_NAME: _sign(key, man)},
                         prerelease, draft)


@pytest.fixture
def server(monkeypatch):
    s = _Server()
    monkeypatch.setenv("KREEKET_UPDATE_API", s.url)
    yield s
    s.httpd.shutdown()


def test_check_picks_newest_signed(keys, server):
    good, _backup, evil = keys
    server.signed_release(good, "v0.3.0", b"stable")
    server.signed_release(good, "v0.4.0-beta.1", b"beta", prerelease=True)
    server.add_release("v0.5.0", {f"kreeket-{PLAT}{EXT}": b"unsigned"})
    server.signed_release(evil, "v0.6.0", b"evil")
    server.signed_release(good, "v0.7.0", b"lie", manifest_version="0.1.0")
    server.signed_release(good, "v0.9.0", b"draft", draft=True)

    r = updater.check("0.2.0", allow_beta=False, api=server.url)
    assert r.info.version == "0.3.0" and not r.info.is_beta
    assert r.info.notes == "notes v0.3.0"
    rejected = dict(r.rejected)
    assert rejected == {"0.7.0": "mismatch", "0.6.0": "bad_signature",
                        "0.5.0": "unsigned"}

    r = updater.check("0.2.0", allow_beta=True, api=server.url)
    assert r.info.version == "0.4.0-beta.1" and r.info.is_beta

    r = updater.check("0.4.0", allow_beta=True, api=server.url)
    assert r.info is None                    # nic novějšího podepsaného


def test_check_ignores_android_releases(keys, server):
    # vydání aplikace pro Android (android-v…) desktop vůbec nebere v úvahu
    good = keys[0]
    server.signed_release(good, "v0.3.0", b"desktop")
    server.add_release("android-v0.9.0.7000",
                       {"KREEKET-0.9.0-android.apk": b"apk"}, prerelease=True)
    r = updater.check("0.2.0", allow_beta=True, api=server.url)
    assert r.info.version == "0.3.0" and r.rejected == []


def test_check_other_platform_skipped(keys, server):
    good = keys[0]
    man = _manifest("0.3.0", {"plan9-mips": {"name": "x.zip", "size": 1,
                                             "sha256": "0" * 64}})
    server.add_release("v0.3.0", {"x.zip": b"x", updater.MANIFEST_NAME: man,
                                  updater.SIG_NAME: _sign(good, man)})
    r = updater.check("0.2.0", allow_beta=False, api=server.url)
    assert r.info is None and r.rejected == [("0.3.0", "no_platform")]


def test_download_verifies_hash(keys, server, tmp_path):
    good = keys[0]
    payload = _bundle_archive("NEW")
    server.signed_release(good, "v0.3.0", payload)
    info = updater.check("0.2.0", allow_beta=False, api=server.url).info
    seen = []
    path = updater.download(info, str(tmp_path / "dl"),
                            progress=lambda g, t: seen.append(g))
    assert open(path, "rb").read() == payload and seen[-1] == len(payload)

    # podvržený obsah na serveru (jiný než v podepsaném manifestu)
    server.files[f"/dl/v0.3.0/{info.asset_name}"] = payload[:-1] + b"!"
    with pytest.raises(updater.UpdateError) as e:
        updater.download(info, str(tmp_path / "dl2"))
    assert e.value.code == "bad_hash"
    assert not os.path.exists(tmp_path / "dl2" / info.asset_name)

    # větší soubor, než slibuje manifest → přerušit
    server.files[f"/dl/v0.3.0/{info.asset_name}"] = payload + b"x" * 1000
    with pytest.raises(updater.UpdateError) as e:
        updater.download(info, str(tmp_path / "dl3"))
    assert e.value.code == "too_big"


# ---------------------------------------------------------------- archivy

def _tar(tmp_path, members):
    p = tmp_path / "a.tar.gz"
    with tarfile.open(p, "w:gz") as tf:
        for ti, data in members:
            tf.addfile(ti, io.BytesIO(data) if data is not None else None)
    return str(p)


def test_extract_rejects_traversal(tmp_path):
    z = tmp_path / "evil.zip"
    with zipfile.ZipFile(z, "w") as zf:
        zf.writestr("../evil.txt", "x")
    with pytest.raises(updater.UpdateError):
        updater.extract(str(z), str(tmp_path / "out"))

    ti = tarfile.TarInfo("../../evil.txt")
    ti.size = 1
    with pytest.raises(updater.UpdateError):
        updater.extract(_tar(tmp_path, [(ti, b"x")]), str(tmp_path / "o2"))

    link = tarfile.TarInfo("kreeket/link")
    link.type = tarfile.SYMTYPE
    link.linkname = "/etc/passwd"
    with pytest.raises(updater.UpdateError):
        updater.extract(_tar(tmp_path, [(link, None)]), str(tmp_path / "o3"))

    up = tarfile.TarInfo("kreeket/up")
    up.type = tarfile.SYMTYPE
    up.linkname = "../../outside"
    with pytest.raises(updater.UpdateError):
        updater.extract(_tar(tmp_path, [(up, None)]), str(tmp_path / "o4"))

    dev = tarfile.TarInfo("kreeket/dev")
    dev.type = tarfile.CHRTYPE
    with pytest.raises(updater.UpdateError):
        updater.extract(_tar(tmp_path, [(dev, None)]), str(tmp_path / "o5"))


@pytest.mark.skipif(os.name == "nt", reason="symlinky v tar (macOS bundle)")
def test_extract_keeps_internal_symlinks(tmp_path):
    f = tarfile.TarInfo("KREEKET.app/Contents/Frameworks/QtCore.real")
    f.size = 2
    ln = tarfile.TarInfo("KREEKET.app/Contents/Frameworks/QtCore")
    ln.type = tarfile.SYMTYPE
    ln.linkname = "QtCore.real"
    out = tmp_path / "out"
    updater.extract(_tar(tmp_path, [(f, b"ok"), (ln, None)]), str(out))
    p = out / "KREEKET.app/Contents/Frameworks/QtCore"
    assert p.is_symlink() and p.read_text() == "ok"


# -------------------------------------------------------- výměna instalace

def _fake_install(tmp_path, marker="OLD"):
    root = tmp_path / "apps" / TOP
    exe = root / EXE_REL
    exe.parent.mkdir(parents=True)
    exe.write_text(marker)
    (root / "_internal").mkdir()
    (root / "_internal" / "data.txt").write_text(marker)
    return str(root)


def test_prepare_and_swap(tmp_path):
    root = _fake_install(tmp_path)
    arch = tmp_path / f"kreeket-{PLAT}{EXT}"
    arch.write_bytes(_bundle_archive("NEW"))
    assert updater.self_update_blocker(root) is None
    new_top = updater.prepare(str(arch), root, "0.3.0")
    assert os.path.isfile(os.path.join(new_top, EXE_REL))

    if updater.os_key() == "windows":
        # skript PowerShellu spustíme synchronně (bez nového spuštění)
        done = subprocess.run([sys.executable, "-c", "pass"])
        assert done.returncode == 0
        script = tmp_path / "upd.ps1"
        log = tmp_path / "result.txt"
        script.write_text(updater.windows_script(
            999999, root, new_top, False, [], str(log)), encoding="utf-8-sig")
        subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy",
                        "Bypass", "-File", str(script)], check=True,
                       timeout=120)
        assert "ok=True" in log.read_text(encoding="utf-8-sig")
    else:
        updater.apply(new_top, root, [], launch=False)

    assert open(os.path.join(root, EXE_REL)).read() == "NEW"
    assert open(os.path.join(root, "_internal", "data.txt")).read() == "NEW"
    updater.cleanup_leftovers(root)
    left = sorted(os.listdir(os.path.dirname(root)))
    assert left == [TOP], left


def test_install_root_and_blockers(tmp_path):
    if updater.os_key() == "macos":
        exe = "/Applications/KREEKET.app/Contents/MacOS/kreeket"
        assert updater.install_root(exe) == "/Applications/KREEKET.app"
        assert updater.self_update_blocker(
            "/private/var/folders/x/AppTranslocation/Y/d/KREEKET.app") \
            == "translocated"
    else:
        exe = os.path.join(str(tmp_path), "kreeket", "kreeket")
        assert updater.install_root(exe) == os.path.join(str(tmp_path),
                                                          "kreeket")
    assert updater.self_update_blocker(None) == "source"


def test_update_dialog_end_to_end(keys, server, tmp_path, monkeypatch):
    """GUI: kontrola → dialog → stažení → ověření → rozbalení → výměna."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    import time
    from PySide6.QtWidgets import QApplication
    from chirp.okui import qt_app
    app = QApplication.instance() or QApplication([])
    good = keys[0]
    server.signed_release(good, "v99.0.0", _bundle_archive("NEW"))
    monkeypatch.setattr(updater, "API_BASE", server.url)
    root = _fake_install(tmp_path)
    monkeypatch.setattr(updater, "install_root", lambda *a: root)
    applied = []
    monkeypatch.setattr(updater, "apply",
                        lambda new_top, r, args, launch=True:
                        applied.append((new_top, r, args)))
    monkeypatch.setattr(QApplication, "quit", lambda *a: None)

    w = qt_app.KreeketWindow()
    w._upd_no_exec = True
    res = updater.check("1.0.0", allow_beta=False)
    assert res.info and res.info.version == "99.0.0"
    w._update = res.info
    w._mark_update_nav()
    assert "●" in w._nav_items[qt_app.NAV_ABOUT].text()
    dlg = w._update_dialog(res.info)
    btn = [b for b in dlg.findChildren(qt_app.QPushButton)
           if b.text() == qt_app.t("upd.install")][0]
    assert btn.isEnabled()
    btn.click()
    deadline = time.time() + 30
    while not applied and time.time() < deadline:
        app.processEvents()
        time.sleep(0.02)
    assert applied, "aktualizace se nedokončila"
    new_top, r, args = applied[0]
    assert r == root and args[0] == "--updated-from"
    assert open(os.path.join(new_top, EXE_REL)).read() == "NEW"


def test_update_dialog_from_source_disables_install(monkeypatch):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication
    from chirp.okui import qt_app
    QApplication.instance() or QApplication([])
    w = qt_app.KreeketWindow()
    w._upd_no_exec = True
    info = updater.UpdateInfo(version="99.0.0", notes="**Novinky**")
    dlg = w._update_dialog(info)                 # běh ze zdrojů → nejde
    btn = [b for b in dlg.findChildren(qt_app.QPushButton)
           if b.text() == qt_app.t("upd.install")][0]
    assert not btn.isEnabled()
