# KREEKET Web - propojení jádra (Python v Pyodide) s webovým UI
# Copyright (C) 2026 OK1SIM
# Licence: GPLv3 (viz COPYING). Fork projektu CHIRP (KK7DS a přispěvatelé).

"""Tenká vrstva nad :mod:`chirp.okui.backend` a :mod:`chirp.okui.blocks`.

Běží v prohlížeči (Pyodide). Funkce berou a vracejí JSON (řetězce), aby
rozhraní s JavaScriptem bylo jednoduché a bez převodu objektů. Soubory se
nikam neposílají – obraz rádia žije jen v paměti prohlížeče.
"""

from __future__ import annotations

import builtins
import dataclasses
import json
import logging
import os
import sys
import tempfile
import types

# --- prostředí prohlížeče ---------------------------------------------------
builtins._ = getattr(builtins, "_", lambda s, *a, **k: s)
from chirp.okui import compat as _compat  # noqa: E402  (bez závislostí)
_compat.ensure_wx_stub()   # wx s MessageBox → „Zrušit“ (ovladače F4HWN)


class _NoSerialPort(Exception):
    pass


def _serial_stub():
    """pyserial v prohlížeči nejde (nejsou systémové porty) → náhrada.
    Ovladače modul jen importují; kabel přes Web Serial přijde později."""
    ser = types.ModuleType("serial")

    class Serial:
        def __init__(self, *a, **k):
            raise _NoSerialPort("serial port not available in the browser")

    ser.Serial = Serial
    ser.SerialException = _NoSerialPort
    ser.SerialTimeoutException = _NoSerialPort
    ser.PARITY_NONE, ser.PARITY_EVEN, ser.PARITY_ODD = "N", "E", "O"
    ser.STOPBITS_ONE, ser.STOPBITS_TWO = 1, 2
    ser.EIGHTBITS, ser.SEVENBITS = 8, 7
    tools = types.ModuleType("serial.tools")
    lp = types.ModuleType("serial.tools.list_ports")
    lp.comports = lambda *a, **k: []
    tools.list_ports = lp
    ser.tools = tools
    sys.modules["serial"] = ser
    sys.modules["serial.tools"] = tools
    sys.modules["serial.tools.list_ports"] = lp


_serial_stub()
os.environ.setdefault("CHIRP_TESTENV", "1")

from chirp import chirp_common, directory  # noqa: E402
from chirp.okui import backend, blocks, history, i18n, parts, zones  # noqa: E402
from chirp.okui.rcfg_names import rcfg_tr  # noqa: E402
from chirp.okui import rgbcolor  # noqa: E402
from chirp.okui import blockformat as bf  # noqa: E402

WORK = os.environ.get("KREEKET_WORK") or os.path.join(tempfile.gettempdir(), "kreeket")
os.makedirs(WORK, exist_ok=True)

STATE: dict = {"radio": None, "name": "", "lib": None, "models": None,
               "scratch": [], "local_blocks": [],
               "rs_tree": None, "rs_radio": None, "rs_vals": []}


def _j(obj) -> str:
    return json.dumps(obj, ensure_ascii=False)


# --- start, jazyky ----------------------------------------------------------
def init() -> str:
    """Naimportuje ovladače; vrátí počet modelů a seznam jazyků."""
    from chirp.okui import applog
    applog.install()                    # log jako desktop (O programu)
    STATE["models"] = backend.list_radio_models()
    return _j({"models": len(STATE["models"]),
               "drivers": len(directory.DRV_TO_RADIO),
               "langs": [[c, n] for c, n in i18n.LANGS.items()]})


def log_report(browser_json: str) -> str:
    """Diagnostika jako desktop (applog.full_report): hlavička + log jádra.
    Prohlížečová část (verze, Web Serial/Bluetooth, porty, chyby JS) přijde
    z app.js – nic osobního (žádné názvy souborů, žádné kanály)."""
    import platform
    import sys
    from chirp.okui import APP_NAME, APP_VERSION, applog
    b = json.loads(browser_json or "{}")
    lines = [f"Aplikace: {APP_NAME} {APP_VERSION} (web, build {b.get('build', '?')})",
             f"Python: {sys.version.split()[0]} (Pyodide)",
             f"Platforma: {platform.platform()}"]
    for k, v in b.get("info", []):
        lines.append(f"{k}: {v}")
    radio = STATE.get("radio")
    if radio is not None:
        lines.append(f"Otevřený obraz: {radio.VENDOR} {radio.MODEL} ({image_kind()})")
    lines.append("Podrobné logování: " + ("ano" if applog._debug_on() else "ne"))
    js = b.get("js", [])
    out = "\n".join(lines) + "\n\n" + "=" * 60 + "\n\n" + applog.get_text()
    if js:
        out += "\n\n--- prohlížeč ---\n" + "\n".join(js)
    return out


def log_lines() -> int:
    from chirp.okui import applog
    return applog.line_count()


def log_clear() -> None:
    from chirp.okui import applog
    applog.clear()


def log_debug(on: bool) -> None:
    from chirp.okui import applog
    applog.set_debug(bool(on))


def whatsnew() -> str:
    """Novinky aktuální verze (changelog desktopu; body jsou česky)."""
    from chirp.okui import changelog
    ver, bullets = changelog.current_entry()
    return _j({"version": ver, "bullets": list(bullets)})


def strings(lang: str) -> str:
    """Všechny texty rozhraní v jazyce (chybějící → angličtina)."""
    i18n._current["lang"] = lang       # popisky z jádra (další údaje) ve stejném jazyce
    out = {}
    for key, entry in i18n.STRINGS.items():
        out[key] = entry.get(lang) or entry.get("en") or entry.get("cs") or key
    return _j(out)


def system_lang(locales_json: str) -> str:
    """Jazyk prohlížeče (navigator.languages) → náš kód, jinak en."""
    for loc in json.loads(locales_json or "[]"):
        code = i18n._lang_from_locale(loc)
        if code:
            return code
    return "en"


