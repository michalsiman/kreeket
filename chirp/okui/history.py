# KREEKET – Zpět / Znovu a přehled změn
# Copyright (C) 2026 OK1SIM
# SPDX-License-Identifier: GPL-3.0-or-later
"""Historie úprav otevřeného obrazu a rozdíl proti výchozímu stavu.

Funguje nad celým obrazem rádia, takže nezáleží na ovladači ani na tom, jaká
úprava to byla: po každé změně se uloží stav obrazu a zóny. Výchozí stav
(``base``) je obraz po otevření, čtení z rádia, nebo po posledním zápisu –
proti němu se počítá, co se změnilo.

Rádia ovládaná „živě“ (bez obrazu) historii nemají (``supported`` = False).
"""

import copy
import logging
import zlib

from chirp import memmap
from chirp.okui import parts

LOG = logging.getLogger(__name__)
MAX_STEPS = 100
MAX_BYTES = 48 * 1024 * 1024       # strop paměti pro uložené stavy

# pole kanálu v přehledu změn: (atribut, klíč překladu)
FIELDS = (("name", "ch.col.name"), ("freq", "ch.col.rx"),
          ("duplex", "ch.col.duptx"), ("offset", "ch.col.offset"),
          ("mode", "ch.col.mode"), ("tmode", "ch.col.tone"),
          ("rtone", "ch.col.ctcss"), ("dtcs", "DTCS"),
          ("power", "blk.col.power"), ("comment", "ch.col.note"),
          ("zones", "zone.col"))


def supported(radio) -> bool:
    if radio is None:
        return False
    if isinstance(getattr(radio, "memories", None), list):
        return True                                     # CSV
    return isinstance(getattr(radio, "_mmap", None), memmap.MemoryMapBytes)


def _take(radio):
    """Stav obrazu: (druh, data, metadata, část paměti)."""
    if isinstance(getattr(radio, "memories", None), list):
        return ("csv", copy.deepcopy(radio.memories), None, 0)
    meta = copy.deepcopy(dict(getattr(radio, "metadata", None) or {}))
    # přímo _mmap: get_mmap() některých Icomů bity obrazu překlápí
    return ("map", zlib.compress(radio._mmap.get_packed(), 1), meta,
            parts.current(radio))


def _same(a, b) -> bool:
    if a[0] != b[0] or a[2] != b[2]:
        return False
    if a[0] == "csv":
        return [vars(m) for m in a[1]] == [vars(m) for m in b[1]]
    return a[1] == b[1]


def _put(radio, state) -> None:
    kind, data, meta, _part = state
    if kind == "csv":
        radio.memories[:] = copy.deepcopy(data)
        return
    radio._mmap = type(radio._mmap)(zlib.decompress(data))
    # metadata se jinak jen doplňují – klíč, který tehdy nebyl, musí zmizet
    radio._metadata = copy.deepcopy(meta)
    # některé ovladače (Retevis HA1G/HA2) si drží seznam obsazených kanálů
    for k in [k for k in vars(radio) if "cache" in k.lower()]:
        if hasattr(type(radio), k):
            delattr(radio, k)
    radio.process_mmap()


