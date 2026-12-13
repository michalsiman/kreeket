# ChirpOK - seznam změn (changelog)
# Copyright (C) 2026 OK1SIM
# Licence: GPLv3 (viz COPYING). Fork projektu CHIRP (KK7DS a přispěvatelé).

"""Seznam změn ChirpOK pro zobrazení v sekci „O programu".

Novější verze nahoře. Pro aktuálně spuštěnou verzi (``APP_VERSION``) se
v okně „O programu" zobrazí její body. Překládá se jen UI okolo; samotné
body píšeme česky (lze později lokalizovat).
"""

from __future__ import annotations

from chirp.okui import APP_VERSION

# (verze, [body změn])
ENTRIES: list[tuple[str, list[str]]] = [
    ("0.1.0-dev", [
        "Nativní rozhraní Qt (PySide6) – rychlá tabulka pamětí i pro tisíce "
        "řádků.",
        "Editace pamětí přímo v tabulce (dvojklik na buňku) a ukládání do "
        "obrazu radia.",
        "Výběr pamětí přes zatrhávátka a blokové operace: posun nahoru/dolů, "
        "vložení řádku, smazání, vyprázdnění.",
        "Fulltextový filtr pamětí (hledá v názvu i frekvenci) a sloupec "
        "Poznámka.",
        "Sbalitelné levé menu s ikonami a vlastní tmavá/světlá lišta okna.",
        "Světlý i tmavý motiv, čeština / slovenština / angličtina.",
        "Kontrola jediné instance a automatická kontrola aktualizací.",
    ]),
]


def current_entry() -> tuple[str, list[str]]:
    """Vrátí (verze, body) pro aktuálně spuštěnou verzi, jinak nejnovější."""
    for ver, bullets in ENTRIES:
        if ver == APP_VERSION:
            return ver, bullets
    return ENTRIES[0] if ENTRIES else (APP_VERSION, [])


def all_entries() -> list[tuple[str, list[str]]]:
    return ENTRIES