def models() -> str:
    return _j([{"vendor": m.vendor, "model": m.model, "variant": m.variant,
                "ident": m.ident, "label": m.label}
               for m in STATE["models"] or []])


# --- obraz rádia ------------------------------------------------------------
def _features(radio) -> dict:
    rf = parts.mem(radio).get_features()
    lo, hi = rf.memory_bounds
    return {
        "vendor": radio.VENDOR, "model": radio.MODEL,
        "variant": getattr(radio, "VARIANT", "") or "",
        "lo": lo, "hi": hi,
        "modes": list(rf.valid_modes or []),
        "duplexes": [d for d in (rf.valid_duplexes or []) if d != "split"]
        + (["split"] if "split" in (rf.valid_duplexes or []) else []),
        "tmodes": list(rf.valid_tmodes or []),
        "powers": [str(p) for p in (rf.valid_power_levels or [])],
        "name_len": getattr(rf, "valid_name_length", 8) or 8,
        "has_comment": bool(getattr(rf, "has_comment", False)),
        "has_dtcs": bool(getattr(rf, "has_dtcs", True)),
        "tones": list(chirp_common.TONES),
        "dtcs_codes": list(chirp_common.DTCS_CODES),
    }


def _ch(c) -> dict:
    return {"number": c.number, "empty": bool(c.empty), "name": c.name,
            "freq": c.freq, "duplex": c.duplex, "offset": c.offset,
            "tmode": c.tmode, "rtone": c.rtone, "ctone": c.ctone,
            "dtcs": c.dtcs, "mode": c.mode, "power": c.power,
            "comment": c.comment, "extra": list(c.extra or []),
            "zones": c.zones}


def _extra_cols(chans) -> list:
    """Rozšířené sloupce (per-kanálové volby ovladače) – metadata z prvního
    kanálu, který je má; všechny kanály modelu sdílejí stejnou sadu."""
    for c in chans:
        if c.extra:
            out = []
            for e in c.extra:
                m = {k: v for k, v in e.items() if k != "value"}
                if m["name"] == backend.SKIP_NAME:
                    m["label"] = i18n.t("ch.skip")
                    m["short"] = i18n.t("ch.skip_short")
                else:
                    m["label"] = rcfg_tr(m.get("label") or m["name"])
                out.append(m)
            return out
    return []


def extra_cols() -> str:
    """Rozšířené sloupce znovu – prázdný obraz je nemá, dokud se neuloží
    první kanál (metadata se berou z obsazeného kanálu, jako na desktopu)."""
    radio = STATE["radio"]
    if radio is None:
        return "[]"
    return _j(_extra_cols(backend.read_channels(radio)[0]))


# --- Zpět / Znovu, přehled změn a skupiny ---------------------------------------
HIST = history.History()


def _hist(chans=None, one=None, commit=True) -> dict:
    """Stav historie po úpravě pro UI. ``chans`` = všechny kanály po úpravě,
    ``one`` = jediný změněný (ostatní se znovu nečtou)."""
    radio = STATE["radio"]
    if one is not None:
        STATE["chans"][one.number] = one
    elif chans is not None:
        STATE["chans"] = {c.number: c for c in chans}
    if commit:
        HIST.commit(radio)
    chans = [STATE["chans"][n] for n in sorted(STATE["chans"])]
    changed = sorted(HIST.changed_numbers(chans))
    return {"undo": HIST.can_undo, "redo": HIST.can_redo, "changed": changed,
            "on": bool(changed) or HIST.differs(radio),
            "parts": parts.tabs(radio, chans), "part": parts.current(radio),
            "others": parts.others_used(radio),
            "groups": history.groups(chans)}


def history_step(delta: int) -> str:
    """Zpět (-1) / Znovu (+1)."""
    if STATE["radio"] is None or not HIST.step(STATE["radio"], int(delta)):
        return _j({"ok": False})
    STATE["rs_radio"] = STATE["rs_tree"] = None      # strom patřil starému stavu
    return _info()


def select_part(index: int) -> str:
    """Přepne část paměti (Left / Right, VHF / UHF…)."""
    if STATE["radio"] is None:
        return _j({"ok": False})
    HIST.show_part(STATE["radio"], int(index))
    return _info()


def changes(limit: int = 300) -> str:
    """Přehled změn proti otevřenému souboru / rádiu."""
    if STATE["radio"] is None:
        return _j({"ok": False})
    chans = [STATE["chans"][n] for n in sorted(STATE["chans"])]
    names = {"off": "dup.off", "": "dup.none"}
    rows = history.rows(HIST.changes(
        STATE["radio"], chans,
        lambda attr, v: i18n.t(names[v]) if attr == "duplex" and v in names
        else v), i18n.t)
    return _j({"ok": True, "kind": HIST.kind, "rows": rows[:limit],
               "more": max(len(rows) - limit, 0)})


def _info(kind="") -> str:
    """Celý obraz pro UI; ``kind`` = nový výchozí stav pro přehled změn."""
    radio = STATE["radio"]
    if radio is None:
        return _j({"ok": False})
    chans, _rf = backend.read_channels(radio)
    if kind:
        HIST.start(radio, chans, kind)
    feats = _features(radio)
    feats["extra_cols"] = _extra_cols(chans)
    feats["has_settings"] = bool(getattr(radio.get_features(), "has_settings", False))
    return _j({"ok": True, "name": STATE["name"], "features": feats,
               "hist": _hist(chans, commit=False),
               "channels": [_ch(c) for c in chans]})


def open_image(name: str, data) -> str:
    """Otevře obraz z bajtů (Uint8Array z JS)."""
    raw = bytes(data.to_py() if hasattr(data, "to_py") else data)
    safe = os.path.basename(name or "radio.img") or "radio.img"
    path = os.path.join(WORK, safe)
    with open(path, "wb") as f:
        f.write(raw)
    try:
        STATE["radio"] = backend.open_image(path)
    except Exception as exc:
        return _j({"ok": False, "error": str(exc)})
    STATE["name"] = safe
    return _info("file")


