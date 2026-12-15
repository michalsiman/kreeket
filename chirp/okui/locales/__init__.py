# KREEKET - překlady dalších jazyků (i18n)
# Copyright (C) 2026 OK1SIM
# Licence: GPLv3 (viz COPYING). Fork projektu CHIRP (KK7DS a přispěvatelé).

"""Jeden jazyk = jeden modul ``<kód>.py`` s ``NAME`` (název jazyka v něm
samém) a ``STRINGS`` (klíč → text). Moduly načítá :mod:`chirp.okui.i18n_more`.
Placeholdery ({file}, {n}, …), zalomení \\n a HTML zůstávají jako v angličtině.
"""

# pořadí v přepínači jazyků
CODES = ["it", "es", "pt", "ru", "nl", "sv", "nb", "hi"]
