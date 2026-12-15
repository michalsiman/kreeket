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

# --- další barevná schémata (tmavá i světlá) ----------------------------
# Nord – chladná modrošedá (tmavá)
NORD = {
    "BG": "#2E3440", "PANEL": "#323948", "HEADER": "#3B4252",
    "ELEV": "#3B4252", "LINE": "#4C566A", "LINE_SOFT": "#3B4252",
    "TEXT": "#ECEFF4", "DIM": "#AEB8CC", "FAINT": "#6B7489",
    "ACCENT": "#88C0D0", "ACCENT_BG": "#3B4A54", "HOVER": "#3B4252",
    "WARNING": "#EBCB8B", "ERROR": "#BF616A", "OK": "#A3BE8C",
}

# Dracula – fialová na tmavé
DRACULA = {
    "BG": "#282A36", "PANEL": "#2E3040", "HEADER": "#343746",
    "ELEV": "#343746", "LINE": "#44475A", "LINE_SOFT": "#343746",
    "TEXT": "#F8F8F2", "DIM": "#9AA0C9", "FAINT": "#6272A4",
    "ACCENT": "#BD93F9", "ACCENT_BG": "#3B3356", "HOVER": "#343746",
    "WARNING": "#FFB86C", "ERROR": "#FF5555", "OK": "#50FA7B",
}

# Gruvbox – teplá retro (tmavá), jantarový akcent
GRUVBOX = {
    "BG": "#282828", "PANEL": "#32302F", "HEADER": "#3C3836",
    "ELEV": "#3C3836", "LINE": "#504945", "LINE_SOFT": "#3C3836",
    "TEXT": "#EBDBB2", "DIM": "#A89984", "FAINT": "#7C6F64",
    "ACCENT": "#FE8019", "ACCENT_BG": "#3B2E22", "HOVER": "#3C3836",
    "WARNING": "#FABD2F", "ERROR": "#FB4934", "OK": "#B8BB26",
}

# Solarized Light – teplá světlá klasika
SOLARIZED = {
    "BG": "#FDF6E3", "PANEL": "#FFFCF2", "HEADER": "#EEE8D5",
    "ELEV": "#FFFCF2", "LINE": "#D8D0B8", "LINE_SOFT": "#EEE8D5",
    "TEXT": "#073642", "DIM": "#657B83", "FAINT": "#93A1A1",
    "ACCENT": "#268BD2", "ACCENT_BG": "#D9E8F5", "HOVER": "#EAE3CC",
    "WARNING": "#B58900", "ERROR": "#DC322F", "OK": "#859900",
}

# Forest – hluboká lesní zelená (tmavá)
FOREST = {
    "BG": "#0F1712", "PANEL": "#142019", "HEADER": "#1A2820",
    "ELEV": "#1F2F25", "LINE": "#2C4033", "LINE_SOFT": "#18241D",
    "TEXT": "#DCE8DF", "DIM": "#8FA596", "FAINT": "#64796B",
    "ACCENT": "#79D07A", "ACCENT_BG": "#1C3320", "HOVER": "#223429",
    "WARNING": "#E8B04B", "ERROR": "#EE6E69", "OK": "#4FC3A1",
}

# Rosé – světlá s malinovým akcentem
ROSE = {
    "BG": "#FBF5F6", "PANEL": "#FFFFFF", "HEADER": "#F3E6E9",
    "ELEV": "#FFFFFF", "LINE": "#E2CBD1", "LINE_SOFT": "#F6ECEE",
    "TEXT": "#2A1A1F", "DIM": "#6B555D", "FAINT": "#9C878E",
    "ACCENT": "#B0306A", "ACCENT_BG": "#F7DDE8", "HOVER": "#F1E2E6",
    "WARNING": "#8F5300", "ERROR": "#B8322A", "OK": "#236F42",
}