def new_image(ident: str) -> str:
    try:
        radio = backend.new_radio(ident)
    except Exception as exc:
        return _j({"ok": False, "error": str(exc), "code": "not_blankable"})
    STATE["radio"] = radio
    STATE["name"] = "%s_%s.img" % (radio.VENDOR, radio.MODEL)
    STATE["name"] = STATE["name"].replace(" ", "_").replace("/", "-")
    return _info("new")


def new_list() -> str:
    """Nový univerzální seznam (generic CSV) – jako „Nový" bez modelu."""
    STATE["radio"] = backend.new_csv()
    STATE["name"] = "Untitled.csv"
    return _info("new")


def channels() -> str:
    return _info()


def _spec(d: dict) -> backend.Channel:
    duplex, offset = d.get("duplex", "") or "", int(d.get("offset") or 0)
    if duplex == "tx":          # přímo zadaná TX frekvence → +/− posun / split
        duplex, offset = backend.tx_to_duplex(int(d["freq"]), offset,
                                              d.get("valid_duplexes"))
    return backend.Channel(
        number=int(d.get("number", 0)), name=d.get("name", "") or "",
        freq=int(d["freq"]), duplex=duplex,
        offset=offset, tmode=d.get("tmode", "") or "",
        rtone=float(d.get("rtone") or 88.5), ctone=float(d.get("ctone") or 88.5),
        dtcs=int(d.get("dtcs") or 23), mode=d.get("mode", "") or "",
        power=d.get("power", "") or "", comment=d.get("comment", "") or "",
        extra=list(d.get("extra") or []), zones=d.get("zones"))


def set_channel(number: int, spec_json: str) -> str:
    radio = STATE["radio"]
    d = json.loads(spec_json)
    spec = _spec(d)
    ok, err = backend.set_channel(radio, int(number), spec)
    if not ok:
        return _j({"ok": False, "error": err})
    one = backend.read_one(radio, int(number))
    return _j({"ok": True, "channel": _ch(one), "hist": _hist(one=one)})


def delete_channel(number: int) -> str:
    try:
        backend.delete_channel(STATE["radio"], int(number))
    except Exception as exc:
        return _j({"ok": False, "error": str(exc)})
    one = backend.read_one(STATE["radio"], int(number))
    return _j({"ok": True, "channel": _ch(one), "hist": _hist(one=one)})


def _after_op(sel, commit=True) -> str:
    radio = STATE["radio"]
    chans, _rf = backend.read_channels(radio)
    return _j({"ok": True, "sel": sorted(sel),
               "hist": _hist(chans, commit=commit),
               "channels": [_ch(c) for c in chans]})


def mem_op(op: str, numbers_json: str, delta: int = 0) -> str:
    """Operace nad vybranými pamětmi – stejné jako kontextové menu desktopu.

    op: move (o `delta`), insert (prázdné řádky na místo výběru),
    delete_shift (smazat a posunout zbytek nahoru), erase (vyprázdnit).
    """
    radio = STATE["radio"]
    nums = {int(n) for n in json.loads(numbers_json)}
    if radio is None or not nums:
        return _j({"ok": False, "error": "no selection"})
    try:
        if op == "move":
            sel, _moved = backend.move_block(radio, nums, int(delta))
        elif op == "insert":
            at = min(nums)
            backend.insert_blanks(radio, at, len(nums))
            sel = set(range(at, at + len(nums)))
        elif op == "delete_shift":
            backend.delete_shift_up(radio, nums)
            sel = {min(nums)}
        elif op == "erase":
            backend.erase_in_place(radio, nums)
            sel = nums
        else:
            return _j({"ok": False, "error": f"unknown op {op}"})
    except Exception as exc:
        return _j({"ok": False, "error": str(exc)})
    return _after_op(sel)


def bulk_edit(numbers_json: str, changes_json: str) -> str:
    """Upravit vybrané…: stejné hodnoty pro všechny vybrané paměti."""
    radio = STATE["radio"]
    nums = {int(n) for n in json.loads(numbers_json)}
    if radio is None or not nums:
        return _j({"ok": False, "error": "no selection"})
    try:
        done, warns = backend.bulk_edit(radio, nums, json.loads(changes_json))
    except Exception as exc:
        return _j({"ok": False, "error": str(exc)})
    out = json.loads(_after_op(nums))
    out.update(done=done, warnings=warns)
    return _j(out)


# --- zóny (skupiny kanálů) -----------------------------------------------------

def zones_info(channels=False) -> str:
    """Zóny načteného obrazu; ``supported`` = rádio je umí."""
    radio = STATE["radio"]
    out = {"ok": True, "supported": radio is not None and zones.supported(radio),
           "max": zones.MAX_ZONES, "len": zones.NAME_LEN,
           "zones": (zones.get(radio) or []) if radio is not None else []}
    if channels:
        chans = backend.read_channels(radio)[0]
        out.update(channels=[_ch(c) for c in chans], hist=_hist(chans))
    return _j(out)


def zone_op(op: str, name: str, arg_json: str = "null") -> str:
    """op: add, rename (arg = nový název), remove, assign (arg = [čísla, bool])."""
    radio, arg = STATE["radio"], json.loads(arg_json)
    try:
        if op == "add":
            zones.add(radio, name)
        elif op == "rename":
            zones.rename(radio, name, arg)
        elif op == "remove":
            zones.remove(radio, name)
        else:
            zones.assign(radio, name, arg[0], bool(arg[1]))
    except zones.ZoneError as exc:
        return _j({"ok": False, "error": i18n.t(exc.code, **exc.kw)})
    return zones_info()


