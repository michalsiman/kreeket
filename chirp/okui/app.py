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

ROW_H = 34       # výška řádku tabulky (px) - nutná pro virtualizaci ListView
ACT_W = 74       # šířka koncového sloupce pro akce (✓/✕)
EDIT_CTRL_H = 28  # výška editačních polí v řádku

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
        self._selected: set[int] = set()     # vybraná čísla pamětí
        self._editing_num: int | None = None  # právě editovaný řádek (inline)
        self._edit_ctrls: dict = {}          # ovládací prvky editace

        i18n.load_saved_lang()
        T.load_saved()
        self._build_shell()
        self._select_nav(NAV_KANALY)
        self._start_update_check()

    # ================= shell =================
    def _build_shell(self):
        page = self.page
        page.title = f"{APP_NAME} – {t('app.subtitle')}"
        page.theme_mode = (ft.ThemeMode.LIGHT if T.mode == "light"
                           else ft.ThemeMode.DARK)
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
    def _spinner(self, label):
        return ft.Container(
            ft.Column([
                ft.ProgressRing(width=30, height=30, stroke_width=3,
                                color=T.ACCENT),
                ft.Text(label, size=12, color=T.DIM, font_family=T.MONO),
            ], horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=12),
            alignment=ft.Alignment.CENTER, expand=True)

    def _table_header(self, interactive=False):
        cells = [ft.Text(t(k), size=11, color=T.DIM, weight=ft.FontWeight.W_600,
                         text_align=_TALIGN[al], no_wrap=True, expand=w)
                 for k, w, al, _m in CH_COLS]
        if interactive:
            cells.append(ft.Container(width=ACT_W))
        return ft.Container(
            ft.Row(cells, spacing=14), height=32, bgcolor=T.HEADER,
            padding=ft.Padding(14, 0, 14, 0),
            border=ft.Border(bottom=ft.BorderSide(1, T.LINE)))

    def _row_texts(self, c):
        if c.empty:
            vals = [str(c.number), "—", "", "", "", "", "", ""]
        else:
            tx = "—" if c.duplex == "off" else (c.duplex or "")
            ctcss = f"{c.rtone:g}" if c.tmode in ("Tone", "TSQL") else ""
            vals = [str(c.number), c.name or "", c.freq_mhz, tx, c.offset_mhz,
                    c.mode or "", c.tmode or "", ctcss]
        out = []
        for i, (_k, w, al, mono) in enumerate(CH_COLS):
            out.append(ft.Text(
                vals[i], size=13, expand=w, no_wrap=True,
                text_align=_TALIGN[al],
                color=(T.FAINT if c.empty else T.TEXT),
                font_family=(T.MONO if mono else None)))
        return out

    def _display_row(self, c, zebra, interactive):
        selected = interactive and c.number in self._selected
        bg = T.ACCENT_BG if selected else (T.LINE_SOFT if zebra else None)
        cells = self._row_texts(c)
        if interactive:
            cells = cells + [ft.Container(width=ACT_W)]
        row = ft.Container(
            ft.Row(cells, spacing=14),
            height=ROW_H, bgcolor=bg, padding=ft.Padding(14, 0, 14, 0),
            border=ft.Border(
                left=ft.BorderSide(2, T.ACCENT if selected else "#00000000"),
                bottom=ft.BorderSide(1, T.LINE_SOFT)))
        if not interactive:
            return row

        def on_enter(e, r=row, sel=selected):
            if not sel:
                r.bgcolor = T.HOVER
                r.update()

        def on_exit(e, r=row, base=bg, sel=selected):
            if not sel:
                r.bgcolor = base
                r.update()

        return ft.GestureDetector(
            content=row, on_enter=on_enter, on_exit=on_exit,
            on_tap=lambda e, n=c.number: self._toggle_select(n),
            on_double_tap=lambda e, n=c.number: self._start_edit(n))

    def _edit_row(self, c):
        modes = list(getattr(self.features, "valid_modes", None)
                     or ["FM", "NFM", "AM"])

        def dd(options, value, w):
            return ft.Dropdown(
                value=(value or ""), expand=w, text_size=12, height=EDIT_CTRL_H,
                options=[ft.DropdownOption(key=o, text=(o or "—"))
                         for o in options],
                content_padding=ft.Padding(6, 0, 2, 0))

        def tf(value, w, align="left"):
            return ft.TextField(
                value=value, expand=w, text_size=12, height=EDIT_CTRL_H,
                content_padding=ft.Padding(6, 0, 6, 0),
                text_vertical_align=ft.VerticalAlignment.CENTER,
                text_align=_TALIGN[align], border_color=T.LINE)

        name = tf(c.name or "", CH_COLS[1][1])
        rx = tf(c.freq_mhz, CH_COLS[2][1], "right")
        dup = dd(["", "+", "-", "off"], c.duplex, CH_COLS[3][1])
        off = tf(c.offset_mhz, CH_COLS[4][1], "right")
        mode = dd(modes, c.mode, CH_COLS[5][1])
        tone = dd(["", "Tone", "TSQL"], c.tmode, CH_COLS[6][1])
        ctc = tf(f"{c.rtone:g}" if c.tmode in ("Tone", "TSQL") else "",
                 CH_COLS[7][1], "right")
        self._edit_ctrls = {"name": name, "rx": rx, "dup": dup, "off": off,
                            "mode": mode, "tone": tone, "ctc": ctc}
        num = ft.Text(str(c.number), size=13, expand=CH_COLS[0][1], no_wrap=True,
                      text_align=_TALIGN["right"], font_family=T.MONO,
                      color=T.ACCENT)
        actions = ft.Container(
            ft.Row([
                ft.IconButton(ft.Icons.CHECK, icon_size=18, icon_color=T.OK,
                              padding=0, tooltip=t("edit.save"),
                              on_click=lambda e: self._save_edit()),
                ft.IconButton(ft.Icons.CLOSE, icon_size=18, icon_color=T.DIM,
                              padding=0, tooltip=t("edit.cancel"),
                              on_click=lambda e: self._cancel_edit()),
            ], spacing=0, alignment=ft.MainAxisAlignment.END),
            width=ACT_W)
        row = ft.Row([num, name, rx, dup, off, mode, tone, ctc, actions],
                     spacing=14, vertical_alignment=ft.CrossAxisAlignment.CENTER)
        return ft.Container(
            row, height=ROW_H, bgcolor=T.ELEV, padding=ft.Padding(14, 0, 14, 0),
            border=ft.Border(left=ft.BorderSide(2, T.ACCENT),
                             bottom=ft.BorderSide(1, T.LINE)))

    def _channel_table(self, chans, show_empty=True, interactive=False):
        shown = chans if show_empty else [c for c in chans if not c.empty]
        if not shown:
            return ft.Container(
                ft.Text(t("ch.none_used"), color=T.DIM, font_family=T.MONO),
                padding=12)
        lv = ft.ListView(expand=True, spacing=0,
                         build_controls_on_demand=True,
                         cache_extent=900, item_extent=ROW_H)
        for i, c in enumerate(shown):
            if interactive and c.number == self._editing_num:
                lv.controls.append(self._edit_row(c))
            else:
                lv.controls.append(
                    self._display_row(c, bool(i % 2), interactive))
        return ft.Container(
            ft.Column([self._table_header(interactive), lv], spacing=0,
                      expand=True),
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
        # Okamžitě přepnout a ukázat kolečko; tabulku dopočítat na pozadí.
        self.body.content = self._spinner(t("ed.loading"))
        self._safe_update()
        self.page.run_thread(self._render_channels)

    def _render_channels(self):
        if not self._radio_loaded():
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

        def tb(icon, key, cb):
            return ft.TextButton(
                content=ft.Row([ft.Icon(icon, size=16, color=T.TEXT),
                                ft.Text(t(key), size=12, color=T.TEXT)],
                               spacing=5, tight=True),
                on_click=lambda e: cb(),
                style=ft.ButtonStyle(
                    shape=_shape(), padding=ft.Padding(10, 6, 10, 6),
                    bgcolor=T.ELEV))

        toolbar = ft.Row([
            tb(ft.Icons.EDIT_OUTLINED, "ed.edit", self._edit_selected),
            tb(ft.Icons.ARROW_UPWARD, "ed.move_up", lambda: self._move_sel(-1)),
            tb(ft.Icons.ARROW_DOWNWARD, "ed.move_down",
               lambda: self._move_sel(1)),
            tb(ft.Icons.ADD, "ed.insert", self._insert_sel),
            tb(ft.Icons.DELETE_OUTLINE, "ed.delete", self._delete_sel),
            tb(ft.Icons.BACKSPACE_OUTLINED, "ed.erase", self._erase_sel),
            ft.Container(expand=True),
            ft.Text(t("ed.selected", n=len(self._selected)), size=12,
                    color=T.DIM, font_family=T.MONO),
            tb(ft.Icons.CLOSE, "ed.clear_sel", self._clear_sel),
        ], spacing=4, vertical_alignment=ft.CrossAxisAlignment.CENTER)

        top = ft.Row([toggle, ft.Container(expand=True),
                      ft.Text(t("ed.hint"), size=11, color=T.FAINT)],
                     vertical_alignment=ft.CrossAxisAlignment.CENTER)

        self.body.content = ft.Column([
            top,
            ft.Container(toolbar, padding=ft.Padding(0, 6, 0, 8)),
            self._channel_table(self.channels, self._show_empty,
                                 interactive=True),
        ], expand=True, spacing=0)
        self._safe_update()

    def _on_toggle_empty(self, e):
        self._show_empty = bool(e.control.value)
        self._render_channels()

    # ---- výběr řádků ----
    def _toggle_select(self, num):
        if num in self._selected:
            self._selected.discard(num)
        else:
            self._selected.add(num)
        self._render_channels()

    def _clear_sel(self):
        self._selected = set()
        self._render_channels()

    # ---- inline editace ----
    def _edit_selected(self):
        if not self._require_sel():
            return
        self._start_edit(min(self._selected))

    def _start_edit(self, num):
        self._editing_num = num
        self._render_channels()

    def _cancel_edit(self):
        self._editing_num = None
        self._edit_ctrls = {}
        self._render_channels()

    @staticmethod
    def _parse_mhz(s):
        s = (s or "").strip().replace(",", ".")
        if not s:
            return None
        return int(round(float(s) * 1_000_000))

    def _save_edit(self):
        num = self._editing_num
        if num is None:
            return
        c = self._edit_ctrls
        try:
            freq = self._parse_mhz(c["rx"].value)
        except ValueError:
            self._notify(t("ed.bad_freq"))
            return
        if freq is None:
            backend.delete_channel(self.radio, num)
        else:
            try:
                off = self._parse_mhz(c["off"].value) or 0
            except ValueError:
                off = 0
            try:
                tone = float((c["ctc"].value or "88.5").replace(",", "."))
            except ValueError:
                tone = 88.5
            chan = backend.Channel(
                number=num, name=c["name"].value or "", freq=freq,
                duplex=c["dup"].value or "", offset=off,
                mode=c["mode"].value or "FM", tmode=c["tone"].value or "",
                rtone=tone, ctone=tone)
            ok, warn = backend.set_channel(self.radio, num, chan)
            if not ok:
                self._notify(warn or t("ed.bad_freq"))
                return
        self._persist_reload(notify=t("ed.saved", n=num), clear_edit=True)

    # ---- blokové operace ----
    def _persist_reload(self, notify=None, clear_edit=False):
        backend.save_radio(self.radio, self.loaded_path)
        self.channels, self.features = backend.read_channels(self.radio)
        if clear_edit:
            self._editing_num = None
            self._edit_ctrls = {}
        if notify:
            self._notify(notify)
        self._render_channels()

    def _require_sel(self):
        if not self._selected:
            self._notify(t("ed.need_sel"))
            return False
        return True

    def _move_sel(self, delta):
        if not self._require_sel():
            return
        new_sel, moved = backend.move_block(self.radio, self._selected, delta)
        if moved:
            self._selected = new_sel
            self._persist_reload()

    def _insert_sel(self):
        if not self._require_sel():
            return
        at = min(self._selected)
        count = len(self._selected)
        backend.insert_blanks(self.radio, at, count)
        self._selected = set(range(at, at + count))
        self._persist_reload()

    def _delete_sel(self):
        if not self._require_sel():
            return
        backend.delete_shift_up(self.radio, self._selected)
        self._selected = set()
        self._persist_reload()

    def _erase_sel(self):
        if not self._require_sel():
            return
        backend.erase_in_place(self.radio, self._selected)
        self._persist_reload()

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