# Ocean – světlá chladná modrá
OCEAN = {
    "BG": "#F2F6FB", "PANEL": "#FFFFFF", "HEADER": "#E3ECF6",
    "ELEV": "#FFFFFF", "LINE": "#C7D5E6", "LINE_SOFT": "#EAF0F7",
    "TEXT": "#0F1B2D", "DIM": "#4F6078", "FAINT": "#8090A6",
    "ACCENT": "#1D5FD1", "ACCENT_BG": "#D9E6FA", "HOVER": "#DDE7F4",
    "WARNING": "#8F5300", "ERROR": "#B8322A", "OK": "#1B7045",
}

# Vysoký kontrast – černá/bílá se žlutým akcentem (čitelné i na slunci,
# pro slabší zrak); i šedé texty mají kontrast přes 7:1
CONTRAST = {
    "BG": "#000000", "PANEL": "#0A0A0A", "HEADER": "#141414",
    "ELEV": "#161616", "LINE": "#8A8A8A", "LINE_SOFT": "#3A3A3A",
    "TEXT": "#FFFFFF", "DIM": "#E6E6E6", "FAINT": "#B3B3B3",
    "ACCENT": "#FFD400", "ACCENT_BG": "#2E2600", "HOVER": "#262626",
    "WARNING": "#FFB000", "ERROR": "#FF7070", "OK": "#5CFF8A",
}

# registr schémat: název -> (paleta, je_tmavé). „auto" není schéma (řeší systém).
THEMES = {
    "dark": (DARK, True),
    "light": (LIGHT, False),
    "nord": (NORD, True),
    "dracula": (DRACULA, True),
    "gruvbox": (GRUVBOX, True),
    "solarized": (SOLARIZED, False),
    "forest": (FOREST, True),
    "rose": (ROSE, False),
    "ocean": (OCEAN, False),
    "contrast": (CONTRAST, True),
}

# pořadí a čitelné názvy pro přepínač v Nastavení
# (světlá pohromadě, pak tmavá; vysoký kontrast na konci)
THEME_ORDER = ["auto", "light", "solarized", "rose", "ocean",
               "dark", "nord", "dracula", "gruvbox", "forest", "contrast"]
THEME_LABELS = {
    "nord": "Nord", "dracula": "Dracula",
    "gruvbox": "Gruvbox", "solarized": "Solarized Light",
    "forest": "Forest", "rose": "Rosé", "ocean": "Ocean",
}

mode = "dark"
pref = "auto"   # uložená volba: "auto" nebo název schématu (dark/light/nord/…)

# Aktuální barvy (modulové proměnné); nastaveny v apply().
BG = PANEL = HEADER = ELEV = LINE = LINE_SOFT = ""
TEXT = DIM = FAINT = ACCENT = ACCENT_BG = HOVER = WARNING = ERROR = OK = ""


def apply(new_mode: str) -> None:
    """Přepne na pojmenované schéma (dark/light/nord/… viz THEMES).

    Neznámý název spadne na tmavé. ``mode`` ("light"/"dark") určuje světlost
    schématu (pro logiku závislou na jasu, např. systémové ikony)."""
    global mode, BG, PANEL, HEADER, ELEV, LINE, LINE_SOFT
    global TEXT, DIM, FAINT, ACCENT, ACCENT_BG, HOVER, WARNING, ERROR, OK
    pal, is_dark = THEMES.get(new_mode, THEMES["dark"])
    mode = "dark" if is_dark else "light"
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


def _valid_pref(value: str) -> bool:
    return value == "auto" or value in THEMES


def resolve(system_mode: str = "dark") -> str:
    """Z volby 'pref' spočítá skutečné schéma; 'auto' = světlé/tmavé dle systému."""
    if pref == "auto":
        return "light" if system_mode == "light" else "dark"
    return pref if pref in THEMES else "dark"


def set_pref(new_pref: str, system_mode: str = "dark") -> None:
    """Nastaví volbu (auto nebo název schématu) a hned ji aplikuje."""
    global pref
    pref = new_pref if _valid_pref(new_pref) else "auto"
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
    pref = text if _valid_pref(text) else "auto"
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
