# KREEKET – testy přepínače částí paměti (Left/Right…) v okně
# Copyright (C) 2026 OK1SIM – GPLv3 (viz COPYING).
import os
import shutil

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

from chirp.okui import parts, qt_app  # noqa: E402

IMAGES = os.path.join(os.path.dirname(__file__), "..", "images")


@pytest.fixture
def win(monkeypatch, tmp_path):
    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(qt_app, "set_flag", lambda *a: None)
    monkeypatch.setattr(qt_app, "set_cfg", lambda *a: None)
    monkeypatch.setattr(qt_app, "get_flag", lambda _n, default=True: default)
    path = str(tmp_path / "ft.img")
    shutil.copy(os.path.join(IMAGES, "Yaesu_FT-8800.img"), path)
    w = qt_app.KreeketWindow()
    w.resize(2600, 900)
    w.show()
    w.load_image(path)
    app.processEvents()
    yield w
    w._dirty = False
    w.close()


def _pump():
    for _ in range(4):
        QApplication.processEvents()


def _tab(w, i):
    return dict(w.groups._chips)["p:%d" % i]


def _used(w):
    return [c for c in w.channels if not c.empty]


def test_switch_edit_undo(win):
    w = win
    assert w.groups.isVisible()
    assert [b.text() for _k, b in w.groups._chips] == ["Left  34", "Right  36"]
    assert _tab(w, 0).isChecked() and not _tab(w, 1).isChecked()
    assert "(70)" in w._nav_text(qt_app.NAV_KANALY)
    left = [vars(c) for c in w.channels]
    _tab(w, 1).click()
    _pump()
    assert _tab(w, 1).isChecked() and not _tab(w, 0).isChecked()
    assert len(_used(w)) == 36
    assert not w._hist.can_undo and not w.model.changed

    # rozepsaný název se uloží do části, kde vznikl
    num = _used(w)[0].number
    w.model.set_checked({num})
    w.panel.form.e_name.setFocus()
    w.panel.form.e_name.setText("RIGHT1")
    _tab(w, 0).click()
    _pump()
    assert parts.current(w.radio) == 0
    assert [vars(c) for c in w.channels] == left
    if not w._hist.can_undo:            # bez okenního správce nemá pole fokus
        _tab(w, 1).click()
        _pump()
        w.model.set_checked({num})
        w.panel.form.e_name.setText("RIGHT1")
        w.panel.form.e_name.editingFinished.emit()
        _pump()
        _tab(w, 0).click()
        _pump()
    assert w._hist.can_undo and w.changes_btn.isVisible()
    assert [vars(c) for c in w.channels] == left
    rows = w._change_rows()
    assert len(rows) == 1 and rows[0]["num"] == f"Right {num}"
    # Zpět ukáže část, kde se měnilo
    w._history_step(-1)
    _pump()
    assert parts.current(w.radio) == 1 and _tab(w, 1).isChecked()
    assert not w._hist.can_undo and w._change_rows() == []


def test_plain_radio_hides_tabs(win, tmp_path):
    path = str(tmp_path / "k5.img")
    shutil.copy(os.path.join(IMAGES, "Yaesu_FT-60.img"), path)
    win.load_image(path)
    _pump()
    assert not any(k.startswith("p:") for k, _b in win.groups._chips)
