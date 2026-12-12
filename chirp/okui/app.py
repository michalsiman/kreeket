# ChirpOK - moderní GUI (Flet) nad jádrem CHIRP, technický vzhled
# Copyright (C) 2026 OK1SIM
# Licence: GPLv3 (viz COPYING). Fork projektu CHIRP (KK7DS a přispěvatelé).

"""Technické (přístrojové) uživatelské rozhraní ChirpOK postavené na Fletu."""

from __future__ import annotations

import base64
import os
import threading
import traceback

import flet as ft

_ICON_B64: str | None = None


def icon_b64() -> str | None:
    """Vrátí ikonu aplikace jako base64 (pro zobrazení v liště)."""
    global _ICON_B64
    if _ICON_B64 is None:
        p = os.path.join(os.path.dirname(__file__), "assets", "icon_128.png")
        try:
            with open(p, "rb") as f:
                _ICON_B64 = base64.b64encode(f.read()).decode()
        except Exception:
            _ICON_B64 = ""
    return _ICON_B64 or None

from chirp.okui import (APP_NAME, APP_VERSION, backend, presets, repeaters,
                        updater, i18n)
from chirp.okui import theme as T
from chirp.okui.i18n import t

NAV_KANALY, NAV_RADIA, NAV_PREDVOLBY, NAV_REPEATERY, NAV_ABOUT = range(5)

_PRESET_GROUP_KEY = {
    "Sdílené VKV/UKV": "presets.group.vhf",
    "PMR446 (jen poslech)": "presets.group.pmr",
}

# Sloupce tabulky kanálů: (i18n klíč, váha, zarovnání, monospace)
CH_COLS = [
    ("ch.col.num", 5, "right", True),
    ("ch.col.name", 20, "left", False),
    ("ch.col.rx", 17, "right", True),
    ("ch.col.duptx", 9, "center", False),
    ("ch.col.offset", 14, "right", True),
    ("ch.col.mode", 8, "center", False),
    ("ch.col.tone", 9, "center", False),
    ("ch.col.ctcss", 11, "right", True),
]

_ALIGN = {
    "left": ft.Alignment.CENTER_LEFT,
    "right": ft.Alignment.CENTER_RIGHT,
    "center": ft.Alignment.CENTER,
}
_TALIGN = {"left": ft.TextAlign.LEFT, "right": ft.TextAlign.RIGHT,
           "center": ft.TextAlign.CENTER}


def _shape():
    return ft.RoundedRectangleBorder(radius=T.RADIUS)


