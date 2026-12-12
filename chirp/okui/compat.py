# ChirpOK - kompatibilní vrstva
# Copyright (C) 2026 OK1SIM
# Licence: GPLv3 (viz COPYING). Fork projektu CHIRP (KK7DS a přispěvatelé).

"""Umožňuje použít datové zdroje CHIRP (``chirp.sources.*``) bez wxPython.

Některé moduly v ``chirp/sources`` importují ``wx`` jen kvůli
``_ = wx.GetTranslation``. Aby ChirpOK nemusel tahat celé wxPython,
nastrčíme před jejich importem lehký náhradní modul ``wx``.
"""

from __future__ import annotations

import builtins
import sys
import types


def ensure_i18n() -> None:
    """Nainstaluje překladovou funkci ``_`` jako builtin.

    Jádro CHIRP i jeho ovladače volají ``_()`` (gettext). Mimo wxPython GUI
    není ``_`` nainstalované, takže ovladače padají na ``NameError``.
    Zde doplníme identitní variantu (později lze napojit české katalogy).
    """
    if getattr(builtins, "_", None) is None or not callable(
            getattr(builtins, "_", None)):
        builtins._ = lambda s, *a, **k: s  # type: ignore[attr-defined]


def ensure() -> None:
    """Zajistí vše potřebné pro běh jádra CHIRP bez wxPython."""
    ensure_i18n()
    ensure_wx_stub()


def ensure_wx_stub() -> None:
    """Zaregistruje minimální náhradní modul ``wx``, pokud wx chybí."""
    if "wx" in sys.modules:
        return
    try:
        import wx  # noqa: F401  (skutečné wx je k dispozici)
        return
    except Exception:
        pass
    stub = types.ModuleType("wx")
    stub.GetTranslation = lambda s, *a, **k: s  # type: ignore[attr-defined]
    stub.__chirpok_stub__ = True  # type: ignore[attr-defined]
    sys.modules["wx"] = stub
