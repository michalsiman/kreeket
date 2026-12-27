# KREEKET – testy Zpět/Znovu, přehledu změn, panelu a skupin v okně
# Copyright (C) 2026 OK1SIM – GPLv3 (viz COPYING).
import os

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QDialog  # noqa: E402

from chirp.okui import backend, qt_app, zones  # noqa: E402

IMG = os.path.join(os.path.dirname(__file__), "..", "images",
                   "Baofeng_UV-5R_Mini.img")


@pytest.fixture
def win(monkeypatch, tmp_path):
    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(qt_app, "set_flag", lambda *a: None)
    monkeypatch.setattr(qt_app, "set_cfg", lambda *a: None)
    monkeypatch.setattr(qt_app, "get_flag", lambda _n, default=True: default)
    path = tmp_path / "mini.img"
    path.write_bytes(open(IMG, "rb").read())
    radio = backend.open_image(str(path))
    monkeypatch.setattr(type(radio), "HAS_ZONES", True, raising=False)
    w = qt_app.KreeketWindow()
    w.resize(2600, 900)
    w.show()
    w.load_image(str(path))
    app.processEvents()
    yield w
    w._dirty = False
    w.close()


def _pump():
    for _ in range(4):
        QApplication.processEvents()


def _ch(w, n):
    return next(c for c in w.channels if c.number == n)


def _pick(combo, text):
    i = combo.findText(text)
    assert i >= 0
    combo.setCurrentIndex(i)
    combo.activated.emit(i)
    _pump()


def test_panel_edit_undo(win):
    w = win
    assert w.panel.isVisible() and w.panel.form is None
    w.model.set_checked({2})
    before = _ch(w, 2)
    f = w.panel.form
    # pouhé zobrazení nic neukládá
    w.panel.flush()
    assert not w._hist.can_undo and not w._dirty
    f.e_name.setText("PMR 2")
    f.e_name.editingFinished.emit()
    _pump()
    assert _ch(w, 2).name == "PMR 2" and w.model.changed == {2}
    assert w.undo_btn.isEnabled() and w.changes_btn.isVisible()
    _pick(w.panel.form.e_power, "Low")
    assert _ch(w, 2).power == "Low"
    # vymazaná frekvence kanál nesmaže, jen ukáže chybu
    w.panel.form.e_freq.setText("")
    w.panel.form.e_freq.editingFinished.emit()
    assert _ch(w, 2).freq == before.freq and not w.panel.err.isHidden()
    w._reload_channels(select={2})
    w.panel._show(w.panel._selected(), w.panel._key)
    w._history_step(-1)
    assert _ch(w, 2).power == before.power and _ch(w, 2).name == "PMR 2"
    assert w.panel.form.e_power.currentText() == before.power
    w._history_step(-1)
    assert _ch(w, 2).name == before.name and w.model.changed == set()
    assert not w.undo_btn.isEnabled() and w.redo_btn.isEnabled()
    w._history_step(1)
    assert _ch(w, 2).name == "PMR 2"


def test_panel_unfinished_goes_to_old_channel(win):
    """Rozepsaný název patří kanálu, u kterého se psal."""
    w = win
    w.model.set_checked({2})
    w.panel.form.e_name.setText("STARY")
    w.model.set_checked({3})
    _pump()
    assert _ch(w, 2).name == "STARY" and _ch(w, 3).name != "STARY"
    assert w.panel.form.base.number == 3
    w.panel.form.e_name.setText("TRI")
    w._flush_radio_settings()             # Uložit / Zapsat
    assert _ch(w, 3).name == "TRI"


def test_panel_bulk(win):
    w = win
    w.model.set_checked({2, 3, 4})
    f = w.panel.form
    assert isinstance(f, qt_app._PanelBulk)
    _pick(f.rows["power"], "Low")
    assert {_ch(w, n).power for n in (2, 3, 4)} == {"Low"}
    assert w.model.checked == {2, 3, 4} and w.model.changed == {2, 3, 4}
    w._history_step(-1)                   # jeden krok pro všechny
    assert w.model.changed == set() and not w._hist.can_undo
    # rozdílné hodnoty se neukazují jako společné
    w.model.set_checked({2})
    _pick(w.panel.form.e_power, "Low")
    w.model.set_checked({2, 3})
    assert w.panel.form.rows["power"].currentIndex() == -1


def test_panel_new_channel(win):
    w = win
    n = next(c.number for c in w.channels if c.empty)
    w.model.set_checked({n})
    w.panel.form.e_name.setText("NOVY")
    w.panel.flush()
    assert _ch(w, n).empty                # bez frekvence se nic neukládá
    w.panel.form.e_freq.setText("145,5")
    w.panel.form.e_freq.editingFinished.emit()
    _pump()
    assert _ch(w, n).freq == 145500000 and _ch(w, n).name == "NOVY"
    assert w.panel.form.e_extra           # u obsazeného i další volby