# --- nastavení rádia (get_settings / set_settings ovladače) --------------------
def _rs_value(v) -> dict | None:
    import chirp.settings as cs
    vid = len(STATE["rs_vals"])
    try:
        mutable = bool(v.get_mutable())
    except Exception:
        mutable = True
    d = {"id": vid, "mutable": mutable}
    try:
        if isinstance(v, cs.RadioSettingValueBoolean):
            d.update(kind="bool", value=bool(v.get_value()))
        elif isinstance(v, cs.RadioSettingValueList):          # i Map
            d.update(kind="list", value=str(v.get_value()),
                     options=[str(o) for o in v.get_options()])
        elif isinstance(v, cs.RadioSettingValueInteger):
            try:
                step = int(v.get_step()) or 1
            except Exception:
                step = 1
            d.update(kind="int", value=int(v.get_value()),
                     min=int(v.get_min()), max=int(v.get_max()), step=step)
        elif isinstance(v, cs.RadioSettingValueFloat):
            lo, hi = v.get_min(), v.get_max()
            d.update(kind="float", value=float(v.get_value()),
                     min=None if lo is None else float(lo),
                     max=None if hi is None else float(hi))
        elif isinstance(v, cs.RadioSettingValueString):
            d.update(kind="str", value=str(v.get_value()).rstrip(),
                     maxlen=int(getattr(v, "maxlength", 0) or 0))
        else:
            d.update(kind="str", value=str(v.get_value()), mutable=False)
    except Exception:
        return None
    STATE["rs_vals"].append(v)
    return d


def _rs_group(group) -> dict:
    import chirp.settings as cs
    out = {"label": rcfg_tr(group.get_shortname() or group.get_name()),
           "items": [], "groups": []}
    # jas červená/zelená/modrá → jedna barva s paletou (jako desktop)
    trips = rgbcolor.find_rgb(list(group))
    first = {id(t[0]): t for t in trips}
    member = {id(x) for t in trips for x in t}
    for el in group:
        if id(el) in first:
            vs = [_rs_value(rgbcolor._int_value(x)) for x in first[id(el)]]
            if all(v is not None for v in vs):
                out["items"].append({
                    "label": rcfg_tr(rgbcolor.LABEL), "kind": "rgb",
                    "values": vs, "custom": rcfg_tr(rgbcolor.CUSTOM),
                    "palette": [{"label": rcfg_tr(n), "hex": h}
                                for n, h in rgbcolor.PALETTE]})
            continue
        if id(el) in member:
            continue
        head = backend.setting_heading(el)   # „===== Nadpis =====“ (F4HWN)
        if head is not None:
            if head:
                out["items"].append({"kind": "heading", "label": head})
            continue
        url = backend.setting_link(el, STATE["radio"])   # „select this box“
        if url:
            out["items"].append({"kind": "link", "label": "Web", "url": url})
            continue
        if isinstance(el, cs.RadioSetting):
            vals = el.value if isinstance(el.value, list) else [el.value]
            # jedno vadné pole (chyba v ovladači) nesmí shodit celou stránku
            vs = [x for x in (_rs_value(v) for v in vals) if x is not None]
            if vs:
                out["items"].append({"label": rcfg_tr(el.get_shortname() or el.get_name()),
                                     "values": vs})
        elif isinstance(el, cs.RadioSettingGroup):
            out["groups"].append(_rs_group(el))
    return out


def settings(lang: str) -> str:
    """Strom nastavení rádia pro UI; hodnoty mají id pro set_setting."""
    radio = STATE["radio"]
    if radio is None:
        return _j({"ok": False, "code": "need_image"})
    if not getattr(radio.get_features(), "has_settings", False):
        return _j({"ok": False, "code": "unsupported"})
    i18n._current["lang"] = lang
    try:
        tree = radio.get_settings()
    except Exception as exc:
        return _j({"ok": False, "code": "read_err", "error": str(exc)})
    STATE["rs_tree"] = tree
    STATE["rs_radio"] = radio
    STATE["rs_vals"] = []
    return _j({"ok": True, "groups": [_rs_group(g) for g in tree]})


def set_setting(vid: int, value_json: str) -> str:
    """Změní jednu hodnotu v načteném stromu (do obrazu až apply_settings)."""
    try:
        if STATE["rs_radio"] is not STATE["radio"]:
            raise IndexError
        v = STATE["rs_vals"][int(vid)]
    except (KeyError, IndexError):
        return _j({"ok": False, "error": "stale"})
    try:
        v.set_value(json.loads(value_json))
    except Exception as exc:
        return _j({"ok": False, "error": str(exc), "value": _rs_cur(v)})
    return _j({"ok": True, "value": _rs_cur(v)})


def _rs_cur(v):
    try:
        val = v.get_value()
    except Exception:
        return None
    return val if isinstance(val, (bool, int, float)) else str(val).rstrip()


def apply_settings() -> str:
    tree = STATE.get("rs_tree")
    if tree is None or STATE["radio"] is None or STATE["rs_radio"] is not STATE["radio"]:
        return _j({"ok": False, "error": "no settings"})
    try:
        STATE["radio"].set_settings(tree)
    except Exception as exc:
        return _j({"ok": False, "error": str(exc)})
    return _j({"ok": True, "hist": _hist()})


def save_image():
    """Uloží obraz a vrátí jeho bajty (JS je nabídne ke stažení)."""
    radio = STATE["radio"]
    path = os.path.join(WORK, "out_" + (STATE["name"] or "radio.img"))
    radio.save(path)
    with open(path, "rb") as f:
        return f.read()


