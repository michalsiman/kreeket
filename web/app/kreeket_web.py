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
from chirp.okui import blockformat as bf  # noqa: E402

WORK = "/tmp/kreeket"
os.makedirs(WORK, exist_ok=True)

STATE: dict = {"radio": None, "name": "", "lib": None, "models": None}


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
            "comment": c.comment}


def _info() -> str:
    radio = STATE["radio"]
    if radio is None:
        return _j({"ok": False})
    chans, _rf = backend.read_channels(radio)
    return _j({"ok": True, "name": STATE["name"],
               "features": _features(radio),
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
        power=d.get("power", "") or "", comment=d.get("comment", "") or "")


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


def save_image():
    """Uloží obraz a vrátí jeho bajty (JS je nabídne ke stažení)."""
    radio = STATE["radio"]
    path = os.path.join(WORK, "out_" + (STATE["name"] or "radio.img"))
    radio.save(path)
    with open(path, "rb") as f:
        return f.read()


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
