# KREEKET - společné fixtures testů GUI
# SPDX-License-Identifier: GPL-3.0-or-later
import pytest


@pytest.fixture(autouse=True)
def _no_blankable_scan(monkeypatch):
    """Plná kontrola „lze bez rádia" projde všechny ovladače (~30 s) na pozadí.
    V izolované konfiguraci testů není cache, takže by ji spustilo každé okno –
    testy ji nepotřebují (kdo ji chce, nastaví ``_blankable_idents`` sám)."""
    try:
        from chirp.okui import qt_app
    except Exception:                    # bez PySide6 – nic k vypnutí
        return
    monkeypatch.setattr(qt_app.ChirpOKWindow, "_load_blankable_async",
                        lambda self: None)