# --- rádio přes kabel (Web Serial) -------------------------------------------
class WebSerialPipe:
    """Náhrada ``serial.Serial`` nad Web Serial (objekt ``SerialLink`` z JS).

    Ovladače CHIRP čtou synchronně; každé čtení/zápis proto počká na
    asynchronní operaci prohlížeče přes ``pyodide.ffi.run_sync`` (JSPI).
    Chování ``read(n)`` odpovídá pyserialu: vrátí nejvýš n bajtů, které
    dorazí do ``timeout`` sekund.
    """

    def __init__(self, link, rclass, baud=None, ble=False):
        self.kreeket_ble = bool(ble)    # ovladač pozná BLE (menší bloky zápisu)
        self.trace = []                 # posledních pár rámců pro diagnostiku
        try:
            from pyodide.ffi import run_sync
        except ImportError:             # Android: nativní linka je synchronní
            def run_sync(x):
                return x
        self._run = run_sync
        self._link = link
        self.port = "webserial"
        self._timeout = 0.5
        self.write_timeout = 2
        self.rtscts = bool(getattr(rclass, "HARDWARE_FLOW", False))
        self._baud = int(baud or getattr(rclass, "BAUD_RATE", 9600))
        self._run(link.open(self._baud, self.rtscts))
        self.is_open = True
        self._rts = bool(getattr(rclass, "WANTS_RTS", False))
        self._dtr = bool(getattr(rclass, "WANTS_DTR", False))
        try:
            self._run(link.setSignals(self._rts, self._dtr))
        except Exception:
            pass

    # nastavení
    @property
    def timeout(self):
        return self._timeout

    @timeout.setter
    def timeout(self, value):
        self._timeout = value

    @property
    def baudrate(self):
        return self._baud

    @baudrate.setter
    def baudrate(self, value):
        value = int(value)
        if value != self._baud:
            self._baud = value
            self._run(self._link.setBaud(value))

    @property
    def rts(self):
        return self._rts

    @rts.setter
    def rts(self, value):
        self._rts = bool(value)
        self._run(self._link.setSignals(self._rts, self._dtr))

    @property
    def dtr(self):
        return self._dtr

    @dtr.setter
    def dtr(self, value):
        self._dtr = bool(value)
        self._run(self._link.setSignals(self._rts, self._dtr))

    def setRTS(self, value=True):
        self.rts = value

    def setDTR(self, value=True):
        self.dtr = value

    # data
    def _ms(self):
        t = self._timeout
        return -1 if t is None else int(t * 1000)

    def read(self, size=1):
        if size <= 0:
            return b""
        data = self._run(self._link.read(int(size), self._ms()))
        data = bytes(data.to_py() if hasattr(data, "to_py") else data)
        if data:
            self._note("←", data)
        return data

    def _note(self, way, data):
        self.trace.append((way, bytes(data[:20]), len(data)))
        del self.trace[:-8]

    def trace_text(self) -> str:
        """Posledních pár přenesených rámců (→ do rádia, ← z rádia) v hexu."""
        return " ".join("%s %s%s" % (w, d.hex(" "), "…(%d B)" % n if n > len(d) else "")
                        for w, d, n in self.trace)

    def drain(self, wait=0.8) -> bytes:
        """Počká a zahodí, co rádio (BLE modul) poslalo samo od sebe –
        např. úvodní hlášku po připojení, která by jinak rozhodila handshake."""
        old = self._timeout
        self._timeout = wait
        try:
            junk = self._run(self._link.read(4096, self._ms()))
            junk = bytes(junk.to_py() if hasattr(junk, "to_py") else junk)
        finally:
            self._timeout = old
        self._link.resetInput()
        if junk:
            self._note("← (samo)", junk)
        return junk

    def read_until(self, expected=b"\n", size=None):
        out = b""
        while size is None or len(out) < size:
            ch = self.read(1)
            if not ch:
                break
            out += ch
            if out.endswith(expected):
                break
        return out

    readline = read_until

    def write(self, data):
        if isinstance(data, str):
            data = data.encode("latin-1")
        data = bytes(data)
        self._note("→", data)
        try:
            from pyodide.ffi import to_js
        except ImportError:             # Android: bajty jdou přímo
            self._run(self._link.write(data))
        else:
            self._run(self._link.write(to_js(data)))
        return len(data)

    @property
    def in_waiting(self):
        return int(self._link.available())

    def inWaiting(self):
        return self.in_waiting

    def reset_input_buffer(self):
        self._link.resetInput()

    flushInput = reset_input_buffer

    def reset_output_buffer(self):
        pass

    flushOutput = reset_output_buffer

    def flush(self):
        pass

    def open(self):
        pass

    def close(self):
        if self.is_open:
            self.is_open = False
            try:
                self._run(self._link.close())
            except Exception:
                pass

    def log(self, *args, **kwargs):
        pass


def _errtext(exc) -> str:
    """Text chyby pro uživatele: bez výpisu zásobníku (výjimky z Javy na
    Androidu ho mají přímo v textu)."""
    import re
    text = str(exc) or type(exc).__name__
    text = re.split(r"\s+at [\w$.<>]+\(", text, maxsplit=1)[0]
    text = re.sub(r"^(java|kotlin|android)\.[\w.$]+: ", "", text.split("\n")[0].strip())
    return text or type(exc).__name__


def _status_cb(progress):
    def cb(status):
        try:
            progress(int(getattr(status, "cur", 0) or 0),
                     int(getattr(status, "max", 0) or 0),
                     str(getattr(status, "msg", "") or ""))
        except Exception:
            pass
    return cb


def radio_kind(ident: str) -> str:
    """clone = podporováno přes kabel ve webu; live = zatím ne."""
    from chirp.okui import comm
    cls = comm._get_radio(ident)
    return "clone" if issubclass(cls, chirp_common.CloneModeRadio) else "live"


def ble_capable(ident: str) -> bool:
    """Umí model Bluetooth LE (HAS_BLE jako na desktopu)?"""
    from chirp.okui import comm
    return comm.ble_capable(ident)


def _pair_name(link, i) -> str:
    """Krátký název BLE linky (služby) pro chybové hlášení."""
    try:
        name = str(link.pairName(i))
    except Exception:
        name = ""
    return name or "#%d" % i


