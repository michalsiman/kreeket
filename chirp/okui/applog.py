# KREEKET - interní log aplikace pro zobrazení v sekci O programu
# SPDX-License-Identifier: GPL-3.0-or-later
"""Záznam běhu aplikace držený v paměti.

Zachytává záznamy ze všech loggerů (KREEKET i jádro CHIRP) do kruhového
bufferu, aby šly zobrazit v sekci „O programu" a zkopírovat při řešení
problému s někým dalším.
"""
from __future__ import annotations

import logging
import logging.handlers
import os
import sys
from collections import deque

# Kolik posledních řádků si pamatujeme (starší se zahazují).
_MAX_LINES = 3000
_buffer: "deque[str]" = deque(maxlen=_MAX_LINES)

# Zápis do souboru (volitelný) – rotace podle velikosti, ať log nikdy nepřeroste.
_FILE_MAX_BYTES = 1_000_000     # 1 MB na soubor
_FILE_BACKUPS = 3               # + 3 starší → max ~4 MB celkem
_file_handler: "logging.handlers.RotatingFileHandler | None" = None


def log_path() -> str:
    """Cesta k souboru logu podle OS (XDG/APPDATA/Library)."""
    home = os.path.expanduser("~")
    if sys.platform.startswith("win"):
        base = os.environ.get("APPDATA") or home
    elif sys.platform == "darwin":
        base = os.path.join(home, "Library", "Logs")
    else:
        base = os.environ.get("XDG_STATE_HOME") or \
            os.path.join(home, ".local", "state")
    return os.path.join(base, "kreeket", "kreeket.log")


class _BufferHandler(logging.Handler):
    """Logovací handler, který formátované záznamy ukládá do bufferu."""

    def emit(self, record: logging.LogRecord) -> None:
        try:
            _buffer.append(self.format(record))
        except Exception:               # handler nikdy nesmí vyhodit výjimku
            self.handleError(record)


_handler: "_BufferHandler | None" = None


def install(level: int = logging.INFO) -> None:
    """Nainstaluje záchytný handler na root logger. Idempotentní."""
    global _handler
    if _handler is not None:
        return
    _handler = _BufferHandler()
    _handler.setFormatter(logging.Formatter(
        "%(asctime)s %(levelname)-7s %(name)s: %(message)s",
        datefmt="%H:%M:%S"))
    _handler.setLevel(level)
    root = logging.getLogger()
    if root.level == logging.NOTSET or root.level > level:
        root.setLevel(level)
    root.addHandler(_handler)
    logging.captureWarnings(True)       # i varování (warnings) do logu
    _install_excepthooks()
    logging.getLogger(__name__).info("KREEKET: log spuštěn")


def _install_excepthooks() -> None:
    """Nezachycené výjimky (i ze slotů Qt a vláken) zapíše do logu.

    Spuštěná aplikace má stdout/stderr často zahozené (/dev/null), takže
    výchozí výpis tracebacku by se ztratil a v logu by chyba nebyla vidět.
    Původní hooky se dál volají (výpis na konzoli zůstává)."""
    log = logging.getLogger("kreeket.crash")
    prev_hook = sys.excepthook

    def hook(etype, value, tb):
        if not issubclass(etype, KeyboardInterrupt):
            log.error("Nezachycená výjimka", exc_info=(etype, value, tb))
        prev_hook(etype, value, tb)

    sys.excepthook = hook
    import threading
    prev_thread_hook = threading.excepthook

    def thread_hook(args):
        if args.exc_type is not SystemExit:
            log.error("Nezachycená výjimka ve vlákně %s",
                      getattr(args.thread, "name", "?"),
                      exc_info=(args.exc_type, args.exc_value,
                                args.exc_traceback))
        prev_thread_hook(args)

    threading.excepthook = thread_hook


def set_debug(on: bool) -> None:
    """Zapne/vypne podrobné (DEBUG) logování včetně komunikace s rádiem."""
    level = logging.DEBUG if on else logging.INFO
    if _handler is not None:
        _handler.setLevel(level)
    if _file_handler is not None:
        _file_handler.setLevel(level)
    logging.getLogger().setLevel(level)
    logging.getLogger(__name__).info(
        "KREEKET: podrobné logování %s", "ZAPNUTO" if on else "vypnuto")


