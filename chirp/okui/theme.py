# ChirpOK - technický vzhled (palety tmavá/světlá)
# Copyright (C) 2026 OK1SIM
# Licence: GPLv3 (viz COPYING). Fork projektu CHIRP (KK7DS a přispěvatelé).

"""Barevné palety a konstanty pro technický vzhled ChirpOK.

Modul drží aktuální paletu v modulových proměnných (BG, PANEL, …). Přepnutí
světlá/tmavá se provede funkcí :func:`apply`, která tyto proměnné přepíše;
GUI se pak překreslí.
"""

from __future__ import annotations

import os

RADIUS = 4
MONO = "monospace"

DARK = {
    "BG": "#0D1110", "PANEL": "#141917", "HEADER": "#1B2220",
    "ELEV": "#202825", "LINE": "#2A3330", "LINE_SOFT": "#1A201E",
    "TEXT": "#D7E0DD", "DIM": "#8A9794", "FAINT": "#5E6B68",
    "ACCENT": "#2FD4BF", "ACCENT_BG": "#14302C", "HOVER": "#25312D",
    "WARNING": "#F0A35E", "ERROR": "#E5595D", "OK": "#5BD18B",
}

LIGHT = {
    "BG": "#F3F6F5", "PANEL": "#FFFFFF", "HEADER": "#E8EEEC",
    "ELEV": "#FFFFFF", "LINE": "#CBD6D2", "LINE_SOFT": "#EDF2F0",
    "TEXT": "#13201D", "DIM": "#566460", "FAINT": "#8B968F",
    "ACCENT": "#0E8C7B", "ACCENT_BG": "#D4EEE9", "HOVER": "#DCE8E4",
    "WARNING": "#9A5A1A", "ERROR": "#C0392B", "OK": "#2E8B57",
}

mode = "dark"
pref = "auto"   # uložená volba: "auto" / "light" / "dark"

# Aktuální barvy (modulové proměnné); nastaveny v apply().
BG = PANEL = HEADER = ELEV = LINE = LINE_SOFT = ""
TEXT = DIM = FAINT = ACCENT = ACCENT_BG = HOVER = WARNING = ERROR = OK = ""


def apply(new_mode: str) -> None:
    """Přepne paletu na 'dark' nebo 'light'."""
    global mode, BG, PANEL, HEADER, ELEV, LINE, LINE_SOFT
    global TEXT, DIM, FAINT, ACCENT, ACCENT_BG, HOVER, WARNING, ERROR, OK
    pal = LIGHT if new_mode == "light" else DARK
    mode = "light" if new_mode == "light" else "dark"
    BG = pal["BG"]; PANEL = pal["PANEL"]; HEADER = pal["HEADER"]
    ELEV = pal["ELEV"]; LINE = pal["LINE"]; LINE_SOFT = pal["LINE_SOFT"]
    TEXT = pal["TEXT"]; DIM = pal["DIM"]; FAINT = pal["FAINT"]
    ACCENT = pal["ACCENT"]; ACCENT_BG = pal["ACCENT_BG"]; HOVER = pal["HOVER"]
    WARNING = pal["WARNING"]; ERROR = pal["ERROR"]; OK = pal["OK"]


def _cfg_path():
    try:
        from chirp import platform as chirp_platform
        return chirp_platform.get_platform().config_file("chirpok_theme")
    except Exception:
        return None


def resolve(system_mode: str = "dark") -> str:
    """Z volby 'pref' spočítá skutečný režim; 'auto' = podle systému."""
    if pref == "auto":
        return "light" if system_mode == "light" else "dark"
    return "light" if pref == "light" else "dark"


def set_pref(new_pref: str, system_mode: str = "dark") -> None:
    """Nastaví volbu (auto/light/dark) a hned ji aplikuje."""
    global pref
    pref = new_pref if new_pref in ("auto", "light", "dark") else "auto"
    apply(resolve(system_mode))


def load_saved(system_mode: str = "dark") -> None:
    """Načte uloženou volbu. Bez souboru = automaticky podle systému."""
    global pref
    text = "auto"
    path = _cfg_path()
    if path and os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                text = f.read().strip()
        except Exception:
            text = "auto"
    pref = text if text in ("auto", "light", "dark") else "auto"
    apply(resolve(system_mode))


def save() -> None:
    path = _cfg_path()
    if path:
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write(pref)
        except Exception:
            pass


apply("dark")
