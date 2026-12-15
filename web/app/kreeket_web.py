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
import json
import os
import sys
import types

# --- prostředí prohlížeče ---------------------------------------------------
builtins._ = getattr(builtins, "_", lambda s, *a, **k: s)
sys.modules.setdefault("wx", types.ModuleType("wx"))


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
from chirp.okui import backend, blocks, i18n  # noqa: E402
from chirp.okui.rcfg_names import rcfg_tr  # noqa: E402
from chirp.okui import blockformat as bf  # noqa: E402

WORK = "/tmp/kreeket"
os.makedirs(WORK, exist_ok=True)

STATE: dict = {"radio": None, "name": "", "lib": None, "models": None,
               "rs_tree": None, "rs_radio": None, "rs_vals": []}


def _j(obj) -> str:
    return json.dumps(obj, ensure_ascii=False)


# --- start, jazyky ----------------------------------------------------------
def init() -> str:
    """Naimportuje ovladače; vrátí počet modelů a seznam jazyků."""
    STATE["models"] = backend.list_radio_models()
    return _j({"models": len(STATE["models"]),
               "drivers": len(directory.DRV_TO_RADIO),
               "langs": [[c, n] for c, n in i18n.LANGS.items()]})


def strings(lang: str) -> str:
    """Všechny texty rozhraní v jazyce (chybějící → angličtina)."""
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
    rf = radio.get_features()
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
            "comment": c.comment, "extra": list(c.extra or [])}


def _extra_cols(chans) -> list:
    """Rozšířené sloupce (per-kanálové volby ovladače) – metadata z prvního
    kanálu, který je má; všechny kanály modelu sdílejí stejnou sadu."""
    for c in chans:
        if c.extra:
            out = []
            for e in c.extra:
                m = {k: v for k, v in e.items() if k != "value"}
                m["label"] = rcfg_tr(m.get("label") or m["name"])
                out.append(m)
            return out
    return []


