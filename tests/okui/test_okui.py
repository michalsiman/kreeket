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
from chirp.okui import comm, backend, i18n, theme, blocks, blockformat
comm.register_ext_drivers()

IMAGES = os.path.join(os.path.dirname(__file__), "..", "images")
BLOCKS = os.path.join(os.path.dirname(__file__), "blocks")


def _fixture_block(name):
    with open(os.path.join(BLOCKS, name), "rb") as f:
        return blockformat.parse_block(f.read(), path=name, strict=True)
PLACEHOLDER = re.compile(r"\{[a-zA-Z_]+\}")


# ----------------------------- i18n -----------------------------
def test_base_languages_complete():
    """cs/sk/en mají všechny klíče."""
    for lang in ("cs", "sk", "en"):
        missing = [k for k, v in i18n.STRINGS.items() if lang not in v]
        assert not missing, f"{lang} chybí: {missing[:5]}"


EXTRA_LANGS = ["de", "pl", "fr", "hr", "sr", "me", "uk",
               "it", "es", "pt", "ru", "nl", "sv", "nb", "hi"]


@pytest.mark.parametrize("lang", EXTRA_LANGS)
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


@pytest.mark.parametrize("lang", ["it", "es", "pt", "ru", "nl", "sv", "nb",
                                  "hi"])
def test_locale_modules_complete(lang):
    """Jazyky v chirp/okui/locales mají všechny klíče a nic navíc."""
    import importlib
    mod = importlib.import_module(f"chirp.okui.locales.{lang}")
    keys = {k for k, v in i18n.STRINGS.items() if v.get("en")}
    assert set(mod.STRINGS) == keys
    assert all(isinstance(v, str) and v.strip() for v in mod.STRINGS.values())


@pytest.mark.parametrize("loc,code", [
    ("cs_CZ.UTF-8", "cs"), ("Czech_Czechia", "cs"), ("de_AT", "de"),
    ("sr_ME.UTF-8", "me"), ("cnr_ME", "me"), ("sr_RS", "sr"),
    ("pt_BR.UTF-8", "pt"), ("nb_NO", "nb"), ("no_NO", "nb"), ("nn_NO", "nb"),
    ("hi_IN", "hi"), ("Russian_Russia", "ru"), ("it_IT:en", "it"),
    ("C.UTF-8", ""), ("ja_JP", ""), ("", "")])
def test_lang_from_locale(loc, code):
    assert i18n._lang_from_locale(loc) == code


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