class History:
    def __init__(self):
        self.clear()

    def clear(self):
        self._states, self._pos, self._ok = [], -1, False
        self._base = None
        self._token = object()           # patří k jednomu otevřenému obrazu
        self._bases, self._part = [[]], 0       # kanály všech částí paměti
        self.kind = "file"

    @property
    def base_channels(self) -> list:
        """Výchozí kanály zobrazené části paměti."""
        return self._bases[self._part] if self._part < len(self._bases) else []

    @staticmethod
    def _all_channels(radio, channels) -> list:
        """Kanály všech částí; zobrazená část je přímo ``channels``."""
        out = parts.read_all(radio) if parts.devices(radio) else [[]]
        out[parts.current(radio)] = list(channels or [])
        return copy.deepcopy(out)

    def show_part(self, radio, index: int) -> None:
        """Přepne zobrazenou část paměti (viz ``parts``)."""
        parts.select(radio, index)
        self._part = parts.current(radio)

    # ---- výchozí stav ----
    def start(self, radio, channels, kind="file") -> None:
        """Nový obraz = výchozí stav. ``kind`` říká, s čím se porovnává:
        ``file`` otevřený soubor, ``radio`` přečtené rádio, ``new`` prázdný."""
        self.clear()
        self.kind = kind
        self._ok = supported(radio)
        self._bases = self._all_channels(radio, channels)
        self._part = parts.current(radio)
        if self._ok:
            self._base = _take(radio)
            self._states, self._pos = [self._base], 0

    def freeze(self, radio, channels):
        """Stav na začátku zápisu do rádia, viz :meth:`mark_written`."""
        return (self._token, self._all_channels(radio, channels),
                _take(radio) if self._ok else None)

    def mark_written(self, frozen) -> None:
        """Stav z :meth:`freeze` je teď v rádiu → další změny se počítají
        od něj. Když se mezitím otevřel jiný obraz, nedělá nic."""
        token, chans, state = frozen
        if token is self._token:
            self._bases, self._base = chans, state
            self.kind = "radio"

    # ---- kroky ----
    def commit(self, radio) -> bool:
        """Zapíše stav po úpravě; True, když se opravdu něco změnilo."""
        if not self._ok:
            return False
        now = _take(radio)
        if _same(now, self._states[self._pos]):
            return False
        del self._states[self._pos + 1:]
        self._states.append(now)
        size = sum(len(s[1]) for s in self._states if s[0] == "map")
        while len(self._states) > 2 and (len(self._states) > MAX_STEPS + 1
                                         or size > MAX_BYTES):
            old = self._states.pop(0)
            size -= len(old[1]) if old[0] == "map" else 0
        self._pos = len(self._states) - 1
        return True

    @property
    def can_undo(self) -> bool:
        return self._ok and self._pos > 0

    @property
    def can_redo(self) -> bool:
        return self._ok and self._pos < len(self._states) - 1

    def step(self, radio, delta: int) -> bool:
        """Zpět (-1) / Znovu (+1) přímo v obraze ``radio``."""
        if not (self.can_undo if delta < 0 else self.can_redo):
            return False
        # ukaž část, ve které se vracená (opakovaná) úprava udělala
        part = self._states[max(self._pos, self._pos + delta)][3]
        _put(radio, self._states[self._pos + delta])
        self._pos += delta
        self.show_part(radio, part)
        return True

    # ---- přehled změn ----
    def differs(self, radio) -> bool:
        """Liší se obraz od výchozího stavu (i jen v nastavení)?"""
        return self._ok and not _same(_take(radio), self._base)

    def changed_numbers(self, channels) -> set:
        """Čísla pamětí, které se liší od výchozího stavu."""
        base = {c.number: _key(c) for c in self.base_channels}
        return {c.number for c in channels
                if base.get(c.number, EMPTY) != _key(c)}

    def changes(self, radio, channels, texts=None) -> list:
        """Rozdíly proti výchozímu stavu, viz :func:`diff`; na konci
        i změněné volby nastavení rádia."""
        labels = parts.names(radio)
        if labels:
            out = []
            now = parts.read_all(radio)
            now[parts.current(radio)] = channels
            for i, label in enumerate(labels):
                base = self._bases[i] if i < len(self._bases) else []
                out += [dict(c, part=label)
                        for c in diff(base, now[i], texts)]
        else:
            out = diff(self.base_channels, channels, texts)
        if self._ok and self._base[0] == "map":
            out += self._setting_changes(radio, bool(out))
        return out

    def _setting_changes(self, radio, chans_differ) -> list:
        now = _take(radio)
        if now[1] == self._base[1]:
            return []
        old = _settings(self._base_radio(radio))
        new = _settings(radio)
        if old is None or new is None:
            # nastavení nejde přečíst: aspoň řekni, že se obraz liší i jinak
            return [] if chans_differ else [{"kind": "other"}]
        out = [{"kind": "setting", "label": new[k][0],
                "old": old[k][1], "new": new[k][1]}
               for k in new if k in old and old[k][1] != new[k][1]]
        return out or ([] if chans_differ else [{"kind": "other"}])

    def _base_radio(self, radio):
        try:
            return type(radio)(memmap.MemoryMapBytes(
                zlib.decompress(self._base[1])))
        except Exception:
            LOG.debug("výchozí obraz nejde otevřít", exc_info=True)
            return None


def _editable(v) -> bool:
    try:
        return bool(v.get_mutable())
    except Exception:
        return True


