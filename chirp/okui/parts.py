# KREEKET – rádia s pamětí rozdělenou na části (levá/pravá strana, VHF/UHF…)
# Copyright (C) 2026 OK1SIM
# SPDX-License-Identifier: GPL-3.0-or-later
"""Části paměti (v CHIRPu „sub-devices“).

Některá rádia (Yaesu FT-8800, BTECH UV-50X3, Alinco DR-635T, Kenwood TK…)
nemají jeden seznam kanálů, ale několik: každý má vlastní číslování a často
i pásma. Paměti pak čte a zapisuje až objekt části; obraz, nastavení
a přenos do rádia zůstávají na hlavním objektu.

Aktivní část si pamatuje hlavní objekt rádia. ``mem(radio)`` vrátí objekt,
přes který se pracuje s kanály – u běžných rádií je to rádio samo.
"""

import logging

LOG = logging.getLogger(__name__)


def devices(radio, fresh=False) -> list:
    """Objekty částí; prázdný seznam = rádio má jediný seznam kanálů."""
    if radio is None or getattr(radio, "_okui_is_part", False):
        return []
    # části ukazují do mapy obrazu – po její výměně (Zpět, čtení) neplatí
    mmap = getattr(radio, "_mmap", None)
    memo = getattr(radio, "_okui_parts", None)
    if memo is not None and memo[0] is mmap and not fresh:
        return memo[1]
    subs = []
    try:
        if getattr(radio.get_features(), "has_sub_devices", False):
            subs = list(radio.get_sub_devices() or [])
    except Exception:
        LOG.warning("části paměti nejde zjistit", exc_info=True)
        subs = []
    for s in subs:
        s._okui_is_part = True
    radio._okui_parts = (mmap, subs)
    return subs


def names(radio) -> list:
    """Názvy pro přepínač; prázdné, když není mezi čím přepínat."""
    subs = devices(radio)
    if len(subs) < 2:
        return []
    return [" ".join(str(getattr(s, "VARIANT", "") or "").split())
            or str(i + 1) for i, s in enumerate(subs)]


def current(radio) -> int:
    n = len(devices(radio))
    if not n:
        return 0
    i = getattr(radio, "_okui_part", None)
    if i is None:                       # po otevření první obsazená část
        i = next((k for k, c in enumerate(counts(radio)) if c), 0)
        radio._okui_part = i
    return i if i < n else 0


def select(radio, index: int) -> None:
    if 0 <= index < len(devices(radio)):
        radio._okui_part = index
        radio._okui_counts = None       # opouštěná část se mohla změnit


def mem(radio, fresh=False):
    """Objekt, přes který se čtou a zapisují kanály aktivní části."""
    subs = devices(radio, fresh)
    return subs[current(radio)] if subs else radio


def read_all(radio) -> list:
    """Kanály všech částí: ``[[Channel, …], …]`` (u běžného rádia jedna)."""
    from chirp.okui import backend
    return [backend.read_channels(s)[0] for s in devices(radio) or [radio]]


def counts(radio) -> list:
    """Počty obsazených pamětí v částech. Mění se jen aktivní část, takže
    pro ni platí spíš to, co je zrovna v tabulce."""
    subs = devices(radio)
    if not subs:
        return []
    mmap = getattr(radio, "_mmap", None)
    memo = getattr(radio, "_okui_counts", None)
    if memo is None or memo[0] is not mmap or len(memo[1]) != len(subs):
        memo = (mmap, [sum(1 for c in chans if not c.empty)
                       for chans in read_all(radio)])
        radio._okui_counts = memo
    return list(memo[1])


def others_used(radio) -> int:
    """Obsazené paměti mimo aktivní část (pro celkové počty)."""
    n = counts(radio)
    return sum(n) - n[current(radio)] if n else 0


def tabs(radio, channels) -> list:
    """Přepínač nad tabulkou: ``[["p:0", "Left", 120], …]``."""
    labels = names(radio)
    if not labels:
        return []
    n = counts(radio)
    n[current(radio)] = sum(1 for c in channels if not c.empty)
    return [["p:%d" % i, label, n[i]] for i, label in enumerate(labels)]
