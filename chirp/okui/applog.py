# KREEKET - interní log aplikace pro zobrazení v sekci O programu
# SPDX-License-Identifier: GPL-3.0-or-later
"""Záznam běhu aplikace držený v paměti.

Zachytává záznamy ze všech loggerů (KREEKET i jádro CHIRP) do kruhového
bufferu, aby šly zobrazit v sekci „O programu" a zkopírovat při řešení
problému s někým dalším.
"""
from __future__ import annotations

import logging
from collections import deque

# Kolik posledních řádků si pamatujeme (starší se zahazují).
_MAX_LINES = 3000
_buffer: "deque[str]" = deque(maxlen=_MAX_LINES)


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
    logging.getLogger(__name__).info("KREEKET: log spuštěn")


def set_debug(on: bool) -> None:
    """Zapne/vypne podrobné (DEBUG) logování včetně komunikace s rádiem."""
    level = logging.DEBUG if on else logging.INFO
    if _handler is not None:
        _handler.setLevel(level)
    logging.getLogger().setLevel(level)
    logging.getLogger(__name__).info(
        "KREEKET: podrobné logování %s", "ZAPNUTO" if on else "vypnuto")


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