def _settings(radio):
    """{cesta: (popisek, hodnota)} všech voleb nastavení rádia."""
    from chirp import settings as cs
    if radio is None:
        return None
    try:
        if not getattr(radio.get_features(), "has_settings", False):
            return {}
        tree = radio.get_settings()
    except Exception:
        LOG.debug("nastavení pro přehled změn nejde přečíst", exc_info=True)
        return None
    out = {}

    def walk(group, path):
        for el in group:
            key = path + "/" + str(el.get_name())
            if isinstance(el, cs.RadioSetting):
                vals = el.value if isinstance(el.value, list) else [el.value]
                if not all(_editable(v) for v in vals):
                    continue                  # jen informace (verze firmwaru…)
                try:
                    txt = " ".join(str(v.get_value()).strip() for v in vals)
                except Exception:
                    continue
                out[key] = (el.get_shortname() or el.get_name(), txt)
            elif isinstance(el, cs.RadioSettingGroup):
                walk(el, key)

    for g in tree:
        walk(g, str(g.get_name()))
    return out


# ------------------------------------------------------------------ rozdíl

EMPTY = ("",)


def _key(c) -> tuple:
    """Obsah kanálu bez čísla; prázdné paměti jsou si rovné."""
    if c.empty:
        return EMPTY
    return tuple(_value(c, a) for a, _k in FIELDS) + tuple(
        (e.get("name"), str(e.get("value"))) for e in (c.extra or []))


def _value(c, attr):
    """Hodnota pole tak, jak má smysl ji porovnat (nepoužité = prázdné)."""
    v = getattr(c, attr)
    if attr == "offset":
        return int(v) if v and c.duplex not in ("", "off") else 0
    if attr == "rtone":
        return ((v or 0) if c.tmode == "Tone"
                else (c.ctone or 0) if c.tmode in ("TSQL",) else
                f"{v:g}/{c.ctone:g}" if c.tmode == "Cross" else 0)
    if attr == "dtcs":
        return v if c.tmode in ("DTCS", "Cross") else 0
    if attr == "zones":
        return tuple(sorted(v or ()))
    if attr == "freq":
        return int(v or 0)            # některé ovladače vrací prvek mapy
    return str(v or "")


def _show(c, attr) -> str:
    v = _value(c, attr)
    if attr == "freq":
        return c.freq_mhz
    if attr == "offset":
        return c.offset_mhz
    if attr == "zones":
        return ", ".join(v)
    if attr in ("rtone", "dtcs"):
        return "" if not v else (f"{v:g}" if isinstance(v, float) else str(v))
    return str(v)


def _brief(c) -> str:
    """Krátký popis kanálu: 145.60000 · FM · High."""
    return " · ".join(x for x in (c.freq_mhz, c.mode, c.power) if x)


def diff(old, new, texts=None) -> list:
    """Seznam změn mezi dvěma seznamy kanálů pro zobrazení.

    ``texts(attr, hodnota)`` může hodnotu přeložit (posun „off“ → „TX
    vypnuto“). Každá položka má ``kind``, ``nums`` (čísla pamětí)
    a ``name`` (u jediného kanálu):

    * ``changed`` – ``fields``: [[klíč překladu nebo popisek, bylo, je], …]
    * ``new`` / ``removed`` – ``text``: krátký popis
    * ``moved`` – ``delta``: o kolik se kanály posunuly

    Stejná změna u víc kanálů za sebou je jedna položka."""
    texts = texts or (lambda _attr, v: v)
    was = {c.number: c for c in old}
    now = {c.number: c for c in new}
    nums = sorted(n for n in set(was) | set(now)
                  if _key_of(was, n) != _key_of(now, n))
    # přesunuté: stejný obsah byl na čísle, kde teď je něco jiného
    source: dict = {}
    for n in nums:
        k = _key_of(was, n)
        if k != EMPTY:
            source.setdefault(k, []).append(n)
    moved, used, last = {}, set(), None
    for n in nums:
        k = _key_of(now, n)
        cand = [m for m in source.get(k, ()) if m not in used]
        if k == EMPTY or not cand:
            continue
        # drž stejný posun jako předchozí kanál, jinak nejbližší číslo
        src = next((m for m in cand if last is not None and n - m == last),
                   min(cand, key=lambda m: abs(m - n)))
        moved[n], last = n - src, n - src
        used.add(src)
    out = []
    for n in nums:
        a, b = was.get(n), now.get(n)
        a_live = a is not None and not a.empty and n not in used
        b_live = b is not None and not b.empty and n not in moved
        if n in moved:
            _add(out, {"kind": "moved", "delta": moved[n]}, n, b.name)
        if a_live and b_live:
            fields = [[key, texts(attr, _show(a, attr)),
                       texts(attr, _show(b, attr))]
                      for attr, key in FIELDS if _value(a, attr) != _value(b, attr)]
            before = {e.get("name"): e for e in (a.extra or [])}
            for e in (b.extra or []):
                o = before.get(e.get("name"))
                if o is not None and str(o.get("value")) != str(e.get("value")):
                    fields.append([e.get("label") or e.get("name"),
                                   o.get("value"), e.get("value")])
            _add(out, {"kind": "changed", "fields": fields}, n, b.name)
        elif a_live:
            _add(out, {"kind": "removed", "text": _brief(a)}, n, a.name)
        elif b_live:
            _add(out, {"kind": "new", "text": _brief(b)}, n, b.name)
    return out


