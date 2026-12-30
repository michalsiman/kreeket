# KREEKET – TSQL: ukazuje a zachovává se tón, který rádio opravdu používá
# Copyright (C) 2026 OK1SIM – GPLv3 (viz COPYING).
import os
import shutil
from dataclasses import replace

import pytest

from chirp.okui import backend

IMAGES = os.path.join(os.path.dirname(__file__), "..", "images")


def _tsql(radio):
    chans, _rf = backend.read_channels(radio)
    return next(c for c in chans if not c.empty and c.tmode == "TSQL"
                and c.freq)


@pytest.mark.parametrize("name,tone", [
    ("Baofeng_5RM.img", 123.0), ("Alinco_DR735T.img", 100.0),
    ("Yaesu_FT-7800_7900.img", 107.2), ("Yaesu_VX-177.img", 114.8)])
def test_shown_and_written(name, tone):
    radio = backend.open_image(os.path.join(IMAGES, name))
    c = _tsql(radio)
    assert c.tone == tone
    start = radio._mmap.get_packed()
    ok, err = backend.set_channel(radio, c.number, c)
    assert ok, err
    assert backend.read_one(radio, c.number).tone == tone
    assert radio._mmap.get_packed() == start
    # web posílá u TSQL jen ctone
    ok, err = backend.set_channel(radio, c.number, replace(c, ctone=136.5))
    assert ok, err
    assert backend.read_one(radio, c.number).tone == 136.5


def test_copy_between_radios():
    src = _tsql(backend.open_image(os.path.join(IMAGES, "Baofeng_5RM.img")))
    dst = backend.open_image(os.path.join(IMAGES, "Yaesu_FT-7800_7900.img"))
    lo = dst.get_features().memory_bounds[0]
    assert backend.place_channels_at(dst, [replace(src, extra=[])], lo)[0] == 1
    assert backend.read_one(dst, lo).tone == src.tone


def test_window_edit_keeps_tone(monkeypatch, tmp_path):
    pytest.importorskip("PySide6")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    from chirp.okui import qt_app
    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(qt_app, "set_flag", lambda *a: None)
    monkeypatch.setattr(qt_app, "set_cfg", lambda *a: None)
    monkeypatch.setattr(qt_app, "get_flag", lambda _n, default=True: default)
    path = str(tmp_path / "x.img")
    shutil.copy(os.path.join(IMAGES, "Baofeng_5RM.img"), path)
    w = qt_app.KreeketWindow()
    try:
        w.resize(2600, 900)
        w.show()
        w.load_image(path)
        app.processEvents()
        n = _tsql(w.radio).number
        c = next(x for x in w.channels if x.number == n)
        assert w.model._display(c, qt_app.COL_CTC) == "123"
        w.model.set_checked({n})
        f = w.panel.form
        f.e_name.setText("NOVY")
        f.e_name.editingFinished.emit()
        app.processEvents()
        c = backend.read_one(w.radio, n)
        assert c.name == "NOVY" and c.ctone == 123.0
        # přepnutí Tone → TSQL nechá tón, který je vidět
        i = w.panel.form.e_ctc.findText("100")
        w.panel.form.e_ctc.setCurrentIndex(i)
        w.panel.form.e_ctc.activated.emit(i)
        app.processEvents()
        assert backend.read_one(w.radio, n).ctone == 100.0
    finally:
        w._dirty = False
        w.close()