def test_panel_only_wide(win):
    w = win
    w.resize(1000, 700)
    _pump()
    assert not w.panel.isVisible() and not w.panel_cb.isVisible()


def test_groups(win):
    w = win
    assert not w.groups.isVisible()
    for n, m in (("PMR", [2, 3]), ("RPT", [5])):
        zones.add(w.radio, n)
        zones.assign(w.radio, n, m)
    w._autosave()
    w._reload_channels()
    assert w.groups.isVisible()
    assert [b.text().split()[0] for _k, b in w.groups._chips][1:] == [
        "PMR", "RPT"]
    w.groups._pick("z:PMR")
    assert [c.number for c in w.model.visible] == [2, 3]
    w._history_step(-1)                   # zóny zmizely → zase všechno
    assert zones.get(w.radio) is None and w.model.group == ""
    assert not w.groups.isVisible() and len(w.model.visible) > 3


def test_changes_dialog_and_write(win, monkeypatch):
    w = win
    w.model.set_checked({1})
    w._erase_sel()
    seen = {}

    def fake(dlg):
        seen["text"] = dlg.view.toPlainText()
        return QDialog.Rejected
    monkeypatch.setattr(qt_app.ChangesDialog, "exec", fake)
    monkeypatch.setattr(w, "_resolve_connection",
                        lambda _f: seen.setdefault("wrote", True))
    w._radio_write_flow()
    assert "1" in seen["text"] and "144.92500" in seen["text"]
    assert "wrote" not in seen            # Zrušit = nic se nezapíše
    # po zápisu je výchozí stav to, co je v rádiu
    w._hist.mark_written(w._hist.freeze(w.radio, w.channels))
    w._hist_refresh()
    assert w.model.changed == set() and not w.changes_btn.isVisible()
    assert w._hist.can_undo


def test_undo_settings(win):
    w = win
    w._select_nav(qt_app.NAV_RADIO_CFG)
    before = w.radio._mmap.get_packed()

    def first(group):
        for el in group:
            if hasattr(el, "value"):
                v = el.value
                if not isinstance(v, list) and hasattr(v, "get_options"):
                    return v
            else:
                got = first(el)
                if got is not None:
                    return got
    v = first(w._radio_settings)
    v.set_value(next(o for o in v.get_options() if o != str(v)))
    w._rs_pending = True
    w._history_step(-1)                   # nejdřív uloží, pak vrátí
    assert w.radio._mmap.get_packed() == before
    assert w._hist.can_redo and not w._rs_pending


def test_no_undo_during_transfer(win):
    w = win
    w.model.set_checked({1})
    w._erase_sel()
    w.body.setEnabled(False)              # běží čtení nebo zápis
    w._history_step(-1)
    assert _ch(w, 1).empty
    w.body.setEnabled(True)


def test_extra_columns_visible_next_to_panel(win):
    """Další sloupce nesmí vedle panelu zůstat celé mimo obraz."""
    w = win
    w.resize(1464, 875)
    w._on_toggle_extra(True)
    _pump()
    _pump()
    t, first = w.table, len(qt_app.CH_COLS)
    assert w.panel.isVisible() and w.model.columnCount() > first
    x = t.columnViewportPosition(first)
    assert 0 <= x and x + t.columnWidth(first) <= t.viewport().width()
    w.model.set_checked({2})
    _pump()
    assert w.panel.form.e_extra
    # bez panelu zase obvyklé pořadí
    w.resize(1000, 800)
    _pump()
    _pump()
    hh = t.horizontalHeader()
    assert not w.panel.isVisible()
    assert [hh.visualIndex(c) for c in range(first + 1)] == list(range(first + 1))


def test_panel_says_why_no_extra(win):
    w = win
    empty = next(c.number for c in w.channels if c.empty)
    w.model.set_checked({empty})
    _pump()
    texts = [x.text() for x in w.panel.findChildren(qt_app.QLabel)]
    assert (qt_app.t("panel.extra_later") in texts) != bool(w.panel.form.e_extra)


def test_name_and_freq_never_cut(win):
    """Název a frekvence musí být vidět celé, ať je okno jakkoli úzké."""
    w = win
    name, rx = qt_app.COL_NAME, qt_app.COL_RX

    def whole():
        t = w.table
        return all(t.columnWidth(c) >= t.sizeHintForColumn(c)
                   for c in (name, rx))

    for width in (2600, 1464, 1000):
        w.resize(width, 875)
        _pump()
        _pump()
        assert whole(), width
    w.resize(1464, 875)
    _pump()
    ch = _ch(w, 2)
    ch.name = "W" * 16
    w.model.beginResetModel()
    w.model.endResetModel()
    assert whole()
    w.table.setColumnWidth(name, 60)        # tažení myší pod délku textu
    w.table.setColumnWidth(rx, 40)
    assert whole()
    w.model.set_checked({2})
    _pump()
    for e in (w.panel.form.e_name, w.panel.form.e_freq):
        assert e.fontMetrics().horizontalAdvance(e.text()) + 20 <= e.width()
