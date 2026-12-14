"""Regresní testy pro KREEKET (balíček chirp.okui).

Záměrně bez cizích volaček a bez závislosti na soukromých obrazech – používají
se jen testovací obrazy přibalené v repozitáři (tests/images).
"""
import os
import re
import glob

import pytest

from chirp.okui import compat
compat.ensure()
from chirp import directory
directory.import_drivers()
from chirp.okui import comm, backend, i18n, theme, presets
comm.register_ext_drivers()

IMAGES = os.path.join(os.path.dirname(__file__), "..", "images")
PLACEHOLDER = re.compile(r"\{[a-zA-Z_]+\}")


# ----------------------------- i18n -----------------------------
def test_base_languages_complete():
    """cs/sk/en mají všechny klíče."""
    for lang in ("cs", "sk", "en"):
        missing = [k for k, v in i18n.STRINGS.items() if lang not in v]
        assert not missing, f"{lang} chybí: {missing[:5]}"


@pytest.mark.parametrize("lang", ["de", "pl", "fr", "hr", "sr", "me", "uk"])
def test_extra_languages_placeholders(lang):
    """Přidané jazyky: placeholdery i počet \\n musí sedět s angličtinou."""
    assert lang in i18n.LANGS
    for k, entry in i18n.STRINGS.items():
        if lang not in entry:
            continue
        en = entry.get("en", "")
        tr = entry[lang]
        assert set(PLACEHOLDER.findall(en)) == set(PLACEHOLDER.findall(tr)), k
        assert en.count("\n") == tr.count("\n"), k


def test_t_fallback_to_english():
    """Nepřeložený klíč spadne na angličtinu, ne na češtinu."""
    i18n.STRINGS["__test_only__"] = {"cs": "C", "en": "E"}
    try:
        i18n.set_lang("de")           # němčina klíč nemá
        assert i18n.t("__test_only__") == "E"
    finally:
        del i18n.STRINGS["__test_only__"]
        i18n.set_lang("cs")


# ----------------------------- theme -----------------------------
REQUIRED_COLORS = ["BG", "PANEL", "HEADER", "ELEV", "LINE", "LINE_SOFT",
                   "TEXT", "DIM", "FAINT", "ACCENT", "ACCENT_BG", "HOVER",
                   "WARNING", "ERROR", "OK"]


@pytest.mark.parametrize("name", list(theme.THEMES))
def test_theme_has_all_colors(name):
    pal, is_dark = theme.THEMES[name]
    for key in REQUIRED_COLORS:
        assert key in pal and pal[key].startswith("#"), f"{name}/{key}"
    assert isinstance(is_dark, bool)


def test_theme_apply_sets_mode():
    theme.apply("nord")
    assert theme.mode == "dark" and theme.BG == theme.NORD["BG"]
    theme.apply("solarized")
    assert theme.mode == "light"
    theme.apply("dark")


# --------------------------- backend ----------------------------
def _first_image():
    imgs = sorted(glob.glob(os.path.join(IMAGES, "Quansheng_UV-K5.img")))
    return imgs[0] if imgs else None


def test_coerce_duplex_fallback():
    """Nepodporovaný duplex (off) spadne na simplex."""
    class RF:
        valid_duplexes = ["", "+", "-"]
    assert backend._coerce_duplex(RF(), "off") == ""
    assert backend._coerce_duplex(RF(), "+") == "+"
    assert backend._coerce_duplex(RF(), "") == ""


@pytest.mark.skipif(_first_image() is None, reason="chybí testovací obraz")
def test_read_and_extra_roundtrip():
    radio = backend.open_image(_first_image())
    chans, feats = backend.read_channels(radio)
    used = [c for c in chans if not c.empty]
    assert used, "obraz nemá žádné kanály"
    c0 = used[0]
    spec = type("S", (), dict(
        freq=c0.freq, name=c0.name, mode=c0.mode or "FM", duplex=c0.duplex,
        offset=c0.offset, tmode=c0.tmode, rtone=c0.rtone, ctone=c0.ctone,
        dtcs=c0.dtcs, power=c0.power, comment=c0.comment, extra=c0.extra))()
    ok, warn = backend.set_channel(radio, c0.number, spec)
    assert ok, f"round-trip selhal: {warn}"


@pytest.mark.skipif(_first_image() is None, reason="chybí testovací obraz")
def test_insert_rx_only_preset():
    """RX-only předvolba (duplex off) jde vložit i do rádia bez 'off'."""
    radio = backend.open_image(_first_image())
    chans, feats = backend.read_channels(radio)
    empty = next((c.number for c in chans if c.empty), None)
    if empty is None:
        pytest.skip("obraz nemá volný slot")
    item = presets.MARINE_VHF[0]        # rx_only, duplex 'off'
    written, warns = backend.place_channels_at(radio, [item], empty)
    assert written == 1, warns


@pytest.mark.skipif(_first_image() is None, reason="chybí testovací obraz")
def test_memories_toggles_persist_after_rebuild():
    """Přepínače „další sloupce" a „skrýt prázdné řádky" musí po návratu do
    sekce Paměti dál fungovat, ne jen zůstat zaškrtnuté (regrese)."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication
    from chirp.okui import qt_app
    QApplication.instance() or QApplication([])
    w = qt_app.ChirpOKWindow()
    radio = backend.open_image(_first_image())
    chans, feats = backend.read_channels(radio)
    w.radio, w.channels, w.features, w.conn_label = radio, chans, feats, "test"
    w._show_extra_cols = True
    w._show_empty = False
    w._show_channels()          # první postavení sekce
    w._show_channels()          # návrat do sekce (přestavění)
    assert w.model.show_extra is True
    assert w.model.show_empty is False