def _contrast(a, b):
    def lum(h):
        h = h.lstrip("#")
        rgb = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
        lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
               for c in rgb]
        return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]
    hi, lo = sorted((lum(a), lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


@pytest.mark.parametrize("name", ["forest", "rose", "ocean", "contrast"])
def test_new_themes_readable(name):
    """Nová témata drží WCAG kontrast: text 7:1, šedý text a akcent 4,5:1."""
    pal, _dark = theme.THEMES[name]
    for bg in (pal["BG"], pal["PANEL"], pal["HEADER"]):
        assert _contrast(pal["TEXT"], bg) >= 7
        for key in ("DIM", "ACCENT", "WARNING", "ERROR", "OK"):
            assert _contrast(pal[key], bg) >= 4.5, (name, key, bg)
    assert _contrast(pal["ACCENT"], pal["ACCENT_BG"]) >= 4.5
    assert name in theme.THEME_ORDER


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


def test_scan_skip_roundtrip_uv5r_mini():
    """„Scan skip" (mem.skip) je vidět jako první extra volba a dá se změnit."""
    img = os.path.join(os.path.dirname(__file__), "..", "images",
                       "Baofeng_UV-5R_Mini.img")
    if not os.path.exists(img):
        pytest.skip("chybí obraz UV-5R Mini")
    radio = backend.open_image(img)
    chans, _rf = backend.read_channels(radio)
    c0 = next(c for c in chans if not c.empty)
    skip = c0.extra[0]
    assert skip["name"] == backend.SKIP_NAME and skip["kind"] == "bool"
    want = not skip["value"]
    extra = [dict(e) for e in c0.extra]
    extra[0]["value"] = want
    spec = type("S", (), dict(
        freq=c0.freq, name=c0.name, mode=c0.mode or "FM", duplex=c0.duplex,
        offset=c0.offset, tmode=c0.tmode, rtone=c0.rtone, ctone=c0.ctone,
        dtcs=c0.dtcs, power=c0.power, comment=c0.comment, extra=extra))()
    ok, warn = backend.set_channel(radio, c0.number, spec)
    assert ok, warn
    assert (radio.get_memory(c0.number).skip == "S") is want
    assert backend.read_one(radio, c0.number).extra[0]["value"] is want
    # ostatní extra volby (S-CODE…) zůstanou beze změny
    assert backend.read_one(radio, c0.number).extra[1:] == c0.extra[1:]


def _mini_img():
    img = os.path.join(os.path.dirname(__file__), "..", "images",
                       "Baofeng_UV-5R_Mini.img")
    if not os.path.exists(img):
        pytest.skip("chybí obraz UV-5R Mini")
    return img


def test_bulk_edit_power_skip_extra():
    """Upravit vybrané…: výkon, Scan skip a extra volba u více kanálů;
    název, kmitočet a nezaškrtnuté volby zůstanou."""
    radio = backend.open_image(_mini_img())
    chans, rf = backend.read_channels(radio)
    used = [c for c in chans if not c.empty][:3]
    assert len(used) == 3
    powers = [str(p) for p in rf.valid_power_levels]
    target = next(p for p in powers if p != used[0].power)
    scode = next(e for e in used[0].extra if e["name"] == "scode")
    new_scode = next(x for x in scode["choices"] if x != scode["value"])
    done, warns = backend.bulk_edit(
        radio, [c.number for c in used] + [9999],
        {"power": target, "extra": {backend.SKIP_NAME: True,
                                    "scode": new_scode}})
    assert done == 3 and not warns
    for old in used:
        c = backend.read_one(radio, old.number)
        assert c.power == target
        assert (c.name, c.freq, c.mode, c.tmode) == (
            old.name, old.freq, old.mode, old.tmode)
        ex = {e["name"]: e["value"] for e in c.extra}
        assert ex[backend.SKIP_NAME] is True and ex["scode"] == new_scode
        oldex = {e["name"]: e["value"] for e in old.extra}
        for k in oldex:
            if k not in (backend.SKIP_NAME, "scode"):
                assert ex[k] == oldex[k], k


def test_set_channel_keeps_and_sets_power():
    radio = backend.open_image(_mini_img())
    chans, rf = backend.read_channels(radio)
    c0 = next(c for c in chans if not c.empty)
    other = next(str(p) for p in rf.valid_power_levels if str(p) != c0.power)
    from dataclasses import replace
    ok, _ = backend.set_channel(radio, c0.number, replace(c0, power=other))
    assert ok and backend.read_one(radio, c0.number).power == other


def test_bulk_dialog_changes():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication
    from chirp.okui import qt_app
    QApplication.instance() or QApplication([])
    radio = backend.open_image(_mini_img())
    chans, feats = backend.read_channels(radio)
    used = [c for c in chans if not c.empty][:2]
    app = type("A", (), {"features": feats})()
    cols = [dict(e) for e in used[0].extra]
    dlg = qt_app.BulkEditDialog(None, app, used, cols)
    assert dlg.changes() == {}
    for cb, key, w, meta in dlg._rows:
        if key == "power":
            cb.setChecked(True)
            assert w.isEnabled()
            w.setCurrentIndex(w.count() - 1)
        if meta and meta["name"] == backend.SKIP_NAME:
            cb.setChecked(True)
            w.setChecked(True)
    ch = dlg.changes()
    assert ch["power"] == str(feats.valid_power_levels[-1])
    assert ch["extra"] == {backend.SKIP_NAME: True}
    assert "mode" not in ch


@pytest.mark.skipif(_first_image() is None, reason="chybí testovací obraz")
def test_insert_rx_only_preset():
    """RX-only předvolba (duplex off) jde vložit i do rádia bez 'off'."""
    radio = backend.open_image(_first_image())
    chans, feats = backend.read_channels(radio)
    empty = next((c.number for c in chans if c.empty), None)
    if empty is None:
        pytest.skip("obraz nemá volný slot")
    item = blocks.to_channels(_fixture_block("marine-vhf.json"))[0]
    assert item.duplex == "off"          # rx_only → duplex 'off'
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
    w = qt_app.KreeketWindow()
    radio = backend.open_image(_first_image())
    chans, feats = backend.read_channels(radio)
    w.radio, w.channels, w.features, w.conn_label = radio, chans, feats, "test"
    w._show_extra_cols = True
    w._show_empty = False
    w._show_channels()          # první postavení sekce
    w._show_channels()          # návrat do sekce (přestavění)
    assert w.model.show_extra is True
    assert w.model.show_empty is False


# ------------------- BLE pipelined čtení (bez HW) -------------------
def _mk_radio():
    from chirp.okui.drivers_ext import uvk10pro_f4wat as uv
    r = uv.UVK10Pro.__new__(uv.UVK10Pro)
    r._magic = 0x1234
    r._obfuscate = False          # BLE = plaintext
    return r, uv


class _FakePipe:
    """Rádio podporující pipelining: na každý READ_REQ odpoví framed READ_RSP.
    `order`: 'fifo' (správně) nebo 'wrong_addr' (nesoulad → fallback)."""
    def __init__(self, uv, order="fifo"):
        self.uv = uv
        self.order = order
        self._wbuf = b""
        self._out = b""

    def _data_for(self, a):
        import struct
        return struct.pack("<I", a) * 32        # 128 B, jednoznačné pro adresu

    def _respond(self, a):
        import struct
        ra = a ^ 0x80 if self.order == "wrong_addr" else a
        payload = struct.pack("<HHIHH", self.uv.READ_RSP, 0, ra, 128, 0) \
            + self._data_for(a)
        self._out += self.uv.frame(payload, False)

    def write(self, data):
        import struct
        self._wbuf += bytes(data)
        while True:
            try:
                pl, end = self.uv.next_frame(self._wbuf, False)
            except self.uv.FrameError:
                break
            self._wbuf = self._wbuf[end:]
            _t, _n, addr = struct.unpack_from("<HHI", pl)
            self._respond(addr)
        return len(data)

    @property
    def in_waiting(self):
        return len(self._out)

    def read(self, n=1):
        chunk, self._out = self._out[:n], self._out[n:]
        return chunk

    def reset_input_buffer(self):
        self._out = b""


class _SeqOnlyPipe(_FakePipe):
    """Rádio BEZ fronty: odpoví jen na dotaz, když zrovna žádný nečeká na
    odpověď (pipelining → timeout; sekvenční čtení funguje)."""
    def __init__(self, uv):
        super().__init__(uv, order="fifo")
        self._busy = False

    def write(self, data):
        import struct
        self._wbuf += bytes(data)
        while True:
            try:
                pl, end = self.uv.next_frame(self._wbuf, False)
            except self.uv.FrameError:
                break
            self._wbuf = self._wbuf[end:]
            if self._busy:
                continue              # další dotaz ve frontě ignoruje
            _t, _n, addr = struct.unpack_from("<HHI", pl)
            self._busy = True
            self._respond(addr)
        return len(data)

    def read(self, n=1):
        chunk = super().read(n)
        if not self._out:
            self._busy = False        # odpověď odebrána → může přijmout další
        return chunk


def test_ble_pipelined_read_correct():
    r, uv = _mk_radio()
    r.pipe = _FakePipe(uv)
    start, end = 0x0000, 0x0000 + 128 * 10
    raw = r._read_pipelined(start, end, None)
    assert len(raw) == end - start
    import struct
    for i, a in enumerate(range(start, end, 128)):
        assert raw[i * 128:i * 128 + 128] == struct.pack("<I", a) * 32


def test_ble_pipelined_addr_mismatch_raises():
    r, uv = _mk_radio()
    r.pipe = _FakePipe(uv, order="wrong_addr")
    with pytest.raises((uv.FrameError, Exception)):
        r._read_pipelined(0x0000, 0x0000 + 128 * 4, None)


def test_ble_read_falls_back_to_sequential():
    r, uv = _mk_radio()
    r._ble_pipeline = True                 # pro tento model jinak default vyp.
    r._ble_pipeline_timeout = 0.3          # ať test netrvá 3 s
    r.pipe = _SeqOnlyPipe(uv)
    data = r._read(0x0000, 128 * 6)        # projde přes _read (pipeline→fallback)
    assert r._ble_pipeline is False        # pipelining se sám vypnul
    import struct
    for i, a in enumerate(range(0x0000, 128 * 6, 128)):
        assert data[i * 128:i * 128 + 128] == struct.pack("<I", a) * 32


class _NoCmdPipe(_FakePipe):
    """Rádio/BlueZ odmítne „Write Command" (vyhodí); se „zápisem s odpovědí"
    funguje normálně."""
    def write(self, data):
        if getattr(self, "_force_no_resp", False):
            raise RuntimeError("write-without-response not supported")
        return super().write(data)


def test_ble_fast_read_write_command_ok():
    """Když rádio Write Command přijme, čte se v rychlém režimu a data sedí."""
    import struct
    r, uv = _mk_radio()
    r._ble_fast_read = True                                # default jinak vyp.
    r.pipe = _FakePipe(uv)
    data = r._read(0x0000, 128 * 5)
    assert getattr(r, "_ble_fast_read", True) is True      # zůstalo zapnuté
    assert getattr(r, "_ble_fast_ok", False) is True
    for i, a in enumerate(range(0, 128 * 5, 128)):
        assert data[i * 128:i * 128 + 128] == struct.pack("<I", a) * 32


def test_ble_fast_read_falls_back_on_reject():
    """Když rádio Write Command odmítne, přepne se na zápis s odpovědí a
    přesto vrátí správná data."""
    import struct
    r, uv = _mk_radio()
    r._ble_fast_read = True                                 # default jinak vyp.
    r.pipe = _NoCmdPipe(uv)
    data = r._read(0x0000, 128 * 5)
    assert r._ble_fast_read is False                        # přepnuto
    for i, a in enumerate(range(0, 128 * 5, 128)):
        assert data[i * 128:i * 128 + 128] == struct.pack("<I", a) * 32


# ------------------- výběr modelu / BLE jen pro BLE model -------------------
def test_ble_capable_flag():
    uv = comm._load_model_driver("uvk10pro")
    assert comm.ble_capable(uv) is True
    assert comm.ble_capable(None) is False
    other = next(i for i in directory.DRV_TO_RADIO if i != uv)
    assert comm.ble_capable(other) is False


def test_ble_row_visible_only_for_ble_model():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication
    from chirp.okui import qt_app
    QApplication.instance() or QApplication([])
    uv = comm._load_model_driver("uvk10pro")
    other = next(i for i in directory.DRV_TO_RADIO if i != uv)
    w = qt_app.KreeketWindow()
    w._show_settings()
    w._conn_set_model(None, "")                    # explicitně bez modelu
    assert w.ble_row_w.isHidden() is True          # bez modelu se BLE nenabízí
    w._conn_set_model(uv, "UV-K10 Pro")
    assert w.ble_row_w.isHidden() is False         # model s BLE → nabídne se
    w._conn_set_model(other, "jiné")
    assert w.ble_row_w.isHidden() is True          # model bez BLE → skryje se


def test_recent_models_remember_connection(monkeypatch):
    """Naposledy použité modely (max 3) si pamatují i kabel / Bluetooth;
    výběr modelu ze seznamu obnoví způsob připojení."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication, QPushButton
    from chirp.okui import qt_app
    cfg = {}
    monkeypatch.setattr(qt_app, "get_cfg", lambda n, d="": cfg.get(n, d))
    monkeypatch.setattr(qt_app, "set_cfg", lambda n, v: cfg.__setitem__(n, str(v)))
    QApplication.instance() or QApplication([])
    uv = comm._load_model_driver("uvk10pro")
    others = [i for i in directory.DRV_TO_RADIO if i != uv][:3]
    w = qt_app.KreeketWindow()
    w._show_settings()
    w._ble_address = "AA:BB:CC:DD:EE:FF"
    w._conn_is_ble = True
    w._conn_pick_ident(uv, "UV-K10 Pro")          # přes Bluetooth
    w._conn_pick_ident(others[0], "A")              # BLE neumí → kabel
    assert w._conn_is_ble is False
    rec = w._recent_models()
    assert [r["ident"] for r in rec] == [others[0], uv]
    assert rec[1]["via"] == "ble" and rec[1]["ble"] == "AA:BB:CC:DD:EE:FF"
    w._conn_pick_ident(uv, "UV-K10 Pro")            # zpět → zase Bluetooth
    assert w._conn_is_ble is True and w._ble_address == "AA:BB:CC:DD:EE:FF"
    for i in others:
        w._conn_pick_ident(i, i)
    assert len(w._recent_models()) == 3 and uv not in [r["ident"] for r in w._recent_models()]
    btns = w.recent_w.findChildren(QPushButton)
    assert len(btns) == 3 and all(b.text().endswith("USB")
                                  and not b.icon().isNull() for b in btns)


# ------------------- nový obraz pro vybraný model -------------------
def test_new_radio_for_model():
    uv = comm._load_model_driver("uvk10pro")
    radio = backend.new_radio(uv)
    chans, feats = backend.read_channels(radio)
    assert len(chans) == 999                       # počet pamětí modelu
    assert all(c.empty for c in chans)             # prázdný obraz
    assert len(radio.get_settings()) > 0           # nastavení modelu dostupná


@pytest.mark.parametrize("ident", ["Alinco_DJ175", "Yaesu_FT-60",
                                   "TYT_TH-9800", "Yaesu_VX-6"])
def test_new_radio_rows_readable(ident):
    """Prázdný obraz z 0xFF dřív u těchto modelů nešel přečíst (v Pamětech
    nebyl jediný řádek). Teď musí mít všechny řádky prázdné a jít naplnit."""
    radio = backend.new_radio(ident)
    chans, rf = backend.read_channels(radio)
    lo, hi = rf.memory_bounds
    assert len(chans) == hi - lo + 1
    assert all(c.empty for c in chans)
    assert backend.model_blankable(ident)


def test_new_list_alinco_window():
    """Desktop: nový obraz pro Alinco DJ-175 ukáže všechny řádky."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication
    from chirp.okui import qt_app
    QApplication.instance() or QApplication([])
    w = qt_app.KreeketWindow()
    w.conn_ident, w.conn_label = "Alinco_DJ175", "DJ175"
    w._new_list()
    assert len(w.channels) == 100
    assert type(w.radio).__name__ == "DJ175Radio"


def test_new_list_uses_selected_model():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication
    from chirp.okui import qt_app
    QApplication.instance() or QApplication([])
    uv = comm._load_model_driver("uvk10pro")
    w = qt_app.KreeketWindow()
    w.conn_ident, w.conn_label = uv, "UV-K10 Pro"
    w._new_list()
    assert len(w.channels) == 999                  # dle modelu
    assert type(w.radio).__name__ == "UVK10Pro"
    assert w.loaded_path.endswith(".img")
    w.conn_ident = None                            # bez modelu → generic CSV
    w._new_list()
    assert w.loaded_path.endswith(".csv")


# ------------------- „lze bez rádia" (prázdný obraz) -------------------
def test_model_blankable():
    # pevná velikost → prázdný obraz jde udělat
    assert backend.model_blankable("Baofeng_UV-5R") is True
    assert backend.model_blankable(comm._load_model_driver("uvk10pro")) is True
    # proměnná velikost obrazu → nejde (nutno číst z rádia)
    assert backend.model_blankable("Quansheng_UV-K5") is False
    # _memsize>0, ale paměti prázdného obrazu nejdou přečíst ani z 0xFF, ani
    # z 0x00 → poctivě False (ne jen podle velikosti)
    assert backend.model_blankable("Kenwood_TK-8160K") is False
    # z 0xFF padá, z 0x00 jde (čitelné prázdné paměti, zápis kanálu)
    assert backend.model_blankable("Alinco_DJ-G7T") is True
    assert backend.model_blankable(None) is False


def test_connect_cable_verified(monkeypatch):
    uv = comm._load_model_driver("uvk10pro")
    cls = directory.get_radio(uv)
    monkeypatch.setattr(comm, "_open_pipe",
                        lambda *a, **k: type("P", (), {"close": lambda s: None})())
    monkeypatch.setattr(cls, "_link", lambda self: {"version": "9.9"},
                        raising=False)
    verified, label = comm.connect_cable(uv, "/dev/null")
    assert verified is True
    assert "9.9" in label


def test_connect_cable_port_only(monkeypatch):
    # model s pevnou velikostí, ale bez lehkého testu komunikace → verified False
    monkeypatch.setattr(comm, "_open_pipe",
                        lambda *a, **k: type("P", (), {"close": lambda s: None})())
    verified, label = comm.connect_cable("Baofeng_UV-5R", "/dev/null")
    assert verified is False
    assert "UV-5R" in label


def test_models_list_marks_blankable():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication
    from chirp.okui import qt_app
    QApplication.instance() or QApplication([])
    w = qt_app.KreeketWindow()
    models = backend.list_radio_models()
    m_yes = next(m for m in models if m.ident == "Baofeng_UV-5R")
    m_no = next(m for m in models if m.ident == "Quansheng_UV-K5")
    w._blankable_idents = {"Baofeng_UV-5R"}
    lst = w._models_list([m_yes, m_no])
    assert "✓" in lst.item(0).text()
    assert "✓" not in lst.item(1).text()


def test_settings_auto_blank_for_fixed_model():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication
    from chirp.okui import qt_app
    QApplication.instance() or QApplication([])
    uv = comm._load_model_driver("uvk10pro")
    w = qt_app.KreeketWindow()
    w.radio = None                                 # nic načteno
    w.conn_ident, w.conn_label = uv, "UV-K10 Pro"  # přímo, bez zápisu configu
    assert w._radio_loaded() is False
    assert w._ensure_model_image() is True         # pevná velikost → vytvoří se
    assert w._radio_loaded() is True
    assert len(w.channels) == 999
    assert w._auto_blank_model is True
    # proměnná velikost → nevytvoří nic
    w2 = qt_app.KreeketWindow()
    w2.radio = None
    w2.conn_ident, w2.conn_label = "Quansheng_UV-K5", "UV-K5"
    assert w2._ensure_model_image() is False
    assert w2._radio_loaded() is False


# ------------------- bloky kanálů (kreeket-block) -------------------
def _mini(**over):
    """Minimální platný blok (dict) s možností přepsat pole."""
    b = {"format": "kreeket-block", "version": 1, "name": "Test",
         "countries": ["all"], "author": {"name": "OK1SIM",
                                          "contact": "https://example.org"},
         "created": "2026-01-01", "updated": "2026-01-02",
         "channels": [{"name": "A", "rx": 145.5}]}
    b.update(over)
    return b


def test_blockformat_tables_match_chirp():
    from chirp import chirp_common
    assert blockformat.CTCSS_TONES == tuple(chirp_common.TONES)
    assert blockformat.DCS_CODES == tuple(chirp_common.DTCS_CODES)
    assert set(blockformat.MODES) <= set(chirp_common.MODES)


def test_block_fixtures_valid_strict():
    for name in os.listdir(BLOCKS):
        assert blockformat.validate_file(os.path.join(BLOCKS, name)) == [], \
            name


@pytest.mark.parametrize("over, needle", [
    ({"author": None}, "author"),
    ({"author": {"name": "X"}}, "author.contact"),
    ({"created": "2026/01/01"}, "created"),
    ({"updated": "2025-01-01"}, "earlier than created"),
    ({"countries": ["Czechia"]}, "countries"),
    ({"countries": ["all", "CZ"]}, "cannot be combined"),
    ({"channels": []}, "non-empty"),
    ({"channels": [{"name": "A", "rx": 145.5, "tone_tx": 88.0}]},
     "CTCSS"),
    ({"channels": [{"name": "A", "rx": 145.5, "tone_rx": "D999N"}]}, "DCS"),
    ({"channels": [{"name": "A", "rx": 145.5, "tx": 145.6,
                    "rx_only": True}]}, "rx_only"),
    ({"channels": [{"name": "A", "rx": 145.5, "lat": 50}]}, "together"),
    ({"channels": [{"name": "A", "rx": 145.5, "mode": "XYZ"}]}, "mode"),
    ({"channels": [{"name": "A", "rx": 145.5, "power": "lots"}]}, "power"),
    ({"dynamic": {"provider": "repeaterbook", "params": {}}}, "country"),
])
def test_block_errors(over, needle):
    with pytest.raises(blockformat.BlockError) as ei:
        blockformat.parse_block(_mini(**over))
    assert any(needle in e for e in ei.value.errors), ei.value.errors


def test_block_version_too_new():
    with pytest.raises(blockformat.BlockError) as ei:
        blockformat.parse_block(_mini(version=99))
    assert "update KREEKET" in str(ei.value)


def test_block_strict_vs_lenient():
    data = _mini(colour="red", category="spaceships")
    b = blockformat.parse_block(data, strict=False)      # aplikace snese
    assert b.category == "other" and b.warnings
    with pytest.raises(blockformat.BlockError):
        blockformat.parse_block(data, strict=True)        # CI ne
    dyn = _mini(dynamic={"provider": "future-service", "params": {}})
    del dyn["channels"]
    b = blockformat.parse_block(dyn, strict=False)
    assert b.is_dynamic and not b.provider_supported


def test_block_countries_regions_and_search():
    pmr = _fixture_block("pmr446.json")
    assert pmr.countries == ["CEPT"]
    assert pmr.applies_to("CZ") and pmr.applies_to("") and \
        not pmr.applies_to("US")
    b = blockformat.parse_block(_mini(countries="cz, sk"))
    assert b.countries == ["CZ", "SK"]
    air = _fixture_block("airport-lkpr-praha.json")
    assert air.matches("ruzyne") and air.matches("Ruzyně TWR")
    assert air.matches("134.56") and not air.matches("pmr")
    assert pmr.matches("446") and pmr.matches("pmr 16")
    assert air.positioned_count == len(air.channels)
    assert air.name_for("cs").startswith("Letiště")
    assert air.name_for("de") == air.name               # fallback


def test_block_locator():
    lat, lon = blockformat.locator_to_latlon("JO70fc")
    assert 50.08 < lat < 50.13 and 14.41 < lon < 14.5
    b = blockformat.parse_block(_mini(channels=[
        {"name": "R", "rx": 145.6, "tx": 145.0, "locator": "jo70FC"}]))
    assert b.channels[0].locator == "JO70fc"
    assert b.channels[0].has_position


def test_block_to_channels_tones_duplex():
    b = blockformat.parse_block(_mini(channels=[
        {"name": "T", "rx": 145.6, "tx": 145.0, "tone_tx": 88.5},
        {"name": "S", "rx": 438.7, "tx": 431.1, "tone_tx": 77, "tone_rx": 77},
        {"name": "D", "rx": 433.5, "tone_tx": "D023N", "tone_rx": "D023N"},
        {"name": "X", "rx": 145.5, "tone_tx": 88.5, "tone_rx": "D754I"},
        {"name": "B", "rx": 145.8, "tx": 435.1},
        {"name": "R", "rx": 156.8, "rx_only": True},
        {"name": "N", "rx": 446.00625, "mode": "FM", "bandwidth": 12.5,
         "power": "500 mW", "lat": 50, "lon": 14, "location": "X"},
    ]))
    c = blocks.to_channels(b)
    assert (c[0].duplex, c[0].offset, c[0].tmode, c[0].rtone) == \
        ("-", 600000, "Tone", 88.5)
    assert (c[1].duplex, c[1].offset, c[1].tmode, c[1].ctone) == \
        ("-", 7600000, "TSQL", 77.0)
    assert (c[2].tmode, c[2].dtcs, c[2].rx_dtcs) == ("DTCS", 23, 23)
    assert (c[3].tmode, c[3].cross_mode, c[3].rx_dtcs,
            c[3].dtcs_polarity) == ("Cross", "Tone->DTCS", 754, "NR")
    assert (c[4].duplex, c[4].offset) == ("split", 435100000)
    assert c[5].duplex == "off"
    assert (c[6].mode, c[6].power, c[6].lat, c[6].location) == \
        ("NFM", "0.5W", 50.0, "X")


def test_pick_power_and_mode():
    from chirp import chirp_common

    class RF:
        valid_power_levels = [chirp_common.PowerLevel("Low", watts=1),
                              chirp_common.PowerLevel("Mid", watts=4),
                              chirp_common.PowerLevel("High", watts=8)]
    pp = backend.pick_power
    assert str(pp(RF, "low")) == "Low" and str(pp(RF, "max")) == "High"
    assert str(pp(RF, "mid")) == "Mid" and str(pp(RF, "high")) == "High"
    assert str(pp(RF, "0.5W")) == "Low" and str(pp(RF, "5W")) == "Mid"
    assert str(pp(RF, "HIGH")) == "High" and pp(RF, "") is None
    assert backend.pick_mode({"FM", "AM"}, "NFM") == "FM"
    assert backend.pick_mode({"NFM", "NAM"}, "AM") == "NAM"
    assert backend.pick_mode({"FM"}, "USB") == "FM"


def _zip_of(files):
    import io
    import zipfile
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, text in files.items():
            zf.writestr("kreeket-blocks-main/" + name, text)
    return buf.getvalue()


def test_blocks_zip_update_and_cache(tmp_path):
    import json
    good = open(os.path.join(BLOCKS, "pmr446.json"), encoding="utf-8").read()
    files = {"blocks/international/pmr446.json": good,
             "blocks/_template.json": good,                 # šablona – ne
             "README.md": "x", "tools/kreeket_block.py": "x",
             "blocks/bad.json": json.dumps({"format": "kreeket-block"})}
    got = blocks.files_from_zip(_zip_of(files))
    assert set(got) == {"blocks/international/pmr446.json", "blocks/bad.json"}

    zpath = tmp_path / "repo.zip"
    zpath.write_bytes(_zip_of(files))
    cache = str(tmp_path / "cache.json")
    assert blocks.load_cached(cache).empty               # čerstvá instalace
    lib = blocks.update(url=zpath.as_uri(), cache_path=cache)
    assert [b.id for b in lib.blocks] == ["pmr446"]
    assert lib.errors and lib.errors[0][0] == "blocks/bad.json"
    again = blocks.load_cached(cache)
    assert [b.id for b in again.blocks] == ["pmr446"] and again.fetched_at
    assert again.search("pmr") and not again.search("", country="US")
    assert "CZ" in again.countries()


def test_blocks_update_failure_keeps_cache(tmp_path):
    cache = str(tmp_path / "cache.json")
    blocks.save_cache({"blocks/a.json": open(
        os.path.join(BLOCKS, "pmr446.json"), encoding="utf-8").read()},
        "x", cache)
    with pytest.raises(Exception):
        blocks.update(url=(tmp_path / "missing.zip").as_uri(),
                      cache_path=cache)
    assert len(blocks.load_cached(cache).blocks) == 1


def test_dynamic_block_errors_without_network():
    b = _fixture_block("repeaters-cz-online.json")
    assert b.is_dynamic and b.provider_supported
    data = _mini(dynamic={"provider": "repeaterbook",
                          "params": {"country": "Czech Republic"}})
    del data["channels"]
    rb = blockformat.parse_block(data, strict=True)
    with pytest.raises(blocks.ProviderError) as ei:
        blocks.fetch_dynamic(rb, {"rb_token": ""})
    assert ei.value.code == "need_rb_token"


def test_blocks_write_to_image():
    img = _first_image()
    if img is None:
        pytest.skip("chybí testovací obraz")
    radio = backend.open_image(img)
    chans, _ = backend.read_channels(radio)
    empty = [c.number for c in chans if c.empty]
    if len(empty) < 3:
        pytest.skip("málo volných slotů")
    items = blocks.to_channels(_fixture_block("pmr446.json"))[:3]
    written, warns = backend.place_channels_at(radio, items, empty[0])
    assert written >= 1, warns


def test_blocks_dialog(tmp_path, monkeypatch):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication
    from chirp.okui import qt_app
    QApplication.instance() or QApplication([])
    monkeypatch.setattr(blocks, "_cache_path",
                        lambda: str(tmp_path / "c.json"))
    w = qt_app.KreeketWindow()
    w._blk_no_exec = True
    w._blk_lib = None
    dlg = w._blocks_dialog()                      # čerstvá instalace
    wd = w._blk_widgets
    assert wd["list"].count() == 0
    dlg.close()
    lib = blocks.Library(blocks=[_fixture_block(n) for n in (
        "pmr446.json", "airport-lkpr-praha.json", "repeaters-cz-online.json")])
    w._blk_lib = lib
    w.scratch.clear()
    dlg = w._blocks_dialog()
    wd = w._blk_widgets
    wd["country"].setCurrentIndex(0)
    assert wd["list"].count() == 3
    wd["search"].setText("ruzyne")
    assert wd["list"].count() == 1
    assert wd["table"].model().rowCount() == 8
    wd["add"]()                                   # přidá do dočasného seznamu
    assert len(w.scratch) == 8 and w.scratch[0].lat is not None


def test_scratch_fulltext_filter(tmp_path):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication
    from chirp.okui import qt_app
    QApplication.instance() or QApplication([])
    w = qt_app.KreeketWindow()
    w.scratch[:] = blocks.to_channels(_fixture_block("airport-lkpr-praha.json"),
                                      "en")
    w.scratch.append(backend.Channel(number=0, name="Rpt", freq=145_600_000,
                                     duplex="-", offset=600_000,
                                     comment="Převaděč Žižkov"))
    w._renumber_scratch()
    w._select_nav(qt_app.NAV_TEMP)
    m, f = w.scratch_model, w.scratch_filter
    total = len(w.scratch)
    f.setText("to")                      # < 3 znaky → nefiltruje
    assert len(m.visible) == total
    f.setText("tow")                     # od 3 znaků filtruje hned
    assert 0 < len(m.visible) < total
    assert all("tow" in m._haystack(c) for c in m.visible)
    assert str(len(m.visible)) in w.scratch_count.text()
    f.setText("134,56")                  # desetinná čárka = tečka
    assert [c.freq for c in m.visible] == [134_560_000]
    f.setText("zizkov")                  # poznámka, bez diakritiky
    assert [c.name for c in m.visible] == ["Rpt"]
    f.setText("145.000")                 # TX kmitočet (145.6 − 0.6)
    assert [c.name for c in m.visible] == ["Rpt"]
    w._select_nav(qt_app.NAV_KANALY)     # filtr přežije přepnutí sekce
    w._select_nav(qt_app.NAV_TEMP)
    assert w.scratch_filter.text() == "145.000"
    assert len(w.scratch_model.visible) == 1
    w.scratch_filter.clear()
    assert len(w.scratch_model.visible) == total
    assert str(total) in w.scratch_count.text()


def test_wheel_does_not_change_combos():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from PySide6.QtCore import QPoint, QPointF, Qt, QEvent
    from PySide6.QtGui import QWheelEvent
    from PySide6.QtWidgets import (QApplication, QComboBox, QSpinBox,
                                   QScrollArea, QWidget, QVBoxLayout)
    from chirp.okui import qt_app
    app = QApplication.instance() or QApplication([])
    qt_app.install_wheel_guard(app)
    qt_app.install_wheel_guard(app)               # idempotentní
    area = QScrollArea()
    inner = QWidget()
    lay = QVBoxLayout(inner)
    combo, spin = QComboBox(), QSpinBox()
    combo.addItems(["a", "b", "c"])
    spin.setRange(0, 10)
    lay.addWidget(combo)
    lay.addWidget(spin)
    inner.setMinimumHeight(3000)
    area.setWidget(inner)
    area.resize(300, 200)
    area.show()
    app.processEvents()

    def wheel(w, dy=-120):
        ev = QWheelEvent(QPointF(5, 5), QPointF(w.mapToGlobal(QPoint(5, 5))),
                         QPoint(0, 0), QPoint(0, dy), Qt.NoButton,
                         Qt.NoModifier, Qt.NoScrollPhase, False)
        QApplication.sendEvent(w, ev)

    before = area.verticalScrollBar().value()
    wheel(combo)
    wheel(spin)
    assert combo.currentIndex() == 0 and spin.value() == 0
    assert area.verticalScrollBar().value() > before   # stránka roluje dál
    assert QEvent.Wheel                                 # (import použit)
    area.close()


def test_framed_dialogs_use_app_titlebar(tmp_path, monkeypatch):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication
    from chirp.okui import qt_app
    QApplication.instance() or QApplication([])
    monkeypatch.setattr(blocks, "_cache_path",
                        lambda: str(tmp_path / "c.json"))
    w = qt_app.KreeketWindow()
    w._blk_no_exec = True
    dlg = w._blocks_dialog()
    assert isinstance(dlg, qt_app.FramedDialog)
    assert dlg.windowFlags() & Qt.FramelessWindowHint
    assert dlg._title_lbl.text() == i18n.t("blk.title")
    dlg.close()
    ed = qt_app.ChannelEditDialog(w, w, backend.Channel(number=3,
                                                         freq=145_500_000))
    assert ed.windowFlags() & Qt.FramelessWindowHint
    assert "3" in ed._title_lbl.text()


def test_uncaught_exception_goes_to_log(monkeypatch):
    import sys
    from chirp.okui import applog
    monkeypatch.setattr(sys, "excepthook", lambda *a: None)
    applog._install_excepthooks()
    try:
        raise ValueError("kreeket-test-boom")
    except ValueError:
        sys.excepthook(*sys.exc_info())
    applog.install()
    import logging
    logging.getLogger("kreeket.crash").error("x")      # buffer běží
    try:
        raise RuntimeError("kreeket-test-boom2")
    except RuntimeError:
        sys.excepthook(*sys.exc_info())
    text = "\n".join(applog._buffer)
    assert "kreeket-test-boom2" in text and "Nezachycená výjimka" in text


@pytest.mark.parametrize("lang", ["cs", "de", "uk", "fr"])
def test_sidebar_fits_labels_no_hscroll(lang):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication
    from chirp.okui import qt_app
    QApplication.instance() or QApplication([])
    w = qt_app.KreeketWindow()
    i18n._current["lang"] = lang
    try:
        w._rebuild()
        w.scratch[:] = [backend.Channel(number=i) for i in range(1, 1177)]
        w._update_nav_counts()
        w.resize(1200, 700)
        w.show()
        QApplication.processEvents()
        nav = w.nav
        assert nav.horizontalScrollBar().maximum() == 0
        need = nav.sizeHintForColumn(0)
        assert nav.viewport().width() >= need - 2, (lang, need,
                                                    nav.viewport().width())
    finally:
        i18n._current["lang"] = "en"
        w.close()


def test_migrate_legacy_names(tmp_path):
    """Složka ~/ChirpOK a nastavení chirpok_* se při startu přejmenují."""
    from chirp.okui import paths
    home = tmp_path / "home"
    cfg = tmp_path / "cfg"
    (home / "ChirpOK").mkdir(parents=True)
    (home / "ChirpOK" / "radio.img").write_bytes(b"x")
    (home / "KREEKET").mkdir()                       # prázdná nová nevadí
    cfg.mkdir()
    (cfg / "chirpok_lang").write_text("cs")
    (cfg / "chirpok_theme").write_text("nord")
    (cfg / "kreeket_theme").write_text("dark")      # novější vyhrává
    (cfg / "chirpok.lock").write_text("")
    (cfg / "kreeket_blocks_cache.json").write_text("{}")
    moved = paths.migrate_legacy(home=str(home), cfg=str(cfg))
    assert (home / "KREEKET" / "radio.img").read_bytes() == b"x"
    assert not (home / "ChirpOK").exists()
    assert (cfg / "kreeket_lang").read_text() == "cs"
    assert (cfg / "kreeket_theme").read_text() == "dark"
    assert (cfg / "chirpok_theme").exists()          # nic se nepřepsalo
    assert not (cfg / "chirpok.lock").exists()
    assert len(moved) == 2
    # podruhé už nic
    assert paths.migrate_legacy(home=str(home), cfg=str(cfg)) == []


def test_rgb_backlight_colour():
    """Jas R/G/B (UV-K10 Pro F4WAT) = jedna barva; paleta zapíše složky."""
    from chirp.okui import rgbcolor
    radio = backend.new_radio("Quansheng_UV-K10_Pro_F4WAT")
    groups = list(radio.get_settings())
    trips = [t for g in groups for t in rgbcolor.find_rgb(list(g))]
    assert len(trips) == 1
    assert [x.get_name() for x in trips[0]] == [
        "red_brightness", "green_brightness", "blue_brightness"]
    assert rgbcolor.to_hex([100, 50, 0], 0, 100) == "#ff8000"
    assert rgbcolor.from_hex("#ff8000", 0, 100) == (100, 50, 0)
    for _n, h in rgbcolor.PALETTE:       # stupnice 0–255 tam a zpět beze ztráty
        assert rgbcolor.to_hex(rgbcolor.from_hex(h, 0, 255), 0, 255) == h
    # desktop: editor s paletou, klik na vzorek nastaví všechny tři složky
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication, QPushButton
    from chirp.okui import qt_app
    QApplication.instance() or QApplication([])
    w = qt_app.KreeketWindow()
    ed = w._rgb_editor(trips[0])
    sw = [b for b in ed.findChildren(QPushButton) if b.toolTip()]
    assert len(sw) == len(rgbcolor.PALETTE)
    blue = [b for b in sw if b.toolTip() in ("Blue", "Modrá")][0]
    blue.click()
    vals = [rgbcolor._int_value(x).get_value() for x in trips[0]]
    assert vals == [0, 0, 100]


def test_cable_upload_after_ble_read_uses_obfuscation(monkeypatch):
    """Obraz načtený přes BLE (plaintext rámce) se kabelem zapisuje zase
    s obfuskací – jinak by rádio rámcům nerozumělo."""
    from chirp.okui import comm

    class FakePipe:
        def close(self):
            pass

    class Radio:
        _obfuscate = True
        pipe = None

        def sync_out(self):
            self.seen = self._obfuscate

    r = Radio()
    r._obfuscate = False                    # jako po comm.read_memories_ble
    monkeypatch.setattr(comm, "_open_pipe", lambda *a, **k: FakePipe())
    comm.upload_radio(r, "/dev/null")
    assert r.seen is True


def test_duplex_labels_clear_in_all_languages():
    """Volba duplexu „bez posunu“ nesmí vypadat jako „-“ (záporný posun)."""
    from chirp.okui import i18n
    from chirp.okui.qt_app import COMBO_COLS, COL_DUP, dup_label
    old = i18n._current["lang"]
    try:
        for lang in i18n.LANGS:
            i18n._current["lang"] = lang
            labels = [dup_label(v) for v in COMBO_COLS[COL_DUP] + ["split", "tx"]]
            assert len(set(labels)) == len(labels), lang
            for lab in labels:
                assert lab not in ("", "-", "—", "+") and not lab.startswith("dup."), (lang, lab)
    finally:
        i18n._current["lang"] = old


def test_tx_to_duplex_standard_chirp():
    """Přímo zadaná TX frekvence → standardní CHIRP duplex/offset."""
    f = backend.tx_to_duplex
    assert f(145_000_000, 144_400_000) == ("-", 600_000)
    assert f(438_850_000, 431_250_000) == ("-", 7_600_000)
    assert f(145_000_000, 145_600_000, ["", "+", "-"]) == ("+", 600_000)
    assert f(145_000_000, 145_000_000) == ("", 0)
    # cross-band: split, když ho rádio umí; jinak velký posun (ověří ovladač)
    assert f(145_000_000, 435_000_000, ["", "+", "-", "split"]) == ("split", 435_000_000)
    assert f(145_000_000, 435_000_000, ["", "+", "-"]) == ("+", 290_000_000)
    # rádio bez +/−, jen se splitem
    assert f(145_000_000, 144_400_000, ["", "split"]) == ("split", 144_400_000)


def test_channel_dialog_tx_frequency_entry(monkeypatch):
    """Editační dialog: volba „TX frekvence“ přepočítá hodnotu a uloží posun."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from types import SimpleNamespace
    from PySide6.QtWidgets import QApplication
    from chirp.okui import qt_app
    QApplication.instance() or QApplication([])
    cfg = {}
    monkeypatch.setattr(qt_app, "get_cfg", lambda n, d="": cfg.get(n, d))
    monkeypatch.setattr(qt_app, "set_cfg", lambda n, v: cfg.__setitem__(n, v))
    app = SimpleNamespace(features=SimpleNamespace(
        valid_duplexes=["", "+", "-", "split", "off"], valid_modes=["FM"]))
    ch = backend.Channel(number=1, name="R", freq=145_600_000, duplex="-",
                         offset=600_000, mode="FM")
    dlg = qt_app.ChannelEditDialog(None, app, ch)
    assert dlg._cur_dup() == "-" and dlg.l_hint.text() == "TX = 145.000 MHz"
    dlg.e_dup.setCurrentIndex(dlg._dup_opts.index("tx"))
    assert float(dlg.e_off.text()) == 145.0          # přepočteno na TX
    dlg.e_off.setText("144.400")
    new = dlg.result_channel(ch)
    assert (new.duplex, new.offset) == ("-", 1_200_000)
    assert cfg[qt_app.CFG_TX_ENTRY] == "tx"
    # příště se kanál s posunem otevře rovnou jako TX frekvence
    dlg2 = qt_app.ChannelEditDialog(None, app, ch)
    assert dlg2._cur_dup() == "tx" and float(dlg2.e_off.text()) == 145.0
    # split kanál se zobrazí jako TX frekvence (dřív spadl na simplex)
    sp = backend.Channel(number=2, name="X", freq=145_000_000, duplex="split",
                         offset=435_000_000, mode="FM")
    dlg3 = qt_app.ChannelEditDialog(None, app, sp)
    assert dlg3._cur_dup() == "tx"
    assert (dlg3.result_channel(sp).duplex, dlg3.result_channel(sp).offset) == ("split", 435_000_000)


def test_uv5r_mini_ble_support(monkeypatch):
    """UV-5R Mini (a UV-5G Mini) se nabízí přes BLE a ovladač pozná naši BLE
    linku → při zápisu použije menší bloky (oprava CHIRPu #12251)."""
    from chirp import directory, platform as cp
    from chirp.drivers import baofeng_uv17Pro as bf
    from chirp.okui import comm
    comm.ensure_ble_support()
    assert comm.ble_capable(directory.radio_class_id(bf.UV5RMini))
    assert comm.ble_capable(directory.radio_class_id(bf.UV5GMini))
    assert not comm.ble_capable(directory.radio_class_id(bf.UV17Pro))

    class BlePipe:
        kreeket_ble = True

    class Plain:                       # roura bez .port (web/Android kabel)
        pass

    plat = cp.get_platform()
    assert plat.is_ble_serial(BlePipe()) is True
    assert plat.is_ble_serial(Plain()) is False
    monkeypatch.setattr(bf.UV17Pro, "sync_out", lambda self: None)
    r = bf.UV5RMini.__new__(bf.UV5RMini)
    r.pipe = BlePipe()
    r.sync_out()
    assert r._is_on_ble is True


_BLE_GREETING_SCRIPT = r'''
import json, sys
sys.path.insert(0, "web/app")
import kreeket_web as kw

class Link:
    """Falešná BLE linka: modul rádia po připojení pošle vlastní hlášku
    (dorazí až při prvním čtení), pak rádio na ident odpoví 0x06."""
    def __init__(self):
        self.buf = b""; self.greet = b"CONNECTED\r\n"; self.writes = []
    def open(self, baud, rts): pass
    def setSignals(self, rts, dtr): pass
    def read(self, n, ms):
        if self.greet:
            self.buf += self.greet; self.greet = b""
        out, self.buf = self.buf[:n], self.buf[n:]
        return out
    def write(self, data):
        self.writes.append(bytes(data))
        if bytes(data).startswith(b"PROGRAM"):
            self.buf += b"\x06"
    def available(self): return len(self.buf)
    def resetInput(self): self.buf = b""
    def close(self): pass
    def pairCount(self): return 1
    def usePair(self, i): pass
    def pairName(self, i): return "0000ffe0 (0000ffe1/0000ffe1)"

link = Link()
res = json.loads(kw.read_radio("Baofeng_UV-5R_Mini", link, lambda *a: None, True))
print(json.dumps({"res": res, "writes": [w.hex() for w in link.writes]}))
'''


def test_ble_generic_driver_drains_greeting_and_reports_trace():
    """BLE u ovladače bez vlastního handshake (UV-5R Mini): úvodní hláška BLE
    modulu se zahodí (ident pak projde) a chyba obsahuje linku + rámce."""
    import json
    import subprocess
    import sys
    out = subprocess.run([sys.executable, "-c", _BLE_GREETING_SCRIPT],
                         capture_output=True, text=True, timeout=120,
                         cwd=os.path.dirname(os.path.dirname(os.path.dirname(
                             os.path.abspath(__file__)))))
    assert out.returncode == 0, out.stderr[-2000:]
    data = json.loads(out.stdout.strip().splitlines()[-1])
    err = data["res"]["error"]
    # ident prošel (po něm šly další příkazy ovladače), hláška byla zahozena
    assert any(w.startswith("46") for w in data["writes"]), data
    assert "Unexpected response" not in err, err
    assert "0000ffe0" in err and "← (samo) 43 4f 4e" in err and "← 06" in err, err


def test_ble_pairs_prefer_dual_characteristic():
    """Služba s charakteristikou zápis+notify (Baofeng ffe1) ji zkusí jako
    obousměrnou linku dřív než „první zápis + první notify“ (ff31 → „!“);
    UV-K10 Pro (ff12: fff2/fff3) zůstává beze změny."""
    from types import SimpleNamespace as NS
    from chirp.okui import ble
    u = "0000%s-0000-1000-8000-00805f9b34fb".__mod__
    ffe0 = NS(uuid=u("ffe0"), characteristics=[
        NS(uuid=u("ff31"), properties=["write-without-response"]),
        NS(uuid=u("ffe1"), properties=["read", "write-without-response", "notify"])])
    ff12 = NS(uuid=u("ff12"), characteristics=[
        NS(uuid=u("fff2"), properties=["write"]),
        NS(uuid=u("fff3"), properties=["write", "notify"])])
    pairs = ble._pairs_from_services([ffe0])
    assert pairs[0] == (u("ffe1"), u("ffe1"), u("ffe0"))
    assert pairs[1] == (u("ff31"), u("ffe1"), u("ffe0"))
    assert ble._pairs_from_services([ff12]) == [(u("fff2"), u("fff3"), u("ff12"))]


def test_ble_nus_pairing_and_small_writes():
    """Nordic UART (firmware Open-UV5R-Mini): MTU 23 → zápisy po 20 B;
    odmítnuté notifikace (nespárováno) → spárovat a zkusit znovu, jinak
    srozumitelná chyba o párování."""
    import asyncio
    import threading
    from types import SimpleNamespace as NS
    from chirp.okui import ble, i18n
    i18n._current["lang"] = "cs"
    rx = "6e400002-b5a3-f393-e0a9-e50e24dcca9e"
    tx = "6e400003-b5a3-f393-e0a9-e50e24dcca9e"

    class Client:
        mtu_size = 23

        def __init__(self, pair_ok):
            self.pair_ok, self.paired, self.writes = pair_ok, False, []
            ch = NS(uuid=rx, properties=["write", "write-without-response"],
                    service_uuid=ble.NUS_SERVICE)
            self.services = NS(get_characteristic=lambda u: ch)

        async def start_notify(self, uuid, cb):
            if not self.paired:
                raise RuntimeError("Insufficient Authentication")

        async def pair(self):
            if not self.pair_ok:
                raise RuntimeError("pairing not supported")
            self.paired = True

        async def write_gatt_char(self, uuid, data, response):
            self.writes.append((len(data), response))

    def pipe(client):
        p = object.__new__(ble.BlePipe)
        p._client, p._lock, p._buf, p._force_no_resp = client, threading.Lock(), bytearray(), False
        p._address = "AA:BB"
        return p

    c = Client(pair_ok=True)
    p = pipe(c)
    asyncio.run(p._astart(rx, tx))
    assert c.paired and p._nus and p._write_no_resp
    asyncio.run(p._awrite(b"W" + bytes(0x83)))          # rámec zápisu 0x80 B
    assert [n for n, _ in c.writes] == [20] * 6 + [12]
    assert not any(r for _, r in c.writes)

    p = pipe(Client(pair_ok=False))
    with pytest.raises(ble.BlePairingError, match="spárování"):
        asyncio.run(p._astart(rx, tx))


def test_uv5r_mini_open_fw_driver(monkeypatch):
    """Baofeng UV-5R Mini (Open-UV5R-Mini): vlastní model v seznamu vedle
    původního, přes BLE zapisuje po 64 B (firmware delší bloky s výplní
    odmítne); původní ovladač dál po 128 B. Původnímu ovladači se při NAKu
    na bloku nastavení poradí správný model."""
    from chirp import directory, errors, memmap
    from chirp.drivers import baofeng_uv17Pro as bf
    from chirp.drivers import baofeng_common as bfc
    from chirp.okui import backend, comm, i18n

    ident = comm._load_model_driver("uv5rmini_open")
    assert ident == "Baofeng_UV-5R_Mini_Open-UV5R-Mini"
    labels = {m.ident: m.label for m in backend.list_radio_models()}
    assert labels[ident] == "Baofeng UV-5R Mini (Open-UV5R-Mini)"
    assert labels["Baofeng_UV-5R_Mini"] == "Baofeng UV-5R Mini"
    assert comm.ble_capable(ident)
    cls = directory.get_radio(ident)
    assert issubclass(cls, bf.UV5RMini) and cls.MODEL == "UV-5R Mini"
    assert cls.match_model(b"\xff" * bf.UV5RMini.MEM_TOTAL + b"UV-5R Mini", "x.img") is False

    class BlePipe:
        kreeket_ble = True
        def log(self, *a): pass

    def sizes(klass):
        frames = []
        monkeypatch.setattr(bf, "_do_ident", lambda radio: None)
        monkeypatch.setattr(bfc, "_rawsend", lambda radio, f: frames.append(bytes(f)))
        monkeypatch.setattr(bfc, "_rawrecv", lambda radio, n: b"\x06")
        r = klass.__new__(klass)
        r.pipe = BlePipe()
        r._mmap = memmap.MemoryMapBytes(b"\xff" * klass.MEM_TOTAL)
        r.status_fn = lambda s: None
        r._is_on_ble = True
        r._upload()
        return {(f[1] << 8 | f[2]): f[3] for f in frames}

    old, new = sizes(bf.UV5RMini), sizes(cls)
    assert old[0x8000] == 0x80 and old[0x9000] == 0x80
    assert new[0x8000] == 0x40 and new[0x9000] == 0x40 and new[0x7FC0] == 0x40
    assert max(new.values()) == 0x40

    i18n._current["lang"] = "cs"
    stock = bf.UV5RMini.__new__(bf.UV5RMini)
    exc = errors.RadioError("Bad ack writing block 8000")
    hint = comm.open_fw_hint(stock, exc)
    assert hint and "Open-UV5R-Mini" in hint and "8000" in hint
    assert comm.open_fw_hint(cls.__new__(cls), exc) is None
    assert comm.open_fw_hint(stock, errors.RadioError("Bad ack writing block 0100")) is None


def test_uvk10pro_f4hwn_driver(monkeypatch):
    """UV-K10 Pro s F4HWN Fusion v8: ovladač je v registru, jen kabel (bez
    BLE), pozdrav F4HWN se rozliší K10 Pro vs. UV-K1/K5 V3 a varovná okna
    ovladače (wx.MessageBox) bez wx odpoví „Zrušit“."""
    import sys
    from chirp import memmap
    ident = comm._load_model_driver("f4hwn_k10pro")
    assert ident == "Quansheng_UV-K10_Pro_F4HWN_Fusion"
    cls = directory.get_radio(ident)
    assert not getattr(cls, "HAS_BLE", False)
    mod = sys.modules[cls.__module__]
    r = cls(memmap.MemoryMapBytes(b"\xff" * mod.MEM_SIZE))
    assert r.get_features().memory_bounds == (1, 1024)
    groups = [g.get_name() for g in r.get_settings()]
    assert "basic" in groups and "gps" in groups

    # bez skutečného wx ovladač pokročilé nahrávání nepovolí, ale nespadne
    import wx
    if getattr(wx, "__kreeket_stub__", False):
        adv = [s for g in r.get_settings() for s in g.walk()
               if s.get_name() == "upload_advanced"][0]
        adv.value.set_value(True)
        assert r.upload_advanced is False

    # detekce: pozdrav F4HWN + bajt modelu K10 → ovladač K10 Pro
    class Pipe:
        def close(self):
            pass
    import chirp.drivers.uvk5 as uvk5
    monkeypatch.setattr(comm, "_open_pipe", lambda *a, **k: Pipe())
    monkeypatch.setattr(uvk5, "_sayhello", lambda p: "F4HWN v8.0.0")
    monkeypatch.setattr(mod, "_sayhello", lambda p: "F4HWN v8.0.0")
    det = comm._probe_uvk5("/dev/null")
    assert det.ident == ident and "UV-K10 Pro" in det.label

    def not_k10(p):
        raise comm.errors.RadioError("not K10")
    monkeypatch.setattr(mod, "_sayhello", not_k10)
    det = comm._probe_uvk5("/dev/null")
    assert det.ident == "Quansheng_UV-K1_&_UV-K5_V3_F4HWN"

    # cizí firmware se na K10 vůbec neptá
    called = []
    monkeypatch.setattr(mod, "_sayhello", lambda p: called.append(1))
    monkeypatch.setattr(uvk5, "_sayhello", lambda p: "k5_2.01.32")
    det = comm._probe_uvk5("/dev/null")
    assert det.ident == comm.UVK5_READ_IDENT and not called


def test_blankable_scan_subprocess(monkeypatch, tmp_path):
    """Seznam modelů s prázdným obrazem se počítá v samostatném procesu
    (okno se nesekne); výsledek jde přes JSON, chyba procesu → None."""
    import json
    import subprocess
    monkeypatch.setattr(backend, "blankable_idents",
                        lambda: ("sig1", ["A_B", "C_D"]))
    out = tmp_path / "scan.json"
    assert backend.blankable_scan_to_file(str(out)) == 0
    assert json.loads(out.read_text()) == {"sig": "sig1",
                                           "idents": ["A_B", "C_D"]}

    seen = {}

    class FakePopen:
        def __init__(self, cmd, rc=0, **kw):
            seen["cmd"] = cmd
            self.rc = rc
            if rc == 0:
                backend.blankable_scan_to_file(cmd[-1].split("=", 1)[1])

        def wait(self, timeout=None):
            return self.rc

        def kill(self):
            seen["killed"] = True
    monkeypatch.setattr(subprocess, "Popen", FakePopen)
    assert backend.blankable_idents_subprocess() == ("sig1", ["A_B", "C_D"])
    assert seen["cmd"][-1].startswith("--blankable-scan=")

    monkeypatch.setattr(subprocess, "Popen",
                        lambda cmd, **kw: FakePopen(cmd, rc=1))
    assert backend.blankable_idents_subprocess() is None


_K10_SETTINGS_SCRIPT = r'''
import json, sys, tempfile, os
sys.path.insert(0, "web/app")
import kreeket_web as kw
from chirp import directory, memmap
from chirp.okui import comm
ident = comm._load_model_driver("f4hwn_k10pro")
cls = directory.get_radio(ident)
mod = sys.modules[cls.__module__]
r = cls(memmap.MemoryMapBytes(b"\xff" * mod.MEM_SIZE))
fd, p = tempfile.mkstemp(suffix=".img"); os.close(fd)
r.save_mmap(p)
data = open(p, "rb").read(); os.unlink(p)
print(json.dumps({"open": json.loads(kw.open_image("k10.img", data)).get("ok", True),
                  "settings": json.loads(kw.settings("cs"))}))
'''


def test_settings_headings_f4hwn():
    """Oddělovače „===== Nadpis ====“ z ovladače F4HWN jsou nadpisy (ne
    textové pole s rovnítky) – na webu i v backendu."""
    import json
    import subprocess
    import sys
    from chirp.settings import (RadioSetting, RadioSettingValueString,
                                RadioSettingValueBoolean)

    def ro(label, descr):
        v = RadioSettingValueString(len(descr), len(descr), descr)
        v.set_mutable(False)
        return RadioSetting("label0", label, v)
    assert backend.setting_heading(
        ro("=" * 6 + " Radio state " + "=" * 300, "=" * 300)) == "Radio state"
    assert backend.setting_heading(ro("", "")) == ""
    assert backend.setting_heading(ro("=" * 106, "=" * 106)) == ""
    assert backend.setting_heading(
        ro("====== Keys ===", "=== When pressing F ===")) == "Keys – When pressing F"
    assert backend.setting_heading(ro("Firmware Version", "v8.0")) is None
    assert backend.setting_heading(
        RadioSetting("x", "=== X ===", RadioSettingValueBoolean(True))) is None

    out = subprocess.run([sys.executable, "-c", _K10_SETTINGS_SCRIPT],
                         capture_output=True, text=True, timeout=120,
                         cwd=os.path.dirname(os.path.dirname(os.path.dirname(
                             os.path.abspath(__file__)))))
    assert out.returncode == 0, out.stderr[-2000:]
    res = json.loads(out.stdout.strip().splitlines()[-1])
    assert res["settings"]["ok"], res["settings"]

    def items(g):
        for it in g["items"]:
            yield it
        for sg in g["groups"]:
            yield from items(sg)
    all_items = [it for g in res["settings"]["groups"] for it in items(g)]
    heads = [it["label"] for it in all_items if it.get("kind") == "heading"]
    links = [it["url"] for it in all_items if it.get("kind") == "link"]
    assert links and all(u.startswith("https://github.com/armel/") for u in links)
    assert not any("select this box" in it["label"].lower() for it in all_items)
    assert "Radio state" in heads and "Backlight settings" in heads
    # žádná položka už nemá v popisku ani hodnotě řadu rovnítek
    for it in all_items:
        assert "===" not in it["label"], it["label"]
        for v in it.get("values", []):
            assert "===" not in str(v.get("value", "")), it


def test_nav_bottom_settings_and_focus():
    """Nastavení je dole v menu (O programu je jeho záložka). Když se během
    přenosu zablokuje horní menu a fokus přejde dolů, stránka se nepřepne."""
    from chirp.okui import qt_app
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    w = qt_app.KreeketWindow()
    w.show()
    assert w.nav.count() == 3 and w.nav_bottom.count() == 1
    w._select_nav(qt_app.NAV_TEMP)
    w._comm_busy(True, "test")
    w.nav_bottom.setEnabled(True)            # i kdyby zůstal povolený
    w.nav_bottom.setFocus()
    QApplication.processEvents()
    assert w._nav == qt_app.NAV_TEMP
    w._comm_busy(False)
    assert w._nav == qt_app.NAV_TEMP
    assert [i.row() for i in w.nav.selectedIndexes()] == [qt_app.NAV_TEMP]
    assert not w.nav_bottom.selectedIndexes()
    # klik na Nastavení dole, pak záložka O programu
    w.nav_bottom.itemClicked.emit(w.nav_bottom.item(0))
    assert w._nav == qt_app.NAV_SETTINGS
    assert not w.nav.selectedIndexes() and w.nav_bottom.selectedIndexes()
    w._select_nav(qt_app.NAV_ABOUT)
    assert w.nav_bottom.selectedIndexes()
    w.nav.setFocus()
    QApplication.processEvents()
    assert w._nav == qt_app.NAV_ABOUT
    # klik na položku, která je „aktuální“, ale nevybraná → přepne
    w.nav.itemClicked.emit(w.nav.item(w.nav.currentRow()))
    assert w._nav == w.nav.currentRow()
    w.close()


def test_radio_settings_flushed_on_leave(monkeypatch):
    """Změna v nastavení rádia se bez „Uložit nastavení do obrazu“ neztratí:
    při odchodu ze stránky (i před zápisem / uložením) se propíše do obrazu."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    from chirp.okui import qt_app
    QApplication.instance() or QApplication([])
    w = qt_app.KreeketWindow()
    monkeypatch.setattr(w, "_autosave", lambda: setattr(w, "_dirty", True))
    uv = comm._load_model_driver("uvk10pro")
    w.radio = backend.new_radio(uv)
    w._select_nav(qt_app.NAV_RADIO_CFG)
    v = None
    for g in w._radio_settings:
        for el in g.walk():
            from chirp.settings import RadioSettingValueInteger
            if isinstance(el.value, RadioSettingValueInteger) and el.value.get_mutable():
                v, name = el.value, el.get_name()
                break
        if v:
            break
    assert v is not None
    new = v.get_max() if v.get_value() != v.get_max() else v.get_min()
    w._set_rs(v, new)
    assert w._rs_pending
    w._select_nav(qt_app.NAV_KANALY)            # odchod ze stránky Rádio
    assert not w._rs_pending and w._dirty
    cur = {el.get_name(): el.value for g in w.radio.get_settings() for el in g.walk()}
    assert int(cur[name].get_value()) == new
    # rozpracovaný strom z jiného obrazu se do nového nepropíše
    w._select_nav(qt_app.NAV_RADIO_CFG)
    w._set_rs(v, v.get_min())
    w.radio = backend.new_radio(uv)
    assert w._flush_radio_settings() is True and not w._rs_pending
    w._dirty = False
    w.close()


def test_ble_scan_lists_system_connected_device(monkeypatch):
    """Rádio připojené k systému (např. správcem Bluetooth po spárování)
    nevysílá ohlašování – sken ho přesto musí ukázat a připojení musí jít
    přes existující spojení, ne přes adresu (bleak by ho hledal skenem)."""
    import asyncio
    import types
    from chirp.okui import ble

    dev = types.SimpleNamespace(
        address="DB:29:22:B7:6C:83", name="TINY DUCK 26",
        details={"props": {"UUIDs": [ble.NUS_SERVICE]}})

    async def connected():
        return [dev]

    class FakeScanner:
        def __init__(self, cb):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

    import bleak
    monkeypatch.setattr(bleak, "BleakScanner", FakeScanner)
    monkeypatch.setattr(ble, "_connected_devices", connected)
    out = asyncio.run(ble._scan(0.05))
    assert len(out) == 1
    d = out[0]
    assert d["connected"] and d["likely"] and d["has_nus"]
    assert d["rssi"] is None and d["name"] == "TINY DUCK 26"
    assert asyncio.run(ble._target("db:29:22:b7:6c:83")) is dev
    assert asyncio.run(ble._target("AA:BB:CC:DD:EE:FF")) == "AA:BB:CC:DD:EE:FF"


def test_ble_connection_kept_between_operations(monkeypatch):
    """Připojit → Načíst → Zapsat jde přes JEDNO BLE spojení (rádio s
    Open-UV5R-Mini po odpojení chvíli nepřijme nové); po chybě se zahodí."""
    from chirp.okui import ble, comm
    opened = []

    class FakePipe:
        def __init__(self, address, rx_uuid=None, tx_uuid=None):
            self._rx_uuid, self._tx_uuid = "rx", "tx"
            self.closed = False
            opened.append(self)

        def candidate_pairs(self):
            return [("rx", "tx", "nus")]

        def is_connected(self):
            return not self.closed

        def reset_input_buffer(self):
            pass

        def use_pair(self, rx, tx):
            self._rx_uuid, self._tx_uuid = rx, tx

        def drain(self, wait=0.8):
            return b""

        def close(self):
            self.closed = True

    class FakeRadio:
        VENDOR, MODEL = "Test", "Mini"
        fail = False

        def __init__(self, pipe):
            self.pipe = pipe

        def sync_in(self):
            if FakeRadio.fail:
                raise RuntimeError("bez odpovědi")

        def sync_out(self):
            pass

    monkeypatch.setattr(ble, "BlePipe", FakePipe)
    monkeypatch.setattr(ble, "_PIPES", {})
    monkeypatch.setattr(comm, "_get_radio", lambda ident: FakeRadio)
    monkeypatch.setattr(backend, "read_channels", lambda r: ([], None))
    addr = "DB:29:22:B7:6C:83"
    comm.connect_ble("x", addr)
    _ch, _info, radio = comm.read_memories_ble("x", addr)
    comm.upload_radio_ble(radio, addr)
    assert len(opened) == 1 and not opened[0].closed
    FakeRadio.fail = True
    with pytest.raises(RuntimeError):
        comm.read_memories_ble("x", addr)
    assert opened[0].closed and addr.upper() not in ble._PIPES
    FakeRadio.fail = False
    comm.read_memories_ble("x", addr)          # po chybě nové spojení
    assert len(opened) == 2
    ble.release_all()
    assert opened[1].closed and not ble._PIPES


def test_locale_tables_have_no_duplicate_keys():
    """Zdvojený klíč v tabulce překladů tiše přepíše dřívější text."""
    import ast
    import glob
    base = os.path.dirname(backend.__file__)
    files = [os.path.join(base, f) for f in ("i18n.py", "i18n_more.py")]
    files += glob.glob(os.path.join(base, "locales", "*.py"))
    dup = []
    for path in files:
        with open(path, encoding="utf-8") as f:
            tree = ast.parse(f.read())
        for node in ast.walk(tree):
            if isinstance(node, ast.Dict):
                seen = set()
                for k in node.keys:
                    if isinstance(k, ast.Constant):
                        if k.value in seen:
                            dup.append((os.path.basename(path), k.value))
                        seen.add(k.value)
    assert not dup


def test_ble_timeout_has_readable_message(monkeypatch):
    """Vypršení připojení nesmí skončit prázdnou hláškou a viset vlákno."""
    from chirp.okui import ble
    pipes = []

    async def never(self, _timeout):
        pipes.append(self)
        raise TimeoutError()

    monkeypatch.setattr(ble.BlePipe, "_aconnect", never)
    monkeypatch.setattr(ble, "_PIPES", {})
    with pytest.raises(ble.BleNoAnswerError) as err:
        ble.get_pipe("DB:29:22:B7:6C:83")
    assert "MENU" in str(err.value)
    pipes[0]._thr.join(3)
    assert not pipes[0]._thr.is_alive() and not ble._PIPES


def test_header_checkbox_selects_all():
    """Políčko v hlavičce: označí vše / odznačí vše, neřadí; klik mimo řadí."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication
    from chirp.okui import qt_app
    QApplication.instance() or QApplication([])
    w = qt_app.KreeketWindow()
    radio = backend.open_image(_mini_img())
    chans, feats = backend.read_channels(radio)
    w.radio, w.channels, w.features, w.conn_label = radio, chans, feats, "test"
    w._show_channels()
    w.resize(1100, 500)
    w.show()                     # bez rozvržení hlavička klik nezpracuje
    QApplication.processEvents()
    m, hh = w.model, w.table.horizontalHeader()
    used = {c.number for c in chans if not c.empty}
    box = hh.box_rect().center()

    def click(pos):
        QTest.mouseClick(hh.viewport(), Qt.LeftButton, Qt.NoModifier, pos)

    order = hh.sortIndicatorOrder()
    assert m.check_state() == Qt.Unchecked
    click(box)
    assert m.checked == used and m.check_state() == Qt.Checked
    m.toggle_checked(min(used))
    assert m.check_state() == Qt.PartiallyChecked
    click(box)
    assert m.checked == used
    click(box)
    assert m.checked == set() and hh.sortIndicatorOrder() == order
    click(QPoint(hh.sectionViewportPosition(qt_app.COL_NUM) + 50, box.y()))
    assert m.checked == set() and hh.sortIndicatorOrder() != order
    w.hide()


class _ZoneRadioPipe:
    """Rádio s firmwarem Open-UV5R-Mini: R/W bloky s XOR, zápis na 0xC000
    smaže celý sektor zón, starší firmware zóny při zápisu odmítne."""
    kreeket_ble = True

    def __init__(self, old_fw=False, fail_at=None):
        self.mem = bytearray(b"\xff" * 0x10000)
        self.old_fw, self.fail_at = old_fw, fail_at
        self.out, self.writes, self.ended = b"", [], 0

    def log(self, *a):
        pass

    def write(self, f):
        from chirp.drivers import baofeng_uv17Pro as bf
        if f == b"E":
            self.ended += 1
            return
        addr, n = f[1] << 8 | f[2], f[3]
        if f[:1] == b"R":
            self.out += bytes(f[:4]) + bf._crypt(1, bytes(self.mem[addr:addr + n]))
            return
        assert f[:1] == b"W" and len(f) == 4 + n
        self.writes.append(addr)
        if (addr >= 0xC000 and self.old_fw) or addr == self.fail_at:
            self.out += b"\x15"
            return
        if addr == 0xC000:
            self.mem[0xC000:0xD000] = b"\xff" * 0x1000
        self.mem[addr:addr + n] = bf._crypt(1, bytes(f[4:]))
        self.out += b"\x06"

    def read(self, n):
        got, self.out = self.out[:n], self.out[n:]
        return got

    def reset_input_buffer(self):
        self.out = b""


def _zone_radio(monkeypatch, pipe=None):
    """Ovladač s obrazem UV-5R Mini; s ``pipe`` jako připojené rádio."""
    from chirp.drivers import baofeng_uv17Pro as bf
    from chirp.okui import comm
    cls = comm._get_radio(comm._load_model_driver("uv5rmini_open"))
    monkeypatch.setattr(bf, "_do_ident", lambda radio: None)
    monkeypatch.setattr("time.sleep", lambda s: None)
    if pipe is None:
        return cls(_mini_img())
    src = open(_mini_img(), "rb").read()
    at = 0
    for start, size in zip(cls.MEM_STARTS, cls.MEM_SIZES):
        pipe.mem[start:start + size] = src[at:at + size]
        at += size
    r = cls(pipe)
    r.status_fn = lambda s: None
    return r


def test_zone_table_layout():
    """Tabulka MMZ1 bajt po bajtu a odmítnutí poškozené tabulky."""
    from chirp.okui import zones
    tab = zones.encode([["Prevadece", [1, 9, 999]], ["B", []]], 999)
    assert len(tab) == 0x1000
    assert tab[:12] == b"MMZ1\x01\x02\0\0\xe7\x03\0\0"
    assert tab[0x200:0x210] == b"Prevadece\0\0\0\x03\0\0\0"
    assert tab[0x400:0x402] == b"\x01\x01" and tab[0x47C:0x480] == b"\x40\0\0\0"
    assert tab[0x40:0x200] == b"\xff" * 0x1C0 and tab[0x500:] == b"\xff" * 0xB00

    def crc(data):                       # nezávislý výpočet CRC-16/XMODEM
        c = 0
        for b in data:
            c ^= b << 8
            for _ in range(8):
                c = (c << 1 ^ 0x1021 if c & 0x8000 else c << 1) & 0xFFFF
        return c
    want = crc(tab[:62] + tab[0x200:0x220] + tab[0x400:0x500])
    assert tab[62:64] == want.to_bytes(2, "little")
    assert zones.decode(tab, 999) == [["Prevadece", [1, 9, 999]], ["B", []]]
    assert zones.decode(b"\xff" * 0x1000, 999) == []
    bad = bytearray(tab)
    bad[0x400] ^= 2
    assert zones.decode(bytes(bad), 999) is None
    full = [["Z%d" % i, list(range(1, 1000))] for i in range(24)]
    assert zones.decode(zones.encode(full, 999), 999) == full


def test_zones_read_write_radio(monkeypatch):
    """Zóny z rádia, zápis jen při změně, až po kanálech, s kontrolou."""
    from chirp import errors
    from chirp.okui import zones
    pipe = _ZoneRadioPipe()
    pipe.mem[0xC000:0xD000] = zones.encode([["Doma", [1, 2]]], 999)
    r = _zone_radio(monkeypatch, pipe)
    r.sync_in()
    assert zones.get(r) == [["Doma", [1, 2]]] and pipe.ended == 1
    r.sync_out()
    assert pipe.ended == 2               # konec programování i po zápisu
    assert not [a for a in pipe.writes if a >= 0xC000]     # beze změny
    zones.add(r, "Letiště")
    zones.assign(r, "Letiste", [3])
    pipe.writes.clear()
    r.sync_out()
    zw = [a for a in pipe.writes if a >= 0xC000]
    assert zw[0] == 0xC000 and pipe.writes.index(0xC000) > pipe.writes.index(0xA000)
    got = zones.decode(bytes(pipe.mem[0xC000:0xD000]), 999)
    assert got == [["Doma", [1, 2]], ["Letiste", [3]]]
    # smazání všech zón se do rádia také zapíše
    zones.remove(r, "Doma")
    zones.remove(r, "Letiste")
    r.sync_out()
    assert pipe.mem[0xC005] == 0
    assert zones.decode(bytes(pipe.mem[0xC000:0xD000]), 999) == []
    # chyba uprostřed se ohlásí
    zones.add(r, "X")
    pipe.fail_at = 0xC200
    with pytest.raises(errors.RadioError):
        r.sync_out()


def test_zones_old_firmware_and_unknown_table(monkeypatch):
    """Firmware bez zón: bez zón se zapisuje normálně, se zónami jasná hláška.
    Neznámou tabulku v rádiu nepřepíšeme, dokud uživatel zóny neupraví."""
    from chirp import errors
    from chirp.okui import i18n, zones
    monkeypatch.setitem(i18n._current, "lang", "cs")
    pipe = _ZoneRadioPipe(old_fw=True)
    r = _zone_radio(monkeypatch, pipe)
    r.sync_in()
    assert zones.get(r) == []
    r.sync_out()
    zones.add(r, "A")
    with pytest.raises(errors.RadioError, match="1.0.24"):
        r.sync_out()

    pipe = _ZoneRadioPipe()
    pipe.mem[0xC000:0xC008] = b"MMZ1\x09\x01\0\0"
    r = _zone_radio(monkeypatch, pipe)
    r.sync_in()
    assert zones.get(r) is None
    r.sync_out()
    assert not [a for a in pipe.writes if a >= 0xC000]


def test_zones_follow_channels(monkeypatch, tmp_path):
    """Zóny jdou s kanály při posunu, vložení, mazání i uložení souboru."""
    from chirp.okui import zones
    r = _zone_radio(monkeypatch)
    used = [c.number for c in backend.read_channels(r)[0] if not c.empty]
    assert used[:4] == [1, 2, 3, 4]
    size = len(r.get_mmap().get_packed())
    zones.add(r, "A")
    zones.add(r, "B")
    zones.assign(r, "A", [1, 3])
    zones.assign(r, "B", [3, 4])
    assert backend.read_one(r, 3).zones == ["A", "B"]
    assert backend.read_one(r, 2).zones == []
    backend.move_block(r, {3}, -1)
    assert zones.get(r) == [["A", [1, 2]], ["B", [2, 4]]]
    backend.insert_blanks(r, 2, 2)
    assert zones.get(r) == [["A", [1, 4]], ["B", [4, 6]]]
    backend.delete_shift_up(r, {1, 2, 3})
    assert zones.get(r) == [["A", [1]], ["B", [1, 3]]]
    backend.erase_in_place(r, {3})
    assert zones.get(r) == [["A", [1]], ["B", [1]]]
    # úprava kanálu zóny nemění, hromadná úprava je umí přidat i odebrat
    ch = backend.read_one(r, 1)
    ch.name = "NOVY"
    assert backend.set_channel(r, 1, ch)[0]
    assert backend.read_one(r, 1).zones == ["A", "B"]
    assert backend.bulk_edit(r, [1, 2, 3], {"zone_add": "A", "zone_del": "B"})[0] == 2
    assert zones.get(r) == [["A", [1, 2]], ["B", []]]
    # vložený cizí kanál zóny po přepsaném nezdědí
    backend.place_channels_at(r, [backend.Channel(number=0, freq=145500000, mode="FM")], 2)
    assert zones.get(r)[0] == ["A", [1]]
    path = str(tmp_path / "z.img")
    backend.save_radio(r, path)
    again = backend.open_image(path)
    assert zones.get(again) == [["A", [1]], ["B", []]]
    assert len(again.get_mmap().get_packed()) == size
    for bad in ("", "ž" * 0, "a"):
        with pytest.raises(zones.ZoneError):
            zones.add(again, bad)         # prázdný název, "a" = "A" už je
    # rádio bez zón: nic se nenabízí ani neukládá
    plain = backend.open_image(_mini_img())
    assert not zones.supported(plain) and backend.read_one(plain, 1).zones is None


def test_zones_desktop(monkeypatch):
    """Tlačítko Zóny, sloupec, dialog a hromadné zařazení v okně."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication, QPushButton
    from chirp.okui import qt_app, zones
    from chirp.okui.i18n import t
    QApplication.instance() or QApplication([])
    w = qt_app.KreeketWindow()
    monkeypatch.setattr(w, "_autosave", lambda *a, **k: None)

    def show(radio):
        w.radio, w.conn_label = radio, "test"
        w.channels, w.features = backend.read_channels(radio)
        w._select_nav(qt_app.NAV_KANALY)

    def has_btn():
        return any(b.text() == t("zone.btn")
                   for b in w.centralWidget().findChildren(QPushButton)
                   if w.table.parent().isAncestorOf(b))

    show(backend.open_image(_mini_img()))
    assert w.table.isColumnHidden(qt_app.COL_ZONES) and not has_btn()
    show(_zone_radio(monkeypatch))
    assert not w.table.isColumnHidden(qt_app.COL_ZONES) and has_btn()
    dlg = qt_app.ZonesDialog(w, w.radio, w.channels)
    dlg.e_name.setText("Převaděče")
    dlg._add()
    dlg.clist.item(0).setCheckState(Qt.Checked)
    assert zones.get(w.radio) == [["Prevadece", [1]]] and dlg.changed
    dlg.e_name.setText("Prevadece")
    dlg._add()
    assert dlg.err.text() and len(zones.get(w.radio)) == 1
    dlg.e_name.setText("PMR")
    dlg._rename()
    assert zones.get(w.radio) == [["PMR", [1]]]
    w._reload_channels()
    idx = w.model.index(0, qt_app.COL_ZONES)
    assert w.model.data(idx) == "PMR"
    assert not w.table.isColumnHidden(qt_app.COL_ZONES)
    ed = qt_app.ChannelEditDialog(w, w, w.model.visible[1])
    ed.e_zones.item(0).setCheckState(Qt.Checked)
    assert ed.result_channel(w.model.visible[1]).zones == ["PMR"]
    bulk = qt_app.BulkEditDialog(w, w, w.channels[:2], w.model.extra_cols)
    row = [x for x in bulk._rows if x[1] == "zone_del"][0]
    row[0].setChecked(True)
    assert bulk.changes() == {"zone_del": "PMR"}
    dlg._delete()
    assert zones.get(w.radio) == []


def test_ble_connects_while_scanning(monkeypatch):
    """Linux: BlueZ připojí rádio se střídanou adresou jen za běžícího
    hledání → hledání skončí až po připojení (i po chybě)."""
    import asyncio
    import sys
    import types
    from chirp.okui import ble
    log = []

    class Scanner:
        def __init__(self, cb):
            self.cb = cb

        async def start(self):
            log.append("scan")
            self.cb(types.SimpleNamespace(address="AA:BB"), None)

        async def stop(self):
            log.append("stop")

    class Client:
        fail = False

        def __init__(self, target, timeout):
            log.append(target if isinstance(target, str) else "dev")

        async def connect(self):
            log.append("connect")
            if Client.fail:
                raise TimeoutError()

    async def none():
        return []
    monkeypatch.setitem(sys.modules, "bleak", types.SimpleNamespace(
        BleakScanner=Scanner, BleakClient=Client))
    monkeypatch.setattr(ble, "_connected_devices", none)
    monkeypatch.setattr(sys, "platform", "linux")
    asyncio.run(ble._open_client("aa:bb"))
    assert log == ["scan", "dev", "connect", "stop"]
    log.clear()
    Client.fail = True
    with pytest.raises(TimeoutError):
        asyncio.run(ble._open_client("aa:bb"))
    assert log[-1] == "stop"
    log.clear()
    Client.fail = False
    monkeypatch.setattr(sys, "platform", "win32")
    asyncio.run(ble._open_client("aa:bb"))
    assert log == ["aa:bb", "connect"]


def test_open_mini_rejects_mixed_replies(monkeypatch):
    """Odpovědi pomíchané druhým programem: jednorázově se čtení zopakuje,
    trvale skončí chybou – nikdy ne tiše poškozeným obrazem."""
    from chirp import errors
    pipe = _ZoneRadioPipe()
    r = _zone_radio(monkeypatch, pipe)
    r.sync_in()
    good = r.get_mmap().get_packed()
    orig, hit = pipe.write, []

    def once(f):
        orig(f)
        if f[:3] == b"R\x10\x00" and not hit:
            hit.append(1)
            pipe.out = b"\x52\x00\x00\x40" + pipe.out
    pipe.write = once
    r.sync_in()
    assert hit and r.get_mmap().get_packed() == good

    def always(f):
        orig(f)
        pipe.out = pipe.out[4:8] + pipe.out
    pipe.write = always
    with pytest.raises(errors.RadioError, match="another program"):
        r.sync_in()


def test_open_mini_channel_options(monkeypatch):
    """Squelch, krok a modulace kanálu: bajty podle firmwaru, zachování při
    úpravě a přesunu (CHIRP je maže), „—“ = podle rádia."""
    r = _zone_radio(monkeypatch)

    def raw(n):
        return bytes(r.get_mmap()[(n - 1) * 32 + 16:(n - 1) * 32 + 20])

    def opts(n):
        return {e["name"]: e["value"] for e in backend.read_one(r, n).extra
                if e["name"].startswith("ow_")}
    before = r.get_mmap().get_packed()
    assert opts(1) == {"ow_squelch": "—", "ow_step": "—", "ow_mod": "AUTO"}
    # hodnoty uložené rádiem: režim 7, varianta 1, AM, krok 12.5, squelch 3
    r.get_mmap()[16] = bytes([7, 2 | 1 << 2 | 4 << 4, 3,
                              0x5A ^ (7 + 0x46 + 3)])
    saved = raw(1)
    assert opts(1) == {"ow_squelch": "3", "ow_step": "12.5", "ow_mod": "AM"}
    ch = backend.read_one(r, 1)
    ch.name = "X"
    assert backend.set_channel(r, 1, ch)[0]
    assert raw(1) == saved                      # úprava názvu je nesmaže
    assert backend.bulk_edit(r, [1], {"power": "Low"})[0] == 1
    assert raw(1) == saved
    backend.move_block(r, {1}, 1)
    assert raw(2) == saved and opts(1)["ow_squelch"] == "—"
    backend.move_block(r, {2}, -1)
    # jen squelch: krok zůstane podle rádia (15), bez režimu
    assert backend.bulk_edit(r, [2, 3], {"extra": {"ow_squelch": "0"}})[0] == 2
    assert raw(2) == bytes([0, 0xF0, 0, 0x5A ^ 0xF0]) == raw(3)
    assert opts(2) == {"ow_squelch": "0", "ow_step": "—", "ow_mod": "AUTO"}
    assert backend.bulk_edit(r, [2], {"extra": {"ow_squelch": "—"}})[0] == 1
    assert raw(2) == b"\xff" * 4
    # přepsaný a smazaný kanál nic nezdědí
    backend.place_channels_at(r, [backend.Channel(number=0, freq=145500000, mode="FM")], 1)
    assert raw(1) == b"\xff" * 4
    # zbytek obrazu se nezměnil
    now = r.get_mmap().get_packed()
    assert now[3 * 32:] == before[3 * 32:]
    from chirp.okui.rcfg_names import RCFG_TR
    from chirp.okui import qt_app
    assert "Channel squelch" in RCFG_TR and "ow_squelch" in qt_app.EXTRA_COL_SHORT


# ------------------- společný vzhled s Androidem -------------------
def test_look_bars_shrink_and_selection(monkeypatch):
    """Lišty se při nedostatku místa smrsknou na ikony, výběr je podbarví
    a neuložené změny zvýrazní tlačítko Uložit."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication
    from chirp.okui import qt_app
    app = QApplication.instance() or QApplication([])
    w = qt_app.KreeketWindow()
    monkeypatch.setattr(w, "_autosave", lambda *a, **k: None)
    w.radio = backend.open_image(_mini_img())
    w.channels, w.features = backend.read_channels(w.radio)
    w._select_nav(qt_app.NAV_KANALY)
    w.resize(2600, 700)        # testovací Windows nemá písma, text je tam 2× širší
    w.show()
    app.processEvents()
    new, bar = w.top_actions[0], w.sel_bar
    assert new.text() and not bar.property("on") and not w.sel_label.isVisible()
    w.model.set_checked({1, 2})
    assert bar.property("on") and w.sel_label.isVisible() and not bar.hint.isVisible()
    w.resize(900, 600)
    app.processEvents()
    assert w.width() == 900                        # texty okno neroztáhnou
    assert not new.text() and new.toolTip()        # jen ikona s bublinou
    assert w.top_actions[3].text() == i18n.t("rw.read")
    w._dirty = True
    assert w.top_actions[2].property("unsaved") and i18n.t("app.unsaved") in w.subtitle.text()
    w._dirty = False
    assert not w.top_actions[2].property("unsaved")
    w.close()


def test_look_radio_settings_folds(monkeypatch):
    """Skupiny nastavení rádia se rozbalují a program si to pamatuje."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication
    from chirp.okui import qt_app
    QApplication.instance() or QApplication([])
    w = qt_app.KreeketWindow()
    monkeypatch.setattr(w, "_autosave", lambda *a, **k: None)
    w.radio = backend.open_image(_mini_img())
    w.channels, w.features = backend.read_channels(w.radio)

    def folds():
        w._select_nav(qt_app.NAV_RADIO_CFG)
        return w.body.findChildren(qt_app.Fold)

    cards = folds()
    assert len(cards) > 1
    assert [c.head.isChecked() for c in cards] == [True] + [False] * (len(cards) - 1)
    cards[1].head.click()
    assert [c.head.isChecked() for c in folds()][:2] == [True, True]


@pytest.mark.parametrize("name", list(theme.THEMES))
def test_look_qss_all_themes(name):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication
    from chirp.okui import qt_look
    QApplication.instance() or QApplication([])
    theme.apply(name)
    try:
        css = qt_look.qss()
        assert "{T." not in css and css.count("{") == css.count("}")
        assert "check-" in css                     # obrázek háčku se podařil
        # text hlavního tlačítka musí být čitelný
        assert _contrast(theme.BG, theme.ACCENT) >= 3
    finally:
        theme.apply("dark")
