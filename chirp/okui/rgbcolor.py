# KREEKET - barva (RGB) v nastavení rádia
# Copyright (C) 2026 OK1SIM · GPLv3 (fork CHIRP, KK7DS a přispěvatelé).
"""Některé ovladače dávají barvu podsvícení jako tři čísla – jas červené,
zelené a modré složky (např. UV-K10 Pro F4WAT: 0–100). Místo tří políček
je nabídneme jako jednu barvu s paletou (desktop i web).

``find_rgb(elements)`` najde v jedné skupině nastavení trojice RadioSetting,
jejichž vnitřní názvy se liší jen slovem red/green/blue a jejichž hodnoty
jsou celá čísla se stejným rozsahem.
"""

import re

# (anglický název pro rcfg_tr, barva) – kliknutelné vzorky v paletě
PALETTE = [
    ("White", "#ffffff"), ("Warm white", "#ffd9a0"), ("Red", "#ff0000"),
    ("Orange", "#ff8000"), ("Yellow", "#ffff00"), ("Lime", "#80ff00"),
    ("Green", "#00ff00"), ("Cyan", "#00ffff"), ("Sky blue", "#0080ff"),
    ("Blue", "#0000ff"), ("Purple", "#8000ff"), ("Magenta", "#ff00ff"),
]

LABEL = "Backlight colour"
CUSTOM = "Custom colour…"

_RX = re.compile(r"(?i)(red|green|blue)")


def _int_value(setting):
    import chirp.settings as cs
    v = setting.value
    if isinstance(v, list):
        if len(v) != 1:
            return None
        v = v[0]
    return v if isinstance(v, cs.RadioSettingValueInteger) else None


def find_rgb(elements) -> list:
    """Vrátí seznam trojic (r, g, b) RadioSetting nalezených mezi `elements`
    (v pořadí výskytu první složky)."""
    import chirp.settings as cs
    groups = {}
    order = []
    for el in elements:
        if not isinstance(el, cs.RadioSetting):
            continue
        name = el.get_name() or ""
        m = _RX.findall(name)
        if len(m) != 1 or _int_value(el) is None:
            continue
        key = _RX.sub("#", name).lower()
        if key not in groups:
            groups[key] = {}
            order.append(key)
        groups[key][m[0].lower()] = el
    out = []
    for key in order:
        g = groups[key]
        if set(g) != {"red", "green", "blue"}:
            continue
        vals = [_int_value(g[c]) for c in ("red", "green", "blue")]
        rng = {(int(v.get_min()), int(v.get_max())) for v in vals}
        if len(rng) != 1 or list(rng)[0][1] <= list(rng)[0][0]:
            continue
        out.append((g["red"], g["green"], g["blue"]))
    return out


def to_hex(values, lo: int, hi: int) -> str:
    """(r, g, b) v rozsahu lo..hi → '#rrggbb'."""
    span = hi - lo
    parts = []
    for v in values:
        x = (min(max(int(v), lo), hi) - lo) / span
        parts.append("%02x" % round(x * 255))
    return "#" + "".join(parts)


def from_hex(color: str, lo: int, hi: int) -> tuple:
    """'#rrggbb' → (r, g, b) v rozsahu lo..hi."""
    c = color.lstrip("#")
    if len(c) != 6:
        raise ValueError("bad colour %r" % color)
    span = hi - lo
    return tuple(lo + round(int(c[i:i + 2], 16) / 255 * span)
                 for i in (0, 2, 4))
