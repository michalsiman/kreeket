# KREEKET – úprava kanálu nesmí změnit nic, na co uživatel nesáhl
# Copyright (C) 2026 OK1SIM – GPLv3 (viz COPYING).
import os
import shutil
from dataclasses import replace

import pytest

from chirp.okui import backend

IMAGES = os.path.join(os.path.dirname(__file__), "..", "images")


def _open(name):
    return backend.open_image(os.path.join(IMAGES, name))


def _first(radio, cond):
    chans, _rf = backend.read_channels(radio)
    return next(c for c in chans if not c.empty and c.freq and cond(c))


def test_fixed_channel_can_be_renamed():
    radio = _open("Baofeng_UV-5G_Mini.img")          # GMRS: pevné kmitočty
    c = _first(radio, lambda c: "GMRS" in c.name)
    ok, err = backend.set_channel(radio, c.number, replace(c, name="FAMILY"))
    assert ok, err
    assert backend.read_one(radio, c.number).name == "FAMILY"
    ok, _err = backend.set_channel(radio, c.number,
                                   replace(c, freq=c.freq + 1_000_000))
    assert not ok                                    # kmitočet dál hlídá


def test_non_ascii_name_stays():
    radio = _open("Quansheng_UV-K5_losehu.img")
    c = _first(radio, lambda c: not c.name.isascii())
    new = "Low" if c.power != "Low" else "High"
    ok, err = backend.set_channel(radio, c.number, replace(c, power=new))
    assert ok, err
    assert backend.read_one(radio, c.number).name == c.name


@pytest.fixture
def win(monkeypatch):
    pytest.importorskip("PySide6")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    from chirp.okui import qt_app
    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(qt_app, "set_flag", lambda *a: None)
    monkeypatch.setattr(qt_app, "set_cfg", lambda *a: None)
    monkeypatch.setattr(qt_app, "get_flag", lambda _n, default=True: default)
    w = qt_app.KreeketWindow()
    w.resize(2600, 900)
    w.show()
    app.processEvents()
    yield w
    w._dirty = False
    w.close()


@pytest.mark.parametrize("name,cond", [
    ("Baofeng_UV-5R_Mini.img", lambda c: c.tmode == ""),
    ("Alinco_DR735T.img", lambda c: c.tmode == "DTCS"),
    ("BTECH_UV-5X3.img", lambda c: c.tmode == "DTCS"),
    ("Baofeng_UV-17.img", lambda c: c.tmode == "Cross"),
    ("Yaesu_FT-817ND.img", lambda c: c.duplex == "split"),
    ("TYT_TH-UVF1.img", lambda c: True),
])
def test_window_rename(win, tmp_path, name, cond):
    from chirp.okui import qt_app
    path = str(tmp_path / name)
    shutil.copy(os.path.join(IMAGES, name), path)
    w = win
    w.load_image(path)
    c = _first(w.radio, cond)
    c = next(x for x in w.channels if x.number == c.number)
    dlg = qt_app.ChannelEditDialog(w, w, c)
    assert dlg.result_channel(c, remember=False) == c
    dlg.e_name.setText("AB")
    new = dlg.result_channel(c, remember=False)
    assert new == replace(c, name="AB")
    ok, err = backend.set_channel(w.radio, c.number, new)
    assert ok, err
    z = backend.read_one(w.radio, c.number)
    assert replace(z, name="", comment="") == replace(c, name="", comment="")
    # zrušení DTCS nebo Cross ve formuláři pořád funguje
    if c.tmode in ("DTCS", "Cross"):
        assert dlg.e_tone.currentText().startswith(c.tmode)
        dlg.e_tone.setCurrentIndex(0)
        assert dlg.result_channel(c, remember=False).tmode == ""