def _info() -> str:
    radio = STATE["radio"]
    if radio is None:
        return _j({"ok": False})
    chans, _rf = backend.read_channels(radio)
    feats = _features(radio)
    feats["extra_cols"] = _extra_cols(chans)
    feats["has_settings"] = bool(getattr(radio.get_features(), "has_settings", False))
    return _j({"ok": True, "name": STATE["name"], "features": feats,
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
    return _info()


def new_image(ident: str) -> str:
    try:
        radio = backend.new_radio(ident)
    except Exception as exc:
        return _j({"ok": False, "error": str(exc), "code": "not_blankable"})
    STATE["radio"] = radio
    STATE["name"] = "%s_%s.img" % (radio.VENDOR, radio.MODEL)
    STATE["name"] = STATE["name"].replace(" ", "_").replace("/", "-")
    return _info()


def channels() -> str:
    return _info()


def _spec(d: dict) -> backend.Channel:
    return backend.Channel(
        number=int(d.get("number", 0)), name=d.get("name", "") or "",
        freq=int(d["freq"]), duplex=d.get("duplex", "") or "",
        offset=int(d.get("offset") or 0), tmode=d.get("tmode", "") or "",
        rtone=float(d.get("rtone") or 88.5), ctone=float(d.get("ctone") or 88.5),
        dtcs=int(d.get("dtcs") or 23), mode=d.get("mode", "") or "",
        power=d.get("power", "") or "", comment=d.get("comment", "") or "",
        extra=list(d.get("extra") or []))


def set_channel(number: int, spec_json: str) -> str:
    radio = STATE["radio"]
    d = json.loads(spec_json)
    spec = _spec(d)
    ok, err = backend.set_channel(radio, int(number), spec)
    if ok:
        # výkon a DCS kód: backend.set_channel je nemění – doplnit
        try:
            rf = radio.get_features()
            mem = radio.get_memory(int(number))
            lvl = backend.pick_power(rf, spec.power)
            if lvl is not None:
                mem.power = lvl
            if spec.tmode == "DTCS" and spec.dtcs:
                mem.dtcs = spec.dtcs
            radio.set_memory(mem)
        except Exception as exc:
            return _j({"ok": False, "error": str(exc)})
    if not ok:
        return _j({"ok": False, "error": err})
    return _j({"ok": True, "channel": _ch(backend.read_one(radio, int(number)))})


def delete_channel(number: int) -> str:
    try:
        backend.delete_channel(STATE["radio"], int(number))
    except Exception as exc:
        return _j({"ok": False, "error": str(exc)})
    return _j({"ok": True, "channel": _ch(backend.read_one(STATE["radio"],
                                                           int(number)))})


def _after_op(sel) -> str:
    radio = STATE["radio"]
    chans, _rf = backend.read_channels(radio)
    return _j({"ok": True, "sel": sorted(sel),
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
    for el in group:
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
    return _j({"ok": True})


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

    def __init__(self, link, rclass, baud=None):
        from pyodide.ffi import run_sync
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
        return bytes(data.to_py())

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
        from pyodide.ffi import to_js
        if isinstance(data, str):
            data = data.encode("latin-1")
        data = bytes(data)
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


def read_radio(ident: str, link, progress) -> str:
    """Stáhne obraz z rádia přes Web Serial. Volat přes callPromising."""
    from chirp.okui import comm
    cls = comm._get_radio(ident)
    if not issubclass(cls, chirp_common.CloneModeRadio):
        return _j({"ok": False, "code": "live"})
    pipe = WebSerialPipe(link, cls)
    try:
        radio = cls(pipe)
        radio.status_fn = _status_cb(progress)
        radio.sync_in()
    except Exception as exc:
        return _j({"ok": False, "error": str(exc) or type(exc).__name__})
    finally:
        pipe.close()
    STATE["radio"] = radio
    name = "%s_%s.img" % (radio.VENDOR, radio.MODEL)
    STATE["name"] = name.replace(" ", "_").replace("/", "-")
    return _info()


def write_radio(link, progress) -> str:
    """Nahraje aktuální obraz do rádia přes Web Serial (jako CHIRP Upload)."""
    radio = STATE["radio"]
    if radio is None:
        return _j({"ok": False, "error": "no image"})
    if not isinstance(radio, chirp_common.CloneModeRadio):
        return _j({"ok": False, "code": "live"})
    pipe = WebSerialPipe(link, type(radio))
    try:
        radio.pipe = pipe
        radio.status_fn = _status_cb(progress)
        radio.sync_out()
    except Exception as exc:
        return _j({"ok": False, "error": str(exc) or type(exc).__name__})
    finally:
        pipe.close()
    used = sum(1 for c in backend.read_channels(radio)[0] if not c.empty)
    return _j({"ok": True, "used": used})


# --- knihovna bloků ---------------------------------------------------------
def load_blocks(data) -> str:
    raw = bytes(data.to_py() if hasattr(data, "to_py") else data)
    files = blocks.files_from_zip(raw)
    STATE["lib"] = blocks._parse_files(files)
    lib = STATE["lib"]
    return _j({"n": len(lib.blocks), "countries": lib.countries(),
               "categories": sorted({b.category for b in lib.blocks})})


def search_blocks(query: str, country: str, category: str, lang: str) -> str:
    lib = STATE["lib"]
    if lib is None:
        return "[]"
    out = []
    for b in lib.search(query, country, category):
        out.append({"id": b.id, "name": b.name_for(lang),
                    "category": b.category, "countries": b.countries,
                    "n": len(b.channels), "online": bool(b.dynamic)})
    return _j(out)


def _block(block_id: str):
    for b in (STATE["lib"].blocks if STATE["lib"] else []):
        if b.id == block_id:
            return b
    raise KeyError(block_id)


def block_detail(block_id: str, lang: str) -> str:
    b = _block(block_id)
    chans = []
    for ch in b.channels:
        chans.append({"name": ch.name, "rx": ch.rx_hz, "tx": ch.tx_hz,
                      "mode": ch.effective_mode, "power": ch.power or "",
                      "tone": blocks.tone_text(ch),
                      "note": ch.comment_for(lang),
                      "place": ch.location or ""})
    return _j({"id": b.id, "name": b.name_for(lang),
               "description": b.description_for(lang),
               "category": b.category, "countries": b.countries,
               "author": b.author_name, "updated": b.updated or b.created,
               "source": b.source, "online": bool(b.dynamic),
               "channels": chans})


def place_block(block_id: str, start: int, lang: str) -> str:
    radio = STATE["radio"]
    if radio is None:
        return _j({"ok": False, "error": "no image"})
    specs = blocks.to_channels(_block(block_id), lang=lang)
    written, warnings = backend.place_channels_at(radio, specs, int(start))
    return _j({"ok": True, "written": written, "warnings": warnings[:20]})


def free_slot() -> int:
    """První prázdná paměť (pro výchozí pozici vložení bloku)."""
    radio = STATE["radio"]
    if radio is None:
        return 0
    rf = radio.get_features()
    lo, hi = rf.memory_bounds
    for i in range(lo, hi + 1):
        try:
            if radio.get_memory(i).empty:
                return i
        except Exception:
            continue
    return lo


__all__ = [n for n in dir() if not n.startswith("_")]
_unused = bf  # pro budoucí validaci bloků ze souboru
