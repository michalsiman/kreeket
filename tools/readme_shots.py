#!/usr/bin/env python3
"""Snímky počítačové verze pro README (docs/screenshots).

    .venv/bin/python tools/readme_shots.py cs      # docs/screenshots/cs/*.png
    .venv/bin/python tools/readme_shots.py en
    .venv/bin/python tools/readme_shots.py multi   # languages.png, themes.png
    .venv/bin/python tools/readme_shots.py phone   # cs|en/phone.png ze snímků
                                                   # telefonu (android/play/shots.py)

Běží bez obrazovky a s prázdnou domovskou složkou, aby se do snímků nedostalo
nic z nastavení toho, kdo je pořizuje. Bloky bere z BLOCKS (kreeket-blocks).
"""
import base64
import builtins
import json
import os
import shutil
import sys
import tempfile
import traceback
from dataclasses import replace

builtins._ = lambda s, *a, **k: s
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
BLOCKS = os.environ.get("BLOCKS", os.path.expanduser("~/src/kreeket-blocks"))
OUT = os.path.join(ROOT, "docs", "screenshots")
HOME = tempfile.mkdtemp(prefix="kreeket-shots-")
os.environ.update(HOME=HOME, XDG_STATE_HOME=HOME, XDG_CONFIG_HOME=HOME,
                  QT_QPA_PLATFORM="offscreen", KREEKET_NO_UPDATE_CHECK="1")

from PySide6.QtCore import Qt, QRect                          # noqa: E402
from PySide6.QtGui import QImage, QPainter                    # noqa: E402
from PySide6.QtWidgets import (QApplication, QLineEdit,       # noqa: E402
                               QListWidget)
from chirp.okui import backend, blocks, comm, i18n, zones     # noqa: E402
from chirp.okui import qt_app as q, theme as T                # noqa: E402

IDENT = "Quansheng_UV-K10_Pro_F4WAT"
MINI = os.path.join(ROOT, "tests", "images", "Baofeng_UV-5R_Mini.img")
MEM = ("iaru-r1-2m-fm-simplex", "iaru-r1-70cm-fm-simplex", "pmr446")
SCRATCH = ("pmr446", "shared-channels-cz", "airport-lkpr-praha")


def pump(app, n=8):
    for _ in range(n):
        app.processEvents()


def block(name):
    for base, _dirs, files in os.walk(os.path.join(BLOCKS, "blocks")):
        if name + ".json" in files:
            return blocks.load_file(os.path.join(base, name + ".json"))
    raise SystemExit("chybí blok " + name)


def library():
    files = {}
    root = os.path.join(BLOCKS, "blocks")
    for base, _dirs, names in os.walk(root):
        for n in names:
            if n.endswith(".json"):
                p = os.path.join(base, n)
                with open(p, encoding="utf-8") as f:
                    files[os.path.relpath(p, BLOCKS)] = f.read()
    return files


def window(app, lang, theme="dark", size=(1464, 875)):
    i18n.load_saved_lang = lambda *a, **k: None
    i18n._current["lang"] = lang
    T.load_saved = lambda *a, **k: T.apply(theme)
    T.save = lambda *a, **k: None
    T.apply(theme)
    comm.list_ports = lambda *a, **k: []
    w = q.KreeketWindow()
    w._autosave = lambda *a, **k: None
    w._load_blankable_async = lambda: None
    w._blankable_idents = {IDENT}
    w.resize(*size)
    w.show()
    radio = backend.new_radio(IDENT)
    items = [c for n in MEM for c in blocks.to_channels(block(n), lang)]
    backend.place_channels_at(radio, items, 1)
    w.radio = radio
    w.loaded_path = os.path.join(HOME, "uv-k10pro.img")
    w.channels, w.features = backend.read_channels(radio)
    w._show_empty = False
    w._dirty = False
    w._hist_start("file")
    w._select_nav(q.NAV_KANALY)
    pump(app)
    return w


def mini_radio(lang):
    """UV-5R Mini s firmwarem Open-UV5R-Mini: umí zóny, takže i skupiny."""
    magic = b"\x00\xffchirp\xeeimg\x00\x01"
    with open(MINI, "rb") as f:
        raw = f.read().split(magic)[0]
    meta = {"rclass": "UV5RMiniOpen", "vendor": "Baofeng",
            "model": "UV-5R Mini", "variant": "Open-UV5R-Mini",
            "chirp_version": "daily-20260101"}
    path = os.path.join(HOME, "uv5r-mini.img")
    with open(path, "wb") as f:
        f.write(raw + magic + base64.b64encode(json.dumps(meta).encode()))
    radio = backend.open_image(path)
    chans, _rf = backend.read_channels(radio)
    backend.erase_in_place(radio, [c.number for c in chans if not c.empty])
    pos = 1
    for name, zone in (("pmr446", "PMR446"),
                       ("iaru-r1-2m-fm-simplex", "2 m"),
                       ("iaru-r1-70cm-fm-simplex", "70 cm")):
        items = blocks.to_channels(block(name), lang)
        backend.place_channels_at(radio, items, pos)
        zones.add(radio, zone)
        zones.assign(radio, zone, list(range(pos, pos + len(items))))
        pos += len(items)
    hike = "Hory" if lang == "cs" else "Hiking"
    zones.add(radio, hike)
    zones.assign(radio, hike, [1, 2, 3])
    backend.save_radio(radio, path)
    return path