def _key_of(chans, n) -> tuple:
    c = chans.get(n)
    return EMPTY if c is None else _key(c)


def _add(out, item, n, name) -> None:
    """Přidá změnu; stejnou jako u předchozího čísla k ní připojí."""
    for prev in reversed(out):
        if prev["nums"][-1] < n - 1:
            break
        if (prev["nums"][-1] == n - 1 and item["kind"] in ("changed", "moved")
                and {k: v for k, v in prev.items() if k not in ("nums", "name")}
                == item):
            prev["nums"].append(n)
            prev["name"] = ""
            return
    out.append(dict(item, nums=[n], name=name or ""))


def nums_text(nums) -> str:
    """[1, 2, 3, 7] → „1–3, 7“."""
    runs = []
    for n in nums:
        if runs and n == runs[-1][1] + 1:
            runs[-1][1] = n
        else:
            runs.append([n, n])
    return ", ".join(str(a) if a == b else f"{a}–{b}" for a, b in runs)


def rows(changes, tr) -> list:
    """Změny jako řádky k zobrazení; ``tr`` = překlad (``i18n.t``).

    Každý řádek: ``kind``, ``num`` (čísla pamětí), ``name``, ``text``."""
    out = []
    for c in changes:
        kind, num = c["kind"], nums_text(c.get("nums") or ())
        if c.get("part"):
            num = f"{c['part']} {num}"
        name = c.get("name") or ""
        if kind == "changed":
            text = " · ".join(
                f"{tr(k) if '.' in str(k) else k}: {_or_dash(a)} → {_or_dash(b)}"
                for k, a, b in c["fields"])
        elif kind == "moved":
            text = tr("hist.moved", d=f"{c['delta']:+d}".replace("-", "−"))
        elif kind == "setting":
            name = c["label"]
            text = f"{_or_dash(c['old'])} → {_or_dash(c['new'])}"
        elif kind == "other":
            text = tr("hist.other")
        else:
            text = f"{tr('hist.' + kind)}: {c['text']}"
        out.append({"kind": kind, "num": num, "name": name, "text": text})
    return out


def _or_dash(v) -> str:
    if v is True or v is False:
        return "✓" if v else "✗"
    return str(v) if v not in (None, "") else "—"


# ------------------------------------------------------------------ skupiny

def groups(channels) -> list:
    """Skupiny pro záložky nad tabulkou: ``[[klíč, název, počet], …]``.

    Zóny, když je rádio má, jinak scan-listy. Prázdný seznam = nejsou."""
    used = [c for c in channels if not c.empty]
    count, order = {}, []
    if any(c.zones is not None for c in used):
        for c in used:
            for z in c.zones or ():
                count[z] = count.get(z, 0) + 1
        return [["z:" + z, z, count[z]]
                for z in sorted(count, key=lambda z: z.lower())]
    for c in used:
        e = _scan(c)
        if e is not None:
            v = str(e.get("value"))
            count[v] = count.get(v, 0) + 1
            order = order or [str(x) for x in e.get("choices") or ()]
    if len(count) < 2:                  # všechno v jednom = není co přepínat
        return []
    rank = {v: i for i, v in enumerate(order)}
    return [["s:" + v, v, count[v]]
            for v in sorted(count, key=lambda v: (rank.get(v, 999), v))]


def _scan(c):
    """Volba kanálu, která říká jeho scan-list (jen výběr ze seznamu)."""
    return next((e for e in c.extra or () if e.get("name") in SCAN_NAMES
                 and e.get("kind", "list") == "list"), None)


SCAN_NAMES = ("scanlists", "scanlist", "scan_list")


def in_group(c, key) -> bool:
    if not key:
        return True
    if c.empty:
        return False
    if key[:2] == "z:":
        return key[2:] in (c.zones or ())
    e = _scan(c)
    return e is not None and str(e.get("value")) == key[2:]