def read_radio(ident: str, link, progress, ble=False) -> str:
    """Stáhne obraz z rádia přes Web Serial nebo (pokusně) Web Bluetooth.
    Volat přes callPromising. Přes BLE se jako na desktopu zkouší kandidátské
    linky postupně na jednom spojení; rámce jdou v plaintextu (_obfuscate)."""
    from chirp.okui import comm
    cls = comm._get_radio(ident)
    if not issubclass(cls, chirp_common.CloneModeRadio):
        return _j({"ok": False, "code": "live"})
    try:
        pipe = WebSerialPipe(link, cls, ble=ble)
    except Exception as exc:             # spojení se vůbec nenavázalo
        return _j({"ok": False, "error": _errtext(exc)})
    radio = None
    pair = 0
    try:
        tries = int(link.pairCount()) if ble else 1
        # ovladače bez vlastního BLE handshake (Baofeng UV-5R Mini…): BLE modul
        # rádia může po připojení poslat vlastní hlášku → zahodit a 1× zopakovat
        generic = ble and not hasattr(cls, "_link")
        last = None
        fails = []
        for i in range(max(tries, 1)):
            if ble and i > 0:
                pipe._run(link.usePair(i))
            for attempt in range(2 if generic else 1):
                if attempt == 0:
                    pipe.trace.clear()
                if generic:
                    pipe.drain()
                radio = cls(pipe)
                if ble:
                    radio._obfuscate = False
                radio.status_fn = _status_cb(progress)
                try:
                    radio.sync_in()
                except Exception as exc:
                    last = exc
                    radio = None
                    if ble:
                        logging.getLogger("kreeket.web").info(
                            "BLE linka %d nefunguje: %s [%s]", i, exc, pipe.trace_text())
                        continue
                    raise
                break
            if radio is not None:
                pair = i
                break
            if ble:
                fails.append("%s: %s [%s]" % (_pair_name(link, i), _errtext(last),
                                              pipe.trace_text()))
        if radio is None:
            if fails:
                raise RuntimeError("%s | BLE: %s" % (_errtext(last) if last else "no link answered",
                                                     " | ".join(fails)))
            raise last or RuntimeError("BLE: no link answered")
    except Exception as exc:
        return _j({"ok": False, "error": _errtext(exc)})
    finally:
        pipe.close()
    STATE["radio"] = radio
    name = "%s_%s.img" % (radio.VENDOR, radio.MODEL)
    STATE["name"] = name.replace(" ", "_").replace("/", "-")
    out = json.loads(_info())
    out["ble_pair"] = pair
    return _j(out)


def image_kind() -> str:
    """Druh otevřeného obrazu pro zápis: clone / csv / live / none."""
    radio = STATE["radio"]
    if radio is None:
        return "none"
    if isinstance(radio, chirp_common.CloneModeRadio):
        return "clone"
    return "csv" if radio.__class__.__name__ == "CSVRadio" else "live"


def write_radio(link, progress, ble=False) -> str:
    """Nahraje aktuální obraz do rádia přes Web Serial nebo (pokusně) BLE."""
    radio = STATE["radio"]
    if radio is None:
        return _j({"ok": False, "error": "no image"})
    if not isinstance(radio, chirp_common.CloneModeRadio):
        csv = radio.__class__.__name__ == "CSVRadio"
        return _j({"ok": False, "code": "csv" if csv else "live"})
    from chirp.okui import comm
    comm.ensure_ble_support()
    if ble and not getattr(type(radio), "HAS_BLE", False):
        return _j({"ok": False, "code": "no_ble"})
    try:
        pipe = WebSerialPipe(link, type(radio), ble=ble)
    except Exception as exc:
        return _j({"ok": False, "error": _errtext(exc)})
    frozen = HIST.freeze(radio, list(STATE["chans"].values()))
    try:
        radio.pipe = pipe
        if ble:
            radio._obfuscate = False         # BLE = plaintext rámce
        elif "_obfuscate" in vars(radio):
            del radio._obfuscate             # kabel = původní (XOR) rámce
        radio.status_fn = _status_cb(progress)
        if ble and not hasattr(type(radio), "_link"):
            pipe.drain()                 # úvodní hláška BLE modulu (viz čtení)
        radio.sync_out()
    except Exception as exc:
        tr = pipe.trace_text() if ble else ""
        hint = comm.open_fw_hint(radio, exc)
        return _j({"ok": False, "error": (hint + " " if hint else "") + _errtext(exc)
                   + (" [%s]" % tr if tr else "")})
    finally:
        pipe.close()
    used = parts.others_used(radio) + sum(
        1 for c in backend.read_channels(radio)[0] if not c.empty)
    HIST.mark_written(frozen)
    return _j({"ok": True, "used": used, "hist": _hist(commit=False)})


# --- knihovna bloků ---------------------------------------------------------
def load_blocks(data) -> str:
    raw = bytes(data.to_py() if hasattr(data, "to_py") else data)
    files = blocks.files_from_zip(raw)
    STATE["lib"] = blocks._parse_files(files)
    return _lib_meta()


def _lib_meta() -> str:
    lib = STATE["lib"]
    return _j({"n": len(lib.blocks), "countries": lib.countries(),
               "errors": len(lib.errors),
               "categories": sorted({b.category for b in lib.blocks})})


def load_block_texts(files_json: str) -> str:
    """Aktualizace bloků přímo z GitHubu (soubory stažené prohlížečem):
    {"blocks/cz/x.json": "<text>"} – stejná pravidla jako zip na desktopu."""
    files = {}
    total = 0
    for path, text in json.loads(files_json).items():
        parts = path.split("/")
        if not path.startswith("blocks/") or not path.endswith(".json"):
            continue
        if ".." in parts or parts[-1].startswith("_"):
            continue
        if len(text) > blocks._MAX_FILE:
            continue
        total += len(text)
        if total > blocks._MAX_TOTAL:
            return _j({"ok": False, "error": "too large"})
        files[path] = text
    if not files:
        return _j({"ok": False, "error": "no blocks"})
    STATE["lib"] = blocks._parse_files(files)
    out = json.loads(_lib_meta())
    out["ok"] = True
    return _j(out)


def search_blocks(query: str, country: str, category: str, lang: str) -> str:
    lib = STATE["lib"]
    found = []
    if STATE["local_blocks"]:
        loc = blocks.Library(blocks=list(STATE["local_blocks"]))
        found += loc.search(query, country, category)
    if lib is not None:
        mine = {b.id for b in STATE["local_blocks"]}
        found += [b for b in lib.search(query, country, category) if b.id not in mine]
    out = []
    for b in found:
        out.append({"id": b.id, "name": b.name_for(lang),
                    "category": b.category, "countries": b.countries,
                    "n": len(b.channels), "online": bool(b.dynamic),
                    "local": b in STATE["local_blocks"]})
    return _j(out)


