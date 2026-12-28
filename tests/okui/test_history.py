# KREEKET – testy Zpět/Znovu, přehledu změn a skupin
# Copyright (C) 2026 OK1SIM – GPLv3 (viz COPYING).
import os
from dataclasses import replace

import pytest

from chirp.okui import backend, history, zones

IMAGES = os.path.join(os.path.dirname(__file__), "..", "images")


def _open(name):
    path = os.path.join(IMAGES, name)
    if not os.path.exists(path):
        pytest.skip("chybí " + name)
    radio = backend.open_image(path)
    chans, _rf = backend.read_channels(radio)
    h = history.History()
    h.start(radio, chans)
    return radio, chans, h


def _raw(radio):
    if isinstance(getattr(radio, "memories", None), list):
        return [dict(vars(m)) for m in radio.memories]
    return radio._mmap.get_packed()


def _chans(radio):
    return backend.read_channels(radio)[0]


@pytest.mark.parametrize("name", [
    "Baofeng_UV-5R.img", "Baofeng_UV-5R_Mini.img", "Quansheng_UV-K5.img",
    "Yaesu_FT-60.img", "Icom_IC-2730A.img",
    "Kenwood_TH-D74_clone_mode.img", "Generic_CSV.csv", "TYT_TH-9800.img"])
def test_undo_redo(name):
    radio, chans, h = _open(name)
    if not history.supported(radio):
        pytest.skip("živé rádio")
    start = _raw(radio)
    assert not h.can_undo and not h.commit(radio)       # beze změny žádný krok
    assert h.changes(radio, chans) == []
    used = [c.number for c in chans if not c.empty][:3]
    if not used:
        pytest.skip("prázdný obraz")
    backend.erase_in_place(radio, used[:1])
    if not h.commit(radio):
        pytest.skip("paměť nejde smazat")
    one = _raw(radio)
    left = [c.number for c in _chans(radio) if not c.empty]
    ch = h.changes(radio, _chans(radio))
    assert ch[0]["kind"] == "removed" and ch[0]["nums"] == used[:1]
    if left:
        backend.erase_in_place(radio, left[:1])
        assert h.commit(radio)
        assert h.step(radio, -1) and _raw(radio) == one
    assert h.step(radio, -1) and _raw(radio) == start
    assert not h.can_undo and not h.step(radio, -1)
    assert h.changes(radio, _chans(radio)) == []
    assert [vars(c) for c in _chans(radio)] == [vars(c) for c in chans]
    assert h.step(radio, 1) and _raw(radio) == one
    # nová úprava po Zpět zahodí, co šlo vrátit přes Znovu
    h.step(radio, -1)
    backend.erase_in_place(radio, used[-1:])
    h.commit(radio)
    assert not h.can_redo and h.can_undo


def _mini():
    radio, chans, h = _open("Baofeng_UV-5R_Mini.img")
    return radio, chans, h


def test_undo_zones(monkeypatch):
    radio, _c, h = _mini()
    monkeypatch.setattr(type(radio), "HAS_ZONES", True, raising=False)
    assert zones.get(radio) is None
    zones.add(radio, "PMR")
    assert h.commit(radio)
    zones.assign(radio, "PMR", [1, 2])
    assert h.commit(radio)
    chans = _chans(radio)
    assert history.groups(chans) == [["z:PMR", "PMR", 2]]
    assert [c.number for c in chans if history.in_group(c, "z:PMR")] == [1, 2]
    (ch,) = h.changes(radio, chans)
    assert ch["nums"] == [1, 2] and ch["fields"] == [["zone.col", "", "PMR"]]
    h.step(radio, -1)
    assert zones.get(radio) == [["PMR", []]]
    h.step(radio, -1)
    assert zones.get(radio) is None                     # jako před úpravou


def test_changes_text():
    radio, chans, h = _mini()
    by = {c.number: c for c in chans}
    assert not any(by[n].empty for n in (1, 2, 3, 4))
    ok, err = backend.set_channel(radio, 1, replace(by[1], name="PMR 1", freq=446006250))
    assert ok, err
    backend.bulk_edit(radio, [2, 3, 4], {"power": "Low"})
    free = next(c.number for c in chans if c.empty)
    backend.set_channel(radio, free, backend.Channel(number=free, freq=145500000, mode="FM", name="NEW"))
    out = h.changes(radio, _chans(radio))
    assert [c["kind"] for c in out] == ["changed", "changed", "new"]
    assert out[0]["name"] == "PMR 1" and ["ch.col.rx", by[1].freq_mhz, "446.00625"] in out[0]["fields"]
    assert out[1]["nums"] == [2, 3, 4] and out[1]["fields"][0][2] == "Low"
    assert out[2]["nums"] == [free] and "145.50000" in out[2]["text"]
    assert h.changed_numbers(_chans(radio)) == {1, 2, 3, 4, free}
    # po zápisu do rádia se počítá znovu od nuly, ale Zpět funguje dál
    h.commit(radio)
    frozen = h.freeze(radio, _chans(radio))
    h.mark_written(frozen)
    assert h.changes(radio, _chans(radio)) == [] and h.can_undo
    assert h.kind == "radio" and not h.differs(radio)
    h.step(radio, -1)                   # zpět před zápis = rozdíl proti rádiu
    assert h.differs(radio) and h.changed_numbers(_chans(radio))
    # zápis starého obrazu, který doběhl až po otevření jiného
    h.start(radio, _chans(radio))
    h.mark_written(frozen)
    assert h.kind == "file"