def set_file_logging(on: bool) -> None:
    """Zapne/vypne zápis logu do souboru (rotace podle velikosti). Idempotentní.

    Soubor se nikdy nerozroste – ``RotatingFileHandler`` drží 1 MB na soubor a 3
    starší zálohy (celkem ~4 MB), nejstarší se přepisují.
    """
    global _file_handler
    root = logging.getLogger()
    if on:
        if _file_handler is not None:
            return
        try:
            path = log_path()
            os.makedirs(os.path.dirname(path), exist_ok=True)
            h = logging.handlers.RotatingFileHandler(
                path, maxBytes=_FILE_MAX_BYTES, backupCount=_FILE_BACKUPS,
                encoding="utf-8")
            h.setFormatter(logging.Formatter(
                "%(asctime)s %(levelname)-7s %(name)s: %(message)s",
                datefmt="%Y-%m-%d %H:%M:%S"))
            h.setLevel(_handler.level if _handler is not None else logging.INFO)
            root.addHandler(h)
            _file_handler = h
            logging.getLogger(__name__).info(
                "KREEKET: zápis logu do souboru %s", path)
        except Exception as exc:        # selhání logu nikdy neshodí aplikaci
            logging.getLogger(__name__).warning(
                "KREEKET: nelze zapisovat log do souboru: %s", exc)
    else:
        if _file_handler is not None:
            logging.getLogger(__name__).info("KREEKET: zápis logu do souboru vypnut")
            root.removeHandler(_file_handler)
            try:
                _file_handler.close()
            except Exception:
                pass
            _file_handler = None


def file_logging_on() -> bool:
    return _file_handler is not None


def system_report() -> str:
    """Diagnostická hlavička: systém, verze, sériové porty.

    Záměrně BEZ osobních údajů (jméno, e-mail, hostname, domovský adresář) –
    text je určený ke sdílení při řešení problému.
    """
    import os
    import platform
    import sys
    lines: list[str] = []

    def add(k, v):
        lines.append(f"{k}: {v}")

    try:
        from chirp.okui import APP_NAME, APP_VERSION
        add("Aplikace", f"{APP_NAME} {APP_VERSION}")
    except Exception:
        pass
    add("Python", sys.version.split()[0])
    add("OS", f"{platform.system()} {platform.release()}")
    add("Platforma", platform.platform())      # bez hostname (to je platform.node)
    add("Architektura", platform.machine() or "?")
    # verze klíčových knihoven
    for mod, label in (("PySide6", "PySide6"), ("serial", "pyserial")):
        try:
            add(label, getattr(__import__(mod), "__version__", "?"))
        except Exception as e:
            add(label, f"? ({e})")
    try:                                        # chirp verzi hlásí jinak
        import chirp
        cver = getattr(chirp, "CHIRP_VERSION", None) or getattr(
            chirp, "__version__", None)
        if not cver:
            from importlib import metadata
            cver = metadata.version("chirp")
        add("chirp", cver)
    except Exception as e:
        add("chirp", f"? ({e})")
    try:
        from PySide6 import QtCore
        add("Qt", QtCore.qVersion())
    except Exception:
        pass
    add("Desktop", os.environ.get("XDG_CURRENT_DESKTOP", "?"))
    add("Grafická relace", os.environ.get("XDG_SESSION_TYPE", "?"))
    add("Podrobné logování", "ano" if _debug_on() else "ne")
    # sériové porty (zařízení, popis, VID:PID, rozpoznaný kabel) – nic osobního
    try:
        from chirp.okui import comm
        ports = comm.list_ports(usb_only=True)   # bez vestavěných ttyS* bez popisu
        if ports:
            lines.append(f"Sériové porty ({len(ports)}):")
            for p in ports:
                extra = f"  → {p.cable}" if p.cable else ""
                lines.append(f"  - {p.device}  {p.description}  "
                             f"[{p.hwid}]{extra}")
        else:
            add("Sériové porty", "žádné")
    except Exception as e:
        add("Sériové porty", f"chyba při výčtu: {e}")
    return "\n".join(lines)


def _debug_on() -> bool:
    return _handler is not None and _handler.level <= logging.DEBUG


def get_text() -> str:
    """Celý zachycený log jako text (nejstarší nahoře)."""
    return "\n".join(_buffer)


def full_report() -> str:
    """Diagnostická hlavička + celý log – to, co uživatel zkopíruje a pošle."""
    return system_report() + "\n\n" + "=" * 60 + "\n\n" + get_text()


def line_count() -> int:
    return len(_buffer)


def clear() -> None:
    """Vyprázdní buffer (např. před reprodukcí problému)."""
    _buffer.clear()
    logging.getLogger(__name__).info("KREEKET: log vymazán")
