# ChirpOK - moderní GUI (Flet) nad jádrem CHIRP
# Copyright (C) 2026 OK1SIM
# Licence: GPLv3 (viz COPYING). Fork projektu CHIRP (KK7DS a přispěvatelé).

"""Moderní uživatelské rozhraní ChirpOK postavené na Fletu (Material 3)."""

from __future__ import annotations

import os
import threading
import traceback

import flet as ft

from chirp.okui import (APP_NAME, APP_VERSION, backend, presets, repeaters,
                        updater, i18n)
from chirp.okui.i18n import t

SEED = ft.Colors.TEAL
RADIUS = 4  # malé zaoblení (ostřejší, modernější vzhled)

NAV_KANALY, NAV_RADIA, NAV_PREDVOLBY, NAV_REPEATERY, NAV_ABOUT = range(5)

_PRESET_GROUP_KEY = {
    "Sdílené VKV/UKV": "presets.group.vhf",
    "PMR446 (jen poslech)": "presets.group.pmr",
}


def _shape():
    return ft.RoundedRectangleBorder(radius=RADIUS)


def _btn_style():
    return ft.ButtonStyle(shape=_shape())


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

        i18n.load_saved_lang()
        self._build_shell()
        self._select_nav(NAV_KANALY)
        self._start_update_check()

    # ---- shell --------------------------------------------------------
    def _build_shell(self):
        page = self.page
        page.title = f"{APP_NAME} – {t('app.subtitle')}"
        page.theme_mode = ft.ThemeMode.DARK
        page.theme = ft.Theme(color_scheme_seed=SEED, use_material3=True,
                             visual_density=ft.VisualDensity.COMPACT)
        page.dark_theme = ft.Theme(color_scheme_seed=SEED, use_material3=True,
                                   visual_density=ft.VisualDensity.COMPACT)
        page.padding = 0
        try:
            icon_path = os.path.join(os.path.dirname(__file__), "assets",
                                     "icon.png")
            if os.path.exists(icon_path):
                page.window.icon = icon_path
        except Exception:
            pass

        self.status = ft.Text(t("status.ready"), size=12,
                              color=ft.Colors.ON_SURFACE_VARIANT)
        self.title_label = ft.Text("", size=20, weight=ft.FontWeight.W_700)

        self.appbar = ft.AppBar(
            leading=ft.Icon(ft.Icons.SETTINGS_INPUT_ANTENNA),
            leading_width=52,
            title=ft.Text(APP_NAME, weight=ft.FontWeight.W_700),
            center_title=False,
            toolbar_height=52,
            bgcolor="#13211F",
            color="#FFFFFF",
            actions=[
                ft.IconButton(ft.Icons.NOTE_ADD_OUTLINED,
                              tooltip=t("app.new"),
                              on_click=lambda e: self._new_list()),
                ft.IconButton(ft.Icons.FOLDER_OPEN,
                              tooltip=t("app.open_image"),
                              on_click=lambda e: self._pick_file()),
                ft.IconButton(ft.Icons.BRIGHTNESS_6,
                              tooltip=t("app.toggle_theme"),
                              on_click=self._toggle_theme),
                self._lang_menu(),
                ft.Container(width=8),
            ],
        )
        page.appbar = self.appbar

        self.rail = ft.NavigationRail(
            selected_index=0,
            label_type=ft.NavigationRailLabelType.ALL,
            min_width=76,
            group_alignment=-0.95,
            indicator_shape=_shape(),
            destinations=self._nav_destinations(),
            on_change=lambda e: self._select_nav(e.control.selected_index),
        )

        self.update_banner = ft.Container(visible=False, padding=ft.Padding(
            left=20, top=10, right=20, bottom=0))

        self.body = ft.Container(expand=True, padding=20)

        self.layout = ft.Row(
            [
                self.rail,
                ft.VerticalDivider(width=1),
                ft.Column(
                    [
                        self.update_banner,
                        ft.Container(self.title_label, padding=ft.Padding(
                            left=20, top=14, right=20, bottom=0)),
                        self.body,
                        ft.Container(self.status, padding=ft.Padding(
                            left=20, top=0, right=20, bottom=8)),
                    ],
                    expand=True, spacing=0),
            ],
            expand=True, spacing=0)
        page.add(self.layout)

        self.file_picker = ft.FilePicker(on_result=self._on_file_picked)
        placed = False
        for holder in ("services", "overlay"):
            container = getattr(page, holder, None)
            if container is not None:
                try:
                    container.append(self.file_picker)
                    placed = True
                    break
                except Exception:
                    continue
        if not placed:
            self.file_picker = None

    def _nav_destinations(self):
        return [
            ft.NavigationRailDestination(
                icon=ft.Icons.LIST_ALT_OUTLINED,
                selected_icon=ft.Icons.LIST_ALT, label=t("nav.channels")),
            ft.NavigationRailDestination(
                icon=ft.Icons.RADIO_OUTLINED,
                selected_icon=ft.Icons.RADIO, label=t("nav.radios")),
            ft.NavigationRailDestination(
                icon=ft.Icons.STAR_OUTLINE,
                selected_icon=ft.Icons.STAR, label=t("nav.presets")),
            ft.NavigationRailDestination(
                icon=ft.Icons.CELL_TOWER_OUTLINED,
                selected_icon=ft.Icons.CELL_TOWER, label=t("nav.repeaters")),
            ft.NavigationRailDestination(
                icon=ft.Icons.INFO_OUTLINE,
                selected_icon=ft.Icons.INFO, label=t("nav.about")),
        ]

    def _lang_menu(self):
        items = []
        for code, name in i18n.LANGS.items():
            items.append(ft.PopupMenuItem(
                content=name,
                on_click=lambda e, c=code: self._set_language(c)))
        return ft.PopupMenuButton(
            icon=ft.Icons.LANGUAGE, tooltip=t("app.language"), items=items)

    # ---- jazyk --------------------------------------------------------
    def _set_language(self, code: str):
        i18n.set_lang(code)
        self.page.title = f"{APP_NAME} – {t('app.subtitle')}"
        # překreslit navigaci
        self.rail.destinations = self._nav_destinations()
        # tooltipy app baru
        try:
            self.appbar.actions[0].tooltip = t("app.new")
            self.appbar.actions[1].tooltip = t("app.open_image")
            self.appbar.actions[2].tooltip = t("app.toggle_theme")
            self.appbar.actions[3].tooltip = t("app.language")
        except Exception:
            pass
        self.status.value = t("status.ready")
        self._select_nav(self.rail.selected_index)

    # ---- pomocné ------------------------------------------------------
    def _notify(self, msg: str):
        self._set_status(msg)
        try:
            self.page.open(ft.SnackBar(ft.Text(msg),
                                       shape=_shape()))
        except Exception:
            pass

    def _set_status(self, text: str):
        self.status.value = text
        self._safe_update()

    def _safe_update(self):
        try:
            self.page.update()
        except Exception:
            pass

    def _toggle_theme(self, e=None):
        is_dark = self.page.theme_mode != ft.ThemeMode.DARK
        self.page.theme_mode = (ft.ThemeMode.DARK if is_dark
                                else ft.ThemeMode.LIGHT)
        self._apply_appbar_color(is_dark)
        self._safe_update()

    def _apply_appbar_color(self, is_dark: bool):
        # Horní lišta musí ladit s režimem (jinak zůstane světlá v tmavém).
        self.appbar.bgcolor = ("#13211F" if is_dark else "#E7F2F0")
        self.appbar.color = ("#FFFFFF" if is_dark else "#0B2B28")

    def _radio_loaded(self) -> bool:
        return self.radio is not None

    def _filled(self, text, icon, on_click):
        return ft.FilledButton(text, icon=icon, on_click=on_click,
                               style=_btn_style())

    def _outlined(self, text, icon, on_click):
        return ft.OutlinedButton(text, icon=icon, on_click=on_click,
                                 style=_btn_style())

    def _card(self, content):
        return ft.Card(content, shape=_shape(), elevation=1)

    # ---- navigace -----------------------------------------------------
    def _select_nav(self, index: int):
        self.rail.selected_index = index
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
        self._safe_update()

    # ---- obrazovka: Kanály -------------------------------------------
    MAX_ROWS = 400

    def _channel_table(self, chans: list[backend.Channel],
                       show_empty: bool = True) -> ft.Control:
        shown = chans if show_empty else [c for c in chans if not c.empty]
        total = len(shown)
        if total == 0:
            return ft.Text(t("ch.none_used"),
                           color=ft.Colors.ON_SURFACE_VARIANT)
        dim = ft.Colors.ON_SURFACE_VARIANT
        rows = []
        for c in shown[:self.MAX_ROWS]:
            if c.empty:
                rows.append(ft.DataRow(cells=[
                    ft.DataCell(ft.Text(str(c.number), color=dim)),
                    ft.DataCell(ft.Text("—", color=dim)),
                    *[ft.DataCell(ft.Text("")) for _ in range(6)],
                ]))
                continue
            txcol = "—" if c.duplex == "off" else (c.duplex or "")
            rows.append(ft.DataRow(cells=[
                ft.DataCell(ft.Text(str(c.number))),
                ft.DataCell(ft.Text(c.name or "")),
                ft.DataCell(ft.Text(c.freq_mhz)),
                ft.DataCell(ft.Text(txcol)),
                ft.DataCell(ft.Text(c.offset_mhz)),
                ft.DataCell(ft.Text(c.mode or "")),
                ft.DataCell(ft.Text(c.tmode or "")),
                ft.DataCell(ft.Text(
                    f"{c.rtone:g}" if c.tmode in ("Tone", "TSQL") else "")),
            ]))
        cols = ["ch.col.num", "ch.col.name", "ch.col.rx", "ch.col.duptx",
                "ch.col.offset", "ch.col.mode", "ch.col.tone", "ch.col.ctcss"]
        table = ft.DataTable(
            columns=[ft.DataColumn(ft.Text(t(k))) for k in cols],
            rows=rows,
            heading_row_color=ft.Colors.SURFACE_CONTAINER_HIGHEST,
            border_radius=RADIUS, column_spacing=20,
            data_row_min_height=34, data_row_max_height=38)
        inner = [ft.Row([table], scroll=ft.ScrollMode.AUTO)]
        if total > self.MAX_ROWS:
            inner.append(ft.Container(
                ft.Text(t("ch.more", n=total - self.MAX_ROWS,
                          shown=self.MAX_ROWS), color=dim), padding=8))
        return ft.Column(inner, scroll=ft.ScrollMode.AUTO, expand=True)

    def _show_channels(self):
        if not self._radio_loaded():
            self.title_label.value = t("nav.channels")
            self.body.content = ft.Column([
                ft.Text(t("ch.none_loaded"),
                        color=ft.Colors.ON_SURFACE_VARIANT),
                ft.Container(height=12),
                self._filled(t("app.open_image"), ft.Icons.FOLDER_OPEN,
                             lambda e: self._pick_file()),
            ])
            return
        used = [c for c in self.channels if not c.empty]
        if self._is_new:
            self.title_label.value = t("ch.new_title", n=len(self.channels))
        else:
            self.title_label.value = t(
                "ch.title", radio=f"{self.radio.VENDOR} {self.radio.MODEL}",
                n=len(used))
        toggle = ft.Switch(label=t("ch.show_empty"), value=self._show_empty,
                           on_change=self._on_toggle_empty)
        self.body.content = ft.Column([
            ft.Row([toggle]),
            self._channel_table(self.channels, self._show_empty),
        ], expand=True, spacing=6)

    def _on_toggle_empty(self, e):
        self._show_empty = bool(e.control.value)
        self._show_channels()
        self._safe_update()

    def _new_list(self):
        try:
            self.radio = backend.new_csv()
            self.channels, self.features = backend.read_channels(self.radio)
            self._is_new = True
            default_dir = os.path.expanduser("~/ChirpOK")
            os.makedirs(default_dir, exist_ok=True)
            self.loaded_path = os.path.join(default_dir, "Untitled.csv")
        except Exception as exc:
            traceback.print_exc()
            self._notify(t("act.load_error", err=exc))
            return
        self._notify(t("act.new_created",
                       file=os.path.basename(self.loaded_path)))
        self._select_nav(NAV_KANALY)

    # ---- obrazovka: Radia (s fulltextem) -----------------------------
    def _show_radios(self):
        self.title_label.value = t("radios.title")
        if self._all_models is None:
            self._all_models = backend.list_radio_models()

        self.radio_list = ft.Column(scroll=ft.ScrollMode.AUTO, expand=True,
                                    spacing=0)
        search = ft.TextField(
            hint_text="Hledat…  (např. Baofeng UV-5R)",
            prefix_icon=ft.Icons.SEARCH, dense=True, value=self._radio_filter,
            border_radius=RADIUS, on_change=self._on_radio_search)
        self.radio_count = ft.Text("", color=ft.Colors.ON_SURFACE_VARIANT)
        self._render_radio_list()
        self.body.content = ft.Column([
            search,
            ft.Container(self.radio_count, padding=ft.Padding(0, 6, 0, 6)),
            self.radio_list,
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
        # Omezíme vykreslení na rozumný počet (výkon); fulltext zúží sám.
        shown = models[:400]
        self.radio_list.controls = [
            ft.ListTile(
                # místo pro budoucí fotku radia (jako instalátor meshcore.io)
                leading=ft.Icon(ft.Icons.RADIO),
                title=ft.Text(m.label), dense=True)
            for m in shown
        ]
        if len(models) > len(shown):
            self.radio_list.controls.append(ft.Container(
                ft.Text(f"… a dalších {len(models) - len(shown)} "
                        f"(zužte hledáním)",
                        color=ft.Colors.ON_SURFACE_VARIANT),
                padding=8))

    # ---- obrazovka: Předvolby ----------------------------------------
    def _preset_group_card(self, title: str,
                           items: list[presets.PresetChannel]) -> ft.Control:
        rows = []
        for p in items:
            rx = t("presets.rx_only") if p.rx_only else ""
            rows.append(ft.DataRow(cells=[
                ft.DataCell(ft.Text(p.name)),
                ft.DataCell(ft.Text(f"{p.freq / 1_000_000:.5f}")),
                ft.DataCell(ft.Text(p.mode)),
                ft.DataCell(ft.Text(rx, color=ft.Colors.ERROR if rx else None)),
                ft.DataCell(ft.Text(p.note or "")),
            ]))
        cols = ["presets.col.name", "presets.col.freq", "presets.col.mode",
                "", "presets.col.note"]
        table = ft.DataTable(
            columns=[ft.DataColumn(ft.Text(t(k) if k else "")) for k in cols],
            rows=rows, column_spacing=18, border_radius=RADIUS,
            data_row_min_height=34, data_row_max_height=38,
            heading_row_color=ft.Colors.SURFACE_CONTAINER_HIGHEST)
        return self._card(ft.Container(
            ft.Column([ft.Text(title, weight=ft.FontWeight.W_700, size=15),
                       ft.Row([table], scroll=ft.ScrollMode.AUTO)]),
            padding=14))

    def _show_presets(self):
        self.title_label.value = t("presets.title")
        content: list[ft.Control] = [
            ft.Text(t("presets.intro"), color=ft.Colors.ON_SURFACE_VARIANT),
        ]
        if self._radio_loaded():
            content.append(self._filled(
                t("presets.apply"), ft.Icons.SAVE,
                lambda e: self._apply_specs(presets.all_presets(),
                                            t("what.presets"))))
        else:
            content.append(ft.Text(t("presets.need_image"),
                                   color=ft.Colors.ON_SURFACE_VARIANT))
        content.append(ft.Container(
            ft.Row([ft.Icon(ft.Icons.WARNING_AMBER, color=ft.Colors.ERROR,
                            size=20),
                    ft.Text(t("presets.pmr_warn"), color=ft.Colors.ERROR,
                            expand=True)]),
            padding=ft.Padding(0, 6, 0, 8)))
        for title, items in presets.GROUPS.items():
            label = t(_PRESET_GROUP_KEY.get(title, "")) or title
            content.append(self._preset_group_card(label, items))
            content.append(ft.Container(height=10))
        self.body.content = ft.Column(content, scroll=ft.ScrollMode.AUTO,
                                      expand=True)

    # ---- obrazovka: Repeatery ----------------------------------------
    def _show_repeaters(self):
        self.title_label.value = t("rep.title")
        content: list[ft.Control] = [
            ft.Text(t("rep.intro"), color=ft.Colors.ON_SURFACE_VARIANT),
            ft.Container(height=8),
            self._filled(t("rep.download"), ft.Icons.CLOUD_DOWNLOAD,
                         lambda e: self._fetch_repeaters()),
            ft.Container(height=12),
        ]
        if self.repeater_channels:
            content.append(ft.Text(t("rep.found", n=len(self.repeater_channels)),
                                   weight=ft.FontWeight.W_700))
            if self._radio_loaded():
                content.append(self._outlined(
                    t("rep.add"), ft.Icons.SAVE,
                    lambda e: self._apply_specs(self.repeater_channels,
                                                t("what.repeaters"))))
            content.append(self._channel_table(self.repeater_channels))
        self.body.content = ft.Column(content, scroll=ft.ScrollMode.AUTO,
                                      expand=True)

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
            if self.rail.selected_index == NAV_REPEATERY:
                self._show_repeaters()
            self._safe_update()

        threading.Thread(target=work, daemon=True).start()

    # ---- obrazovka: O programu ---------------------------------------
    def _show_about(self):
        self.title_label.value = t("nav.about")
        self.body.content = ft.Column([
            ft.Text(f"{APP_NAME} {APP_VERSION}", size=18,
                    weight=ft.FontWeight.W_700),
            ft.Text(t("about.tagline")),
            ft.Container(height=8),
            ft.Text(t("about.fork"), color=ft.Colors.ON_SURFACE_VARIANT),
            ft.Text(t("about.license"), color=ft.Colors.ON_SURFACE_VARIANT),
            ft.Container(height=8),
            self._outlined(t("about.check_update"), ft.Icons.SYSTEM_UPDATE,
                           lambda e: self._start_update_check(manual=True)),
        ], spacing=4)

    # ---- zápis předvoleb / repeaterů do radia ------------------------
    def _apply_specs(self, specs, what: str):
        if not self._radio_loaded():
            self._notify(t("act.need_image"))
            return
        if not self.loaded_path:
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

    # ---- práce se soubory --------------------------------------------
    def _pick_file(self):
        if self.file_picker is not None:
            try:
                self.file_picker.pick_files(
                    dialog_title=t("app.open_image"),
                    allowed_extensions=["img"], allow_multiple=False)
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

    def load_image(self, path: str):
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

    # ---- automatická aktualizace -------------------------------------
    def _start_update_check(self, manual: bool = False):
        if manual:
            self._set_status(t("upd.checking"))

        def work():
            info = updater.check_for_update(APP_VERSION)
            if info:
                self._update = info
                self._show_update_banner(info)
            elif manual:
                self._notify(t("upd.latest"))

        threading.Thread(target=work, daemon=True).start()

    def _show_update_banner(self, info: updater.UpdateInfo):
        self.update_banner.content = ft.Container(
            ft.Row([
                ft.Icon(ft.Icons.SYSTEM_UPDATE, color=ft.Colors.PRIMARY),
                ft.Text(t("upd.available", v=info.version),
                        weight=ft.FontWeight.W_700, expand=True),
                self._filled(t("upd.now"), ft.Icons.DOWNLOAD,
                             lambda e: self._do_update()),
            ], spacing=12),
            bgcolor=ft.Colors.SECONDARY_CONTAINER,
            padding=12, border_radius=RADIUS)
        self.update_banner.visible = True
        self._safe_update()

    def _do_update(self):
        info = self._update
        if not info:
            return
        self._set_status(t("upd.downloading", v=info.version))

        def work():
            try:
                from chirp import platform as chirp_platform
                dest_dir = chirp_platform.get_platform().config_file("updates")
                path = updater.download_update(info, dest_dir)
                self._notify(t("upd.downloaded", path=path))
            except Exception as exc:
                self._notify(t("upd.failed", err=exc))

        threading.Thread(target=work, daemon=True).start()


def main(page: ft.Page):
    ChirpOKApp(page)