def test_changes_moved():
    radio, chans, h = _mini()
    by = {c.number: c for c in chans}
    backend.insert_blanks(radio, 1, 1)
    out = h.changes(radio, _chans(radio))
    moved = [c for c in out if c["kind"] == "moved"]
    assert moved and moved[0]["nums"][0] == 2 and moved[0]["delta"] == 1
    assert not [c for c in out if c["kind"] in ("changed", "new", "removed")]
    h.commit(radio)
    h.step(radio, -1)
    backend.move_block(radio, {1}, 1)                   # prohození dvou kanálů
    out = h.changes(radio, _chans(radio))
    assert by[1].freq != by[2].freq
    assert sorted((c["nums"][0], c["delta"]) for c in out) == [(1, -1), (2, 1)]


def test_changes_settings():
    radio, _c, h = _mini()
    tree = radio.get_settings()
    found = []

    def walk(g):
        for el in g:
            if hasattr(el, "value") and not isinstance(el.value, list):
                if el.get_name().endswith("squelch"):
                    found.append(el)
            elif not hasattr(el, "value"):
                walk(el)
    for g in tree:
        walk(g)
    sql = found[0]
    old = str(sql.value.get_value())
    sql.value.set_value("5" if old != "5" else "4")
    radio.set_settings(tree)
    (ch,) = h.changes(radio, _chans(radio))
    assert ch["kind"] == "setting" and ch["old"] == old and ch["new"] != old
    assert h.commit(radio) and h.step(radio, -1)
    assert h.changes(radio, _chans(radio)) == []


def test_groups_scanlist():
    ch = [backend.Channel(number=i, freq=145000000, extra=[
        {"name": "scanlist", "value": v, "choices": ["None", "1", "2", "All"]}])
        for i, v in enumerate(("2", "None", "2", "1"))]
    assert history.groups(ch) == [["s:None", "None", 1], ["s:1", "1", 1], ["s:2", "2", 2]]
    assert [c.number for c in ch if history.in_group(c, "s:2")] == [0, 2]
    assert history.groups(ch[:1]) == []                 # jen jedna skupina = žádné záložky


def test_limit(monkeypatch):
    monkeypatch.setattr(history, "MAX_STEPS", 5)
    radio, _c, h = _mini()
    for i in range(12):
        backend.bulk_edit(radio, [1], {"power": "Low" if i % 2 == 0 else "High"})
        h.commit(radio)
    n = 0
    while h.step(radio, -1):
        n += 1
    assert n == 5


def test_rows():
    from chirp.okui import i18n
    assert history.nums_text([1, 2, 3, 7, 9, 10]) == "1–3, 7, 9–10"
    old = [backend.Channel(number=n, name=f"C{n}", freq=145000000 + n * 25000,
                           mode="FM", power="High") for n in (1, 2, 3)]
    new = [replace(old[0], power="Low"), replace(old[1], power="Low"),
           backend.Channel(number=3, empty=True)]
    got = history.rows(history.diff(old, new), lambda k, **kw: k)
    assert [r["num"] for r in got] == ["1–2", "3"]
    assert got[0]["text"] == "blk.col.power: High → Low"
    assert got[1]["text"].startswith("hist.removed: 145.07500")
    for key in ("hist.moved", "hist.new", "hist.removed", "hist.other"):
        assert key in i18n.STRINGS


@pytest.mark.parametrize("name", [
    "Rocky_Talkie_RT5WV1.img", "Wouxun_KG-UV8E.img",
    "Wouxun_KG-UV96G.img", "Wouxun_KG-WV50.img"])
def test_read_keeps_image(name):
    """Pouhé otevření a načtení kanálů nesmí obraz změnit (příznaky CTCSS)."""
    radio = backend.open_image(os.path.join(IMAGES, name))
    raw = radio.get_mmap().get_packed()
    backend.read_channels(radio)
    assert radio.get_mmap().get_packed() == raw