def mini_window(app, lang, theme="dark"):
    """Skupiny podle zón, panel úprav a označené změny."""
    w = window(app, lang, theme)
    del w._autosave                     # tady je potřeba: přidává kroky Zpět
    w.load_image(mini_radio(lang))
    w._show_empty = False
    w._reload_channels()
    pump(app)
    names = (("Chata", "Tábor", "Auto 1") if lang == "cs"
             else ("Cabin", "Camp", "Car 1"))
    for num, name in zip((2, 3, 5), names):
        c = next(x for x in w.channels if x.number == num)
        backend.set_channel(w.radio, num, replace(c, name=name))
        w._autosave()
        w._reload_channels()
    w.model.set_checked({2})
    w._update_sel_label()
    w._hist_refresh()
    pump(app)
    return w


def one(app, lang):
    out = os.path.join(OUT, lang)
    os.makedirs(out, exist_ok=True)
    w = window(app, lang)

    def shot(name, x=None):
        pump(app)
        (x or w).grab().toImage().convertToFormat(
            QImage.Format_RGB888).save(os.path.join(out, name + ".png"))

    demo = mini_window(app, lang)
    shot("memories", demo)
    dlg = q.ChangesDialog(demo, demo._change_rows(), demo._hist.kind)
    dlg.resize(640, 420)
    dlg.show()
    shot("changes", dlg)
    dlg.close()
    demo.hide()
    d = q.ChannelEditDialog(w, w, w.model.visible[0])
    d.show()
    shot("channel-edit", d)
    d.close()
    w._select_nav(q.NAV_RADIO_CFG)
    shot("radio-settings")
    w.scratch = [c for n in SCRATCH for c in blocks.to_channels(block(n), lang)]
    w._renumber_scratch()
    w._select_nav(q.NAV_TEMP)
    w._update_nav_counts()
    shot("scratch-list")
    w.scratch_filter.setText("radar")
    shot("scratch-filter")
    w.scratch_filter.clear()
    w._select_nav(q.NAV_SETTINGS)
    shot("settings-radios")
    blocks.save_cache(library(), "https://github.com/michalsiman/kreeket-blocks")
    box = []
    run = q.FramedDialog.exec
    q.FramedDialog.exec = lambda d: (d.resize(1240, 740), d.show(),
                                     box.append(d), 0)[3]
    try:
        w._blocks_dialog()
    finally:
        q.FramedDialog.exec = run
    lst = box[0].findChildren(QListWidget)[0]
    for i in range(lst.count()):
        if "PMR446" in lst.item(i).text():
            lst.setCurrentRow(i)
    shot("block-library", box[0])
    box[0].findChildren(QLineEdit)[0].setText(
        "námořní" if lang == "cs" else "marine")
    pump(app)
    lst.setCurrentRow(0)
    shot("block-library-search", box[0])


def grid(images, cols, width, gap=12):
    ims = [i.scaledToWidth(width, Qt.SmoothTransformation) for i in images]
    h = ims[0].height()
    rows = -(-len(ims) // cols)
    res = QImage(cols * width + (cols - 1) * gap, rows * h + (rows - 1) * gap,
                 QImage.Format_ARGB32)
    res.fill(Qt.transparent)
    p = QPainter(res)
    for n, im in enumerate(ims):
        p.drawImage(QRect((n % cols) * (width + gap), (n // cols) * (h + gap),
                          width, h), im)
    p.end()
    return res


def phone():
    """Čtyři snímky telefonu vedle sebe (z fastlane, pořídí je shots.py)."""
    meta = os.path.join(ROOT, "android", "fastlane", "metadata", "android")
    for lang, loc in (("cs", "cs-CZ"), ("en", "en-US")):
        ims = [QImage(os.path.join(meta, loc, "images", "phoneScreenshots",
                                   f"{n}.png")) for n in (1, 3, 4, 6)]
        grid(ims, 4, 420, 24).save(os.path.join(OUT, lang, "phone.png"))


def multi(app):
    def grab(lang, theme):
        w = mini_window(app, lang, theme)
        w._apply_theme()
        w.model.set_checked({2})
        w._update_sel_label()
        pump(app)
        im = w.grab().toImage()
        w.hide()
        w.deleteLater()
        return im
    grid([grab(x, "dark") for x in ("cs", "de", "fr", "ru", "pt", "hi")],
         2, 660).save(os.path.join(OUT, "languages.png"))
    grid([grab("en", x) for x in ("light", "rose", "ocean", "nord", "forest",
                                  "contrast")],
         3, 528).save(os.path.join(OUT, "themes.png"))


if __name__ == "__main__":
    app = QApplication([])
    try:
        if sys.argv[1] == "multi":
            multi(app)
        elif sys.argv[1] == "phone":
            phone()
        else:
            one(app, sys.argv[1])
        rc = 0
    except Exception:
        with open(os.path.join(tempfile.gettempdir(), "readme_shots.log"),
                  "w", encoding="utf-8") as f:
            traceback.print_exc(file=f)
        rc = 1
    shutil.rmtree(HOME, ignore_errors=True)
    os._exit(rc)