def _all_blocks():
    return list(STATE["local_blocks"]) + list(STATE["lib"].blocks if STATE["lib"] else [])


def _block(block_id: str):
    for b in _all_blocks():
        if b.id == block_id:
            return b
    raise KeyError(block_id)


def block_detail(block_id: str, lang: str) -> str:
    b = _block(block_id)
    chans = []
    for ch in b.channels:
        place = ch.location or ""
        if ch.has_position:              # jako desktop: 📍 souřadnice
            pos = f"📍 {ch.lat:.4f}, {ch.lon:.4f}"
            place = f"{place}  {pos}" if place else pos
        chans.append({"name": ch.name, "rx": ch.rx_hz, "tx": ch.tx_hz,
                      "rx_only": bool(ch.rx_only),
                      "mode": ch.effective_mode, "power": ch.power or "",
                      "tone": blocks.tone_text(ch),
                      "note": ch.comment_for(lang), "place": place})
    return _j({"id": b.id, "name": b.name_for(lang),
               "description": b.description_for(lang),
               "category": b.category, "countries": b.countries,
               "author": b.author_name, "updated": b.updated or b.created,
               "source": b.source, "online": bool(b.dynamic),
               "provider": (b.dynamic or {}).get("provider", ""),
               "channels": chans})


def _block_channels(block_id: str, lang: str) -> list:
    return blocks.to_channels(_block(block_id), lang=lang)


def load_block_file(name: str, data) -> str:
    """Blok ze souboru (.json) – pro autory bloků; přidá se navrch seznamu."""
    raw = bytes(data.to_py() if hasattr(data, "to_py") else data)
    try:
        b = bf.parse_block(raw, path=os.path.basename(name or "block.json"),
                           strict=False)
    except bf.BlockError as exc:
        return _j({"ok": False, "error": "\n".join("• " + e for e in exc.errors[:15])})
    except Exception as exc:
        return _j({"ok": False, "error": str(exc)})
    STATE["local_blocks"] = [x for x in STATE["local_blocks"] if x.id != b.id]
    STATE["local_blocks"].insert(0, b)
    return _j({"ok": True, "id": b.id, "name": b.name_for(i18n.get_lang())})


# --- vkládání do pamětí (bloky i dočasný seznam), stejně jako desktop ---------
def _items(source: str, lang: str) -> list:
    """source: "block:<id>" nebo "scratch:<json čísel 1..N>" ([] = vše)."""
    kind, _, arg = source.partition(":")
    if kind == "block":
        return _block_channels(arg, lang)
    if kind == "scratch":
        nums = set(json.loads(arg or "[]"))
        sc = STATE["scratch"]
        return [c for i, c in enumerate(sc) if not nums or (i + 1) in nums]
    raise ValueError(source)


def insert_check(source: str, start: int, lang: str) -> str:
    """Kolik pamětí by vložení přepsalo a zda se vejde (pro dotaz uživateli)."""
    radio = STATE["radio"]
    if radio is None:
        return _j({"ok": False, "code": "need_main"})
    items = _items(source, lang)
    if not items:
        return _j({"ok": False, "code": "empty"})
    lo, hi = parts.mem(radio).get_features().memory_bounds
    start = int(start)
    if start < lo or start > hi:
        return _j({"ok": False, "code": "pos_invalid"})
    count = len(items)
    end = start + count - 1
    chans, _rf = backend.read_channels(radio)
    occupied = sum(1 for c in chans if start <= c.number <= min(end, hi) and not c.empty)
    return _j({"ok": True, "count": count, "occupied": occupied,
               "oob": end > hi, "hi": hi})


def insert_items(source: str, start: int, mode: str, lang: str) -> str:
    """Vloží od pozice; mode = "shift" (posunout dolů) nebo "overwrite"."""
    radio = STATE["radio"]
    if radio is None:
        return _j({"ok": False, "code": "need_main"})
    items = _items(source, lang)
    start = int(start)
    try:
        if mode == "shift":
            backend.insert_blanks(radio, start, len(items))
        written, warns = backend.place_channels_at(radio, items, start)
    except Exception as exc:
        return _j({"ok": False, "error": str(exc)})
    chans, _rf = backend.read_channels(radio)
    return _j({"ok": True, "written": written, "warnings": warns[:20],
               "hist": _hist(chans),
               "channels": [_ch(c) for c in chans]})


def place_block(block_id: str, start: int, lang: str) -> str:
    """Zpětná kompatibilita (přepíše od pozice)."""
    return insert_items("block:" + block_id, start, "overwrite", lang)


def slot_labels() -> str:
    """Pozice pro výběr „vložit od" – číslo, název a kmitočet."""
    radio = STATE["radio"]
    if radio is None:
        return "[]"
    chans, _rf = backend.read_channels(radio)
    return _j([{"n": c.number, "name": "" if c.empty else (c.name or ""),
                "freq": c.freq_mhz if not c.empty else "", "empty": bool(c.empty)}
               for c in chans])


# --- dočasný seznam -----------------------------------------------------------
_SCR_FIELDS = ("name", "freq", "duplex", "offset", "tmode", "rtone", "ctone",
               "dtcs", "mode", "power", "comment", "rx_dtcs", "dtcs_polarity",
               "cross_mode", "lat", "lon", "location")


def _scr_out() -> str:
    sc = STATE["scratch"]
    for i, c in enumerate(sc):
        c.number = i + 1
    items = []
    for c in sc:
        d = _ch(c)
        d["place"] = c.location or ""
        items.append(d)
    return _j({"ok": True, "items": items})


def scratch_list() -> str:
    return _scr_out()


def scratch_export() -> str:
    """Obsah seznamu pro uložení v prohlížeči (localStorage)."""
    return _j([{k: getattr(c, k) for k in _SCR_FIELDS} for c in STATE["scratch"]])