class ChirpOKApp:
    def __init__(self, page: ft.Page):
        self.page = page
        self.radio = None
        self.features = None
        self.channels: list[backend.Channel] = []
        self.loaded_path: str | None = None
        self.repeater_channels: list[backend.Channel] = []
        self._update: updater.UpdateInfo | None = None
        self._all_models: list[backend.RadioModel] | None = None
        self._radio_filter = ""
        self._show_empty = True
        self._is_new = False
        self._nav = NAV_KANALY

        i18n.load_saved_lang()
        T.load_saved()
        self._build_shell()
        self._select_nav(NAV_KANALY)
        self._start_update_check()

    # ================= shell =================
    def _build_shell(self):
        page = self.page
        page.title = f"{APP_NAME} – {t('app.subtitle')}"
        page.theme_mode = ft.ThemeMode.DARK
        page.theme = ft.Theme(color_scheme_seed=T.ACCENT, use_material3=True,
                             visual_density=ft.VisualDensity.COMPACT)
        page.bgcolor = T.BG
        page.padding = 0
        page.spacing = 0

        # skrýt systémovou lištu okna -> vlastní tmavá technická lišta
        try:
            page.window.title_bar_hidden = True
            page.window.title_bar_buttons_hidden = True
            page.window.min_width = 900
            page.window.min_height = 560
            icon_path = os.path.join(os.path.dirname(__file__), "assets",
                                     "icon.png")
            if os.path.exists(icon_path):
                page.window.icon = icon_path
        except Exception:
            pass

        self.status = ft.Text(t("status.ready"), size=12, font_family=T.MONO,
                              color=T.DIM)
        self.status_right = ft.Text("", size=12, font_family=T.MONO,
                                    color=T.FAINT)
        self.title_label = ft.Text("", size=15, weight=ft.FontWeight.W_600,
                                   color=T.TEXT)
        self.body = ft.Container(expand=True, padding=ft.Padding(16, 12, 16, 8),
                                 bgcolor=T.BG)
        self.update_bar = ft.Container(visible=False)
        self.sidebar = ft.Container(
            width=168, bgcolor=T.PANEL,
            border=ft.Border(right=ft.BorderSide(1, T.LINE)))
        self._render_sidebar()

        content = ft.Column([
            ft.Container(self.title_label,
                         padding=ft.Padding(16, 12, 16, 6)),
            ft.Divider(height=1, color=T.LINE),
            self.update_bar,
            self.body,
        ], expand=True, spacing=0)

        page.add(ft.Column([
            self._toolbar(),
            ft.Row([self.sidebar, content], expand=True, spacing=0),
            self._statusbar(),
        ], expand=True, spacing=0))

        self.file_picker = ft.FilePicker(on_result=self._on_file_picked)
        for holder in ("services", "overlay"):
            c = getattr(page, holder, None)
            if c is not None:
                try:
                    c.append(self.file_picker)
                    break
                except Exception:
                    continue
        else:
            self.file_picker = None

    # ---- horní lišta (vlastní) ----
    def _tool_icon(self, icon, tooltip, on_click):
        return ft.IconButton(icon, tooltip=tooltip, icon_size=18,
                             icon_color=T.DIM, on_click=on_click,
                             style=ft.ButtonStyle(shape=_shape(),
                                                  padding=6))

    def _win_btn(self, icon, on_click, danger=False):
        return ft.IconButton(icon, icon_size=16,
                             icon_color=(T.ERROR if danger else T.DIM),
                             on_click=on_click,
                             style=ft.ButtonStyle(shape=_shape(), padding=6))

    def _toolbar(self):
        b64 = icon_b64()
        logo = (ft.Image(src=f"data:image/png;base64,{b64}",
                         width=20, height=20)
                if b64 else
                ft.Container(width=4, height=18, bgcolor=T.ACCENT,
                             border_radius=T.RADIUS))
        mark = ft.Row([
            logo,
            ft.Text(APP_NAME, size=14, weight=ft.FontWeight.W_700,
                    color=T.TEXT, font_family=T.MONO),
            ft.Text(f"v{APP_VERSION}", size=10, color=T.FAINT,
                    font_family=T.MONO),
        ], spacing=8, alignment=ft.MainAxisAlignment.START)

        actions = ft.Row([
            self._tool_icon(ft.Icons.NOTE_ADD_OUTLINED, t("app.new"),
                            lambda e: self._new_list()),
            self._tool_icon(ft.Icons.FOLDER_OPEN_OUTLINED, t("app.open_image"),
                            lambda e: self._pick_file()),
            self._tool_icon(
                (ft.Icons.LIGHT_MODE if T.mode == "dark"
                 else ft.Icons.DARK_MODE),
                t("app.toggle_theme"), lambda e: self._toggle_theme()),
            self._lang_menu(),
        ], spacing=0)

        controls = ft.Row([
            self._win_btn(ft.Icons.REMOVE, self._win_min),
            self._win_btn(ft.Icons.CROP_SQUARE, self._win_max),
            self._win_btn(ft.Icons.CLOSE, self._win_close, danger=True),
        ], spacing=0)

        drag = ft.WindowDragArea(
            ft.Container(height=40), expand=True)

        return ft.Container(
            ft.Row([
                ft.Container(mark, padding=ft.Padding(12, 0, 0, 0)),
                drag,
                actions,
                ft.Container(width=8),
                controls,
                ft.Container(width=4),
            ], spacing=0, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            height=40, bgcolor=T.HEADER,
            border=ft.Border(bottom=ft.BorderSide(1, T.LINE)))

    def _lang_menu(self):
        items = [ft.PopupMenuItem(content=name,
                                  on_click=lambda e, c=code: self._set_language(c))
                 for code, name in i18n.LANGS.items()]
        return ft.PopupMenuButton(icon=ft.Icons.LANGUAGE, tooltip=t("app.language"),
                                  icon_size=18, icon_color=T.DIM, items=items)

    # ---- okno ----
    def _win_min(self, e=None):
        try:
            self.page.window.minimized = True
            self.page.update()
        except Exception:
            pass

    def _win_max(self, e=None):
        try:
            self.page.window.maximized = not bool(self.page.window.maximized)
            self.page.update()
        except Exception:
            pass

    def _win_close(self, e=None):
        try:
            self.page.window.close()
        except Exception:
            pass

    # ---- levý panel (IDE-like) ----
    def _render_sidebar(self):
        items = [
            (NAV_KANALY, ft.Icons.LIST_ALT_OUTLINED, t("nav.channels")),
            (NAV_RADIA, ft.Icons.RADIO_OUTLINED, t("nav.radios")),
            (NAV_PREDVOLBY, ft.Icons.STAR_OUTLINE, t("nav.presets")),
            (NAV_REPEATERY, ft.Icons.CELL_TOWER_OUTLINED, t("nav.repeaters")),
            (NAV_ABOUT, ft.Icons.INFO_OUTLINE, t("nav.about")),
        ]
        rows = [ft.Container(height=8)]
        for idx, icon, label in items:
            sel = (idx == self._nav)
            rows.append(ft.Container(
                ft.Row([
                    ft.Container(width=3, height=22,
                                 bgcolor=(T.ACCENT if sel else "transparent"),
                                 border_radius=T.RADIUS),
                    ft.Icon(icon, size=18,
                            color=(T.ACCENT if sel else T.DIM)),
                    ft.Text(label, size=13,
                            color=(T.TEXT if sel else T.DIM),
                            weight=(ft.FontWeight.W_600 if sel
                                    else ft.FontWeight.W_400)),
                ], spacing=10),
                padding=ft.Padding(6, 9, 10, 9),
                bgcolor=(T.ACCENT_BG if sel else None),
                on_click=lambda e, i=idx: self._select_nav(i),
                ink=True))
        self.sidebar.content = ft.Column(rows, spacing=2)

    # ---- jazyk / téma ----
    def _set_language(self, code):
        i18n.set_lang(code)
        self._rebuild()

    def _toggle_theme(self):
        T.apply("light" if T.mode == "dark" else "dark")
        T.save()
        self._rebuild()

    def _rebuild(self):
        """Překreslí celé okno (po změně tématu/jazyka)."""
        page = self.page
        try:
            page.controls.clear()
        except Exception:
            pass
        for holder in ("services", "overlay"):
            c = getattr(page, holder, None)
            if c is not None:
                try:
                    c.clear()
                except Exception:
                    pass
        self._build_shell()
        self._select_nav(self._nav)
        self._safe_update()

    # ================= pomocné =================
    def _notify(self, msg):
        self._set_status(msg)
        try:
            self.page.open(ft.SnackBar(ft.Text(msg, font_family=T.MONO),
                                       bgcolor=T.ELEV, shape=_shape()))
        except Exception:
            pass

    def _set_status(self, text):
        self.status.value = text
        self._safe_update()

    def _update_status_right(self):
        parts = []
        if self.radio is not None:
            parts.append(f"{self.radio.VENDOR} {self.radio.MODEL}")
        if self.loaded_path:
            parts.append(os.path.basename(self.loaded_path))
        parts.append(i18n.get_lang().upper())
        self.status_right.value = "  ·  ".join(parts)

    def _safe_update(self):
        try:
            self.page.update()
        except Exception:
            pass

    def _radio_loaded(self):
        return self.radio is not None

    def _btn(self, text, icon, on_click, primary=True):
        style = ft.ButtonStyle(
            shape=_shape(),
            bgcolor=(T.ACCENT_BG if primary else "transparent"),
            color=(T.ACCENT if primary else T.DIM),
            side=ft.BorderSide(1, (T.ACCENT if primary else T.LINE)),
            padding=ft.Padding(14, 10, 14, 10))
        return ft.TextButton(text, icon=icon, on_click=on_click, style=style)

    def _statusbar(self):
        return ft.Container(
            ft.Row([self.status, ft.Container(expand=True), self.status_right],
                   vertical_alignment=ft.CrossAxisAlignment.CENTER),
            height=26, bgcolor=T.HEADER,
            padding=ft.Padding(12, 0, 12, 0),
            border=ft.Border(top=ft.BorderSide(1, T.LINE)))

    # ================= navigace =================
    def _select_nav(self, index):
        self._nav = index
        self._render_sidebar()
        if index == NAV_KANALY:
            self._show_channels()
        elif index == NAV_RADIA:
            self._show_radios()
        elif index == NAV_PREDVOLBY:
            self._show_presets()
        elif index == NAV_REPEATERY:
            self._show_repeaters()
        else:
            self._show_about()
        self._update_status_right()
        self._safe_update()

    # ================= tabulka kanálů (celá šířka, mřížka) ===========
    def _cell(self, value, weight, align, mono, color=None, dim=False):
        return ft.Container(
            ft.Text(value, size=13, color=(color or (T.FAINT if dim else T.TEXT)),
                    font_family=(T.MONO if mono else None),
                    text_align=_TALIGN[align], no_wrap=True),
            expand=weight, alignment=_ALIGN[align],
            padding=ft.Padding(10, 0, 10, 0))

    def _table_header(self):
        cells = [ft.Container(
            ft.Text(t(k), size=11, color=T.DIM, weight=ft.FontWeight.W_600,
                    text_align=_TALIGN[al], no_wrap=True),
            expand=w, alignment=_ALIGN[al], padding=ft.Padding(10, 0, 10, 0))
            for k, w, al, _m in CH_COLS]
        return ft.Container(
            ft.Row(cells, spacing=0), height=32, bgcolor=T.HEADER,
            border=ft.Border(bottom=ft.BorderSide(1, T.LINE)))

    def _table_row(self, c: backend.Channel, zebra: bool):
        bg = T.LINE_SOFT if zebra else None
        if c.empty:
            cells = [self._cell(str(c.number), CH_COLS[0][1], "right", True,
                                dim=True),
                     self._cell("—", CH_COLS[1][1], "left", False, dim=True)]
            cells += [self._cell("", w, al, m) for (_k, w, al, m) in CH_COLS[2:]]
        else:
            tx = "—" if c.duplex == "off" else (c.duplex or "")
            ctcss = f"{c.rtone:g}" if c.tmode in ("Tone", "TSQL") else ""
            vals = [str(c.number), c.name or "", c.freq_mhz, tx, c.offset_mhz,
                    c.mode or "", c.tmode or "", ctcss]
            cells = [self._cell(vals[i], w, al, m)
                     for i, (_k, w, al, m) in enumerate(CH_COLS)]
        return ft.Container(
            ft.Row(cells, spacing=0), height=30, bgcolor=bg,
            border=ft.Border(bottom=ft.BorderSide(1, T.LINE_SOFT)))

    def _channel_table(self, chans, show_empty=True):
        shown = chans if show_empty else [c for c in chans if not c.empty]
        if not shown:
            return ft.Container(
                ft.Text(t("ch.none_used"), color=T.DIM, font_family=T.MONO),
                padding=12)
        lv = ft.ListView(expand=True, spacing=0)
        for i, c in enumerate(shown):
            lv.controls.append(self._table_row(c, zebra=bool(i % 2)))
        return ft.Container(
            ft.Column([self._table_header(), lv], spacing=0, expand=True),
            expand=True, bgcolor=T.PANEL,
            border=ft.Border.all(1, T.LINE), border_radius=T.RADIUS)

    # ================= obrazovka: Kanály =================
    def _show_channels(self):
        if not self._radio_loaded():
            self.title_label.value = t("nav.channels")
            self.body.content = ft.Column([
                ft.Text(t("ch.none_loaded"), color=T.DIM, font_family=T.MONO),
                ft.Container(height=12),
                ft.Row([
                    self._btn(t("app.open_image"), ft.Icons.FOLDER_OPEN_OUTLINED,
                              lambda e: self._pick_file()),
                    self._btn(t("app.new"), ft.Icons.NOTE_ADD_OUTLINED,
                              lambda e: self._new_list(), primary=False),
                ], spacing=10),
            ])
            return
        used = [c for c in self.channels if not c.empty]
        if self._is_new:
            self.title_label.value = t("ch.new_title", n=len(self.channels))
        else:
            self.title_label.value = t(
                "ch.title", radio=f"{self.radio.VENDOR} {self.radio.MODEL}",
                n=len(used))
        toggle = ft.Checkbox(label=t("ch.show_empty"), value=self._show_empty,
                             check_color=T.BG, fill_color=T.ACCENT,
                             label_style=ft.TextStyle(size=12, color=T.DIM),
                             on_change=self._on_toggle_empty)
        self.body.content = ft.Column([
            ft.Row([toggle]),
            ft.Container(height=4),
            self._channel_table(self.channels, self._show_empty),
        ], expand=True, spacing=0)

    def _on_toggle_empty(self, e):
        self._show_empty = bool(e.control.value)
        self._show_channels()
        self._safe_update()

    def _new_list(self):
        try:
            self.radio = backend.new_csv()
            self.channels, self.features = backend.read_channels(self.radio)
            self._is_new = True
            d = os.path.expanduser("~/ChirpOK")
            os.makedirs(d, exist_ok=True)
            self.loaded_path = os.path.join(d, "Untitled.csv")
        except Exception as exc:
            traceback.print_exc()
            self._notify(t("act.load_error", err=exc))
            return
        self._notify(t("act.new_created",
                       file=os.path.basename(self.loaded_path)))
        self._select_nav(NAV_KANALY)

    # ================= obrazovka: Radia =================
    def _show_radios(self):
        self.title_label.value = t("radios.title")
        if self._all_models is None:
            self._all_models = backend.list_radio_models()
        self.radio_list = ft.ListView(expand=True, spacing=0)
        search = ft.TextField(
            hint_text="Hledat…  (Baofeng UV-5R)", prefix_icon=ft.Icons.SEARCH,
            dense=True, value=self._radio_filter, border_radius=T.RADIUS,
            text_size=13, border_color=T.LINE, focused_border_color=T.ACCENT,
            bgcolor=T.PANEL, color=T.TEXT, on_change=self._on_radio_search)
        self.radio_count = ft.Text("", color=T.DIM, size=12, font_family=T.MONO)
        self._render_radio_list()
        self.body.content = ft.Column([
            search,
            ft.Container(self.radio_count, padding=ft.Padding(2, 6, 0, 6)),
            ft.Container(self.radio_list, expand=True, bgcolor=T.PANEL,
                         border=ft.Border.all(1, T.LINE),
                         border_radius=T.RADIUS),
        ], expand=True)

    def _on_radio_search(self, e):
        self._radio_filter = (e.control.value or "").strip().lower()
        self._render_radio_list()
        self._safe_update()

    def _render_radio_list(self):
        models = self._all_models or []
        q = self._radio_filter
        if q:
            terms = q.split()
            models = [m for m in models
                      if all(w in m.label.lower() for w in terms)]
        self.radio_count.value = t("radios.count", n=len(models))
        rows = []
        for i, m in enumerate(models):
            rows.append(ft.Container(
                ft.Row([
                    # místo pro budoucí fotku radia (jako instalátor meshcore.io)
                    ft.Icon(ft.Icons.RADIO, size=16, color=T.FAINT),
                    ft.Text(m.label, size=13, color=T.TEXT),
                ], spacing=10),
                padding=ft.Padding(12, 7, 12, 7),
                bgcolor=(T.LINE_SOFT if i % 2 else None)))
        self.radio_list.controls = rows

    # ================= obrazovka: Předvolby =================
    def _preset_table(self, items):
        cols = [("presets.col.name", 18, "left"),
                ("presets.col.freq", 16, "right"),
                ("presets.col.mode", 8, "center"),
                ("", 10, "center"),
                ("presets.col.note", 30, "left")]
        header = ft.Container(ft.Row([
            ft.Container(ft.Text(t(k) if k else "", size=11, color=T.DIM,
                                 weight=ft.FontWeight.W_600,
                                 text_align=_TALIGN[al]),
                         expand=w, alignment=_ALIGN[al],
                         padding=ft.Padding(10, 0, 10, 0))
            for k, w, al in cols], spacing=0),
            height=30, bgcolor=T.HEADER,
            border=ft.Border(bottom=ft.BorderSide(1, T.LINE)))
        rows = [header]
        for i, p in enumerate(items):
            rx = t("presets.rx_only") if p.rx_only else ""
            vals = [(p.name, "left", False, None),
                    (f"{p.freq/1_000_000:.5f}", "right", True, None),
                    (p.mode, "center", True, None),
                    (rx, "center", False, T.ERROR if rx else None),
                    (p.note or "", "left", False, T.DIM)]
            cells = [ft.Container(
                ft.Text(v, size=12, color=(col or T.TEXT),
                        font_family=(T.MONO if mono else None),
                        text_align=_TALIGN[al], no_wrap=True),
                expand=cols[j][1], alignment=_ALIGN[al],
                padding=ft.Padding(10, 0, 10, 0))
                for j, (v, al, mono, col) in enumerate(vals)]
            rows.append(ft.Container(ft.Row(cells, spacing=0), height=28,
                                     bgcolor=(T.LINE_SOFT if i % 2 else None)))
        return ft.Container(ft.Column(rows, spacing=0), bgcolor=T.PANEL,
                            border=ft.Border.all(1, T.LINE),
                            border_radius=T.RADIUS)

    def _show_presets(self):
        self.title_label.value = t("presets.title")
        content = [ft.Text(t("presets.intro"), color=T.DIM, size=13)]
        if self._radio_loaded():
            content.append(ft.Container(
                self._btn(t("presets.apply"), ft.Icons.SAVE_OUTLINED,
                          lambda e: self._apply_specs(presets.all_presets(),
                                                      t("what.presets"))),
                padding=ft.Padding(0, 8, 0, 4)))
        else:
            content.append(ft.Text(t("presets.need_image"), color=T.DIM,
                                   size=12))
        content.append(ft.Container(
            ft.Row([ft.Icon(ft.Icons.WARNING_AMBER, color=T.WARNING, size=18),
                    ft.Text(t("presets.pmr_warn"), color=T.WARNING, size=12,
                            expand=True)]),
            padding=ft.Padding(0, 8, 0, 10)))
        for title, items in presets.GROUPS.items():
            label = t(_PRESET_GROUP_KEY.get(title, "")) or title
            content.append(ft.Text(label, size=13, weight=ft.FontWeight.W_600,
                                   color=T.TEXT))
            content.append(ft.Container(height=4))
            content.append(self._preset_table(items))
            content.append(ft.Container(height=12))
        self.body.content = ft.Column(content, scroll=ft.ScrollMode.AUTO,
                                      expand=True)

    # ================= obrazovka: Repeatery =================
    def _show_repeaters(self):
        self.title_label.value = t("rep.title")
        content = [
            ft.Text(t("rep.intro"), color=T.DIM, size=13),
            ft.Container(
                self._btn(t("rep.download"), ft.Icons.CLOUD_DOWNLOAD_OUTLINED,
                          lambda e: self._fetch_repeaters()),
                padding=ft.Padding(0, 8, 0, 8)),
        ]
        if self.repeater_channels:
            content.append(ft.Text(t("rep.found", n=len(self.repeater_channels)),
                                   weight=ft.FontWeight.W_600, color=T.TEXT,
                                   size=13))
            if self._radio_loaded():
                content.append(ft.Container(
                    self._btn(t("rep.add"), ft.Icons.SAVE_OUTLINED,
                              lambda e: self._apply_specs(
                                  self.repeater_channels, t("what.repeaters")),
                              primary=False),
                    padding=ft.Padding(0, 4, 0, 8)))
            content.append(self._channel_table(self.repeater_channels))
        self.body.content = ft.Column(content, expand=True)

    def _fetch_repeaters(self):
        self._set_status(t("rep.downloading"))

        def work():
            res = repeaters.fetch_czech_repeaters(
                progress=lambda s, p: self._set_status(f"{s} ({p}%)"))
            if res.ok:
                self.repeater_channels = res.channels
                self._set_status(t("rep.downloaded", n=len(res.channels)))
            else:
                self.repeater_channels = []
                self._notify(t("rep.failed", err=res.error))
            if self._nav == NAV_REPEATERY:
                self._show_repeaters()
            self._safe_update()

        threading.Thread(target=work, daemon=True).start()

    # ================= obrazovka: O programu =================
    def _show_about(self):
        self.title_label.value = t("nav.about")
        self.body.content = ft.Column([
            ft.Text(f"{APP_NAME} {APP_VERSION}", size=16,
                    weight=ft.FontWeight.W_700, color=T.TEXT,
                    font_family=T.MONO),
            ft.Text(t("about.tagline"), color=T.TEXT, size=13),
            ft.Container(height=8),
            ft.Text(t("about.fork"), color=T.DIM, size=12),
            ft.Text(t("about.license"), color=T.DIM, size=12),
            ft.Container(height=10),
            self._btn(t("about.check_update"), ft.Icons.SYSTEM_UPDATE_ALT,
                      lambda e: self._start_update_check(manual=True),
                      primary=False),
        ], spacing=4)

    # ================= zápis do radia =================
    def _apply_specs(self, specs, what):
        if not self._radio_loaded() or not self.loaded_path:
            self._notify(t("act.need_image"))
            return
        try:
            written, warns = backend.apply_channels_to_radio(self.radio, specs)
            backend.save_radio(self.radio, self.loaded_path)
            self.channels, self.features = backend.read_channels(self.radio)
        except Exception as exc:
            traceback.print_exc()
            self._notify(t("act.write_error", err=exc))
            return
        msg = t("act.written", n=written, what=what,
                bak=os.path.basename(self.loaded_path) + ".bak")
        if warns:
            msg += t("act.skipped", n=len(warns))
        self._notify(msg)
        self._select_nav(NAV_KANALY)

    # ================= soubory =================
    def _pick_file(self):
        if self.file_picker is not None:
            try:
                self.file_picker.pick_files(dialog_title=t("app.open_image"),
                                            allowed_extensions=["img", "csv"],
                                            allow_multiple=False)
                return
            except Exception:
                pass
        self._notify(t("act.need_image"))

    def _on_file_picked(self, e):
        try:
            files = e.files or []
        except Exception:
            files = []
        if files:
            self.load_image(files[0].path)

    def load_image(self, path):
        if not path or not os.path.exists(path):
            self._notify(t("act.file_not_found", file=path))
            return
        try:
            self.radio = backend.open_image(path)
            self.channels, self.features = backend.read_channels(self.radio)
            self.loaded_path = path
            self._is_new = False
        except Exception as exc:
            traceback.print_exc()
            self._notify(t("act.load_error", err=exc))
            return
        used = len([c for c in self.channels if not c.empty])
        self._set_status(t("act.loaded",
                           radio=f"{self.radio.VENDOR} {self.radio.MODEL}",
                           n=used, file=os.path.basename(path)))
        self._select_nav(NAV_KANALY)

    # ================= aktualizace =================
    def _start_update_check(self, manual=False):
        if manual:
            self._set_status(t("upd.checking"))

        def work():
            info = updater.check_for_update(APP_VERSION)
            if info:
                self._update = info
                self._show_update_bar(info)
            elif manual:
                self._notify(t("upd.latest"))

        threading.Thread(target=work, daemon=True).start()

    def _show_update_bar(self, info):
        self.update_bar.content = ft.Row([
            ft.Icon(ft.Icons.SYSTEM_UPDATE_ALT, color=T.ACCENT, size=18),
            ft.Text(t("upd.available", v=info.version), color=T.TEXT, size=13,
                    expand=True),
            self._btn(t("upd.now"), ft.Icons.DOWNLOAD, lambda e: self._do_update()),
        ], vertical_alignment=ft.CrossAxisAlignment.CENTER)
        self.update_bar.bgcolor = T.ELEV
        self.update_bar.padding = ft.Padding(16, 8, 16, 8)
        self.update_bar.border = ft.Border(bottom=ft.BorderSide(1, T.LINE))
        self.update_bar.visible = True
        self._safe_update()

    def _do_update(self):
        info = self._update
        if not info:
            return
        self._set_status(t("upd.downloading", v=info.version))

        def work():
            try:
                from chirp import platform as chirp_platform
                dest = chirp_platform.get_platform().config_file("updates")
                path = updater.download_update(info, dest)
                self._notify(t("upd.downloaded", path=path))
            except Exception as exc:
                self._notify(t("upd.failed", err=exc))

        threading.Thread(target=work, daemon=True).start()


def main(page: ft.Page):
    ChirpOKApp(page)
