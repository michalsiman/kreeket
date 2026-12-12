# ChirpOK - moderní GUI (Flet) nad jádrem CHIRP
# Copyright (C) 2026 OK1SIM
# Licence: GPLv3 (viz COPYING). Fork projektu CHIRP (KK7DS a přispěvatelé).

"""Moderní uživatelské rozhraní ChirpOK postavené na Fletu (Material 3)."""

from __future__ import annotations

import os
import threading
import traceback

import flet as ft

from chirp.okui import APP_NAME, APP_VERSION, backend, presets, repeaters, updater

SEED = ft.Colors.TEAL

NAV_KANALY, NAV_RADIA, NAV_PREDVOLBY, NAV_REPEATERY, NAV_ABOUT = range(5)


class ChirpOKApp:
    def __init__(self, page: ft.Page):
        self.page = page
        self.radio = None
        self.features = None
        self.channels: list[backend.Channel] = []
        self.loaded_path: str | None = None
        self.repeater_channels: list[backend.Channel] = []
        self._update: updater.UpdateInfo | None = None

        self._build_shell()
        self._select_nav(NAV_KANALY)
        self._start_update_check()

    # ---- shell --------------------------------------------------------
    def _build_shell(self):
        page = self.page
        page.title = f"{APP_NAME} – programování radiostanic"
        page.theme_mode = ft.ThemeMode.SYSTEM
        page.theme = ft.Theme(color_scheme_seed=SEED, use_material3=True)
        page.dark_theme = ft.Theme(color_scheme_seed=SEED, use_material3=True)
        page.padding = 0

        self.status = ft.Text("Připraveno", size=12,
                              color=ft.Colors.ON_SURFACE_VARIANT)
        self.title_label = ft.Text("", size=22, weight=ft.FontWeight.BOLD)

        self.appbar = ft.AppBar(
            leading=ft.Icon(ft.Icons.SETTINGS_INPUT_ANTENNA),
            leading_width=56,
            title=ft.Text(APP_NAME, weight=ft.FontWeight.BOLD),
            center_title=False,
            bgcolor=ft.Colors.SURFACE_CONTAINER_HIGHEST,
            actions=[
                ft.IconButton(ft.Icons.FOLDER_OPEN,
                              tooltip="Otevřít obraz (.img)",
                              on_click=lambda e: self._pick_file()),
                ft.IconButton(ft.Icons.BRIGHTNESS_6,
                              tooltip="Světlý/tmavý režim",
                              on_click=self._toggle_theme),
            ],
        )
        page.appbar = self.appbar

        self.rail = ft.NavigationRail(
            selected_index=0,
            label_type=ft.NavigationRailLabelType.ALL,
            min_width=72,
            min_extended_width=180,
            group_alignment=-0.9,
            destinations=[
                ft.NavigationRailDestination(
                    icon=ft.Icons.LIST_ALT_OUTLINED,
                    selected_icon=ft.Icons.LIST_ALT, label="Kanály"),
                ft.NavigationRailDestination(
                    icon=ft.Icons.RADIO_OUTLINED,
                    selected_icon=ft.Icons.RADIO, label="Radia"),
                ft.NavigationRailDestination(
                    icon=ft.Icons.STAR_OUTLINE,
                    selected_icon=ft.Icons.STAR, label="Předvolby"),
                ft.NavigationRailDestination(
                    icon=ft.Icons.CELL_TOWER_OUTLINED,
                    selected_icon=ft.Icons.CELL_TOWER, label="Repeatery"),
                ft.NavigationRailDestination(
                    icon=ft.Icons.INFO_OUTLINE,
                    selected_icon=ft.Icons.INFO, label="O programu"),
            ],
            on_change=lambda e: self._select_nav(e.control.selected_index),
        )

        # banner aktualizace (skrytý, dokud není nová verze)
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
                            left=20, top=16, right=20, bottom=0)),
                        self.body,
                        ft.Container(self.status, padding=ft.Padding(
                            left=20, top=0, right=20, bottom=8)),
                    ],
                    expand=True, spacing=0),
            ],
            expand=True, spacing=0)
        page.add(self.layout)

        # FilePicker je ve Fletu 1.x služba (page.services)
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

    # ---- pomocné ------------------------------------------------------
    def _notify(self, msg: str):
        self._set_status(msg)
        try:
            self.page.open(ft.SnackBar(ft.Text(msg)))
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
        self.page.theme_mode = (
            ft.ThemeMode.DARK if self.page.theme_mode != ft.ThemeMode.DARK
            else ft.ThemeMode.LIGHT)
        self._safe_update()

    def _radio_loaded(self) -> bool:
        return self.radio is not None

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
    def _channel_table(self, chans: list[backend.Channel]) -> ft.Control:
        used = [c for c in chans if not c.empty]
        if not used:
            return ft.Text("Žádné obsazené kanály.",
                           color=ft.Colors.ON_SURFACE_VARIANT)
        rows = []
        for c in used:
            tx = "—" if c.duplex == "off" else ""
            rows.append(ft.DataRow(cells=[
                ft.DataCell(ft.Text(str(c.number))),
                ft.DataCell(ft.Text(c.name or "")),
                ft.DataCell(ft.Text(c.freq_mhz)),
                ft.DataCell(ft.Text(tx or (c.duplex or ""))),
                ft.DataCell(ft.Text(c.offset_mhz)),
                ft.DataCell(ft.Text(c.mode or "")),
                ft.DataCell(ft.Text(c.tmode or "")),
                ft.DataCell(ft.Text(
                    f"{c.rtone:g}" if c.tmode in ("Tone", "TSQL") else "")),
            ]))
        table = ft.DataTable(
            columns=[ft.DataColumn(ft.Text(h)) for h in
                     ("#", "Název", "RX [MHz]", "Dup/TX", "Offset",
                      "Mód", "Tón", "CTCSS")],
            rows=rows,
            heading_row_color=ft.Colors.SURFACE_CONTAINER_HIGHEST,
            column_spacing=22)
        return ft.Column([ft.Row([table], scroll=ft.ScrollMode.AUTO)],
                         scroll=ft.ScrollMode.AUTO, expand=True)

    def _show_channels(self):
        if not self._radio_loaded():
            self.title_label.value = "Kanály"
            self.body.content = ft.Column([
                ft.Text("Zatím není načtený žádný obraz radia.",
                        color=ft.Colors.ON_SURFACE_VARIANT),
                ft.Container(height=12),
                ft.FilledButton("Otevřít obraz (.img)",
                                icon=ft.Icons.FOLDER_OPEN,
                                on_click=lambda e: self._pick_file()),
            ])
            return
        used = [c for c in self.channels if not c.empty]
        self.title_label.value = (
            f"Kanály – {self.radio.VENDOR} {self.radio.MODEL} "
            f"({len(used)} obsazených)")
        self.body.content = self._channel_table(self.channels)

    # ---- obrazovka: Radia --------------------------------------------
    def _show_radios(self):
        self.title_label.value = "Podporovaná radia"
        models = backend.list_radio_models()
        items = [ft.ListTile(leading=ft.Icon(ft.Icons.RADIO),
                             title=ft.Text(m.label), dense=True)
                 for m in models]
        self.body.content = ft.Column(
            [ft.Text(f"Celkem {len(models)} modelů:",
                     color=ft.Colors.ON_SURFACE_VARIANT),
             ft.Column(items, scroll=ft.ScrollMode.AUTO, expand=True)],
            expand=True)

    # ---- obrazovka: Předvolby ----------------------------------------
    def _preset_group_card(self, title: str,
                           items: list[presets.PresetChannel]) -> ft.Control:
        rows = []
        for p in items:
            rx = "jen příjem" if p.rx_only else ""
            rows.append(ft.DataRow(cells=[
                ft.DataCell(ft.Text(p.name)),
                ft.DataCell(ft.Text(f"{p.freq / 1_000_000:.5f}")),
                ft.DataCell(ft.Text(p.mode)),
                ft.DataCell(ft.Text(rx, color=ft.Colors.ERROR if rx else None)),
                ft.DataCell(ft.Text(p.note or "")),
            ]))
        table = ft.DataTable(
            columns=[ft.DataColumn(ft.Text(h)) for h in
                     ("Název", "Frekvence [MHz]", "Mód", "", "Poznámka")],
            rows=rows, column_spacing=20,
            heading_row_color=ft.Colors.SURFACE_CONTAINER_HIGHEST)
        return ft.Card(ft.Container(
            ft.Column([ft.Text(title, weight=ft.FontWeight.BOLD, size=16),
                       ft.Row([table], scroll=ft.ScrollMode.AUTO)]),
            padding=16))

    def _show_presets(self):
        self.title_label.value = "Předvolby – sdílené kanály"
        content = [
            ft.Text("Sdílené VKV/UKV kanály a PMR446 k zapsání do radia.",
                    color=ft.Colors.ON_SURFACE_VARIANT),
            ft.Container(
                ft.Row([ft.Icon(ft.Icons.WARNING_AMBER, color=ft.Colors.ERROR),
                        ft.Text("PMR446 jsou jen pro poslech – na amatérské "
                                "radiostanici se na nich nesmí vysílat "
                                "(zapisují se s vypnutým vysíláním).",
                                color=ft.Colors.ERROR)]),
                padding=ft.Padding(left=0, top=4, right=0, bottom=8)),
        ]
        for title, items in presets.GROUPS.items():
            content.append(self._preset_group_card(title, items))
            content.append(ft.Container(height=10))

        apply_btn = ft.FilledButton(
            "Přidat do načteného radia a uložit",
            icon=ft.Icons.SAVE,
            on_click=lambda e: self._apply_specs(presets.all_presets(),
                                                 "předvolby"))
        if not self._radio_loaded():
            content.insert(1, ft.Text(
                "Nejdřív otevřete obraz radia (.img), pak půjde předvolby "
                "zapsat.", color=ft.Colors.ON_SURFACE_VARIANT))
        content.insert(1 if self._radio_loaded() else 2, apply_btn)
        self.body.content = ft.Column(content, scroll=ft.ScrollMode.AUTO,
                                      expand=True)

    # ---- obrazovka: Repeatery ----------------------------------------
    def _show_repeaters(self):
        self.title_label.value = "České repeatery"
        fetch_btn = ft.FilledButton(
            "Stáhnout české repeatery (RepeaterBook)",
            icon=ft.Icons.CLOUD_DOWNLOAD,
            on_click=lambda e: self._fetch_repeaters())
        content: list[ft.Control] = [
            ft.Text("Stáhne aktuální seznam českých repeaterů z RepeaterBooku "
                    "(přes zdroj CHIRP). Data se ukládají do mezipaměti.",
                    color=ft.Colors.ON_SURFACE_VARIANT),
            ft.Container(height=8),
            fetch_btn,
            ft.Container(height=12),
        ]
        if self.repeater_channels:
            content.append(ft.Text(f"Nalezeno {len(self.repeater_channels)} "
                                   f"repeaterů:", weight=ft.FontWeight.BOLD))
            if self._radio_loaded():
                content.append(ft.OutlinedButton(
                    "Přidat repeatery do načteného radia a uložit",
                    icon=ft.Icons.SAVE,
                    on_click=lambda e: self._apply_specs(
                        self.repeater_channels, "repeatery")))
            content.append(self._channel_table(self.repeater_channels))
        self.body.content = ft.Column(content, scroll=ft.ScrollMode.AUTO,
                                      expand=True)

    def _fetch_repeaters(self):
        self._set_status("Stahuji české repeatery…")

        def work():
            res = repeaters.fetch_czech_repeaters(
                progress=lambda s, p: self._set_status(f"Repeatery: {s} ({p}%)"))
            if res.ok:
                self.repeater_channels = res.channels
                self._set_status(f"Staženo {len(res.channels)} repeaterů.")
            else:
                self.repeater_channels = []
                self._notify(f"Repeatery se nepodařilo stáhnout: {res.error}")
            if self.rail.selected_index == NAV_REPEATERY:
                self._show_repeaters()
            self._safe_update()

        threading.Thread(target=work, daemon=True).start()

    # ---- obrazovka: O programu ---------------------------------------
    def _show_about(self):
        self.title_label.value = "O programu"
        self.body.content = ft.Column([
            ft.Text(f"{APP_NAME} {APP_VERSION}", size=18,
                    weight=ft.FontWeight.BOLD),
            ft.Text("Moderní programovací nástroj pro radioamatéry z ČR."),
            ft.Container(height=8),
            ft.Text("ChirpOK je fork projektu CHIRP "
                    "(https://chirpmyradio.com), autor Dan Smith (KK7DS) "
                    "a přispěvatelé CHIRP.",
                    color=ft.Colors.ON_SURFACE_VARIANT),
            ft.Text("Licence: GNU GPL v3 – viz soubor COPYING.",
                    color=ft.Colors.ON_SURFACE_VARIANT),
            ft.Container(height=8),
            ft.OutlinedButton("Zkontrolovat aktualizace",
                              icon=ft.Icons.SYSTEM_UPDATE,
                              on_click=lambda e: self._start_update_check(
                                  manual=True)),
        ], spacing=4)

    # ---- zápis předvoleb / repeaterů do radia ------------------------
    def _apply_specs(self, specs, label: str):
        if not self._radio_loaded():
            self._notify("Nejdřív otevřete obraz radia (.img).")
            return
        if not self.loaded_path:
            self._notify("Neznámá cesta k souboru – otevřete obraz znovu.")
            return
        try:
            written, warns = backend.apply_channels_to_radio(self.radio, specs)
            backend.save_radio(self.radio, self.loaded_path)
            self.channels, self.features = backend.read_channels(self.radio)
        except Exception as exc:
            traceback.print_exc()
            self._notify(f"Chyba při zápisu: {exc}")
            return
        msg = (f"Zapsáno {written} kanálů ({label}) a uloženo. "
               f"Záloha: {os.path.basename(self.loaded_path)}.bak")
        if warns:
            msg += f"  (přeskočeno {len(warns)})"
        self._notify(msg)
        self._select_nav(NAV_KANALY)

    # ---- práce se soubory --------------------------------------------
    def _pick_file(self):
        if self.file_picker is not None:
            try:
                self.file_picker.pick_files(
                    dialog_title="Vyberte obraz radia",
                    allowed_extensions=["img"], allow_multiple=False)
                return
            except Exception:
                pass
        self._notify("Výběr souboru není dostupný.")

    def _on_file_picked(self, e):
        try:
            files = e.files or []
        except Exception:
            files = []
        if files:
            self.load_image(files[0].path)

    def load_image(self, path: str):
        if not path or not os.path.exists(path):
            self._notify(f"Soubor nenalezen: {path}")
            return
        try:
            self.radio = backend.open_image(path)
            self.channels, self.features = backend.read_channels(self.radio)
            self.loaded_path = path
        except Exception as exc:
            traceback.print_exc()
            self._notify(f"Chyba při načítání: {exc}")
            return
        used = len([c for c in self.channels if not c.empty])
        self._set_status(f"Načteno: {self.radio.VENDOR} {self.radio.MODEL} – "
                         f"{used} kanálů ({os.path.basename(path)})")
        self._select_nav(NAV_KANALY)

    # ---- automatická aktualizace -------------------------------------
    def _start_update_check(self, manual: bool = False):
        if manual:
            self._set_status("Kontroluji aktualizace…")

        def work():
            info = updater.check_for_update(APP_VERSION)
            if info:
                self._update = info
                self._show_update_banner(info)
            elif manual:
                self._notify("Máte nejnovější verzi.")

        threading.Thread(target=work, daemon=True).start()

    def _show_update_banner(self, info: updater.UpdateInfo):
        self.update_banner.content = ft.Container(
            ft.Row([
                ft.Icon(ft.Icons.SYSTEM_UPDATE, color=ft.Colors.PRIMARY),
                ft.Text(f"K dispozici je nová verze {info.version}.",
                        weight=ft.FontWeight.BOLD),
                ft.FilledButton("Aktualizovat teď",
                                icon=ft.Icons.DOWNLOAD,
                                on_click=lambda e: self._do_update()),
            ], spacing=12),
            bgcolor=ft.Colors.SECONDARY_CONTAINER,
            padding=12, border_radius=10)
        self.update_banner.visible = True
        self._safe_update()

    def _do_update(self):
        info = self._update
        if not info:
            return
        self._set_status(f"Stahuji aktualizaci {info.version}…")

        def work():
            try:
                from chirp import platform as chirp_platform
                dest_dir = chirp_platform.get_platform().config_file("updates")
                path = updater.download_update(info, dest_dir)
                self._notify(f"Aktualizace stažena: {path}. "
                             f"Zavřete ChirpOK a soubor spusťte/nainstalujte.")
            except Exception as exc:
                self._notify(f"Aktualizace selhala: {exc}")

        threading.Thread(target=work, daemon=True).start()


def main(page: ft.Page):
    ChirpOKApp(page)