def scratch_restore(saved_json: str) -> str:
    try:
        rows = json.loads(saved_json or "[]")
        STATE["scratch"] = [backend.Channel(number=i + 1, **{k: r[k] for k in _SCR_FIELDS if k in r})
                            for i, r in enumerate(rows)]
    except Exception:
        STATE["scratch"] = []
    return _scr_out()


def _scr_add(chans, where: str) -> str:
    chans = [c for c in chans if not c.empty]
    if not chans:
        # nic k přidání – seznam nesmí zmizet ani při volbě „nahradit“
        out = json.loads(_scr_out())
        out["added"] = 0
        return _j(out)
    if where == "replace":
        STATE["scratch"] = list(chans)
    elif where == "start":
        STATE["scratch"][:0] = chans
    else:
        STATE["scratch"].extend(chans)
    out = json.loads(_scr_out())
    out["added"] = len(chans)
    return _j(out)


def scratch_add_block(block_id: str, where: str, lang: str) -> str:
    return _scr_add(_block_channels(block_id, lang), where)


def online_supported() -> bool:
    """Online bloky (živé stažení převaděčů) jdou jen mimo prohlížeč – tedy
    v aplikaci pro Android; v Pyodide by stažení zablokovalo CORS."""
    return sys.platform != "emscripten"


def scratch_add_online(block_id: str, where: str, lang: str) -> str:
    """Online blok (zatím převaděče ze smoce): stáhne kanály od poskytovatele
    a přidá je do dočasného seznamu – jako desktop."""
    if not online_supported():
        return _j({"ok": False, "code": "unsupported", "error": "browser"})
    try:
        chans = blocks.fetch_dynamic(_block(block_id), {})
    except blocks.ProviderError as exc:
        return _j({"ok": False, "code": exc.code, "error": str(exc)})
    except Exception as exc:
        return _j({"ok": False, "code": "failed", "error": str(exc)})
    return _scr_add(chans, where)


def scratch_add_memories(numbers_json: str, where: str) -> str:
    """Zkopíruje vybrané paměti otevřeného obrazu do dočasného seznamu."""
    radio = STATE["radio"]
    nums = {int(n) for n in json.loads(numbers_json)}
    chans, _rf = backend.read_channels(radio)
    picked = [dataclasses.replace(c, extra=[]) for c in chans if c.number in nums and not c.empty]
    return _scr_add(picked, where)


def scratch_import(name: str, data, where: str) -> str:
    """Import z .img/.csv/.txt (stejně jako desktop: obraz, CSV, seznam kmitočtů)."""
    raw = bytes(data.to_py() if hasattr(data, "to_py") else data)
    safe = os.path.basename(name or "import.img") or "import.img"
    path = os.path.join(WORK, "import_" + safe)
    with open(path, "wb") as f:
        f.write(raw)
    try:
        chans, _kind = backend.import_channels_file(path)
    except Exception as exc:
        return _j({"ok": False, "error": str(exc)})
    if not chans:
        return _j({"ok": False, "code": "empty"})
    return _scr_add([dataclasses.replace(c, extra=[]) for c in chans], where)


def scratch_op(op: str, numbers_json: str, delta: int = 0) -> str:
    """move (o delta), delete, clear – čísla 1..N jako na desktopu."""
    sc = STATE["scratch"]
    nums = {int(n) for n in json.loads(numbers_json or "[]")}
    sel: set = set()
    if op == "clear":
        sc.clear()
    elif op == "delete":
        first = min(nums) if nums else 1
        STATE["scratch"] = [c for i, c in enumerate(sc) if (i + 1) not in nums]
        if STATE["scratch"]:
            sel = {min(first, len(STATE["scratch"]))}
    elif op == "move":
        idxs = sorted(n - 1 for n in nums if 1 <= n <= len(sc))
        d = int(delta)
        if idxs and not (d < 0 and idxs[0] <= 0) and not (d > 0 and idxs[-1] >= len(sc) - 1):
            for i in sorted(idxs, reverse=(d > 0)):
                sc[i], sc[i + d] = sc[i + d], sc[i]
            sel = {i + d + 1 for i in idxs}
        else:
            sel = nums
    out = json.loads(_scr_out())
    out["sel"] = sorted(sel)
    return _j(out)


def scratch_set(number: int, spec_json: str) -> str:
    """Úprava položky dočasného seznamu (poloha a tóny navíc zůstanou)."""
    sc = STATE["scratch"]
    i = int(number) - 1
    if not 0 <= i < len(sc):
        return _j({"ok": False, "error": "no such item"})
    d = json.loads(spec_json)
    new = _spec(d)
    old = sc[i]
    keep_cross = (new.tmode == old.tmode and new.dtcs == old.dtcs)
    sc[i] = dataclasses.replace(
        old, name=new.name, freq=new.freq, duplex=new.duplex, offset=new.offset,
        tmode=new.tmode, rtone=new.rtone, ctone=new.ctone, dtcs=new.dtcs,
        mode=new.mode, power=new.power, comment=new.comment, empty=False,
        cross_mode=old.cross_mode if keep_cross else "",
        rx_dtcs=old.rx_dtcs if keep_cross else 0)
    return _scr_out()


def scratch_features() -> str:
    """Volby editoru pro dočasný seznam: otevřený obraz, jinak univerzální."""
    radio = STATE["radio"] or backend.new_csv()
    f = _features(radio)
    f["extra_cols"] = []
    return _j(f)


def free_slot() -> int:
    """První prázdná paměť (pro výchozí pozici vložení bloku)."""
    radio = STATE["radio"]
    if radio is None:
        return 0
    radio = parts.mem(radio)
    lo, hi = radio.get_features().memory_bounds
    for i in range(lo, hi + 1):
        try:
            if radio.get_memory(i).empty:
                return i
        except Exception:
            continue
    return lo


__all__ = [n for n in dir() if not n.startswith("_")]
_unused = bf  # pro budoucí validaci bloků ze souboru
