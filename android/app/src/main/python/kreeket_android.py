# KREEKET pro Android – most mezi nativní aplikací a jádrem (kreeket_web)
# Copyright (C) 2026 OK1SIM
# Licence: GPLv3 (viz COPYING). Fork projektu CHIRP (KK7DS a přispěvatelé).

"""Volá ho Kotlin (Chaquopy). Webové UI (android.js) posílá názvy funkcí
z :mod:`kreeket_web` a argumenty v JSON; bajty jdou jako base64. Čtení
a zápis rádia běží ve vlákně aplikace přes nativní linku (USB / BLE), která
má stejné metody jako SerialLink z webu – jen synchronní."""

import base64
import json
import logging
import os
import threading
import traceback

LOG = logging.getLogger("kreeket.android")

_state = {"pct": 5, "ready": False, "error": None}
_init = None
kw = None


def warmup(cache_dir):
    """Načte jádro a všechny ovladače (volá se hned při startu aplikace,
    na pozadí – než se zobrazí UI, bývá hotovo)."""
    global kw, _init
    try:
        os.environ.setdefault("KREEKET_WORK", os.path.join(cache_dir, "kreeket"))
        _state["pct"] = 25
        import kreeket_web
        kw = kreeket_web
        _state["pct"] = 60
        _init = kw.init()
        _state["pct"] = 100
        _state["ready"] = True
    except Exception as exc:
        _state["error"] = "%s: %s" % (type(exc).__name__, exc)
        LOG.error("start selhal:\n%s", traceback.format_exc())


def status():
    return json.dumps(_state)


def _dec(a):
    if isinstance(a, dict) and set(a) == {"__b64"}:
        return base64.b64decode(a["__b64"])
    return a


def call(name, args_json):
    """Synchronní volání funkce kreeket_web z UI → JSON obálka:
    {"r": výsledek} / {"b": base64 bajtů} / {"e": chyba}."""
    try:
        if name == "init" and _init is not None:
            res = _init
        else:
            if name.startswith("_") or name in ("read_radio", "write_radio"):
                raise AttributeError(name)
            fn = getattr(kw, name)
            res = fn(*[_dec(a) for a in json.loads(args_json)])
        if isinstance(res, (bytes, bytearray)):
            return json.dumps({"b": base64.b64encode(bytes(res)).decode("ascii")})
        return json.dumps({"r": res}, ensure_ascii=False)
    except Exception as exc:
        LOG.exception("volání %s selhalo", name)
        return json.dumps({"e": "%s: %s" % (type(exc).__name__, exc)}, ensure_ascii=False)


_rw_lock = threading.Lock()


def run_rw(req_id, mode, ident, ble, link, bridge):
    """Čtení / zápis rádia (vlákno z Kotlinu). `link` je nativní linka,
    `bridge` posílá průběh do UI. Vrací JSON výsledek jako na webu."""
    def progress(cur, mx, msg=""):
        try:
            bridge.progress(req_id, int(cur), int(mx))
        except Exception:
            pass
    with _rw_lock:
        try:
            if mode == "read":
                return kw.read_radio(ident, link, progress, bool(ble))
            return kw.write_radio(link, progress, bool(ble))
        except Exception as exc:
            LOG.exception("přenos %s selhal", mode)
            return json.dumps({"ok": False, "error": "%s: %s" % (type(exc).__name__, exc)})
