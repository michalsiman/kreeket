# KREEKET – přechody mezi stránkami okna (Paměti, Rádio, Dočasný seznam…)
# Copyright (C) 2026 OK1SIM – GPLv3 (viz COPYING).
import os
import shutil
import sys

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication, QEvent       # noqa: E402
from PySide6.QtWidgets import QApplication                # noqa: E402

from chirp.okui import qt_app                             # noqa: E402

IMAGES = os.path.join(os.path.dirname(__file__), "..", "images")
PAGES = (qt_app.NAV_KANALY, qt_app.NAV_RADIO_CFG, qt_app.NAV_TEMP,
         qt_app.NAV_SETTINGS, qt_app.NAV_ABOUT)


def _spin(n=4):
    """Události jako v běžícím programu: zrušené části okna opravdu zmizí
    (samotné processEvents() odložené mazání nedělá)."""
    for _ in range(n):
        QApplication.processEvents()
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)


@pytest.fixture
def win(monkeypatch, tmp_path):
    app = QApplication.instance() or QApplication([])
    errors = []
    monkeypatch.setattr(sys, "excepthook", lambda *a: errors.append(a[1]))
    monkeypatch.setattr(qt_app, "set_flag", lambda *a: None)
    monkeypatch.setattr(qt_app, "set_cfg", lambda *a: None)
    monkeypatch.setattr(qt_app, "get_flag", lambda _n, default=True: default)
    w = qt_app.KreeketWindow()
    w.resize(1500, 850)
    w.show()
    app.processEvents()
    w.errors = errors
    w.tmp = tmp_path
    yield w
    w._dirty = False
    w.close()
    _spin()
    assert not errors


def _load(w, name):
    path = str(w.tmp / name)
    shutil.copy(os.path.join(IMAGES, name), path)
    w.load_image(path)
    _spin()


def _check(w, page):
    assert w._nav == page and not w.errors
    if page == qt_app.NAV_KANALY and w.radio is not None:
        assert w.table.isVisible() and w.panel.isVisible()
        assert w.body.isAncestorOf(w.table) and w.body.isAncestorOf(w.panel)
        assert w.model.rowCount() > 0


@pytest.mark.parametrize("image", [None, "Baofeng_UV-5R_Mini.img",
                                   "Yaesu_FT-8800.img"])
def test_every_page_from_every_page(win, image):
    w = win
    if image:
        _load(w, image)
    for a in PAGES:
        for b in PAGES:
            for page in (a, b, a):
                w._select_nav(page)
                _spin()
                _check(w, page)


def test_edit_leave_and_return(win):
    w = win
    _load(w, "Baofeng_UV-5R_Mini.img")
    c = next(c for c in w.channels if not c.empty)
    w._select_numbers({c.number})
    _spin()
    form = w.panel.findChild(qt_app._PanelForm)
    form.e_name.setText("NAVRAT")                 # rozepsané, nepotvrzené
    w._select_nav(qt_app.NAV_RADIO_CFG)
    _spin()
    w._select_nav(qt_app.NAV_KANALY)
    _spin()
    _check(w, qt_app.NAV_KANALY)
    assert next(x for x in w.channels if x.number == c.number).name == "NAVRAT"
    w._history_step(-1)
    _spin()
    assert next(x for x in w.channels if x.number == c.number).name == c.name
    w._on_toggle_extra(True)
    w._on_toggle_panel(False)
    w._on_toggle_panel(True)
    _spin()
    w._select_nav(qt_app.NAV_TEMP)
    _spin()
    _load(w, "Yaesu_FT-8800.img")                 # jiný obraz odjinud
    w._select_nav(qt_app.NAV_KANALY)
    _spin()
    _check(w, qt_app.NAV_KANALY)


@pytest.mark.parametrize("width", [900, 1000, 1180, 1500, 2200])
def test_header_is_never_cut(win, width):
    """Název stránky, rádio, přehled změn i čtení a zápis jsou vidět celé."""
    from chirp.okui import i18n
    w = win
    fm = w.fontMetrics()
    if fm.horizontalAdvance("n" * 20) > 12 * fm.height():
        pytest.skip("stroj bez písem: náhradní znaky jsou moc široké")
    _load(w, "Baofeng_UV-5R_Mini.img")
    old = i18n._current["lang"]
    try:
        for lang in i18n.LANGS:
            i18n._current["lang"] = lang
            w._rebuild()
            w.resize(width, 700)
            w._dirty = True
            w.changes_btn.setText("")
            c = next(c for c in w.channels if not c.empty)
            c.name = "X"                         # aby byl vidět přehled změn
            w._hist_refresh()
            type(w.radio).MODEL, model = "TH-D74 (clone mode) XL", \
                type(w.radio).MODEL
            try:
                w._update_subtitle()
                _spin()
                assert w.width() >= width
                assert not w.changes_btn.isHidden()
                for x in (w.title, w.subtitle, w.changes_btn,
                          *w.top_actions):
                    assert x.isVisible()
                    assert x.width() >= x.sizeHint().width(), (
                        i18n._current["lang"], x.text())
                assert w.titlebar.isAncestorOf(w.top_actions[-1])
            finally:
                type(w.radio).MODEL = model
    finally:
        i18n._current["lang"] = old
