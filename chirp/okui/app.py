# ChirpOK - moderní GUI (Flet) nad jádrem CHIRP
# Copyright (C) 2026 OK1SIM
# Licence: GPLv3 (viz COPYING). Fork projektu CHIRP (KK7DS a přispěvatelé).

"""Moderní uživatelské rozhraní ChirpOK postavené na Fletu (Material 3)."""

from __future__ import annotations

import os
import traceback

import flet as ft

from chirp.okui import APP_NAME, APP_VERSION, backend

# Barva značky ChirpOK (OK = český prefix) - teplá zelenomodrá
SEED = ft.Colors.TEAL


class ChirpOKApp:
    def __init__(self, page: ft.Page):
        self.page = page
        self.radio = None
        self.features = None
        self.channels: list[backend.Channel] = []

        self._build_shell()
        self._show_welcome()

    # ---- základní vzhled / shell -------------------------------------
    def _build_shell(self):
        page = self.page
        page.title = f"{APP_NAME} – programování radiostanic"
        page.theme_mode = ft.ThemeMode.SYSTEM
        page.theme = ft.Theme(color_scheme_seed=SEED, use_material3=True)
        page.dark_theme = ft.Theme(color_scheme_seed=SEED, use_material3=True)
        page.padding = 0

        self.status = ft.Text("Připraveno", size=12,
                              color=ft.Colors.ON_SURFACE_VARIANT)
        self.title_label = ft.Text("Vítejte v ChirpOK", size=22,
                                   weight=ft.FontWeight.BOLD)

        # horní lišta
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
                ft.IconButton(ft.Icons.INFO_OUTLINE,
                              tooltip="O programu",
                              on_click=lambda e: self._select_nav(2)),
            ],
        )
        page.appbar = self.appbar

        # levý navigační panel
        self.rail = ft.NavigationRail(
            selected_index=0,
            label_type=ft.NavigationRailLabelType.ALL,
            min_width=72,
            min_extended_width=180,
            group_alignment=-0.9,
            destinations=[
                ft.NavigationRailDestination(
                    icon=ft.Icons.LIST_ALT_OUTLINED,
                    selected_icon=ft.Icons.LIST_ALT,
                    label="Kanály"),
                ft.NavigationRailDestination(
                    icon=ft.Icons.RADIO_OUTLINED,
                    selected_icon=ft.Icons.RADIO,
                    label="Radia"),
                ft.NavigationRailDestination(
                    icon=ft.Icons.INFO_OUTLINE,
                    selected_icon=ft.Icons.INFO,
                    label="O programu"),
            ],
            on_change=lambda e: self._select_nav(e.control.selected_index),
        )

        # hlavní obsah
        self.body = ft.Container(expand=True, padding=20)

        self.layout = ft.Row(
            [
                self.rail,
                ft.VerticalDivider(width=1),
                ft.Column(
                    [
                        ft.Container(self.title_label, padding=ft.Padding(
                            left=20, top=16, right=20, bottom=0)),
                        self.body,
                        ft.Container(self.status, padding=ft.Padding(
                            left=20, top=0, right=20, bottom=8)),
                    ],
                    expand=True,
                    spacing=0,
                ),
            ],
            expand=True,
            spacing=0,
        )
        page.add(self.layout)

        # výběr souboru - ve Fletu 1.x je FilePicker služba (page.services)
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

    # ---- navigace -----------------------------------------------------
    def _select_nav(self, index: int):
        self.rail.selected_index = index
        if index == 0:
            self._show_channels()
        elif index == 1:
            self._show_radios()
        else:
            self._show_about()
        self.page.update()

    def _toggle_theme(self, e=None):
        self.page.theme_mode = (
            ft.ThemeMode.DARK
            if self.page.theme_mode != ft.ThemeMode.DARK
            else ft.ThemeMode.LIGHT)
        self.page.update()

    def _set_status(self, text: str):
        self.status.value = text
        self.page.update()

    # ---- obrazovky ----------------------------------------------------
    def _show_welcome(self):
        self.title_label.value = "Vítejte v ChirpOK"
        self.body.content = ft.Column(
            [
                ft.Text("Moderní programování radiostanic pro OK radioamatéry.",
                        size=15, color=ft.Colors.ON_SURFACE_VARIANT),
                ft.Container(height=12),
                ft.FilledButton(
                    "Otevřít obraz radia (.img)",
                    icon=ft.Icons.FOLDER_OPEN,
                    on_click=lambda e: self._pick_file()),
                ft.Container(height=20),
                ft.Card(
                    content=ft.Container(
                        ft.Column([
                            ft.Text("Postaveno na jádru CHIRP",
                                    weight=ft.FontWeight.BOLD),
                            ft.Text(f"Podporováno {len(backend.list_vendors())} "
                                    f"výrobců radií.",
                                    color=ft.Colors.ON_SURFACE_VARIANT),
                        ], spacing=4),
                        padding=16, width=360),
                ),
            ],
            spacing=4,
        )
        self.page.update()

    def _show_channels(self):
        if not self.channels:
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
        rows = []
        for c in used:
            rows.append(ft.DataRow(cells=[
                ft.DataCell(ft.Text(str(c.number))),
                ft.DataCell(ft.Text(c.name or "")),
                ft.DataCell(ft.Text(c.freq_mhz)),
                ft.DataCell(ft.Text(c.duplex or "")),
                ft.DataCell(ft.Text(c.offset_mhz)),
                ft.DataCell(ft.Text(c.mode or "")),
                ft.DataCell(ft.Text(c.tmode or "")),
                ft.DataCell(ft.Text(
                    f"{c.rtone:g}" if c.tmode in ("Tone", "TSQL") else "")),
            ]))
        table = ft.DataTable(
            columns=[
                ft.DataColumn(ft.Text("#")),
                ft.DataColumn(ft.Text("Název")),
                ft.DataColumn(ft.Text("RX [MHz]")),
                ft.DataColumn(ft.Text("Dup")),
                ft.DataColumn(ft.Text("Offset")),
                ft.DataColumn(ft.Text("Mód")),
                ft.DataColumn(ft.Text("Tón")),
                ft.DataColumn(ft.Text("CTCSS")),
            ],
            rows=rows,
            heading_row_color=ft.Colors.SURFACE_CONTAINER_HIGHEST,
            column_spacing=24,
        )
        self.body.content = ft.Column([ft.Row([table], scroll=ft.ScrollMode.AUTO)],
                                      scroll=ft.ScrollMode.AUTO, expand=True)

    def _show_radios(self):
        self.title_label.value = "Podporovaná radia"
        models = backend.list_radio_models()
        items = [
            ft.ListTile(
                leading=ft.Icon(ft.Icons.RADIO),
                title=ft.Text(m.label),
                dense=True)
            for m in models
        ]
        self.body.content = ft.Column(
            [ft.Text(f"Celkem {len(models)} modelů:",
                     color=ft.Colors.ON_SURFACE_VARIANT),
             ft.Column(items, scroll=ft.ScrollMode.AUTO, expand=True)],
            expand=True)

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
        ], spacing=4)

    # ---- práce se soubory --------------------------------------------
    def _pick_file(self):
        if self.file_picker is not None:
            try:
                self.file_picker.pick_files(
                    dialog_title="Vyberte obraz radia",
                    allowed_extensions=["img"],
                    allow_multiple=False)
                return
            except Exception:
                pass
        self._set_status("Výběr souboru není dostupný – spusťte s cestou k .img")

    def _on_file_picked(self, e):
        try:
            files = e.files or []
        except Exception:
            files = []
        if not files:
            return
        self.load_image(files[0].path)

    def load_image(self, path: str):
        if not path or not os.path.exists(path):
            self._set_status(f"Soubor nenalezen: {path}")
            return
        try:
            self.radio = backend.open_image(path)
            self.channels, self.features = backend.read_channels(self.radio)
        except Exception as exc:
            traceback.print_exc()
            self._set_status(f"Chyba při načítání: {exc}")
            return
        used = len([c for c in self.channels if not c.empty])
        self._set_status(
            f"Načteno: {self.radio.VENDOR} {self.radio.MODEL} – "
            f"{used} kanálů ({os.path.basename(path)})")
        self._select_nav(0)


def main(page: ft.Page):
    ChirpOKApp(page)
