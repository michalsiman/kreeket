# KREEKET – testy rádií s pamětí rozdělenou na části (Left/Right, VHF/UHF…)
# Copyright (C) 2026 OK1SIM – GPLv3 (viz COPYING).
import os
from dataclasses import replace

import pytest

from chirp.okui import backend, history, parts

IMAGES = os.path.join(os.path.dirname(__file__), "..", "images")
SPLIT = ["Alinco_DR-635T", "BTECH_UV-50X3", "Bajeton_BJ7800", "Baojie_BJ-9900",
         "Icom_IC-E90", "Icom_IC-W32A", "Icom_IC-W32E", "Jetstream_JT270MH",
         "Kenwood_NX-800", "Kenwood_TK-280", "Kenwood_TK-3140K",
         "Kenwood_TK-3180K2", "Kenwood_TK-481", "Kenwood_TK-7160K",
         "Kenwood_TK-8180", "Kenwood_TK-880", "Kenwood_TK-981",
         "LUITON_LT-725UV", "Radtel_RT-920", "Retevis_RA87", "Yaesu_FT-7100M",
         "Yaesu_FT-8000R", "Yaesu_FT-8100", "Yaesu_FT-8800", "Yaesu_FTM-350",
         "Yaesu_VX-1"]


def _open(name):
    path = os.path.join(IMAGES, name + ".img")
    if not os.path.exists(path):
        pytest.skip("chybí " + name)
    return backend.open_image(path)


def _raw(radio):
    return radio._mmap.get_packed()


def _chans(radio):
    return backend.read_channels(radio)[0]


@pytest.mark.parametrize("name", SPLIT)
def test_every_part(name, tmp_path):
    radio = _open(name)
    start = _raw(radio)
    chans, _rf = backend.read_channels(radio)
    subs = parts.devices(radio)
    assert subs and chans
    assert _raw(radio) == start                     # čtení obraz nemění
    n = parts.counts(radio)
    if any(n):                                      # otevře se obsazená část
        assert n[parts.current(radio)]
    h = history.History()
    h.start(radio, chans)
    labels = parts.names(radio)
    assert len(labels) == (len(subs) if len(subs) > 1 else 0)
    assert len(set(labels)) == len(labels)
    before = [[vars(c) for c in p] for p in parts.read_all(radio)]
    for i in range(len(subs)):
        h.show_part(radio, i)
        assert parts.current(radio) == i
        mine, rf = backend.read_channels(radio)
        lo, hi = subs[i].get_features().memory_bounds
        assert [c.number for c in mine][:1] == [lo] and rf.memory_bounds == (lo, hi)
        assert h.changed_numbers(mine) == set()
        used = [c.number for c in mine if not c.empty]
        if not used:
            continue
        backend.erase_in_place(radio, used[:1])
        if not h.commit(radio):
            continue                                # paměť nejde smazat
        now = parts.read_all(radio)
        for k, p in enumerate(now):                 # ostatní části beze změny
            if k != i:
                assert [vars(c) for c in p] == before[k]
        ch = h.changes(radio, _chans(radio))
        assert [c["nums"] for c in ch if "nums" in c] == [used[:1]]
        if labels:
            row = history.rows(ch, lambda k, **kw: k)[0]
            assert row["num"] == f"{labels[i]} {used[0]}"
        path = str(tmp_path / "x.img")
        backend.save_radio(radio, path)
        again = backend.open_image(path)
        assert _raw(again) == _raw(radio)
        # Zpět i z jiné části: vrátí změnu a ukáže, kde byla
        h.show_part(radio, (i + 1) % len(subs))
        assert h.step(radio, -1) and parts.current(radio) == i
        assert _raw(radio) == start
        assert [[vars(c) for c in p] for p in parts.read_all(radio)] == before
        h.start(radio, _chans(radio))


@pytest.mark.parametrize("name", ["Yaesu_FT-8800", "Alinco_DR-635T",
                                  "Yaesu_FTM-350", "Kenwood_TK-8180"])
def test_edit_in_part(name):
    radio = _open(name)
    start = parts.current(radio)
    last = max(i for i, n in enumerate(parts.counts(radio)) if n)
    parts.select(radio, last)
    c = next(c for c in _chans(radio) if not c.empty)
    ok, err = backend.set_channel(radio, c.number, replace(c, name="AB1"))
    assert ok, err
    assert backend.read_one(radio, c.number).name.strip().upper() == "AB1"
    assert backend.read_one(radio, c.number).freq == c.freq
    parts.select(radio, start)
    if start != last:
        assert backend.read_one(radio, c.number).name.strip().upper() != "AB1"


def test_written_covers_all_parts():
    radio = _open("Yaesu_FT-8800")
    h = history.History()
    h.start(radio, _chans(radio))
    h.show_part(radio, 1)
    c = next(c for c in _chans(radio) if not c.empty)
    backend.erase_in_place(radio, [c.number])
    h.commit(radio)
    h.show_part(radio, 0)
    assert h.differs(radio) and h.changes(radio, _chans(radio))
    h.mark_written(h.freeze(radio, _chans(radio)))
    assert not h.differs(radio) and h.changes(radio, _chans(radio)) == []
    h.show_part(radio, 1)
    assert h.changed_numbers(_chans(radio)) == set()


def test_plain_radio_has_no_parts():
    for name in ("Baofeng_UV-5R_Mini", "Quansheng_UV-K5"):
        radio = _open(name)
        chans = _chans(radio)
        assert parts.devices(radio) == [] and parts.tabs(radio, chans) == []
        assert parts.mem(radio) is radio and parts.others_used(radio) == 0
