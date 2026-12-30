# KREEKET - moderní GUI (Qt / PySide6) nad jádrem CHIRP, technický vzhled
# Copyright (C) 2026 OK1SIM
# Licence: GPLv3 (viz COPYING). Fork projektu CHIRP (KK7DS a přispěvatelé).

"""Nativní (Qt) uživatelské rozhraní KREEKET.

Nahrazuje původní Flet UI – důvodem je rychlost: tabulka kanálů je nativní
``QTableView`` nad modelem, takže tisíce řádků se vykreslují a scrollují
okamžitě, výběr bloků i editace jsou zabudované v Qt.
"""

from __future__ import annotations

import logging
import os
import re
import sys
import time
import traceback
from html import escape as _html_escape
from dataclasses import replace

LOG = logging.getLogger(__name__)

from PySide6.QtCore import (Qt, QAbstractTableModel, QModelIndex, QObject,
                            QRunnable, QThreadPool, Signal, QItemSelectionModel,
                            QSize, QPoint, QPointF, QRect, QRectF, QTimer,
                            QUrl, QEvent)
from PySide6.QtGui import (QAction, QBrush, QColor, QFont, QIcon, QPixmap,
                           QPainter, QPalette, QPen, QKeySequence,
                           QDesktopServices,
                           QFontMetrics, QShortcut)
from PySide6.QtWidgets import (QApplication, QBoxLayout, QMainWindow, QWidget, QVBoxLayout,
                               QHBoxLayout, QLabel, QPushButton, QToolButton,
                               QMenu, QListWidget, QListWidgetItem, QTableView,
                               QHeaderView, QAbstractItemView, QCheckBox,
                               QLineEdit, QComboBox, QStyledItemDelegate,
                               QFileDialog, QStatusBar, QFrame, QSizePolicy,
                               QGridLayout, QScrollArea, QSpinBox, QMessageBox,
                               QDialog, QFormLayout, QDialogButtonBox,
                               QCompleter, QProgressBar, QPlainTextEdit,
                               QDoubleSpinBox, QAbstractSpinBox, QTextBrowser,
                               QAbstractScrollArea)

from chirp.okui import (APP_NAME, APP_VERSION, backend, blocks, updater,
                        i18n, zones)
from chirp.okui import blockformat, history, parts, paths
from chirp.okui import qt_look as look
from chirp.okui import theme as T
from chirp.okui.qt_look import ActBar, Chip, Fold, Switch, qss
from chirp.okui.i18n import t
from chirp.okui.rcfg_names import RCFG_TR, rcfg_tr  # noqa: F401
from chirp import chirp_common

# Standardní CTCSS tóny (Hz) – CTCSS je pevná sada, ne libovolná hodnota.
# "" = bez tónu; zbytek jako "88.5", "100" (stejný formát jako v tabulce).
CTCSS_OPTS = [""] + [f"{tn:g}" for tn in chirp_common.TONES]

# Překlad popisků per-kanálových „extra" voleb ovladače do češtiny. Hodnoty
# v comboboxech zůstávají anglicky (ovladač je páruje podle textu, stejně
# jako u nastavení rádia). Neznámý popisek se nechá v originále.
EXTRA_TR = {
    "Channel squelch": "Squelch kanálu",
    "Channel step (kHz)": "Krok kanálu (kHz)",
    "Channel modulation": "Modulace kanálu",
    "Busy channel lockout": "Blokace obsazeného kanálu",
    "Reverse": "Reverz (prohozené RX/TX)",
    "PTT-ID": "PTT-ID (vyslat ID při PTT)",
    "Scrambler": "Skrambler",
    "Signaling decode": "Dekódování signalizace",
    "Signaling system": "Systém signalizace",
    "Tuning step": "Ladicí krok",
    "Squelch": "Squelch",
    "APRS beacon on PTT": "APRS maják na PTT",
    "APRS TX channel": "APRS TX kanál",
    "APRS RX (decode beacons)": "APRS RX (dekódovat majáky)",
    "Scan list membership": "Zařazení do scan-listu",
}


def power_options(features) -> list[str]:
    """Úrovně výkonu rádia jako texty (stejné jako Channel.power)."""
    return [str(p) for p in
            (getattr(features, "valid_power_levels", None) or [])]


def extra_label(en: str) -> str:
    # „Scan skip" je standardní pole paměti – přeložené ve všech jazycích
    if en == backend.SKIP_LABEL:
        return t("ch.skip")
    # EXTRA_TR jsou české popisky ovladačových (anglických) názvů – používej je
    # jen v češtině; v jiných jazycích ponech anglický originál z ovladače
    if i18n.get_lang() == "cs":
        return EXTRA_TR.get(en, en)
    return en


# Krátké hlavičky extra sloupců v tabulce (plný popisek je v tooltipu).
EXTRA_COL_SHORT = {
    "busy": "Busy", "reverse": "Reverz", "pttid": "PTT-ID",
    "encrypt": "Skramb.", "dtmf_decode_flag": "Dek.sig.",
    "signal": "Signal.", "step": "Krok", "sq": "SQ",
    "aprs_ptt": "APRS PTT", "aprs_tx_channel": "APRS TX",
    "aprs_rx_switch": "APRS RX", "scanlist": "Scan-list",
    "ow_squelch": "SQ", "ow_step": "Krok", "ow_mod": "Modulace",
}
# anglické zkratky pro ostatní jazyky (plný popisek je v tooltipu)
EXTRA_COL_SHORT_EN = {
    "ow_squelch": "SQ", "ow_step": "Step", "ow_mod": "Modulation",
    "busy": "Busy", "reverse": "Rev", "pttid": "PTT-ID",
    "encrypt": "Scramb", "dtmf_decode_flag": "Dec.sig",
    "signal": "Signal", "step": "Step", "sq": "SQ",
    "aprs_ptt": "APRS PTT", "aprs_tx_channel": "APRS TX",
    "aprs_rx_switch": "APRS RX", "scanlist": "Scanlist",
}


def extra_col_short(name: str) -> str:
    if name == backend.SKIP_NAME:
        return t("ch.skip_short")
    table = EXTRA_COL_SHORT if i18n.get_lang() == "cs" else EXTRA_COL_SHORT_EN
    return table.get(name, name)

# Pořadí položek levého menu: Paměti, Rádio (nastavení stanice),
# Dočasný seznam, Nastavení (vč. připojení k rádiu), O programu.
(NAV_KANALY, NAV_RADIO_CFG, NAV_TEMP, NAV_SETTINGS, NAV_ABOUT) = range(5)


# --- jednoduché uložení příznaků (bool) do konfigurace, jako kreeket_beta ---
def _flag_path(name):
    try:
        from chirp import platform as chirp_platform
        return chirp_platform.get_platform().config_file(name)
    except Exception:
        return None


def get_flag(name, default=True) -> bool:
    p = _flag_path(name)
    if p and os.path.exists(p):
        try:
            with open(p, "r", encoding="utf-8") as f:
                return f.read().strip() == "1"
        except Exception:
            return default
    return default


def set_flag(name, value) -> None:
    p = _flag_path(name)
    if p:
        try:
            with open(p, "w", encoding="utf-8") as f:
                f.write("1" if value else "0")
        except Exception:
            pass


def get_cfg(name, default="") -> str:
    """Načte textovou konfigurační hodnotu (uloženou jako soubor)."""
    p = _flag_path(name)
    if p and os.path.exists(p):
        try:
            with open(p, "r", encoding="utf-8") as f:
                return f.read().strip()
        except Exception:
            return default
    return default


def set_cfg(name, value) -> None:
    """Uloží textovou konfigurační hodnotu."""
    p = _flag_path(name)
    if p:
        try:
            with open(p, "w", encoding="utf-8") as f:
                f.write(str(value or "").strip())
        except Exception:
            pass


CFG_CONFIRM_RW = "kreeket_confirm_rw"   # ptát se před přepsáním při čtení/zápisu
CFG_WARN_DELSHIFT = "kreeket_warn_delshift"  # upozornit na posun čísel při mazání
CFG_PANEL = "kreeket_edit_panel"        # panel úprav vpravo od tabulky
CFG_DEBUG_LOG = "kreeket_debug_log"     # podrobné (DEBUG) logování komunikace
CFG_FILE_LOG = "kreeket_file_log"       # zápis logu do souboru (rotace dle velikosti)
CFG_RB_TOKEN = "kreeket_rb_token"       # RepeaterBook API token (per-user)
CFG_RB_CONTACT = "kreeket_rb_contact"   # kontaktní e-mail do User-Agent (volí uživatel)
# poslední použité spojení s rádiem (pamatuje se přes restart)
# fulltextový filtr dočasného seznamu začne filtrovat od tolika znaků
SCRATCH_FILTER_MIN = 3

CFG_CONN_IDENT = "kreeket_conn_ident"
CFG_CONN_LABEL = "kreeket_conn_label"
CFG_CONN_DEVICE = "kreeket_conn_device"
CFG_CONN_BAUD = "kreeket_conn_baud"
CFG_CONN_BLE = "kreeket_conn_ble"
CFG_CONN_IS_BLE = "kreeket_conn_is_ble"   # poslední spojení bylo přes BLE?
# naposledy použité modely (3) i se způsobem připojení – JSON seznam
CFG_RECENT_MODELS = "kreeket_recent_models"
# cache seznamu „blankovatelných" modelů (prázdný obraz bez čtení z rádia)
CFG_BLANK_SIG = "kreeket_blank_sig"       # otisk sady ovladačů (platnost cache)
CFG_BLANK_IDENTS = "kreeket_blank_idents"  # identy oddělené \n
CFG_BLK_COUNTRY = "kreeket_blk_country"   # poslední filtr země v knihovně bloků

# Sloupce tabulky kanálů: (i18n klíč, zarovnání, monospace, pevná šířka/None)
(COL_NUM, COL_NAME, COL_RX, COL_DUP, COL_OFF, COL_MODE, COL_TONE, COL_CTC,
 COL_POWER, COL_ZONES, COL_COMMENT) = range(11)
CH_COLS = [
    ("ch.col.num", "right", True, 92),
    ("ch.col.name", "left", False, None),   # None = roztáhnout
    ("ch.col.rx", "right", True, 104),
    ("ch.col.duptx", "center", False, 64),
    ("ch.col.offset", "right", True, 96),
    ("ch.col.mode", "center", False, 74),
    ("ch.col.tone", "center", False, 74),
    ("ch.col.ctcss", "right", True, 88),
    ("blk.col.power", "center", False, 80),
    ("zone.col", "left", False, 130),       # jen u rádií se zónami
    ("ch.col.note", "left", False, None),   # None = roztáhnout
]
EDITABLE_COLS = {COL_NAME, COL_RX, COL_DUP, COL_OFF, COL_MODE, COL_TONE,
                 COL_CTC, COL_POWER, COL_COMMENT}
COMBO_COLS = {
    COL_DUP: ["", "+", "-", "off"],
    COL_TONE: ["", "Tone", "TSQL"],
    COL_CTC: CTCSS_OPTS,
}
ROW_H = 38

_DUP_KEYS = {"": "dup.none", "+": "dup.plus", "-": "dup.minus",
             "tx": "dup.tx", "split": "dup.split", "off": "dup.off"}
# volby v editačním dialogu: split se zadává jako „TX frekvence"
_DUP_EDIT_ORDER = ["", "+", "-", "tx", "off"]
CFG_TX_ENTRY = "kreeket_tx_entry"     # naposledy zvolené zadání: tx / ofs


def dup_edit_options(valid_duplexes) -> list:
    """Volby duplexu pro editační dialog podle schopností rádia."""
    d = list(valid_duplexes) if valid_duplexes else ["", "+", "-", "split",
                                                       "off"]
    have = set(d)
    if have & {"+", "-", "split"}:
        have.add("tx")
    return ([x for x in _DUP_EDIT_ORDER if x in have]
            + [x for x in d if x not in _DUP_EDIT_ORDER and x != "split"])


def _short_mhz(hz: int) -> str:
    """145600000 → 145.600, 145612500 → 145.6125."""
    txt = f"{hz / 1_000_000:.5f}"
    head, tail = txt.split(".")
    return f"{head}.{tail[:3]}{tail[3:].rstrip('0')}"


def dup_label(value: str) -> str:
    """Srozumitelný popisek duplexu do rozbalovacích seznamů – prázdná
    hodnota nesmí vypadat jako „-“ (záporný posun)."""
    key = _DUP_KEYS.get(value or "")
    return t(key) if key else str(value)

_QT_ALIGN = {
    "left": Qt.AlignLeft | Qt.AlignVCenter,
    "right": Qt.AlignRight | Qt.AlignVCenter,
    "center": Qt.AlignHCenter | Qt.AlignVCenter,
}

_MONO: QFont | None = None


def _mono() -> QFont:
    global _MONO
    if _MONO is None:
        f = QFont("Monospace")
        f.setStyleHint(QFont.TypeWriter)
        _MONO = f
    return _MONO


def _parse_mhz(s):
    s = (s or "").strip().replace(",", ".")
    if not s:
        return None
    return int(round(float(s) * 1_000_000))


# ======================= model tabulky kanálů =======================

class ChannelModel(QAbstractTableModel):
    def __init__(self, app, channels=None, inplace=False):
        super().__init__()
        self.app = app
        self.inplace = inplace    # True = dočasný seznam (edituje jen v paměti)
        if inplace and channels is not None:
            self.all: list[backend.Channel] = channels   # stejná reference
        else:
            self.all = list(channels or [])
        self.show_empty = True
        self._hover = -1
        self.checked: set = set()      # vybraná čísla pamětí (zatržená)
        self.changed: set = set()      # změněné od otevření / čtení / zápisu
        self.group = ""                # záložka nad tabulkou (zóna, scan-list)
        self.filter_text = ""          # fulltextový filtr (název/frekvence/pozn.)
        self._sort_col = COL_NUM
        self._sort_desc = False
        self.show_extra = False           # zobrazit per-kanálové extra sloupce
        self.extra_cols = self._compute_extra_cols()
        self.visible = self._rebuild_visible()

    def _compute_extra_cols(self):
        """Metadata extra sloupců z prvního neprázdného kanálu, který je má
        (všechny kanály daného modelu sdílejí stejnou sadu)."""
        for c in self.all:
            ex = getattr(c, "extra", None)
            if ex:
                return [dict(e) for e in ex]
        return []

    def _ncols(self):
        return len(CH_COLS) + (len(self.extra_cols) if self.show_extra else 0)

    def set_show_extra(self, value):
        self.beginResetModel()
        self.show_extra = bool(value)
        self.endResetModel()

    @staticmethod
    def _extra_value(c, name):
        for e in (getattr(c, "extra", None) or []):
            if e.get("name") == name:
                return e.get("value")
        return None

    # --- data ---
    def _filtered(self):
        rows = self.all if self.show_empty else [c for c in self.all
                                                 if not c.empty]
        if self.group:
            rows = [c for c in rows if history.in_group(c, self.group)]
        q = self.filter_text
        if q:
            terms = q.split()
            rows = [c for c in rows
                    if all(term in self._haystack(c) for term in terms)]
        return rows

    @staticmethod
    def _haystack(c) -> str:
        """Text, ve kterém fulltextový filtr hledá: název, RX i TX kmitočet,
        poznámka a místo – malými písmeny a bez diakritiky."""
        parts = [c.name or "", c.freq_mhz, c.comment or "",
                 getattr(c, "location", "") or "",
                 " ".join(getattr(c, "zones", None) or [])]
        if c.freq and c.offset and c.duplex in ("+", "-", "split"):
            tx = {"+": c.freq + c.offset, "-": c.freq - c.offset,
                  "split": c.offset}[c.duplex]
            parts.append(f"{tx / 1_000_000:.5f}")
        return blockformat.fold(" ".join(parts))

    @staticmethod
    def normalize_filter(text) -> str:
        """Dotaz filtru: bez diakritiky, malými písmeny, desetinná čárka
        u kmitočtu jako tečka (145,5 → 145.5)."""
        q = blockformat.fold((text or "").strip())
        return re.sub(r"(?<=\d),(?=\d)", ".", q)

    def _sort_key(self, c):
        col = self._sort_col
        if col == COL_RX:
            return c.freq or 0
        if col == COL_OFF:
            return c.offset or 0
        if col == COL_CTC:
            return c.tone if c.tmode in ("Tone", "TSQL") else -1.0
        if col == COL_NUM:
            return c.number
        return self._display(c, col).lower()

    def _rebuild_visible(self):
        rows = self._filtered()
        if self._sort_col == COL_NUM and not self._sort_desc:
            return rows  # výchozí = fyzické pořadí pamětí
        # prázdné paměti vždy dole, zbytek seřazen dle sloupce
        nonempty = [c for c in rows if not c.empty]
        empty = [c for c in rows if c.empty]
        nonempty.sort(key=self._sort_key, reverse=self._sort_desc)
        return nonempty + empty

    def sort(self, column, order=Qt.AscendingOrder):
        self.beginResetModel()
        self._sort_col = column
        self._sort_desc = (order == Qt.DescendingOrder)
        self.visible = self._rebuild_visible()
        self.endResetModel()

    def set_filter(self, text):
        self.beginResetModel()
        self.filter_text = self.normalize_filter(text)
        self.visible = self._rebuild_visible()
        self.endResetModel()

    def set_group(self, key):
        self.beginResetModel()
        self.group = key
        self.visible = self._rebuild_visible()
        self.endResetModel()

    def set_changed(self, numbers):
        """Čísla změněných pamětí – v tabulce mají barevný proužek."""
        if numbers != self.changed:
            self.changed = set(numbers)
            if self.visible:
                self.dataChanged.emit(
                    self.index(0, COL_NUM),
                    self.index(len(self.visible) - 1, COL_NUM))

    def set_data(self, channels):
        self.beginResetModel()
        self.all = list(channels)
        self.extra_cols = self._compute_extra_cols()
        self.visible = self._rebuild_visible()
        self.endResetModel()

    def set_show_empty(self, value):
        self.beginResetModel()
        self.show_empty = bool(value)
        self.visible = self._rebuild_visible()
        self.endResetModel()

    def refresh_inplace(self):
        """Překreslí po změně self.all (dočasný seznam) beze změny reference."""
        self.beginResetModel()
        self.visible = self._rebuild_visible()
        self.endResetModel()

    def channel_at(self, row):
        return self.visible[row]

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.visible)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else self._ncols()

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if orientation != Qt.Horizontal:
            return None
        if section >= len(CH_COLS):            # extra sloupec
            meta = self.extra_cols[section - len(CH_COLS)]
            if role == Qt.DisplayRole:
                return extra_col_short(meta["name"])
            if role == Qt.ToolTipRole:
                return extra_label(meta.get("label", meta["name"]))
            return None
        if role == Qt.DisplayRole:
            return t(CH_COLS[section][0])
        if role == Qt.TextAlignmentRole and section != COL_NUM:
            return _QT_ALIGN[CH_COLS[section][1]]
        return None

    def _display(self, c, col):
        if c.empty:
            return str(c.number) if col == COL_NUM else ("—" if col ==
                                                         COL_NAME else "")
        if col == COL_NUM:
            return str(c.number)
        if col == COL_NAME:
            return c.name or ""
        if col == COL_RX:
            return c.freq_mhz
        if col == COL_DUP:
            return t("dup.off") if c.duplex == "off" else (c.duplex or "")
        if col == COL_OFF:
            return c.offset_mhz
        if col == COL_MODE:
            return c.mode or ""
        if col == COL_TONE:
            return c.tmode or ""
        if col == COL_CTC:
            return f"{c.tone:g}" if c.tmode in ("Tone", "TSQL") else ""
        if col == COL_POWER:
            return c.power or ""
        if col == COL_ZONES:
            return ", ".join(getattr(c, "zones", None) or [])
        if col == COL_COMMENT:
            return c.comment or ""
        if col >= len(CH_COLS):
            if c.empty:
                return ""
            meta = self.extra_cols[col - len(CH_COLS)]
            val = self._extra_value(c, meta["name"])
            if meta.get("kind") == "bool":
                return t("common.yes") if val else t("common.no")
            return "" if val is None else str(val)
        return ""

    def _edit_value(self, c, col):
        if col >= len(CH_COLS):
            if c.empty:
                return ""
            meta = self.extra_cols[col - len(CH_COLS)]
            val = self._extra_value(c, meta["name"])
            if meta.get("kind") == "bool":
                return t("common.yes") if val else t("common.no")
            return "" if val is None else str(val)
        if col == COL_NAME:
            return c.name or ""
        if col == COL_RX:
            return c.freq_mhz
        if col == COL_DUP:
            return c.duplex or ""
        if col == COL_OFF:
            return c.offset_mhz
        if col == COL_MODE:
            return c.mode or ""
        if col == COL_TONE:
            return c.tmode or ""
        if col == COL_CTC:
            return f"{c.tone:g}" if c.tmode in ("Tone", "TSQL") else ""
        if col == COL_POWER:
            return c.power or ""
        if col == COL_COMMENT:
            return c.comment or ""
        return self._display(c, col)

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid():
            return None
        c = self.visible[index.row()]
        col = index.column()
        if role == Qt.DisplayRole:
            return self._display(c, col)
        if role == Qt.EditRole:
            return self._edit_value(c, col)
        if (role == Qt.ToolTipRole and col == COL_NUM
                and c.number in self.changed):
            return self.app._change_tip(c)
        if role == Qt.TextAlignmentRole:
            if col >= len(CH_COLS):
                return _QT_ALIGN["center"]
            return _QT_ALIGN[CH_COLS[col][1]]
        if role == Qt.FontRole and col < len(CH_COLS) and CH_COLS[col][2]:
            return _mono()
        if role == Qt.ForegroundRole:
            if c.empty:
                return QBrush(QColor(T.FAINT))
            if col == COL_NUM:
                return QBrush(QColor(T.ACCENT))
            return QBrush(QColor(T.TEXT))
        if role == Qt.CheckStateRole and col == COL_NUM:
            return (Qt.Checked if c.number in self.checked else Qt.Unchecked)
        if role == Qt.BackgroundRole:
            if c.number in self.checked:
                return QBrush(QColor(T.ACCENT_BG))
            if index.row() == self._hover:
                return QBrush(QColor(T.HOVER))
        return None

    def flags(self, index):
        base = Qt.ItemIsSelectable | Qt.ItemIsEnabled
        col = index.column()
        if col == COL_NUM:
            return base | Qt.ItemIsUserCheckable
        if col in EDITABLE_COLS:
            return base | Qt.ItemIsEditable
        if col >= len(CH_COLS):          # extra sloupec – editovatelný mimo prázdné
            c = self.visible[index.row()]
            if not getattr(c, "empty", False):
                return base | Qt.ItemIsEditable
        return base

    def _emit_check_refresh(self):
        if self.visible:
            self.dataChanged.emit(
                self.index(0, 0),
                self.index(len(self.visible) - 1, self._ncols() - 1),
                [Qt.CheckStateRole, Qt.BackgroundRole])

    def set_checked(self, numbers):
        self.checked = set(numbers)
        self._emit_check_refresh()
        self.app._update_sel_label()

    def toggle_checked(self, number):
        if number in self.checked:
            self.checked.discard(number)
        else:
            self.checked.add(number)
        self._emit_check_refresh()
        self.app._update_sel_label()

    def add_checked(self, numbers):
        self.checked |= set(numbers)
        self._emit_check_refresh()
        self.app._update_sel_label()

    def check_all_visible(self):
        """Zatrhne všechny aktuálně zobrazené (po filtru) neprázdné kanály."""
        self.checked = {c.number for c in self.visible
                        if not getattr(c, "empty", False)}
        self._emit_check_refresh()
        self.app._update_sel_label()

    def check_state(self):
        """Stav políčka v hlavičce: zatrženo vše / část / nic (z neprázdných
        zobrazených kanálů, stejně jako Ctrl+A)."""
        nums = {c.number for c in self.visible
                if not getattr(c, "empty", False)}
        if nums and nums <= self.checked:
            return Qt.Checked
        return Qt.PartiallyChecked if self.checked else Qt.Unchecked

    def toggle_all(self):
        """Klik na políčko v hlavičce: označí vše, nebo vše odznačí."""
        if self.check_state() == Qt.Checked:
            self.set_checked(set())
        else:
            self.check_all_visible()

    def set_hover(self, row):
        if row == self._hover:
            return
        old = self._hover
        self._hover = row
        for r in (old, row):
            if 0 <= r < len(self.visible):
                self.dataChanged.emit(self.index(r, 0),
                                      self.index(r, self._ncols() - 1),
                                      [Qt.BackgroundRole])

    # --- editace jedné buňky ---
    def setData(self, index, value, role=Qt.EditRole):
        if not index.isValid():
            return False
        if role == Qt.CheckStateRole and index.column() == COL_NUM:
            c = self.visible[index.row()]
            raw = value.value if isinstance(value, Qt.CheckState) else int(value)
            if raw == Qt.Checked.value:
                self.checked.add(c.number)
            else:
                self.checked.discard(c.number)
            self.dataChanged.emit(
                self.index(index.row(), 0),
                self.index(index.row(), self._ncols() - 1),
                [Qt.CheckStateRole, Qt.BackgroundRole])
            self.app._update_sel_label()
            return True
        if role != Qt.EditRole:
            return False
        c = self.visible[index.row()]
        col = index.column()
        num = c.number
        app = self.app
        text = value.strip() if isinstance(value, str) else value
        new = replace(c)
        try:
            if col == COL_NAME:
                new.name = text
            elif col == COL_RX:
                new.freq = _parse_mhz(text)
            elif col == COL_DUP:
                new.duplex = text
            elif col == COL_OFF:
                new.offset = _parse_mhz(text) or 0
            elif col == COL_MODE:
                new.mode = text or "FM"
            elif col == COL_TONE:
                new.tmode = text
                if text in ("Tone", "TSQL") and text != c.tmode:
                    # tón, který byl vidět, zůstane i v novém režimu
                    new.rtone = new.ctone = c.tone if c.tone > 0 else 88.5
                elif text and new.rtone <= 0:
                    new.rtone = new.ctone = 88.5
            elif col == COL_CTC:
                tone = float((text or "88.5").replace(",", "."))
                new.rtone = new.ctone = tone
            elif col == COL_POWER:
                new.power = text
            elif col == COL_COMMENT:
                new.comment = text
            elif col >= len(CH_COLS):
                meta = self.extra_cols[col - len(CH_COLS)]
                new.extra = self._set_extra_value(c, meta, text)
        except ValueError:
            app.notify(t("ed.bad_freq"))
            return False

        return self._commit_channel(index.row(), c, new)

    def _set_extra_value(self, c, meta, value):
        """Vrátí nový seznam extra dictů s upravenou jednou hodnotou."""
        name = meta["name"]
        kind = meta.get("kind")
        out = []
        for e in (getattr(c, "extra", None) or []):
            e = dict(e)
            if e.get("name") == name:
                if kind == "bool":
                    e["value"] = (str(value) == t("common.yes"))
                elif kind == "int":
                    e["value"] = int(value)
                else:
                    e["value"] = str(value)
            out.append(e)
        return out

    def _commit_channel(self, row, c, new):
        """Uloží upravený kanál. inplace = jen v paměti, jinak zápis do radia.
        Používá setData (editace buňky) i editační dialog."""
        num = c.number
        app = self.app
        if self.inplace:
            # dočasný seznam – uprav jen v paměti, žádný zápis do radia
            new.empty = new.freq is None
            new.number = num
            for i, x in enumerate(self.all):
                if x is c:
                    self.all[i] = new
                    break
            self.visible[row] = new
            self.dataChanged.emit(
                self.index(row, 0), self.index(row, self._ncols() - 1))
            app._update_nav_counts()
            return True

        if new.freq is None:
            if not c.empty:
                backend.delete_channel(app.radio, num)
        else:
            new.empty = False
            ok, warn = backend.set_channel(app.radio, num, new)
            if not ok:
                app.notify(warn or t("ed.bad_freq"))
                return False
        try:
            app._autosave()
        except Exception as exc:
            app.notify(t("act.write_error", err=exc))
            return False

        fresh = backend.read_one(app.radio, num)
        for i, x in enumerate(self.all):
            if x is c:
                self.all[i] = fresh
                break
        app._channel_saved(fresh)
        # aktualizuj i viditelný seznam (může být filtrovaný/seřazený);
        # row None = kanál teď filtr nezobrazuje
        if row is not None:
            self.visible[row] = fresh
            self.dataChanged.emit(self.index(row, 0),
                                  self.index(row, self._ncols() - 1))
        app.notify(t("ed.saved", n=num))
        app._update_nav_counts()
        return True


# ======================= pohled + delegát =======================

class CheckHeader(QHeaderView):
    """Hlavička tabulky kanálů s políčkem „označit vše“ v prvním sloupci.
    Klik mimo políčko dál řadí a tažení přesouvá sloupce."""
    BOX = 16

    def __init__(self, parent=None):
        super().__init__(Qt.Horizontal, parent)
        self._on_box = False

    def box_rect(self):
        x = self.sectionViewportPosition(COL_NUM) + 9
        return QRect(x, (self.height() - self.BOX) // 2, self.BOX, self.BOX)

    def _hit(self, e):
        # o pár bodů větší plocha, ať se políčko dobře trefuje
        return (e.button() == Qt.LeftButton
                and isinstance(self.model(), ChannelModel)
                and self.box_rect().adjusted(-5, -5, 5, 5).contains(e.pos()))

    def paintSection(self, painter, rect, logical):
        painter.save()
        super().paintSection(painter, rect, logical)
        painter.restore()
        m = self.model()
        if logical != COL_NUM or not isinstance(m, ChannelModel):
            return
        state = m.check_state()
        r = self.box_rect()
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        full = state == Qt.Checked
        painter.setPen(QPen(QColor(T.ACCENT if full else T.FAINT), 1.5))
        painter.setBrush(QColor(T.ACCENT if full else T.PANEL))
        painter.drawRoundedRect(r, 5, 5)
        if full:
            painter.setPen(QPen(QColor(T.PANEL), 2))
            painter.drawPolyline([r.topLeft() + QPoint(4, 8),
                                  r.topLeft() + QPoint(7, 11),
                                  r.topLeft() + QPoint(12, 5)])
        elif state == Qt.PartiallyChecked:
            painter.setPen(QPen(QColor(T.ACCENT), 2))
            painter.drawLine(r.left() + 3, r.center().y() + 1,
                             r.right() - 2, r.center().y() + 1)
        painter.restore()

    def mousePressEvent(self, e):
        self._on_box = self._hit(e)
        if self._on_box:
            self.model().toggle_all()
            e.accept()
            return
        super().mousePressEvent(e)

    def mouseReleaseEvent(self, e):
        if self._on_box:                 # klik na políčko nesmí řadit
            self._on_box = False
            e.accept()
            return
        super().mouseReleaseEvent(e)

    def mouseDoubleClickEvent(self, e):
        self.mousePressEvent(e)


class ChannelView(QTableView):
    def __init__(self):
        super().__init__()
        self.setHorizontalHeader(CheckHeader(self))
        self.setMouseTracking(True)
        self._anchor = -1
        self._presel = None

    def dataChanged(self, *args):
        super().dataChanged(*args)
        self.horizontalHeader().viewport().update()   # políčko „označit vše“

    def keyPressEvent(self, e):
        m = self.model()
        if isinstance(m, ChannelModel) and e.matches(QKeySequence.SelectAll):
            m.check_all_visible()          # Ctrl+A = zatrhnout vše
            e.accept()
            return
        if isinstance(m, ChannelModel) and e.key() == Qt.Key_Delete:
            # Delete = smazat (odstranit) označené řádky; když nic není
            # označeno, vezmi řádek pod kurzorem.
            if not m.checked:
                idx = self.currentIndex()
                if idx.isValid():
                    m.set_checked({m.channel_at(idx.row()).number})
            if m.checked:
                if m.inplace:
                    m.app._scratch_delete()
                else:
                    m.app._delete_sel()
            e.accept()
            return
        super().keyPressEvent(e)

    def leaveEvent(self, e):
        m = self.model()
        if isinstance(m, ChannelModel):
            m.set_hover(-1)
        super().leaveEvent(e)

    def mouseMoveEvent(self, e):
        m = self.model()
        if isinstance(m, ChannelModel):
            idx = self.indexAt(e.pos())
            m.set_hover(idx.row() if idx.isValid() else -1)
        super().mouseMoveEvent(e)

    def mousePressEvent(self, e):
        m = self.model()
        idx = self.indexAt(e.pos())
        if (e.button() == Qt.LeftButton and isinstance(m, ChannelModel)
                and idx.isValid()):
            mods = e.modifiers()
            row = idx.row()
            num = m.channel_at(row).number
            # výběr před tímto kliknutím (pro případné vrácení při dvojkliku)
            self._presel = set(m.checked)
            # Shift = souvislý rozsah od kotvy
            if (mods & Qt.ShiftModifier) and self._anchor >= 0:
                a, b = sorted((self._anchor, row))
                m.add_checked({m.channel_at(r).number
                               for r in range(a, b + 1)})
                self.setCurrentIndex(idx)
                return
            on_checkbox = (idx.column() == COL_NUM)
            ctrl = bool(mods & Qt.ControlModifier)
            # Ctrl, klik na zatrhávátko, nebo již víc vybraných -> přidávej/ubírej.
            # Jinak (0–1 vybraných) jednoklik vybere jen tento řádek.
            if ctrl or on_checkbox or len(m.checked) >= 2:
                m.toggle_checked(num)
            else:
                m.set_checked({num})
            self._anchor = row
            self.setCurrentIndex(idx)
            return
        super().mousePressEvent(e)

    def mouseDoubleClickEvent(self, e):
        m = self.model()
        idx = self.indexAt(e.pos())
        if (e.button() == Qt.LeftButton and isinstance(m, ChannelModel)
                and idx.isValid()):
            num = m.channel_at(idx.row()).number
            if idx.column() == COL_ZONES and not m.inplace:
                m.set_checked({num})
                m.app._edit_in_dialog(m, self, idx.row())
                return
            # Víc vybraných řádků → zachovej výběr (edituj, aniž se ztratí).
            # 0–1 vybraných → přesuň výběr na právě editovaný kanál.
            if self._presel is not None and len(self._presel) >= 2:
                m.set_checked(self._presel)
            else:
                m.set_checked({num})
            if idx.flags() & Qt.ItemIsEditable:
                self.setCurrentIndex(idx)
                self.edit(idx)
            return
        super().mouseDoubleClickEvent(e)

    def _edit_row(self, row):
        idx = self.model().index(row, COL_NAME)
        self.setCurrentIndex(idx)
        self.edit(idx)

    def contextMenuEvent(self, e):
        m = self.model()
        idx = self.indexAt(e.pos())
        if not (isinstance(m, ChannelModel) and idx.isValid()):
            return super().contextMenuEvent(e)
        app = m.app
        row = idx.row()
        num = m.channel_at(row).number
        # když kliknutý řádek není ve výběru, vyber jen jeho
        if num not in m.checked:
            m.set_checked({num})
            self._anchor = row
            self.setCurrentIndex(idx)

        menu = QMenu(self)

        def item(text, cb):
            menu.addAction(text).triggered.connect(lambda _=False: cb())

        if m.inplace:
            # dočasný seznam
            item(t("ed.edit"), lambda: app._edit_in_dialog(m, self, row))
            item("↑ " + t("ed.move_up"), lambda: app._scratch_move(-1))
            item("↓ " + t("ed.move_down"), lambda: app._scratch_move(1))
            menu.addSeparator()
            item(t("ed.delete"), app._scratch_delete)
        else:
            # hlavní seznam pamětí
            item(t("ed.edit"), lambda: app._edit_in_dialog(m, self, row))
            n_used = len([c for c in m.all
                          if c.number in m.checked and not c.empty])
            if n_used > 1:
                item(t("bulk.menu", n=n_used), app._bulk_edit)
            item("↑ " + t("ed.move_up"), lambda: app._move_sel(-1))
            item("↓ " + t("ed.move_down"), lambda: app._move_sel(1))
            item(t("ed.insert"), app._insert_sel)
            item(t("ed.delete_shift"), app._delete_sel)
            item(t("ed.erase"), app._erase_sel)
            menu.addSeparator()
            n_scr = len(app.scratch)
            if n_scr:
                item(t("ctx.insert_here", n=n_scr),
                     lambda n=num: app._insert_scratch_at(n))
            else:
                empty_act = menu.addAction(t("ctx.insert_here_empty"))
                empty_act.setEnabled(False)
            menu.addSeparator()
            item(t("ed.clear_sel"), app._clear_sel)

        menu.exec(e.globalPos())


class _NoCut(QObject):
    """Hlídá, aby se vybrané sloupce (název, frekvence) nikdy nezkrátily:
    drží je aspoň tak široké jako nejdelší text, i po úpravě kanálu nebo
    když uživatel sloupec táhne myší."""

    PAD = 30                                  # okraje buňky ze stylu + linka

    def __init__(self, view, fonts):
        super().__init__(view)
        self._view, self._fonts = view, fonts     # {sloupec: písmo | None}
        self._need = {}
        m = view.model()
        m.modelReset.connect(self.refresh)
        m.layoutChanged.connect(self.refresh)
        m.dataChanged.connect(self._changed)
        view.horizontalHeader().sectionResized.connect(self._resized)
        self.refresh()

    def _width(self, col, rows):
        m = self._view.model()
        fm = QFontMetrics(self._fonts[col] or self._view.font())
        texts = {str(m.index(r, col).data() or "") for r in rows}
        return max((fm.horizontalAdvance(x) for x in texts), default=0) \
            + self.PAD

    def refresh(self, *_a):
        hf = QFont(self._view.horizontalHeader().font())
        hf.setBold(True)
        hm, m = QFontMetrics(hf), self._view.model()
        rows = range(m.rowCount())
        for col in self._fonts:
            head = str(m.headerData(col, Qt.Horizontal) or "")
            self._need[col] = max(hm.horizontalAdvance(head) + 34,
                                  self._width(col, rows))
        self._apply()

    def _changed(self, first, last, *_a):
        rows = range(first.row(), last.row() + 1)
        for col in self._fonts:
            if first.column() <= col <= last.column():
                self._need[col] = max(self._need[col], self._width(col, rows))
        self._apply()

    def _apply(self):
        for col, need in self._need.items():
            if self._view.columnWidth(col) < need:
                self._view.setColumnWidth(col, need)

    def _resized(self, col, _old, new):
        if 0 < new < self._need.get(col, 0):      # 0 = skrytý sloupec
            self._view.setColumnWidth(col, self._need[col])


class _WholeRow(QWidget):
    """Řádek panelu, jehož text se nesmí uříznout: popisek je vedle políčka,
    a když se text nevejde, přesune se políčko pod něj na celou šířku."""

    def __init__(self, label, edit):
        super().__init__()
        self._edit = edit
        self._lay = QBoxLayout(QBoxLayout.LeftToRight, self)
        self._lay.setContentsMargins(0, 0, 0, 0)
        self._lay.setSpacing(10)
        self._lay.addWidget(label)
        self._lay.addWidget(edit, 1)
        edit.textChanged.connect(self._fit)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._fit()

    def _fit(self, *_a):
        e = self._edit
        need = e.fontMetrics().horizontalAdvance(e.text()) + 30
        below = need > self.width() - 112 - 10
        self._lay.setDirection(QBoxLayout.TopToBottom if below
                               else QBoxLayout.LeftToRight)
        self._lay.setSpacing(4 if below else 10)

    @staticmethod
    def wrap(form, edit):
        row = form.getWidgetPosition(edit)[0]
        if row < 0:
            return
        label = form.labelForField(edit)
        form.takeRow(row)
        form.insertRow(row, _WholeRow(label, edit))


class LineDelegate(QStyledItemDelegate):
    """Jemná linka pod každým řádkem místo mřížky."""

    def paint(self, p, option, index):
        super().paint(p, option, index)
        p.save()
        p.setPen(QPen(QColor(T.LINE_SOFT), 1))
        p.drawLine(option.rect.bottomLeft(), option.rect.bottomRight())
        p.restore()


class ComboDelegate(QStyledItemDelegate):
    """Rozbalovací editor pro sloupce duplex / mód / tón."""

    def __init__(self, app, parent=None):
        super().__init__(parent)
        self.app = app

    def _options(self, col):
        if col in COMBO_COLS:
            return COMBO_COLS[col]
        if col == COL_MODE:
            return list(getattr(self.app.features, "valid_modes", None)
                        or ["FM", "NFM", "AM"])
        if col == COL_POWER:
            return power_options(self.app.features) or None
        return None

    def paint(self, p, option, index):
        m = index.model()
        if index.column() == COL_NUM and isinstance(m, ChannelModel):
            self._paint_num(p, option.rect, m, index)
        else:
            super().paint(p, option, index)
        p.save()
        p.setPen(QPen(QColor(T.LINE_SOFT), 1))
        p.drawLine(option.rect.bottomLeft(), option.rect.bottomRight())
        p.restore()

    @staticmethod
    def _paint_num(p, rect, m, index):
        """Políčko výběru a číslo paměti v dlaždici (jako na telefonu)."""
        c = m.channel_at(index.row())
        on = c.number in m.checked
        p.save()
        bg = index.data(Qt.BackgroundRole)
        if bg is not None:
            p.fillRect(rect, bg)
        p.setRenderHint(QPainter.Antialiasing)
        b = CheckHeader.BOX
        r = QRectF(rect.x() + 9.5, rect.center().y() - b / 2 + 0.5, b - 1, b - 1)
        p.setPen(QPen(QColor(T.ACCENT if on else T.FAINT), 1.5))
        p.setBrush(QColor(T.ACCENT) if on else Qt.NoBrush)
        p.drawRoundedRect(r, 5, 5)
        if on:
            p.setPen(QPen(QColor(T.BG), 2, Qt.SolidLine, Qt.RoundCap,
                          Qt.RoundJoin))
            p.drawPolyline([r.topLeft() + QPointF(3.6, 7.8),
                            r.topLeft() + QPointF(6.4, 10.6),
                            r.topLeft() + QPointF(11.4, 4.8)])
        if c.number in getattr(m, "changed", ()):     # změněno → proužek
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T.WARNING))
            p.drawRoundedRect(QRectF(rect.x() + 1.5, rect.y() + 5, 3.5,
                                     rect.height() - 11), 1.7, 1.7)
        tile = QRectF(rect.right() - 53, rect.y() + 5, 46, rect.height() - 11)
        p.setPen(Qt.NoPen)
        if c.empty:
            p.setPen(QPen(QColor(T.LINE), 1, Qt.DashLine))
            p.setBrush(Qt.NoBrush)
        else:
            p.setBrush(QColor(T.ACCENT if on else look.tile()))
        p.drawRoundedRect(tile, 9, 9)
        f = QFont(p.font())
        f.setBold(True)
        p.setFont(f)
        p.setPen(QColor(T.FAINT if c.empty else T.BG if on else T.ACCENT))
        p.drawText(tile, Qt.AlignCenter, str(c.number))
        p.restore()

    @staticmethod
    def _extra_meta(index):
        m = index.model()
        col = index.column()
        if (getattr(m, "show_extra", False) and col >= len(CH_COLS)
                and col - len(CH_COLS) < len(getattr(m, "extra_cols", []))):
            return m.extra_cols[col - len(CH_COLS)]
        return None

    def createEditor(self, parent, option, index):
        meta = self._extra_meta(index)
        if meta is not None:
            kind = meta.get("kind")
            if kind == "list":
                opts = list(meta.get("choices") or [])
                cb = QComboBox(parent)
                cb.addItems(opts)
                cb._opts = opts
                return cb
            if kind == "bool":
                opts = [t("common.no"), t("common.yes")]
                cb = QComboBox(parent)
                cb.addItems(opts)
                cb._opts = opts
                return cb
            if kind == "int":
                sp = QSpinBox(parent)
                sp.setRange(int(meta.get("min", 0)),
                            int(meta.get("max", 0xFFFF)))
                return sp
            return super().createEditor(parent, option, index)
        opts = self._options(index.column())
        if opts is None:
            return super().createEditor(parent, option, index)
        cb = QComboBox(parent)
        cb.addItems([dup_label(o) for o in opts] if index.column() == COL_DUP
                    else [o or "—" for o in opts])
        cb._opts = opts
        return cb

    def setEditorData(self, editor, index):
        if isinstance(editor, QComboBox):
            val = index.data(Qt.EditRole) or ""
            try:
                editor.setCurrentIndex(editor._opts.index(val))
            except ValueError:
                editor.setCurrentIndex(0)
        elif isinstance(editor, QSpinBox):
            try:
                editor.setValue(int(index.data(Qt.EditRole) or 0))
            except (TypeError, ValueError):
                pass
        else:
            super().setEditorData(editor, index)

    def setModelData(self, editor, model, index):
        if isinstance(editor, QComboBox):
            model.setData(index, editor._opts[editor.currentIndex()],
                          Qt.EditRole)
        elif isinstance(editor, QSpinBox):
            model.setData(index, str(editor.value()), Qt.EditRole)
        else:
            super().setModelData(editor, model, index)


# ======================= editační dialog kanálu =======================

class WheelGuard(QObject):
    """Kolečko myši nemění hodnoty rozbalovacích seznamů ani číselných polí.

    Při rolování stránkou (např. Nastavení rádia) se jinak snadno omylem
    přepíše hodnota, nad kterou kurzor zrovna projíždí. Událost se místo toho
    předá nejbližší rolovací oblasti, takže stránka dál plynule roluje.
    Instaluje se jednou na celou aplikaci (platí ve všech oknech i dialozích).
    """

    def eventFilter(self, obj, ev):
        if (ev.type() == QEvent.Wheel
                and isinstance(obj, (QComboBox, QAbstractSpinBox))):
            area = obj.parentWidget()
            while area is not None and not isinstance(area,
                                                      QAbstractScrollArea):
                area = area.parentWidget()
            if area is not None:
                horiz = abs(ev.angleDelta().x()) > abs(ev.angleDelta().y())
                bar = (area.horizontalScrollBar() if horiz
                       else area.verticalScrollBar())
                if bar is not None and bar.isVisible():
                    QApplication.sendEvent(bar, ev)
            return True                       # hodnotu prvku neměnit
        return False


def install_wheel_guard(app) -> None:
    """Nainstaluje WheelGuard na aplikaci (idempotentní)."""
    if app is None or getattr(app, "_kreeket_wheel_guard", None) is not None:
        return
    guard = WheelGuard(app)
    app.installEventFilter(guard)
    app._kreeket_wheel_guard = guard


class ElidedLabel(QLabel):
    """Jednořádkový popisek, který se při nedostatku místa zkrátí „…“
    (celý text je v bublině) – dlouhé překlady pak nerozbijí lištu."""

    def __init__(self, text: str = "", parent=None):
        super().__init__(text, parent)
        self.setToolTip(text)
        self.setSizePolicy(QSizePolicy.Policy.Preferred,
                           QSizePolicy.Policy.Preferred)

    def setText(self, text):
        super().setText(text)
        self.setToolTip(text)

    def minimumSizeHint(self):
        return QSize(40, super().minimumSizeHint().height())

    def paintEvent(self, event):
        painter = QPainter(self)
        r = self.contentsRect()
        txt = self.fontMetrics().elidedText(self.text(),
                                            Qt.TextElideMode.ElideRight,
                                            r.width())
        self.style().drawItemText(
            painter, r, int(self.alignment()) | int(Qt.AlignmentFlag.AlignVCenter),
            self.palette(), self.isEnabled(), txt,
            self.foregroundRole())


class FramedDialog(QDialog):
    """Dialog s vlastní horní lištou ve stylu hlavního okna.

    Nativní titulek dialogu kreslí správce oken systému, a ten má jinou barvu
    než bezrámové hlavní okno – proto i dialogy jsou bezrámové s naší lištou.
    Obsah patří do ``self.body`` (např. ``QVBoxLayout(dlg.body)``)."""

    def __init__(self, parent=None, title="", resizable=True):
        super().__init__(parent)
        self.setWindowFlag(Qt.FramelessWindowHint, True)
        self.setObjectName("framed")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(1, 1, 1, 1)     # místo pro rámeček (QSS)
        outer.setSpacing(0)
        bar = TitleBar(self)
        bar.setObjectName("topbar")
        bar.setFixedHeight(38)
        bl = QHBoxLayout(bar)
        bl.setContentsMargins(12, 0, 6, 0)
        bl.setSpacing(8)
        icon_path = os.path.join(os.path.dirname(__file__), "assets",
                                 "icon_128.png")
        if os.path.exists(icon_path):
            logo = QLabel()
            logo.setPixmap(QPixmap(icon_path).scaled(
                16, 16, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            bl.addWidget(logo)
        self._title_lbl = QLabel(title)
        self._title_lbl.setObjectName("mark")
        bl.addWidget(self._title_lbl)
        bl.addStretch(1)
        self._resizable = resizable
        if resizable:
            mx = QToolButton()
            mx.setText("☐")
            mx.setObjectName("winctrl")
            mx.clicked.connect(lambda: self._toggle_max())
            bl.addWidget(mx)
        close = QToolButton()
        close.setText("✕")
        close.setObjectName("winclose")
        close.clicked.connect(lambda: self.reject())
        bl.addWidget(close)
        outer.addWidget(bar)
        self.body = QWidget()
        outer.addWidget(self.body, 1)
        self._grip = None
        if resizable:
            self._grip = SizeGrip(self)
            self._grip.raise_()
        if title:
            super().setWindowTitle(title)

    def setWindowTitle(self, title):
        super().setWindowTitle(title)
        self._title_lbl.setText(title)

    def _toggle_max(self):
        if not self._resizable:
            return
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self._grip is not None:
            self._grip.move(self.width() - self._grip.width() - 2,
                            self.height() - self._grip.height() - 2)
            self._grip.raise_()


class _ChannelForm:
    """Políčka jednoho kanálu – společná pro okno úprav a panel vpravo."""

    def _build_fields(self, app, channel, cols) -> bool:
        """Naplní rozložení ``cols``; True = má i druhou část (zóny a další
        volby ovladače)."""
        form, side = QFormLayout(), QFormLayout()   # základní | další volby
        for f in (form, side):
            f.setHorizontalSpacing(16)
            f.setVerticalSpacing(9)
            f.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        cols.addLayout(form, 1)

        modes = list(getattr(app.features, "valid_modes", None)
                     or ["FM", "NFM", "AM"])
        if channel.mode and channel.mode not in modes:
            modes.append(channel.mode)      # LSB apod.: ukaž, co v rádiu je

        self.e_name = QLineEdit(channel.name or "")
        self.e_freq = QLineEdit(channel.freq_mhz)   # už hotový řetězec / ""
        self._valid_dup = getattr(app.features, "valid_duplexes", None)
        self._dup_opts = dup_edit_options(self._valid_dup)
        self.e_dup = QComboBox()
        self.e_dup.addItems([dup_label(o) for o in self._dup_opts])
        dup, off_txt = channel.duplex or "", channel.offset_mhz
        if dup == "split":
            dup = "tx"
        elif (dup in ("+", "-") and channel.offset and channel.freq
              and get_cfg(CFG_TX_ENTRY) == "tx"):
            tx = channel.freq + (channel.offset if dup == "+"
                                 else -channel.offset)
            dup, off_txt = "tx", f"{tx / 1_000_000:.5f}"
        self._set_combo(self.e_dup, self._dup_opts, dup)
        self._dup_prev = self._dup_opts[self.e_dup.currentIndex()]
        self.e_off = QLineEdit(off_txt)   # posun, nebo TX frekvence
        self.l_off = QLabel(t("edit.offset"))
        self.l_hint = QLabel("")
        self.l_hint.setObjectName("dim")
        off_box = QWidget()
        off_lay = QVBoxLayout(off_box)
        off_lay.setContentsMargins(0, 0, 0, 0)
        off_lay.setSpacing(2)
        off_lay.addWidget(self.e_off)
        off_lay.addWidget(self.l_hint)
        self.e_mode = QComboBox()
        self.e_mode.addItems(modes)
        self._set_combo(self.e_mode, modes, channel.mode or "FM")
        self.e_tone = QComboBox()
        self._tones = list(COMBO_COLS[COL_TONE])
        self.e_tone.addItems([o or "—" for o in self._tones])
        if channel.tmode and channel.tmode not in self._tones:
            # DTCS a Cross se tu nenastavují, ale musí být vidět a zůstat
            self._tones.append(channel.tmode)
            self.e_tone.addItem(channel.tmode + (
                f" {channel.dtcs:03d}" if channel.tmode.startswith("DTCS")
                and channel.dtcs else ""))
        self._set_combo(self.e_tone, self._tones, channel.tmode or "")
        self.e_ctc = QComboBox()
        self.e_ctc.addItems([o or "—" for o in CTCSS_OPTS])
        cur_ctc = (f"{channel.tone:g}"
                   if channel.tmode in ("Tone", "TSQL") and channel.tone
                   else "")
        self._set_combo(self.e_ctc, CTCSS_OPTS, cur_ctc)
        self.e_comment = QLineEdit(channel.comment or "")
        self._powers = power_options(app.features)
        self.e_power = None
        if self._powers:
            self.e_power = QComboBox()
            self.e_power.addItems(self._powers)
            self._set_combo(self.e_power, self._powers,
                            channel.power or self._powers[0])

        form.addRow(t("ch.col.name"), self.e_name)
        form.addRow(t("edit.freq"), self.e_freq)
        form.addRow(t("ch.col.duptx"), self.e_dup)
        form.addRow(self.l_off, off_box)
        self._form, self._off_box = form, off_box
        form.addRow(t("ch.col.mode"), self.e_mode)
        form.addRow(t("ch.col.tone"), self.e_tone)
        form.addRow(t("ch.col.ctcss"), self.e_ctc)
        if self.e_power is not None:
            form.addRow(t("blk.col.power"), self.e_power)
        form.addRow(t("ch.col.note"), self.e_comment)
        self.e_zones = None
        # jen v tabulce pamětí; dočasný seznam zóny nemá
        have = (zones.get(getattr(app, "radio", None))
                if getattr(app, "_nav", None) != NAV_TEMP else None)
        if have:
            self.e_zones = QListWidget()
            self.e_zones.setObjectName("list")
            self.e_zones.setMaximumHeight(min(34 * len(have) + 14, 150))
            for name, members in have:
                it = QListWidgetItem(name)
                it.setFlags(Qt.ItemIsEnabled | Qt.ItemIsUserCheckable)
                it.setCheckState(Qt.Checked if channel.number in members
                                 else Qt.Unchecked)
                self.e_zones.addItem(it)
            side.addRow(t("zone.col"), self.e_zones)

        # per-kanálové „extra" volby ovladače (APRS, scan-list, scrambler…)
        self.e_extra = {}
        if getattr(channel, "extra", None):
            hdr = QLabel(t("edit.extra_title"))
            hdr.setObjectName("rcfgsub")
            side.addRow(hdr)
            for item in channel.extra:
                w = self._make_extra_editor(item)
                if w is None:
                    continue
                self.e_extra[item["name"]] = (w, item)
                side.addRow(extra_label(item.get("label", item["name"])), w)
        if side.rowCount():
            cols.addLayout(side, 1)

        self.e_dup.currentIndexChanged.connect(self._on_dup_change)
        self.e_freq.textChanged.connect(self._update_dup_ui)
        self.e_off.textChanged.connect(self._update_dup_ui)
        self._update_dup_ui()
        self.untouched()
        return side.rowCount() > 0

    def _state(self) -> dict:
        """Co je právě v políčkách; ``dup`` a ``tone`` patří k sobě."""
        def val(w):
            if isinstance(w, QLineEdit):
                return w.text()
            if isinstance(w, QComboBox):
                return w.currentIndex()
            return w.value() if isinstance(w, QSpinBox) else w.isChecked()

        out = {"name": val(self.e_name), "freq": val(self.e_freq),
               "mode": val(self.e_mode), "comment": val(self.e_comment),
               "dup": (val(self.e_dup), val(self.e_off), val(self.e_freq)),
               "tone": (val(self.e_tone), val(self.e_ctc)),
               "power": val(self.e_power) if self.e_power else None}
        out.update({"x:" + k: val(w) for k, (w, _i) in self.e_extra.items()})
        return out

    def untouched(self) -> None:
        """Políčka teď odpovídají kanálu. Co uživatel od té chvíle nezmění,
        to :meth:`result_channel` nechá v kanálu tak, jak bylo – formulář
        všechno zobrazit neumí (DTCS, split, neznámé hodnoty ovladače)."""
        self._initial = self._state()

    def _touched(self) -> set:
        now = self._state()
        return {k for k, v in now.items() if v != self._initial.get(k)}

    @staticmethod
    def _mhz_or_none(txt):
        try:
            return _parse_mhz(txt) or None
        except ValueError:
            return None

    def _cur_dup(self):
        return self._dup_opts[self.e_dup.currentIndex()]

    def _on_dup_change(self, *_):
        """Přepnutí posun ↔ TX frekvence přepočítá hodnotu v políčku."""
        now, prev = self._cur_dup(), self._dup_prev
        rx = self._mhz_or_none(self.e_freq.text())
        v = self._mhz_or_none(self.e_off.text())
        if rx and v:
            if prev in ("+", "-") and now == "tx":
                tx = rx + (v if prev == "+" else -v)
                self.e_off.setText(f"{tx / 1_000_000:.5f}")
            elif prev == "tx" and now in ("+", "-"):
                self.e_off.setText(
                    "" if v == rx else f"{abs(v - rx) / 1_000_000:.5f}")
        self._dup_prev = now
        self._update_dup_ui()

    def _update_dup_ui(self, *_):
        """Popisek a viditelnost políčka + nápověda s výslednou TX/posunem."""
        dup = self._cur_dup()
        show = dup in ("+", "-", "tx", "split")
        self._form.setRowVisible(self._off_box, show)
        self.l_off.setText(t("edit.txfreq") if dup in ("tx", "split")
                           else t("edit.offset"))
        rx = self._mhz_or_none(self.e_freq.text())
        v = self._mhz_or_none(self.e_off.text())
        hint = ""
        if show and rx and v:
            if dup in ("+", "-"):
                hint = t("dup.hint_tx",
                         f=_short_mhz(rx + (v if dup == "+" else -v)))
            elif dup == "tx":
                d = v - rx
                hint = (t("dup.hint_off", o=("+" if d > 0 else "−")
                          + _short_mhz(abs(d))) if d else t("dup.none"))
        self.l_hint.setText(hint)
        self.l_hint.setVisible(bool(hint))

    @staticmethod
    def _set_combo(cb, opts, value):
        try:
            cb.setCurrentIndex(opts.index(value))
        except ValueError:
            cb.setCurrentIndex(0)

    def _make_extra_editor(self, item):
        """Vytvoří editor pro jednu extra volbu podle jejího typu."""
        kind = item.get("kind")
        val = item.get("value")
        if kind == "bool":
            w = Switch()
            w.setChecked(bool(val))
            return w
        if kind == "list":
            opts = list(item.get("choices") or [])
            if val is not None and str(val) not in opts:
                opts.append(str(val))
            w = QComboBox()
            w.addItems(opts)
            w._opts = opts
            self._set_combo(w, opts, str(val))
            return w
        if kind == "int":
            w = QSpinBox()
            w.setRange(int(item.get("min", 0)), int(item.get("max", 0xFFFF)))
            try:
                w.setValue(int(val))
            except (TypeError, ValueError):
                pass
            return w
        return QLineEdit("" if val is None else str(val))

    def _read_extra(self, base):
        """Vrátí nový seznam extra dictů s hodnotami z editorů (nemutuje base)."""
        out, touched = [], self._touched()
        for item in (getattr(base, "extra", None) or []):
            it = dict(item)
            pair = self.e_extra.get(item["name"])
            if pair is not None and "x:" + item["name"] in touched:
                w = pair[0]
                kind = item.get("kind")
                try:
                    if kind == "bool":
                        it["value"] = bool(w.isChecked())
                    elif kind == "list":
                        it["value"] = w._opts[w.currentIndex()]
                    elif kind == "int":
                        it["value"] = int(w.value())
                    else:
                        it["value"] = w.text()
                except Exception:
                    pass
            out.append(it)
        return out

    def _read_dup(self, new, remember) -> bool:
        """Posun nebo TX frekvence z formuláře; False = není úplná."""
        txt = self.e_off.text().strip()
        new.offset = _parse_mhz(txt) or 0 if txt else 0
        dup = self._cur_dup()
        if dup in ("", "off"):
            new.duplex, new.offset = dup, 0
        elif not new.offset or (dup == "tx" and not new.freq):
            return False
        elif dup == "tx":
            new.duplex, new.offset = backend.tx_to_duplex(
                new.freq, new.offset, self._valid_dup)
        else:
            new.duplex = dup
        if remember and dup == "tx":
            set_cfg(CFG_TX_ENTRY, "tx")
        elif remember and dup in ("+", "-"):
            set_cfg(CFG_TX_ENTRY, "ofs")
        return True

    def result_channel(self, base, remember=True):
        """Vrátí nový Channel dle formuláře (None při chybné frekvenci)."""
        new, touched = replace(base), self._touched()
        if "name" in touched:
            new.name = self.e_name.text().strip()
        if "comment" in touched:
            new.comment = self.e_comment.text().strip()
        try:
            if "freq" in touched:
                txt = self.e_freq.text().strip()
                new.freq = _parse_mhz(txt) if txt else None
            if "dup" in touched and not self._read_dup(new, remember):
                return None
            if "tone" in touched:
                new.tmode = self._tones[self.e_tone.currentIndex()]
                txt = CTCSS_OPTS[self.e_ctc.currentIndex()]
                if txt:
                    new.rtone = new.ctone = float(txt)
        except ValueError:
            return None
        if "mode" in touched:
            new.mode = self.e_mode.currentText() or "FM"
        elif base.empty:
            new.mode = new.mode or self.e_mode.currentText() or "FM"
        if self.e_power is not None and ("power" in touched or base.empty):
            new.power = self._powers[self.e_power.currentIndex()]
        new.extra = self._read_extra(base)
        if self.e_zones is not None:
            items = [self.e_zones.item(i) for i in range(self.e_zones.count())]
            new.zones = [it.text() for it in items
                         if it.checkState() == Qt.Checked]
        return new


class ChannelEditDialog(_ChannelForm, FramedDialog):
    """Kompletní úprava jednoho kanálu ve formuláři (všechna pole)."""

    def __init__(self, parent, app, channel):
        FramedDialog.__init__(self, parent, resizable=False)
        self.app = app
        self.setWindowTitle(t("edit.title", n=channel.number))
        outer = QVBoxLayout(self.body)
        outer.setContentsMargins(20, 12, 20, 18)
        outer.setSpacing(14)
        cols = QHBoxLayout()
        cols.setSpacing(28)
        outer.addLayout(cols, 1)
        self.setMinimumWidth(
            800 if self._build_fields(app, channel, cols) else 420)
        bb = QHBoxLayout()
        bb.addStretch(1)
        save = QPushButton(t("edit.save"))
        save.setObjectName("primary")
        save.setDefault(True)
        save.clicked.connect(self.accept)
        cancel = QPushButton(t("edit.cancel"))
        cancel.setObjectName("cancelbtn")   # podbarvené a poslední
        cancel.clicked.connect(self.reject)
        bb.addWidget(save)
        bb.addWidget(cancel)
        outer.addLayout(bb)


class ZonesDialog(FramedDialog):
    """Správa zón: vlevo zóny, vpravo kanály vybrané zóny.

    Změny jdou hned do obrazu rádia (``changed``); do rádia se zapíšou
    až tlačítkem Zapsat."""

    def __init__(self, parent, radio, channels):
        super().__init__(parent)
        self.radio, self.changed = radio, False
        self._chans = [c for c in channels if not c.empty]
        self.setWindowTitle(t("zone.title"))
        self.resize(720, 540)
        lay = QVBoxLayout(self.body)
        lay.setContentsMargins(20, 12, 20, 18)
        lay.setSpacing(12)
        info = QLabel(t("zone.info", n=zones.MAX_ZONES, len=zones.NAME_LEN))
        info.setObjectName("dim")
        info.setWordWrap(True)
        lay.addWidget(info)
        cols = QHBoxLayout()
        cols.setSpacing(16)
        lay.addLayout(cols, 1)
        left = QVBoxLayout()
        cols.addLayout(left, 2)
        self.zlist = QListWidget()
        self.zlist.setObjectName("list")
        self.zlist.currentRowChanged.connect(lambda _r: self._show_members())
        left.addWidget(self.zlist, 1)
        self.e_name = QLineEdit()
        self.e_name.setMaxLength(zones.NAME_LEN)
        self.e_name.setPlaceholderText(t("zone.name"))
        self.e_name.returnPressed.connect(self._add)
        left.addWidget(self.e_name)
        row = QHBoxLayout()
        self.b_add = QPushButton(t("zone.add"))
        self.b_ren = QPushButton(t("zone.rename"))
        self.b_del = QPushButton(t("zone.delete"))
        self.b_del.setObjectName("danger")
        for b, cb in ((self.b_add, self._add), (self.b_ren, self._rename),
                      (self.b_del, self._delete)):
            b.setAutoDefault(False)
            b.clicked.connect(lambda _c=False, f=cb: f())
            row.addWidget(b)
        left.addLayout(row)
        right = QVBoxLayout()
        cols.addLayout(right, 3)
        self.members_lbl = QLabel("")
        right.addWidget(self.members_lbl)
        self.clist = QListWidget()
        self.clist.setObjectName("list")
        for c in self._chans:
            it = QListWidgetItem(f"{c.number}  {c.name or ''}  {c.freq_mhz}")
            it.setData(Qt.UserRole, c.number)
            it.setFlags(Qt.ItemIsEnabled | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Unchecked)
            self.clist.addItem(it)
        self.clist.itemChanged.connect(self._toggle)
        right.addWidget(self.clist, 1)
        self.err = QLabel("")
        self.err.setWordWrap(True)
        self.err.setStyleSheet(f"color:{T.ACCENT};")
        lay.addWidget(self.err)
        bb = QHBoxLayout()
        bb.addStretch(1)
        close = QPushButton(t("zone.close"))
        close.setObjectName("primary")
        close.setAutoDefault(False)
        close.clicked.connect(self.accept)
        bb.addWidget(close)
        lay.addLayout(bb)
        self._refresh(0)

    def current(self):
        data = zones.get(self.radio) or []
        row = self.zlist.currentRow()
        return data[row] if 0 <= row < len(data) else None

    def _refresh(self, row):
        data = zones.get(self.radio) or []
        self.zlist.blockSignals(True)
        self.zlist.clear()
        self.zlist.addItems([f"{n}  ({len(ms)})" for n, ms in data])
        self.zlist.setCurrentRow(min(row, len(data) - 1))
        self.zlist.blockSignals(False)
        self._show_members()

    def _show_members(self):
        z = self.current()
        self.err.setText("")
        self.b_ren.setEnabled(z is not None)
        self.b_del.setEnabled(z is not None)
        self.clist.setEnabled(z is not None)
        self.members_lbl.setText(t("zone.members", name=z[0]) if z
                                 else t("zone.none"))
        have = set(z[1]) if z else set()
        self.clist.blockSignals(True)
        for i in range(self.clist.count()):
            it = self.clist.item(i)
            it.setCheckState(Qt.Checked if it.data(Qt.UserRole) in have
                             else Qt.Unchecked)
        self.clist.blockSignals(False)

    def _do(self, fn, *args):
        try:
            fn(self.radio, *args)
        except zones.ZoneError as exc:
            self.err.setText(t(exc.code, **exc.kw))
            return False
        self.changed = True
        return True

    def _add(self):
        if self._do(zones.add, self.e_name.text()):
            self.e_name.clear()
            self._refresh(len(zones.get(self.radio)) - 1)

    def _rename(self):
        z = self.current()
        if z and self._do(zones.rename, z[0], self.e_name.text()):
            self.e_name.clear()
            self._refresh(self.zlist.currentRow())

    def _delete(self):
        z = self.current()
        if z and self._do(zones.remove, z[0]):
            self._refresh(max(self.zlist.currentRow(), 0))

    def _toggle(self, item):
        z = self.current()
        if z and self._do(zones.assign, z[0], [item.data(Qt.UserRole)],
                          item.checkState() == Qt.Checked):
            z = self.current()
            self.zlist.currentItem().setText(f"{z[0]}  ({len(z[1])})")


class BulkEditDialog(FramedDialog):
    """Hromadná úprava: zaškrtnuté vlastnosti se nastaví všem vybraným
    kanálům, ostatní hodnoty zůstanou."""

    def __init__(self, parent, app, channels, extra_cols):
        super().__init__(parent, resizable=False)
        self.setWindowTitle(t("bulk.title", n=len(channels)))
        self.setMinimumWidth(820)
        lay = QVBoxLayout(self.body)
        lay.setContentsMargins(20, 12, 20, 18)
        lay.setSpacing(12)
        info = QLabel(t("bulk.info"))
        info.setObjectName("dim")
        info.setWordWrap(True)
        lay.addWidget(info)
        grid = QGridLayout()
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(8)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(4, 1)
        grid.setColumnMinimumWidth(2, 14)
        lay.addLayout(grid)
        self._rows = []          # (checkbox, key, widget, meta)
        first = channels[0] if channels else None

        def row(label, key, widget, meta=None):
            cb = QCheckBox(label)
            widget.setEnabled(False)
            cb.toggled.connect(widget.setEnabled)
            r, c = divmod(len(self._rows), 2)
            grid.addWidget(cb, r, 3 * c)
            grid.addWidget(widget, r, 3 * c + 1)
            self._rows.append((cb, key, widget, meta))

        def combo(opts, labels=None, cur=None):
            w = QComboBox()
            w.addItems(labels or [o or "—" for o in opts])
            w._opts = list(opts)
            if cur in w._opts:
                w.setCurrentIndex(w._opts.index(cur))
            return w

        powers = power_options(app.features)
        if powers:
            row(t("blk.col.power"), "power",
                combo(powers, cur=first.power if first else None))
        modes = list(getattr(app.features, "valid_modes", None)
                     or ["FM", "NFM", "AM"])
        row(t("ch.col.mode"), "mode",
            combo(modes, cur=first.mode if first else None))
        row(t("ch.col.tone"), "tmode",
            combo(COMBO_COLS[COL_TONE], cur=first.tmode if first else None))
        row(t("ch.col.ctcss"), "rtone", combo(
            [o for o in CTCSS_OPTS if o],
            cur=(f"{first.tone:g}" if first and first.tmode else "88.5")))
        names = [z[0] for z in zones.get(getattr(app, "radio", None)) or []]
        if names:
            row(t("zone.bulk_add"), "zone_add", combo(names))
            row(t("zone.bulk_del"), "zone_del", combo(names))
        for meta in extra_cols:
            kind = meta.get("kind")
            cur = None
            for e in (first.extra or []) if first else []:
                if e.get("name") == meta["name"]:
                    cur = e.get("value")
            if kind == "bool":
                w = Switch()
                w.setChecked(bool(cur))
            elif kind == "list":
                w = combo(list(meta.get("choices") or []),
                          labels=list(meta.get("choices") or []),
                          cur=str(cur) if cur is not None else None)
            elif kind == "int":
                w = QSpinBox()
                w.setRange(int(meta.get("min", 0)), int(meta.get("max", 0xFFFF)))
                try:
                    w.setValue(int(cur))
                except (TypeError, ValueError):
                    pass
            else:
                w = QLineEdit("" if cur is None else str(cur))
            row(extra_label(meta.get("label", meta["name"])), "extra", w, meta)

        bb = QHBoxLayout()
        bb.addStretch(1)
        self.ok = QPushButton(t("bulk.apply"))
        self.ok.setObjectName("primary")
        self.ok.setDefault(True)
        self.ok.clicked.connect(self.accept)
        cancel = QPushButton(t("edit.cancel"))
        cancel.setObjectName("cancelbtn")
        cancel.clicked.connect(self.reject)
        bb.addWidget(self.ok)
        bb.addWidget(cancel)
        lay.addLayout(bb)

    def changes(self) -> dict:
        """Slovník změn pro backend.bulk_edit (jen zaškrtnuté řádky)."""
        out: dict = {}
        extra: dict = {}
        for cb, key, w, meta in self._rows:
            if not cb.isChecked():
                continue
            if isinstance(w, QComboBox):
                val = w._opts[w.currentIndex()]
            elif isinstance(w, QCheckBox):
                val = w.isChecked()
            elif isinstance(w, QSpinBox):
                val = int(w.value())
            else:
                val = w.text()
            if key == "extra":
                extra[meta["name"]] = val
            elif key == "rtone":
                out["rtone"] = out["ctone"] = float(val)
            else:
                out[key] = val
        if extra:
            out["extra"] = extra
        return out


# ======================= přehled změn, skupiny, panel =======================

class ChangesDialog(FramedDialog):
    """Co se změnilo od otevření, čtení z rádia nebo posledního zápisu.

    S ``text`` je to zároveň dotaz před zápisem do rádia."""
    MAX_ROWS = 300

    def __init__(self, parent, rows, kind, title="", text="", yes_label=""):
        super().__init__(parent)
        self.setWindowTitle(title or t("hist.title"))
        self.resize(680, 520 if rows else 240)
        lay = QVBoxLayout(self.body)
        lay.setContentsMargins(20, 12, 20, 18)
        lay.setSpacing(10)
        if text:
            q = QLabel(text)
            q.setWordWrap(True)
            lay.addWidget(q)
            head = QLabel(t("hist.title"))
            head.setObjectName("sechead")
            lay.addWidget(head)
        base = QLabel(t({"radio": "hist.radio", "new": "hist.base_new"}.get(
            kind, "hist.file")))
        base.setObjectName("dim")
        base.setWordWrap(True)
        lay.addWidget(base)
        self.view = QTextBrowser()
        self.view.setObjectName("changes")
        self.view.setOpenLinks(False)
        self.view.setHtml(self._html(rows))
        lay.addWidget(self.view, 1)
        if text:
            whole = QLabel(t("hist.whole"))
            whole.setObjectName("dim")
            whole.setWordWrap(True)
            lay.addWidget(whole)
        bb = QHBoxLayout()
        bb.addStretch(1)
        if text:
            yes = QPushButton(yes_label)
            yes.setObjectName("primary")
            yes.setAutoDefault(False)
            yes.clicked.connect(self.accept)
            bb.addWidget(yes)
        no = QPushButton(t("edit.cancel") if text else t("zone.close"))
        no.setObjectName("cancelbtn")
        no.setDefault(True)
        no.clicked.connect(self.reject)
        bb.addWidget(no)
        lay.addLayout(bb)

    def _html(self, rows):
        if not rows:
            return f"<p>{t('hist.none')}</p>"
        color = {"new": T.OK, "removed": T.ERROR}
        esc = _html_escape
        out = []
        for r in rows[:self.MAX_ROWS]:
            what = "  ".join(x for x in (
                f"<b style='color:{color.get(r['kind'], T.ACCENT)}'>"
                f"{esc(r['num'])}</b>" if r["num"] else "",
                f"<b>{esc(r['name'])}</b>" if r["name"] else "") if x)
            out.append(f"<p style='margin:0 0 9px 0'>{what}"
                       f"{'<br>' if what else ''}{esc(r['text'])}</p>")
        if len(rows) > self.MAX_ROWS:
            out.append("<p>" + t("hist.more", n=len(rows) - self.MAX_ROWS)
                       + "</p>")
        return "".join(out)


class GroupBar(QScrollArea):
    """Záložky skupin nad tabulkou: „Vše 22 · RPT 4 · PMR 8“."""

    def __init__(self, on_pick):
        super().__init__()
        self._on_pick, self._sig, self._chips = on_pick, None, []
        self.setFrameShape(QFrame.NoFrame)
        self.setWidgetResizable(True)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setSizePolicy(QSizePolicy.Policy.Ignored,
                           QSizePolicy.Policy.Fixed)
        self.hide()

    def fill(self, channels, current, radio=None):
        """Obnoví záložky; vrací platnou vybranou skupinu. Rádio s pamětí
        rozdělenou na části má vpředu jejich přepínač."""
        items = history.groups(channels)
        tabs = parts.tabs(radio, channels)
        part = "p:%d" % parts.current(radio) if tabs else ""
        if current not in [g[0] for g in items]:
            current = ""
        used = len([c for c in channels if not c.empty])
        sig = (items, current, used, tabs, part)
        if sig == self._sig:
            return current
        self._sig = sig
        w = QWidget()
        row = QHBoxLayout(w)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        self._chips = []
        rest = [["", t("grp.all"), used], *items] if items or not tabs else []
        for key, name, n in [*tabs, *rest]:
            b = Chip(f"{name}  {n}".replace("&", "&&"))
            b.setChecked(key in (current, part) if key else not current)
            b.clicked.connect(lambda _c=False, k=key: self._pick(k))
            row.addWidget(b)
            self._chips.append((key, b))
        row.addStretch(1)
        self.setWidget(w)
        self.setFixedHeight(w.sizeHint().height() + 2)
        self.setVisible(bool(items or tabs))
        return current

    def _pick(self, key):
        part = key.startswith("p:")
        for k, b in self._chips:
            if k.startswith("p:") == part:
                b.setChecked(k == key)
        if not part:
            self._sig = (self._sig[0], key, *self._sig[2:])
        self._on_pick(key)

    def wheelEvent(self, e):             # kolečko posouvá do stran
        sb = self.horizontalScrollBar()
        d = e.angleDelta()
        sb.setValue(sb.value() - (d.y() or d.x()))
        e.accept()


class PanelHost(QWidget):
    """Obrazovka Paměti: vlevo tabulka, na širokém okně vpravo panel."""
    MIN_WIDTH = 1120

    def __init__(self):
        super().__init__()
        self.panel = self._chip = None
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(12)
        self.main = QVBoxLayout()
        row.addLayout(self.main, 1)

    def set_panel(self, panel, chip):
        self.panel, self._chip = panel, chip
        self.layout().addWidget(panel)
        self.fit()

    def fit(self):
        if self.panel is None:
            return
        wide = self.width() >= self.MIN_WIDTH
        self._chip.setVisible(wide)
        on = wide and self._chip.isChecked()
        if on == self.panel.isHidden():
            self.panel.setVisible(on)
            self.panel.refresh()
            self.panel.app._panel_moved()
        elif on:
            self.panel.app._panel_moved()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.fit()


class _PanelForm(_ChannelForm, QWidget):
    """Formulář jednoho kanálu v panelu; změna se ukládá hned."""

    def __init__(self, app, channel, on_edit):
        QWidget.__init__(self)
        self.setObjectName("panelbody")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 8, 0)
        lay.setSpacing(14)
        self.app, self.base = app, channel
        self._build_fields(app, channel, lay)
        for i in range(lay.count()):
            if isinstance(lay.itemAt(i).layout(), QFormLayout):
                _narrow_form(lay.itemAt(i).layout())
        for e in (self.e_name, self.e_freq):
            for i in range(lay.count()):
                fl = lay.itemAt(i).layout()
                if isinstance(fl, QFormLayout) and fl.indexOf(e) >= 0:
                    _WholeRow.wrap(fl, e)
        if not self.e_extra:              # ať je jasné, proč tu volby nejsou
            hdr = QLabel(t("edit.extra_title"))
            hdr.setObjectName("rcfgsub")
            lay.addWidget(hdr)
            why = QLabel(t("panel.extra_later" if channel.empty and not
                           isinstance(getattr(app.radio, "memories", None),
                                      list) else "panel.extra_none"))
            why.setObjectName("dim")
            why.setWordWrap(True)
            lay.addWidget(why)
        lay.setStretch(0, 0)
        lay.addStretch(1)
        self.last = self.result_channel(channel, remember=False)
        for w in [self.e_name, self.e_freq, self.e_dup, self.e_off,
                  self.e_mode, self.e_tone, self.e_ctc, self.e_power,
                  self.e_comment, self.e_zones,
                  *[x[0] for x in self.e_extra.values()]]:
            _on_edit(w, on_edit)

    def incomplete(self):
        """Posun nebo TX frekvence se teprve bude psát – to není chyba."""
        return (self._cur_dup() in ("+", "-", "tx", "split")
                and not self.e_off.text().strip()
                and self._mhz_or_none(self.e_freq.text()))


def _narrow_form(form):
    """Přizpůsobí formulář úzkému panelu: políčka se smí zúžit, dlouhé
    popisky zalomit."""
    form.setHorizontalSpacing(10)
    form.setVerticalSpacing(6)
    for i in range(form.rowCount()):
        lab = form.itemAt(i, QFormLayout.LabelRole)
        fld = form.itemAt(i, QFormLayout.FieldRole)
        if lab is not None and isinstance(lab.widget(), QLabel):
            lab.widget().setWordWrap(True)
            lab.widget().setFixedWidth(112)
        w = fld.widget() if fld is not None else None
        if w is not None and not isinstance(w, QCheckBox):
            w.setMinimumWidth(100)
            for x in [w, *w.findChildren(QLineEdit)]:
                x.setSizePolicy(QSizePolicy.Policy.Ignored,
                                x.sizePolicy().verticalPolicy())


def _on_edit(w, cb):
    """Zavolá ``cb`` po dokončené úpravě políčka (ne po každém znaku)."""
    if w is None:
        return
    if isinstance(w, QComboBox):
        w.activated.connect(lambda *_: cb())
    elif isinstance(w, QCheckBox):
        w.toggled.connect(lambda *_: cb())
    elif isinstance(w, QListWidget):
        w.itemChanged.connect(lambda *_: cb())
    else:                                # QLineEdit, QSpinBox
        w.editingFinished.connect(lambda: cb())


class _PanelBulk(QWidget):
    """Společné hodnoty víc kanálů; změna platí hned pro všechny vybrané."""

    def __init__(self, app, chans, extra_cols, on_change):
        super().__init__()
        self.setObjectName("panelbody")
        self._chans, self._cb = chans, on_change
        self.rows = {}
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 8, 0)
        self._form = QFormLayout()
        self._form.setHorizontalSpacing(16)
        self._form.setVerticalSpacing(9)
        self._form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        lay.addLayout(self._form)
        lay.addStretch(1)
        powers = power_options(app.features)
        if powers:
            self._combo("power", t("blk.col.power"), powers,
                        self._same(lambda c: c.power))
        self._combo("mode", t("ch.col.mode"),
                    list(getattr(app.features, "valid_modes", None)
                         or ["FM", "NFM", "AM"]),
                    self._same(lambda c: c.mode))
        self._combo("tmode", t("ch.col.tone"), COMBO_COLS[COL_TONE],
                    self._same(lambda c: c.tmode))
        self._combo("rtone", t("ch.col.ctcss"), [o for o in CTCSS_OPTS if o],
                    self._same(lambda c: f"{c.tone:g}" if c.tmode in
                               ("Tone", "TSQL") and c.tone else ""),
                    lambda v: {"rtone": float(v), "ctone": float(v)})
        names = [z[0] for z in zones.get(getattr(app, "radio", None)) or []]
        if names:
            self._combo("zone_add", t("zone.bulk_add"), names, None)
            self._combo("zone_del", t("zone.bulk_del"), names, None)
        for meta in extra_cols:
            self._extra(meta)
        _narrow_form(self._form)

    def _same(self, get):
        """Společná hodnota, nebo ``None``, když se kanály liší."""
        vals = {get(c) for c in self._chans}
        return vals.pop() if len(vals) == 1 else None

    def _combo(self, key, label, opts, cur, change=None, labels=None):
        w = QComboBox()
        w.addItems(labels or [str(o) or "—" for o in opts])
        w.setPlaceholderText("—" if key[:5] == "zone_" or cur is not None
                             else t("panel.mixed"))
        w.setCurrentIndex(opts.index(cur) if cur in opts else -1)
        change = change or (lambda v: {key: v})
        w.activated.connect(lambda i: self._cb(key, change(opts[i])))
        self._form.addRow(label, w)
        self.rows[key] = w

    def _extra(self, meta):
        name, kind = meta["name"], meta.get("kind")
        label = extra_label(meta.get("label", name))
        cur = self._same(lambda c: next((
            e.get("value") for e in c.extra or () if e.get("name") == name),
            None))
        key = "x:" + name
        send = (lambda v: self._cb(key, {"extra": {name: v}}))
        if kind in ("bool", "list"):
            opts = ([False, True] if kind == "bool"
                    else [str(o) for o in meta.get("choices") or []])
            self._combo(key, label, opts,
                        bool(cur) if kind == "bool" and cur is not None
                        else cur if cur is None else str(cur)
                        if kind == "list" else cur,
                        lambda v: {"extra": {name: v}},
                        [t("common.no"), t("common.yes")]
                        if kind == "bool" else None)
            return
        w = QLineEdit("" if cur is None else str(cur))
        w.setPlaceholderText(t("panel.mixed") if cur is None else "")

        def done():
            if not w.isModified():
                return
            w.setModified(False)
            txt = w.text().strip()
            if kind == "int":
                try:
                    txt = min(max(int(txt), int(meta.get("min", 0))),
                              int(meta.get("max", 0xFFFF)))
                except ValueError:
                    w.setText("" if cur is None else str(cur))
                    return
            send(txt)
        w.editingFinished.connect(done)
        self._form.addRow(label, w)
        self.rows[key] = w


class EditPanel(QFrame):
    """Panel vpravo od tabulky: vybraný kanál (nebo víc kanálů) rovnou
    k úpravě, bez okna. Každá změna se uloží hned; vrátí ji Zpět."""

    def __init__(self, app):
        super().__init__()
        self.app, self.form, self._key, self._busy = app, None, None, False
        self.setObjectName("editpanel")
        self.setFixedWidth(340)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 14, 8, 14)
        lay.setSpacing(8)
        self.title = QLabel("")
        self.title.setObjectName("paneltitle")
        self.title.setWordWrap(True)
        lay.addWidget(self.title)
        self.note = QLabel("")
        self.note.setObjectName("dim")
        self.note.setWordWrap(True)
        lay.addWidget(self.note)
        self.err = QLabel("")
        self.err.setObjectName("panelerr")
        self.err.setWordWrap(True)
        self.err.hide()
        lay.addWidget(self.err)
        self.area = QScrollArea()
        self.area.setFrameShape(QFrame.NoFrame)
        self.area.setWidgetResizable(True)
        self.area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        lay.addWidget(self.area, 1)

    def _selected(self):
        m = self.app.model
        return [c for c in m.all if c.number in m.checked] if m else []

    def refresh(self):
        """Ukáže, co je právě vybrané (volá se po každé změně výběru)."""
        if self._busy or self.isHidden():
            return
        sel = self._selected()
        if len(sel) > 1:
            sel = [c for c in sel if not c.empty] or sel[:1]
        key = [replace(c) for c in sel]
        if key == self._key:
            return
        if [c.number for c in key] != [c.number for c in self._key or []]:
            self.flush()                  # rozepsaná hodnota patří starému
            sel = [c for c in self._selected()
                   if c.number in {x.number for x in sel}]
            key = [replace(c) for c in sel]
        self._show(sel, key)

    def _show(self, sel, key):
        focus = self._focus_name() if self._key and [
            c.number for c in self._key] == [c.number for c in key] else None
        pos = self.area.verticalScrollBar().value()
        self._key = key
        self._set_err("")
        old = self.area.takeWidget()
        if old is not None:
            old.hide()
            old.deleteLater()             # může právě vysílat signál
        self.form = None
        if not sel:
            self.title.setText(t("panel.show"))
            self.note.setText(t("panel.none"))
            return
        self.note.setText(t("panel.live"))
        if len(sel) == 1:
            self.title.setText(t("edit.title", n=sel[0].number))
            self.form = _PanelForm(self.app, sel[0], self._commit)
        else:
            self.title.setText(t("bulk.title", n=len(sel)))
            self.form = _PanelBulk(self.app, sel, self.app.model.extra_cols,
                                   self._bulk)
        self.area.setWidget(self.form)
        self.form.show()
        w = self._fields().get(focus) if focus else None
        if w is not None:
            w.setFocus()
            self.area.verticalScrollBar().setValue(pos)

    def _fields(self):
        """{jméno: políčko} – podle jména se po obnovení vrátí kurzor."""
        if isinstance(self.form, _PanelBulk):
            return dict(self.form.rows)
        out = {k: v for k, v in vars(self.form or self).items()
               if k[:2] == "e_" and isinstance(v, QWidget)}
        for k, v in getattr(self.form, "e_extra", {}).items():
            out["x:" + k] = v[0]
        return out

    def _focus_name(self):
        w = QApplication.focusWidget()
        return next((k for k, v in self._fields().items() if v is w), None)

    def focus_first(self):
        for w in self._fields().values():
            w.setFocus()
            if isinstance(w, QLineEdit):
                w.selectAll()
            return

    def _set_err(self, text):
        self.err.setText(text)
        self.err.setVisible(bool(text))

    def flush(self):
        """Uloží hodnotu, kterou uživatel píše a políčko ještě neopustil."""
        if isinstance(self.form, _PanelForm):
            self._commit()
        elif isinstance(self.form, _PanelBulk):
            w = QApplication.focusWidget()
            if isinstance(w, QLineEdit) and w in self.form.rows.values():
                w.editingFinished.emit()

    def _commit(self):
        f = self.form
        if self._busy or not isinstance(f, _PanelForm):
            return
        new = f.result_channel(f.base)
        if new is None or (new.freq is None and not f.base.empty):
            self._set_err("" if f.incomplete() else t("ed.bad_freq"))
            return
        self._set_err("")
        if new == f.last or new.freq is None:
            return                        # nic se nezměnilo / zatím jen název
        m, num = self.app.model, f.base.number
        cur = next((c for c in m.all if c.number == num), None)
        if cur is None:
            return
        row = next((i for i, c in enumerate(m.visible) if c is cur), None)
        self._busy = True
        try:
            ok = m._commit_channel(row, cur, new)
        finally:
            self._busy = False
        if not ok:
            self._set_err(t("ed.bad_freq"))
            return
        fresh = next(c for c in m.all if c.number == num)
        show = _PanelForm(self.app, fresh, lambda: None)
        same = show.last == replace(new, number=show.last.number) \
            if show.last else False
        show.deleteLater()
        if same and not f.base.empty:     # rádio hodnoty nezměnilo
            f.base, f.last = fresh, show.last
            f.untouched()
            self._key = [replace(fresh)]
        else:                             # zkrácený název, nové volby…
            QTimer.singleShot(0, self._again)

    def _again(self):
        try:
            sel = self._selected()
            self._show(sel, [replace(c) for c in sel]) if len(sel) == 1 \
                else self.refresh()
        except RuntimeError:              # mezitím jiná obrazovka
            pass

    def _bulk(self, _key, changes):
        if self._busy:
            return
        nums = [c.number for c in self._key or []]
        self._busy = True
        try:
            self.app._apply_bulk(nums, changes)
        finally:
            self._busy = False
        QTimer.singleShot(0, self._refresh_later)

    def _refresh_later(self):
        try:
            self._key = self._key and [replace(c, name="\0") for c in self._key]
            self.refresh()
        except RuntimeError:
            pass


# ======================= pracovní vlákna =======================

class _Signals(QObject):
    done = Signal(object)
    error = Signal(str)
    progress = Signal(str)
    progress_pct = Signal(int)     # 0..100 (určitý průběh), -1 = neurčitý


class _Worker(QRunnable):
    def __init__(self, fn):
        super().__init__()
        self.fn = fn
        self.signals = _Signals()
        self.last_exc = None

    def run(self):
        try:
            result = self.fn(self.signals)
        except Exception as exc:  # noqa: BLE001
            traceback.print_exc()
            self.last_exc = exc
            self.signals.error.emit(str(exc))
            return
        self.signals.done.emit(result)


# ======================= vlastní titulková lišta =======================

class TitleBar(QFrame):
    """Horní lišta bezrámového okna: tažení + dvojklik maximalizuje."""

    def __init__(self, win):
        super().__init__()
        self._win = win

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            wh = self._win.windowHandle()
            if wh is not None:
                wh.startSystemMove()
                return
        super().mousePressEvent(e)

    def mouseDoubleClickEvent(self, e):
        self._win._toggle_max()
        super().mouseDoubleClickEvent(e)


class SizeGrip(QWidget):
    """Viditelně šrafovaný úchyt v pravém dolním rohu pro změnu velikosti
    bezrámového okna (nativní QSizeGrip je na tmavém motivu neviditelný)."""

    def __init__(self, window):
        super().__init__()
        self._win = window
        self._press = None
        self._start_size = None
        self.setFixedSize(18, 18)
        self.setCursor(Qt.SizeFDiagCursor)
        self.setToolTip(t("win.resize_hint"))

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        pen = QPen(QColor(T.DIM), 1.6)
        pen.setCapStyle(Qt.RoundCap)
        p.setPen(pen)
        w, h = self.width(), self.height()
        # tři diagonální čárky (šrafování) v pravém dolním rohu
        for off in (4, 9, 14):
            p.drawLine(QPointF(w - 3, h - off), QPointF(w - off, h - 3))
        p.end()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            # Ruční změna velikosti – spolehlivá i tam, kde WM neumí
            # startSystemResize (X11/Cinnamon apod.).
            self._press = e.globalPosition().toPoint()
            self._start_size = self._win.size()
            e.accept()
            return
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self._press is not None and self._start_size is not None:
            d = e.globalPosition().toPoint() - self._press
            mn = self._win.minimumSize()
            self._win.resize(
                max(self._start_size.width() + d.x(), mn.width()),
                max(self._start_size.height() + d.y(), mn.height()))
            e.accept()
            return
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        if self._press is not None:
            self._press = None
            self._start_size = None
            e.accept()
            return
        super().mouseReleaseEvent(e)


# ======================= hlavní okno =======================

class KreeketWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.radio = None
        self.features = None
        self.channels: list[backend.Channel] = []
        self.loaded_path: str | None = None
        self.scratch: list[backend.Channel] = []   # dočasný seznam pamětí
        self._scratch_filter_text = ""   # text filtru (drží se přes přepnutí)
        self.scratch_model: ChannelModel | None = None
        # zapamatovaný stav seznamů (označení + odrolování) pro přepínání sekcí
        self._view_state: dict[int, dict] = {}
        self._all_models: list[backend.RadioModel] | None = None
        # identy modelů, pro které lze udělat prázdný obraz bez čtení z rádia
        # (dopočítává se na pozadí, cache mezi spuštěními) – None = ještě neznámo
        self._blankable_idents: set[str] | None = None
        self._radio_filter = ""
        self._radio_vendor: str | None = None
        self.conn_ident: str | None = None   # ident ovladače vybraného rádia
        self.conn_label: str = ""            # čitelný název vybraného rádia
        self.conn_baud: int | None = None
        self.conn_device: str | None = None  # naposledy zvolený/nalezený port
        self._ble_address: str | None = None  # naposledy použité BLE rádio
        self._conn_is_ble = False            # poslední čtení proběhlo přes BLE
        self._load_conn_state()              # obnov poslední spojení z konfigurace
        self._rcfg_open: set | None = None   # rozbalené skupiny nastavení
        self._show_empty = True
        self._show_extra_cols = False
        self._is_new = False
        self._dirty_flag = False     # neuložené změny v sekci Paměti
        self._hist = history.History()   # Zpět / Znovu a přehled změn
        self._group = ""                 # záložka nad tabulkou
        self.panel = None                # panel úprav vpravo
        self._nav = NAV_KANALY
        self._update = None
        self.model: ChannelModel | None = None
        self.table: ChannelView | None = None
        self.pool = QThreadPool.globalInstance()
        self._workers: set = set()
        self._nav_collapsed = False

        i18n.load_saved_lang()
        T.load_saved(self._system_color_scheme())
        # kolečko myši nemění rozbalovací seznamy/číselná pole (celý program)
        install_wheel_guard(QApplication.instance())

        # bezrámové okno -> vlastní tmavá lišta (nativní titulek bývá světlý)
        self.setWindowFlag(Qt.FramelessWindowHint, True)
        icon_path = os.path.join(os.path.dirname(__file__), "assets",
                                 "icon.png")
        if os.path.exists(icon_path):
            self.setWindowIcon(QIcon(icon_path))
        self.setMinimumSize(900, 560)
        self.resize(1180, 740)

        self._build_ui()
        self._apply_theme()
        self._select_nav(NAV_KANALY)
        self._start_update_check()
        # při volbě „auto" reaguj na změnu světlého/tmavého režimu systému
        try:
            QApplication.styleHints().colorSchemeChanged.connect(
                self._on_system_scheme_changed)
        except Exception:
            pass

    # ---- sestavení skeletu ----
    def _build_ui(self):
        self.setWindowTitle(f"{APP_NAME} – {t('app.subtitle')}")
        self.nav_toggle_btn = None
        central = QWidget()
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        root.addWidget(self._topbar())

        mid = QHBoxLayout()
        mid.setContentsMargins(0, 0, 0, 0)
        mid.setSpacing(0)
        mid.addWidget(self._sidebar())

        right = QWidget()
        rlay = QVBoxLayout(right)
        rlay.setContentsMargins(0, 0, 0, 0)
        rlay.setSpacing(0)

        titlebar = ActBar("titlebar")
        self.titlebar = titlebar
        tlay = QHBoxLayout(titlebar)
        tlay.setContentsMargins(12, 6, 18, 6)
        tlay.setSpacing(8)
        self.nav_toggle_btn = QToolButton()
        self.nav_toggle_btn.setObjectName("navtoggle")
        self.nav_toggle_btn.setIconSize(QSize(20, 20))
        self.nav_toggle_btn.setIcon(
            look.icon("side", T.DIM, 20))
        self.nav_toggle_btn.setToolTip(t("app.toggle_menu"))
        self.nav_toggle_btn.clicked.connect(self._toggle_nav)
        tlay.addWidget(self.nav_toggle_btn)
        names = QWidget()
        nlay = QVBoxLayout(names)
        nlay.setContentsMargins(0, 0, 0, 0)
        nlay.setSpacing(0)
        self.title = ElidedLabel("")          # dlouhý název se zkrátí,
        self.title.setObjectName("title")     # tlačítka vpravo ne
        nlay.addWidget(self.title)
        self.subtitle = ElidedLabel("")       # rádio · neuloženo
        self.subtitle.setObjectName("subtitle")
        self.subtitle.setTextFormat(Qt.PlainText)
        sub = QHBoxLayout()
        sub.setSpacing(8)
        sub.addWidget(self.subtitle)
        self.changes_btn = QToolButton()      # přehled změn (počet)
        self.changes_btn.setObjectName("sublink")
        self.changes_btn.setCursor(Qt.PointingHandCursor)
        self.changes_btn.clicked.connect(lambda: self._show_changes())
        self.changes_btn.hide()
        for keys, step in (("Ctrl+Z", -1), ("Ctrl+Y", 1),
                           ("Ctrl+Shift+Z", 1)):
            QShortcut(QKeySequence(keys), self).activated.connect(
                lambda d=step: self._history_step(d))
        sub.addWidget(self.changes_btn)
        sub.addStretch(1)
        nlay.addLayout(sub)
        titlebar.add_soft(names, 130)
        self._names_box = names
        # obraz + komunikace s rádiem nahoře: v Pamětech i v Rádiu (do rádia
        # se zapisuje i jen změněné nastavení), v ostatních sekcích skryté
        self.top_actions = [
            titlebar.add_btn(self._toolbtn(text, cb, ic, name="topaction"))
            for text, cb, ic in (
                (t("app.new"), self._new_list, "plus"),
                (t("app.open_image"), self._pick_file, "folder"),
                (t("app.save_image"), self._save_image, "save"))]
        for text, cb, ic, col, tint in (
                (t("rw.read"), self._radio_read_flow, "down", T.OK, "read"),
                (t("rw.write"), self._radio_write_flow, "up", T.ERROR, "write")):
            b = self._toolbtn(text, cb, ic, name="topaction", color=col)
            b.setProperty("tint", tint)
            tlay.addWidget(b)            # čtení a zápis vždy celým popiskem
            self.top_actions.append(b)
        rlay.addWidget(titlebar)

        self.body = QWidget()
        self.body_lay = QVBoxLayout(self.body)
        self.body_lay.setContentsMargins(18, 6, 18, 10)
        self.body_lay.setSpacing(0)
        rlay.addWidget(self.body, 1)

        mid.addWidget(right, 1)
        root.addLayout(mid, 1)

        self.setCentralWidget(central)

        # status bar (s vlastním šrafovaným úchytem pro změnu velikosti okna)
        sb = QStatusBar()
        sb.setSizeGripEnabled(False)
        self.status = QLabel(t("status.ready"))
        self.status_right = QLabel("")
        sb.addWidget(self.status)
        # ukazatel probíhající komunikace s rádiem (obousměrně)
        self.comm_busy_lbl = QLabel("")
        self.comm_busy_lbl.setObjectName("commbusy")
        self.comm_busy_lbl.setVisible(False)
        self.comm_bar = QProgressBar()
        self.comm_bar.setObjectName("commbar")
        self.comm_bar.setRange(0, 0)          # neurčitý (animovaný) průběh
        self.comm_bar.setTextVisible(False)
        self.comm_bar.setFixedWidth(180)
        self.comm_bar.setFixedHeight(8)
        self.comm_bar.setVisible(False)
        sb.addPermanentWidget(self.comm_busy_lbl)
        sb.addPermanentWidget(self.comm_bar)
        sb.addPermanentWidget(self.status_right)
        sb.addPermanentWidget(SizeGrip(self))
        self.setStatusBar(sb)

    def _topbar(self):
        bar = TitleBar(self)
        bar.setObjectName("topbar")
        bar.setFixedHeight(40)
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(12, 0, 6, 0)
        lay.setSpacing(2)

        logo = QLabel()
        icon_path = os.path.join(os.path.dirname(__file__), "assets",
                                 "icon_128.png")
        if os.path.exists(icon_path):
            logo.setPixmap(QPixmap(icon_path).scaled(
                20, 20, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        lay.addWidget(logo)
        mark = QLabel(APP_NAME)
        mark.setObjectName("mark")
        lay.addWidget(mark)
        # indikátor nastaveného rádia (model + zkrácený port) ze sekce Rádio
        self.conn_indicator = QLabel("")
        self.conn_indicator.setObjectName("dim")
        lay.addWidget(self.conn_indicator)
        lay.addSpacing(12)
        lay.addStretch(1)
        self._update_conn_indicator()

        # tlačítka souboru (Nový/Otevřít/Uložit) jsou nově dole v sekci Paměti,
        # ne tady v horní liště (ať se nepletou do ostatních sekcí)

        # ovládání okna (bezrámové)
        lay.addSpacing(10)
        lay.addWidget(self._win_ctrl("—", self.showMinimized))
        lay.addWidget(self._win_ctrl("☐", self._toggle_max))
        lay.addWidget(self._win_ctrl("✕", self.close, close=True))
        return bar

    def _win_ctrl(self, text, cb, close=False):
        b = QToolButton()
        b.setText(text)
        b.setObjectName("winclose" if close else "winctrl")
        b.clicked.connect(lambda: cb())
        return b

    def _toggle_max(self):
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()

    def _toolbtn(self, text, cb, icon=None, name=None, color=None):
        b = QToolButton()
        b.setText(text)
        if name:
            b.setObjectName(name)
        if icon is not None:
            look.set_icon(b, icon, color)
            b.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        b.clicked.connect(lambda: cb())
        return b

    def _sidebar(self):
        frame = QFrame()
        frame.setObjectName("sidebar")
        self.sidebar_frame = frame
        lay = QVBoxLayout(frame)
        lay.setContentsMargins(0, 8, 0, 8)
        lay.setSpacing(2)

        self.nav = QListWidget()
        self.nav.setObjectName("nav")
        self.nav.setFrameShape(QFrame.NoFrame)
        self.nav.setIconSize(QSize(20, 20))
        # menu se nikdy neroluje do strany – šířka se přizpůsobí textům
        self.nav.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.nav.setTextElideMode(Qt.ElideRight)
        # pořadí musí odpovídat NAV_* konstantám
        self._nav_labels = [t("nav.channels"), t("nav.radio_cfg"),
                            t("nav.temp"), t("nav.settings"), t("nav.about")]
        self._nav_items = []
        nav_icons = [look.icon(n, T.DIM, 20, selected=T.ACCENT)
                     for n in ("mem", "radio", "stack", "gear")]
        # dole, odděleně od práce s rádiem: Nastavení programu (O programu je
        # jeho záložka) – položky NAV_SETTINGS i NAV_ABOUT sdílí jeden řádek
        self.nav_bottom = QListWidget()
        self.nav_bottom.setObjectName("nav")
        self.nav_bottom.setFrameShape(QFrame.NoFrame)
        self.nav_bottom.setIconSize(QSize(20, 20))
        self.nav_bottom.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.nav_bottom.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.nav_bottom.setTextElideMode(Qt.ElideRight)
        for i, label in enumerate(self._nav_labels[:NAV_SETTINGS]):
            it = QListWidgetItem(nav_icons[i], self._nav_text(i), self.nav)
            it.setToolTip(label)
            self._nav_items.append(it)
        it = QListWidgetItem(nav_icons[NAV_SETTINGS],
                             self._nav_text(NAV_SETTINGS), self.nav_bottom)
        it.setToolTip(t("nav.settings"))
        self._nav_items += [it, it]          # NAV_SETTINGS, NAV_ABOUT
        # obě části menu mají vždy platnou „aktuální“ položku (zvýraznění
        # dělá jen výběr) – jinak by ji Qt při převzetí fokusu (např. když se
        # během přenosu zablokuje druhá část) samo nastavilo a přepnulo stránku
        self.nav.currentRowChanged.connect(self._select_nav)
        self.nav.itemClicked.connect(
            lambda it: self._nav != self.nav.row(it)
            and self._select_nav(self.nav.row(it)))
        for sig in (self.nav_bottom.itemClicked, self.nav_bottom.itemActivated):
            sig.connect(lambda _it: self._nav != NAV_SETTINGS
                        and self._select_nav(NAV_SETTINGS))
        self._sync_nav_rows(self._nav)
        lay.addWidget(self.nav, 1)
        sep = QFrame()
        sep.setObjectName("hsep")
        sep.setFixedHeight(1)
        lay.addWidget(sep)
        lay.addWidget(self.nav_bottom)
        self._apply_nav_collapsed()
        return frame

    def _fit_nav_bottom(self):
        """Výška spodního menu na jednu položku (okraje z QSS)."""
        try:
            fm = self.nav_bottom.fontMetrics()
            h = max(self.nav_bottom.sizeHintForRow(0),
                    max(fm.height(), 20) + 24)
        except RuntimeError:
            return
        self.nav_bottom.setFixedHeight(h + 2 * self.nav_bottom.frameWidth() + 4)

    def _sync_nav_rows(self, index):
        """Zvýrazní položku menu (nahoře, nebo Nastavení dole) bez signálů.
        Aktuální řádek zůstává v obou seznamech platný, mění se jen výběr."""
        bottom = index in (NAV_SETTINGS, NAV_ABOUT)
        for lst, row, active in ((self.nav, index, not bottom),
                                 (self.nav_bottom, 0, bottom)):
            lst.blockSignals(True)
            if active:
                lst.setCurrentRow(row)
                lst.item(row).setSelected(True)
            else:
                if lst.currentRow() < 0:
                    lst.setCurrentRow(0)
                lst.clearSelection()
            lst.blockSignals(False)

    def _used_count(self):
        """Obsazené paměti celého obrazu (i v částech, které nejsou vidět)."""
        return (sum(1 for c in self.channels or () if not c.empty)
                + parts.others_used(self.radio))

    def _nav_text(self, i):
        """Popisek položky menu; u Pamětí a Dočasného seznamu s počtem
        obsazených řádků v závorce."""
        label = self._nav_labels[i]
        if i == NAV_KANALY:
            return f"{label} ({self._used_count()})"
        if i == NAV_TEMP:
            n = sum(1 for c in self.scratch if not c.empty)
            return f"{label} ({n})"
        if i in (NAV_SETTINGS, NAV_ABOUT):
            label = self._nav_labels[NAV_SETTINGS]
            if getattr(self, "_update", None):
                return f"{label}  ●"
        return label

    def _update_nav_counts(self):
        """Obnoví počty v závorkách u Pamětí a Dočasného seznamu."""
        items = getattr(self, "_nav_items", None)
        if not items or self._nav_collapsed:
            return
        for i in (NAV_KANALY, NAV_TEMP):
            items[i].setText(self._nav_text(i))
        self._fit_sidebar_width()

    def _fit_sidebar_width(self):
        """Šířka levého menu podle nejdelší položky (jazyk, počty v závorce),
        aby se text vešel celý – min. 180 px, max. 300 px (u širšího písma
        úměrně víc)."""
        if getattr(self, "sidebar_frame", None) is None:
            return
        if self._nav_collapsed:
            self.sidebar_frame.setFixedWidth(62)
            return
        try:
            need = max(self.nav.sizeHintForColumn(0),
                       self.nav_bottom.sizeHintForColumn(0)) \
                + 2 * self.nav.frameWidth() + 6
        except RuntimeError:
            return
        # strop roste s písmem (jiné systémové písmo, zvětšené písmo)
        cap = max(300, self.nav.fontMetrics().horizontalAdvance("x" * 40))
        width = max(180, min(cap, need))
        if self.sidebar_frame.width() != width:
            self.sidebar_frame.setFixedWidth(width)

    def _apply_nav_collapsed(self):
        collapsed = self._nav_collapsed
        for i, it in enumerate(self._nav_items):
            it.setText("" if collapsed else self._nav_text(i))
        self._fit_nav_bottom()
        self._fit_sidebar_width()

    def _toggle_nav(self):
        self._nav_collapsed = not self._nav_collapsed
        self._apply_nav_collapsed()

    # ---- obsah těla ----
    def _set_body(self, widget):
        while self.body_lay.count():
            item = self.body_lay.takeAt(0)
            w = item.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()
        self.body_lay.addWidget(widget)

    # ---- jazyk / téma ----
    def _apply_theme(self):
        app = QApplication.instance()
        if app is not None:
            pal = app.palette()          # odkazy v textech barvou tématu
            pal.setColor(QPalette.Link, QColor(T.ACCENT))
            pal.setColor(QPalette.LinkVisited, QColor(T.ACCENT))
            app.setPalette(pal)
            app.setStyleSheet(qss())

    @staticmethod
    def _system_color_scheme():
        """Vrátí 'light'/'dark' podle systémového nastavení (Qt styleHints)."""
        try:
            sh = QApplication.styleHints()
            cs = sh.colorScheme()
            if cs == Qt.ColorScheme.Light:
                return "light"
            if cs == Qt.ColorScheme.Dark:
                return "dark"
        except Exception:
            pass
        return "dark"

    def _on_system_scheme_changed(self, *_):
        """Systém přepnul světlý/tmavý režim – při volbě „auto" následuj."""
        if getattr(T, "pref", "auto") == "auto":
            T.set_pref("auto", self._system_color_scheme())
            self._rebuild()

    def _toggle_theme(self):
        T.apply("light" if T.mode == "dark" else "dark")
        T.save()
        self._rebuild()

    def _set_language(self, code):
        i18n.set_lang(code)
        self._rebuild()

    def _rebuild(self):
        # zachovej svislou pozici scrollu aktuální stránky (nastavení ap.),
        # ať změna jazyka/motivu neskočí nahoru na začátek
        old_scroll = None
        cur = getattr(self, "_cur_scroll", None)
        if cur is not None:
            try:
                old_scroll = cur.verticalScrollBar().value()
            except RuntimeError:
                old_scroll = None
        self._cur_scroll = None
        self._build_ui()
        self._apply_theme()
        self._select_nav(self._nav)
        new = getattr(self, "_cur_scroll", None)
        if old_scroll and new is not None:
            QTimer.singleShot(
                0, lambda v=old_scroll, a=new: a.verticalScrollBar().setValue(v))

    # ---- pomocné ----
    @property
    def _dirty(self):
        return self._dirty_flag

    @_dirty.setter
    def _dirty(self, value):
        self._dirty_flag = bool(value)
        self._update_subtitle()

    def _update_subtitle(self):
        """Pod názvem sekce: rádio · neuloženo (i zvýrazněné tlačítko)."""
        lbl = getattr(self, "subtitle", None)
        if lbl is None:
            return
        parts = []
        if (self.radio is not None
                and self._nav in (NAV_KANALY, NAV_RADIO_CFG)):
            if self._is_new and self._nav == NAV_KANALY:
                parts.append(t("ch.new_title", n=len(self.channels)))
            else:
                parts.append(f"{self.radio.VENDOR} {self.radio.MODEL}")
            if self._dirty_flag:
                parts.append(t("app.unsaved"))
        try:
            lbl.setText("  ·  ".join(parts))
            lbl.setVisible(bool(parts))
            save = self.top_actions[2]
            if save.property("unsaved") != self._dirty_flag:
                save.setProperty("unsaved", self._dirty_flag)
                save.style().unpolish(save)
                save.style().polish(save)
        except RuntimeError:             # okno se právě přestavuje
            pass
        self._hist_refresh()

    def _autosave(self, commit=True):
        """Uloží aktuální stav do pracovního souboru a označí, že od posledního
        vědomého *Uložit obraz* existují změny (kvůli dotazu při zavírání).
        ``commit`` = přidat krok pro Zpět."""
        if commit:
            self._hist.commit(self.radio)
        backend.save_radio(self.radio, self.loaded_path)
        self._dirty = True

    # ---- Zpět / Znovu a přehled změn ----
    def _hist_start(self, kind):
        self._group = ""
        self._hist.start(self.radio, self.channels, kind)
        self._hist_refresh()

    def _hist_refresh(self):
        """Proužky u změněných kanálů, počet změn a tlačítka Zpět / Znovu."""
        nums, on = set(), False
        if self.radio is not None:
            nums = self._hist.changed_numbers(self.channels)
            on = bool(nums) or self._hist.differs(self.radio)
        try:
            btn = getattr(self, "changes_btn", None)
            if btn is not None:
                btn.setText(t("hist.title") + (f" ({len(nums)})" if nums
                                               else ""))
                show = on and self._nav in (NAV_KANALY, NAV_RADIO_CFG)
                if btn.isHidden() == show:
                    btn.setVisible(show)
                    # odkaz potřebuje místo → tlačítka se dřív zúží na ikony
                    self.titlebar.set_least(self._names_box,
                                            270 if show else 130)
            if self._nav == NAV_KANALY and self.model is not None:
                self.model.set_changed(nums)
                self.undo_btn.setEnabled(self._hist.can_undo)
                self.redo_btn.setEnabled(self._hist.can_redo)
        except (AttributeError, RuntimeError):    # okno se právě přestavuje
            pass

    def _channel_saved(self, fresh):
        """Jeden kanál upravený v tabulce nebo v panelu."""
        self.channels = [fresh if c.number == fresh.number else c
                         for c in self.channels]
        self._update_groups()
        self._hist_refresh()

    def _change_tip(self, c):
        """Bublina u čísla změněného kanálu."""
        old = [b for b in self._hist.base_channels if b.number == c.number]
        return "\n".join(r["text"] for r in history.rows(
            history.diff(old, [c]), t))

    def _history_step(self, delta):
        """Zpět (-1) / Znovu (+1)."""
        if (self._nav not in (NAV_KANALY, NAV_RADIO_CFG)
                or not self._radio_loaded() or not self.body.isEnabled()):
            return                      # běží čtení nebo zápis
        if not self._flush_radio_settings():
            return
        if not self._hist.step(self.radio, delta):
            return
        self._rs_pending = False
        try:
            self._autosave(commit=False)
        except Exception as exc:
            self.notify(t("act.write_error", err=exc))
        if self._nav == NAV_RADIO_CFG:
            self.channels, self.features = backend.read_channels(self.radio)
            self._show_radio_settings()
            self._update_nav_counts()
            self._hist_refresh()
        else:
            self._reload_channels(select=set(self.model.checked)
                                  if self.model else None, scroll=False)
        self.notify(t("hist.undone" if delta < 0 else "hist.redone"))

    def _change_rows(self):
        """Řádky přehledu změn (chvíli trvá jen u velkých DMR rádií)."""
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            return history.rows(self._hist.changes(
                self.radio, self.channels,
                lambda attr, v: dup_label(v) if attr == "duplex" and v
                else v), t)
        finally:
            QApplication.restoreOverrideCursor()

    def _show_changes(self):
        if self._flush_radio_settings():
            ChangesDialog(self, self._change_rows(), self._hist.kind).exec()

    def _confirm_write(self, n_used):
        """Dotaz před zápisem do rádia s přehledem změn."""
        text = (t("rw.write_confirm", n=n_used) if n_used
                else t("rw.write_confirm_empty"))
        dlg = ChangesDialog(self, self._change_rows(), self._hist.kind,
                            title=t("rw.write_title"), text=text,
                            yes_label=t("rw.write_yes"))
        return dlg.exec() == QDialog.Accepted

    def _update_groups(self):
        """Záložky skupin nad tabulkou podle zón nebo scan-listů."""
        if self._nav != NAV_KANALY or self.model is None:
            return
        try:
            self._group = self.groups.fill(self.channels, self._group,
                                           self.radio)
        except (AttributeError, RuntimeError):
            return
        if self.model.group != self._group:
            self.model.set_group(self._group)

    def _on_group(self, key):
        if key.startswith("p:"):
            # rozepsané políčko v panelu patří ještě staré části
            w = QApplication.focusWidget()
            if w is not None:
                w.clearFocus()
            self.panel.flush()
            self._group = ""
            self._hist.show_part(self.radio, int(key[2:]))
            self.model.set_group("")
            QTimer.singleShot(0, self._reload_channels)   # záložka se právě kliká
            return
        self._group = key
        if self.model is not None:
            self.model.set_group(key)

    def closeEvent(self, e):
        self._flush_radio_settings()
        if getattr(self, "_dirty", False):
            box = QMessageBox(self)
            box.setIcon(QMessageBox.Warning)
            box.setWindowTitle(t("close.title"))
            box.setText(t("close.text"))
            save = box.addButton(t("close.save"), QMessageBox.AcceptRole)
            box.addButton(t("close.discard"), QMessageBox.DestructiveRole)
            cancel = box.addButton(t("temp.cancel"), QMessageBox.RejectRole)
            self._style_cancel(cancel)
            box.setDefaultButton(save)
            box.setEscapeButton(cancel)
            box.exec()
            clicked = box.clickedButton()
            if clicked is cancel:
                e.ignore()
                return
            if clicked is save:
                if not self._save_image():   # uživatel zrušil dialog uložení
                    e.ignore()
                    return
        e.accept()

    def notify(self, msg):
        self.status.setText(msg)
        self.statusBar().showMessage(msg, 5000)

    def _set_status(self, msg):
        self.status.setText(msg)

    def _update_status_right(self):
        parts = []
        if self.radio is not None:
            parts.append(f"{self.radio.VENDOR} {self.radio.MODEL}")
        if self.loaded_path:
            parts.append(os.path.basename(self.loaded_path))
        parts.append(i18n.get_lang().upper())
        self.status_right.setText("   ·   ".join(parts))

    def _radio_loaded(self):
        return self.radio is not None

    def _start(self, worker, comm=False, direction=""):
        """Spustí worker a podrží referenci, dokud nedoběhne. Při comm=True
        zobrazí ukazatel probíhající komunikace s rádiem."""
        self._workers.add(worker)
        if comm:
            self._comm_busy(True, direction)
            worker.signals.progress_pct.connect(self._comm_progress)
            worker.signals.done.connect(lambda *_: self._comm_busy(False))
            worker.signals.error.connect(lambda *_: self._comm_busy(False))
        worker.signals.done.connect(lambda *_: self._workers.discard(worker))
        worker.signals.error.connect(lambda *_: self._workers.discard(worker))
        self.pool.start(worker)

    def _comm_busy(self, on, direction=""):
        """Zobrazí/skryje ukazatel komunikace s rádiem (↓ čtení / ↑ zápis).
        Během operace zakáže přepínání sekcí, ať se nerozbíhá/neruší UI uprostřed
        čtení nebo zápisu (jinak může dojít ke smazání widgetů a nedokončení)."""
        # během operace zakaž navigaci i celé tělo (tabulka, tlačítka, editace) –
        # ukazatel průběhu je ve status baru, ten zůstává aktivní; jediné, co
        # uživatel může, je čekat
        for widget in (getattr(self, "nav", None),
                       getattr(self, "nav_bottom", None),
                       getattr(self, "body", None)):
            if widget is not None:
                try:
                    widget.setEnabled(not on)
                except RuntimeError:
                    pass
        bar = getattr(self, "comm_bar", None)
        lbl = getattr(self, "comm_busy_lbl", None)
        if bar is None:
            return
        try:
            if on and direction:
                lbl.setText(direction)
            lbl.setVisible(bool(on and direction))
            if on:
                # start vždy jako neurčitý (handshake), procenta přijdou vzápětí
                self._comm_bar_busy(bar, True)
                bar.setRange(0, 0)
                bar.setTextVisible(False)
            bar.setVisible(bool(on))
        except RuntimeError:
            pass

    @staticmethod
    def _comm_bar_busy(bar, busy):
        """Přepne vzhled baru mezi neurčitým (animovaný blok) a určitým (čára)."""
        if bar.property("busy") == bool(busy):
            return
        bar.setProperty("busy", bool(busy))
        bar.style().unpolish(bar)
        bar.style().polish(bar)

    def _comm_progress(self, pct):
        """Určitý průběh: čára roste podle procent; pct < 0 = neurčitý (animovaný)."""
        bar = getattr(self, "comm_bar", None)
        if bar is None:
            return
        try:
            bar.setTextVisible(False)   # bez čísel, jen rostoucí čára
            if pct < 0:
                self._comm_bar_busy(bar, True)
                bar.setRange(0, 0)
            else:
                self._comm_bar_busy(bar, False)
                if bar.maximum() != 100:
                    bar.setRange(0, 100)
                bar.setValue(max(0, min(100, pct)))
        except RuntimeError:
            pass

    def _primary_btn(self, text, cb):
        b = QPushButton(text)
        b.setObjectName("primary")
        b.clicked.connect(lambda: cb())
        return b

    def _btn(self, text, cb):
        b = QPushButton(text)
        b.clicked.connect(lambda: cb())
        return b

    def _act_btn(self, text, ic, cb):
        b = self._btn(text, cb)
        b.setObjectName("act")
        look.set_icon(b, ic, T.ACCENT)
        b.setToolTip(text)
        return b

    def _act_bar(self, actions):
        """Lišta úprav nad tabulkou: ikony s popiskem, vpravo nápověda."""
        bar = ActBar("selbar")
        bl = QHBoxLayout(bar)
        bl.setContentsMargins(5, 4, 8, 4)
        bl.setSpacing(2)
        for text, ic, cb in actions:
            bar.add_btn(self._act_btn(text, ic, cb))
        bar.hint = ElidedLabel(t("ed.hint_qt"))
        bar.hint.setAlignment(Qt.AlignmentFlag.AlignRight)
        bl.addSpacing(10)
        bar.add_soft(bar.hint)
        bl.addStretch(0)
        return bar

    @staticmethod
    def _style_search(edit):
        """Hledací pole s lupou, zaoblené."""
        edit.setObjectName("search")
        edit.setClearButtonEnabled(True)
        edit.addAction(look.icon("search", T.DIM), QLineEdit.LeadingPosition)

    def _cancel_btn(self, text, cb):
        """Tlačítko Zrušit – podbarvené a určené k umístění jako poslední."""
        b = QPushButton(text)
        b.setObjectName("cancelbtn")
        b.clicked.connect(lambda: cb())
        return b

    @staticmethod
    def _style_cancel(btn):
        """Dá existujícímu tlačítku (např. v QMessageBoxu) vzhled Zrušit."""
        if btn is None:
            return
        btn.setObjectName("cancelbtn")
        st = btn.style()
        if st is not None:
            st.unpolish(btn)
            st.polish(btn)

    # ---- navigace ----
    def _save_view_state(self):
        """Uloží označení a odrolování právě zobrazeného seznamu."""
        nav = self._nav
        model = table = None
        if nav == NAV_KANALY:
            model, table = self.model, getattr(self, "table", None)
        elif nav == NAV_TEMP:
            model, table = self.scratch_model, getattr(self, "scratch_table", None)
        if model is None or table is None:
            return
        try:
            self._view_state[nav] = {
                "checks": set(model.checked),
                "scroll": table.verticalScrollBar().value()}
        except RuntimeError:
            pass    # widget už byl nahrazen

    def _restore_view_state(self, nav, model, table):
        """Obnoví označení a odrolování seznamu po návratu do sekce."""
        st = self._view_state.get(nav)
        if not st or model is None or table is None:
            return
        try:
            nums = {c.number for c in model.visible}
            model.set_checked(st.get("checks", set()) & nums)
        except RuntimeError:
            pass
        scroll = st.get("scroll", 0)
        # scroll až po rozložení (jinak je viewport ještě nulový)
        QTimer.singleShot(0, lambda: self._apply_scroll(table, scroll))

    @staticmethod
    def _apply_scroll(table, value):
        try:
            sb = table.verticalScrollBar()
            sb.setValue(min(value, sb.maximum()))
        except RuntimeError:
            pass

    def _select_nav(self, index):
        if index < 0:
            return
        if self._nav == NAV_RADIO_CFG and index != NAV_RADIO_CFG:
            self._flush_radio_settings()
        elif self._nav == NAV_KANALY:
            self._panel_flush()
        self._save_view_state()
        self._nav = index
        self._sync_nav_rows(index)
        for b in self.top_actions:
            b.setVisible(index in (NAV_KANALY, NAV_RADIO_CFG))
        if index == NAV_KANALY:
            self._show_channels()
        elif index == NAV_RADIO_CFG:
            self._show_radio_settings()
        elif index == NAV_TEMP:
            self._show_scratch()
        elif index == NAV_SETTINGS:
            self._show_settings()
        else:
            self._show_about()
        self._update_status_right()
        self._update_nav_counts()
        self._update_subtitle()
        self.titlebar.fit()

    # ================= obrazovka: Kanály =================
    def _show_channels(self):
        if not self._radio_loaded():
            self.title.setText(t("nav.channels"))
            w = QWidget()
            lay = QVBoxLayout(w)
            lay.setContentsMargins(0, 0, 0, 0)
            lay.addStretch(2)
            col = QVBoxLayout()
            col.setSpacing(12)
            logo = QLabel()
            logo.setPixmap(QIcon(os.path.join(
                os.path.dirname(__file__), "assets", "icon_256.png")).pixmap(
                    QSize(88, 88), self.devicePixelRatioF()))
            logo.setAlignment(Qt.AlignCenter)
            col.addWidget(logo)
            lbl = QLabel(t("ch.none_loaded"))
            lbl.setObjectName("hello")
            lbl.setAlignment(Qt.AlignCenter)
            lbl.setWordWrap(True)
            col.addWidget(lbl)
            col.addSpacing(8)
            for text, cb, ic, main in (
                    (t("rw.read"), self._radio_read_flow, "down", True),
                    (t("app.open_image"), self._pick_file, "folder", False),
                    (t("app.new"), self._new_list, "plus", False)):
                b = self._btn(text, cb)
                b.setObjectName("heromain" if main else "hero")
                look.set_icon(b, ic, T.BG if main else T.ACCENT, 22)
                b.setCursor(Qt.PointingHandCursor)
                col.addWidget(b)
            box = QWidget()
            box.setLayout(col)
            box.setFixedWidth(440)
            lay.addWidget(box, 0, Qt.AlignHCenter)
            lay.addStretch(3)
            self._set_body(w)
            self.model = None
            self.table = None
            return

        self.title.setText(t("nav.channels"))

        w = PanelHost()
        lay = w.main
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)

        top = QHBoxLayout()
        self.ch_filter = QLineEdit()
        self.ch_filter.setPlaceholderText(t("ch.filter_hint"))
        self._style_search(self.ch_filter)
        self.ch_filter.textChanged.connect(
            lambda s: self.model.set_filter(s) if self.model else None)
        need = (self.ch_filter.fontMetrics().horizontalAdvance(
            t("ch.filter_hint")) + 48)
        self.ch_filter.setMinimumWidth(min(max(190, need), 360))
        self.ch_filter.setMaximumWidth(min(max(320, need), 420))
        top.addWidget(self.ch_filter, 1)
        self.hide_empty_cb = Chip(t("ch.hide_empty"))
        self.hide_empty_cb.setChecked(not self._show_empty)
        self.hide_empty_cb.toggled.connect(
            lambda hide: self._on_toggle_empty(not hide))
        top.addWidget(self.hide_empty_cb)
        self.show_extra_cb = Chip(t("ch.show_extra"))
        self.show_extra_cb.setChecked(getattr(self, "_show_extra_cols", False))
        self.show_extra_cb.toggled.connect(self._on_toggle_extra)
        top.addWidget(self.show_extra_cb)
        self.panel_cb = Chip(t("panel.show"))
        self.panel_cb.setChecked(get_flag(CFG_PANEL, True))
        self.panel_cb.toggled.connect(self._on_toggle_panel)
        top.addWidget(self.panel_cb)
        top.addStretch(1)
        lay.addLayout(top)
        self.groups = GroupBar(self._on_group)
        lay.addWidget(self.groups)

        bar = self._act_bar([
            (t("ed.edit"), "edit", self._edit_selected),
            (t("ed.move_up"), "mup", lambda: self._move_sel(-1)),
            (t("ed.move_down"), "mdown", lambda: self._move_sel(1)),
            (t("ed.insert"), "insert", self._insert_sel),
            (t("ed.delete_shift"), "trash", self._delete_sel),
            (t("ed.erase"), "erase", self._erase_sel),
        ] + ([(t("zone.btn"), "zones", self._edit_zones)]
             if zones.supported(self.radio) else []))
        self.undo_btn = self._act_btn("", "undo",
                                      lambda: self._history_step(-1))
        self.undo_btn.setToolTip(t("hist.undo") + " (Ctrl+Z)")
        self.redo_btn = self._act_btn("", "redo",
                                      lambda: self._history_step(1))
        self.redo_btn.setToolTip(t("hist.redo") + " (Ctrl+Y)")
        for i, b in enumerate((self.undo_btn, self.redo_btn)):
            b.setEnabled(False)
            b.setVisible(history.supported(self.radio))
            bar.layout().insertWidget(i, b)
        self.sel_label = QLabel(t("ed.selected", n=0))
        bar.layout().addWidget(self.sel_label)
        self.clear_sel_btn = self._act_btn(t("ed.clear_sel"), "close",
                                           self._clear_sel)
        bar.layout().addWidget(self.clear_sel_btn)
        self.sel_bar = bar
        lay.addWidget(bar)

        self.model = ChannelModel(self, self.channels)
        # obnov zaškrtnuté přepínače (jinak checkbox zůstane zaškrtnutý, ale
        # model se po návratu do sekce postaví s výchozím stavem → nesoulad)
        self.model.set_show_extra(getattr(self, "_show_extra_cols", False))
        self.model.set_show_empty(getattr(self, "_show_empty", True))
        self.table = ChannelView()
        self.table.setModel(self.model)
        self._configure_table(self.table)
        lay.addWidget(self.table, 1)
        self.panel = EditPanel(self)
        w.set_panel(self.panel, self.panel_cb)

        self._set_body(w)
        self._update_groups()
        self._restore_view_state(NAV_KANALY, self.model, self.table)
        self._update_sel_label()
        self._hist_refresh()

    def _on_toggle_panel(self, value):
        set_flag(CFG_PANEL, bool(value))
        self.panel.parentWidget().fit()
        self._panel_refresh()

    def _panel_moved(self):
        """Panel se ukázal, schoval nebo se změnila šířka okna."""
        QTimer.singleShot(0, self._fit_later)

    def _fit_later(self):
        try:
            if self._nav == NAV_KANALY and self.table is not None:
                self._apply_col_widths(self.table)
        except RuntimeError:             # mezitím jiná obrazovka
            pass

    def _panel_refresh(self):
        try:
            if self.panel is not None and self._nav == NAV_KANALY:
                self.panel.refresh()
        except RuntimeError:
            pass

    def _panel_flush(self):
        """Dopsanou, ale ještě neopuštěnou hodnotu z panelu uloží."""
        try:
            if self.panel is not None and self._nav == NAV_KANALY:
                self.panel.flush()
        except RuntimeError:
            pass

    def _configure_table(self, view):
        view.setSelectionBehavior(QAbstractItemView.SelectRows)
        view.setSelectionMode(QAbstractItemView.NoSelection)
        view.setAlternatingRowColors(False)
        view.setShowGrid(False)
        view.setFrameShape(QFrame.NoFrame)
        view.setWordWrap(False)
        view.setCornerButtonEnabled(False)
        view.setEditTriggers(QAbstractItemView.DoubleClicked |
                             QAbstractItemView.SelectedClicked |
                             QAbstractItemView.EditKeyPressed |
                             QAbstractItemView.AnyKeyPressed)
        vh = view.verticalHeader()
        vh.setVisible(False)
        vh.setDefaultSectionSize(ROW_H)
        vh.setSectionResizeMode(QHeaderView.Fixed)
        hh = view.horizontalHeader()
        hh.setHighlightSections(False)
        hh.setFixedHeight(36)
        hh.setDefaultSectionSize(92)      # výchozí šířka i pro extra sloupce
        hh.setSectionsMovable(True)       # přesouvání sloupců tažením hlavičky
        hh.setSectionsClickable(True)     # klik na hlavičku = řazení
        # jeden delegát pro celý pohled: rozhoduje podle sloupce (combo / spin /
        # text), takže zahrne i CTCSS a dynamické extra sloupce
        view.setItemDelegate(ComboDelegate(self, view))
        self._apply_col_widths(view)
        view.nocut = _NoCut(view, {COL_NAME: None, COL_RX: _mono()})
        view.setSortingEnabled(True)
        hh.setSortIndicator(COL_NUM, Qt.AscendingOrder)
        hh.setSortIndicatorShown(True)

    def _apply_col_widths(self, view):
        hh = view.horizontalHeader()
        # Všechny sloupce ručně měnitelné (Interactive) – uživatel si tahá šířku
        # i přehazuje pořadí. Roztahovací (None) sloupce dostanou rozumnou
        # výchozí šířku; poslední volné místo vyplní poslední sloupec.
        hh.setStretchLastSection(True)
        default_w = {COL_NAME: 170, COL_COMMENT: 180}
        for col, spec in enumerate(CH_COLS):
            hh.setSectionResizeMode(col, QHeaderView.Interactive)
            width = spec[3]
            view.setColumnWidth(col, width if width is not None
                                else default_w.get(col, 140))
        view.setColumnHidden(COL_ZONES, view is not self.table
                             or not zones.supported(self.radio))
        if view is self.table:
            self._fit_cols()

    def _fit_cols(self):
        """Tabulka vedle panelu: sloupce podle obsahu, a když se ani tak
        nevejdou, další sloupce hned za frekvenci – jinak by zůstaly celé
        mimo obraz a jejich zapnutí by nebylo vidět."""
        view, m = self.table, self.model
        if view is None or m is None or view.model() is not m:
            return
        hh = view.horizontalHeader()
        first = [COL_NUM, COL_NAME, COL_RX]
        extra = list(range(len(CH_COLS), m.columnCount()))
        base = [c for c in range(len(CH_COLS)) if c not in first]
        order = first + base + extra
        if self.panel is not None and not self.panel.isHidden():
            fm, mono = view.fontMetrics(), QFontMetrics(_mono())
            hf = QFont(hh.font())
            hf.setBold(True)
            hm = QFontMetrics(hf)
            used = [c for c in m.all if not c.empty]
            for col in order[1:]:
                f = mono if col < len(CH_COLS) and CH_COLS[col][2] else fm
                head = m.headerData(col, Qt.Horizontal) or ""
                texts = {m._display(c, col) for c in used}
                w = max([hm.horizontalAdvance(head) + 20]
                        + [f.horizontalAdvance(x) + 30 for x in texts])
                view.setColumnWidth(col, min(max(w, 52), 220))
            total = sum(view.columnWidth(c) for c in order
                        if not view.isColumnHidden(c))
            if extra and total > view.viewport().width():
                order = first + extra + base
        else:
            for col in extra:
                view.setColumnWidth(col, hh.defaultSectionSize())
        for pos, col in enumerate(order):
            hh.moveSection(hh.visualIndex(col), pos)

    def _on_toggle_empty(self, value):
        self._show_empty = bool(value)
        if self.model is not None:
            self.model.set_show_empty(self._show_empty)

    def _on_toggle_extra(self, value):
        self._show_extra_cols = bool(value)
        if self.model is not None:
            self.model.set_show_extra(self._show_extra_cols)
            self._apply_col_widths(self.table)

    # ---- výběr (přes zatrhávátka v prvním sloupci) ----
    def _selected_numbers(self):
        if self.model is None:
            return set()
        return set(self.model.checked)

    def _select_numbers(self, numbers):
        if self.model is None:
            return
        self.model.set_checked(numbers)
        rows = [r for r, c in enumerate(self.model.visible)
                if c.number in numbers]
        if rows and self.table is not None:
            self.table.scrollTo(self.model.index(rows[0], 0))

    def _update_sel_label(self):
        if hasattr(self, "sel_label") and self.model is not None:
            try:
                n = len(self.model.checked)
                self.sel_label.setText(t("ed.selected", n=n))
                self.sel_label.setVisible(n > 0)
                self.clear_sel_btn.setVisible(n > 0)
                self.sel_bar.hint.setVisible(n == 0)
                self.sel_bar.set_on(n > 0)
                self.sel_bar.fit()
            except RuntimeError:
                pass    # widget už byl nahrazen (jiná obrazovka)
            self._panel_refresh()
        # počet přenášených z dočasného seznamu reaguje na označení
        self._update_scratch_insert_label()

    def _clear_sel(self):
        if self.model is not None:
            self.model.set_checked(set())
            self._update_sel_label()

    def _require_sel(self):
        self._panel_flush()
        if not self._selected_numbers():
            self.notify(t("ed.need_sel"))
            return False
        return True

    def _row_to_edit(self, model, view):
        """Najde řádek k úpravě: první vybraný, jinak aktuální."""
        if model is None or view is None:
            return None
        checked = set(model.checked)
        if checked:
            target = min(checked)
            for r, c in enumerate(model.visible):
                if c.number == target:
                    return r
        ci = view.currentIndex()
        return ci.row() if ci.isValid() else None

    def _edit_in_dialog(self, model, view, row):
        """Otevře kompletní editační dialog pro daný řádek a uloží změny."""
        if model is None or row is None or row < 0 or row >= len(model.visible):
            self.notify(t("ed.need_sel"))
            return
        c = model.visible[row]
        dlg = ChannelEditDialog(self, self, c)
        if dlg.exec() != QDialog.Accepted:
            return
        new = dlg.result_channel(c)
        if new is None:
            self.notify(t("ed.bad_freq"))
            return
        model._commit_channel(row, c, new)

    def _bulk_edit(self):
        """Upravit vybrané…: stejné hodnoty pro všechny vybrané kanály."""
        if self.model is None or self.radio is None:
            return
        nums = sorted(n for n in self.model.checked)
        chans = [c for c in self.channels
                 if c.number in set(nums) and not c.empty]
        if not chans:
            self.notify(t("ed.need_sel"))
            return
        dlg = BulkEditDialog(self, self, chans, self.model.extra_cols)
        if dlg.exec() != QDialog.Accepted:
            return
        changes = dlg.changes()
        if not changes:
            self.notify(t("bulk.nothing"))
            return
        self._apply_bulk([c.number for c in chans], changes)

    def _apply_bulk(self, nums, changes):
        done, warns = backend.bulk_edit(self.radio, nums, changes)
        try:
            self._autosave()
        except Exception as exc:
            self.notify(t("act.write_error", err=exc))
        self._reload_channels(select=set(self.model.checked), scroll=False)
        if warns:
            LOG.warning("hromadná úprava: %s", "; ".join(warns))
            self.notify(t("bulk.done_warn", n=done, w=len(warns),
                          first=warns[0]))
        else:
            self.notify(t("bulk.done", n=done))

    def _edit_zones(self):
        """Správa zón: dialog mění zóny rovnou v obraze."""
        dlg = ZonesDialog(self, self.radio, self.channels)
        dlg.exec()
        if not dlg.changed:
            return
        try:
            self._autosave()
        except Exception as exc:
            self.notify(t("act.write_error", err=exc))
        self._reload_channels(select=set(self.model.checked))

    def _edit_selected(self):
        if self.panel is not None and self.panel.isVisible():
            if self._require_sel():
                self.panel.focus_first()
            return
        if self.model is not None and len(
                [c for c in self.model.all
                 if c.number in self.model.checked and not c.empty]) > 1:
            self._bulk_edit()
            return
        row = self._row_to_edit(self.model, self.table)
        if row is None:
            self.notify(t("ed.need_sel"))
            return
        self._edit_in_dialog(self.model, self.table, row)

    def _scratch_edit(self):
        row = self._row_to_edit(self.scratch_model, self.scratch_table)
        if row is None:
            self.notify(t("ed.need_sel"))
            return
        self._edit_in_dialog(self.scratch_model, self.scratch_table, row)

    # ---- blokové operace ----
    def _reload_channels(self, select=None, scroll=True):
        self.channels, self.features = backend.read_channels(self.radio)
        if self.model is not None:
            pos = self.table.verticalScrollBar().value()
            self.model.set_data(self.channels)
            self._update_groups()
            if scroll:
                self._select_numbers(select or set())
            else:                        # Zpět, hromadná úprava: neodskočit
                self.model.set_checked(select or set())
                self.table.verticalScrollBar().setValue(pos)
        self._update_sel_label()
        self._update_nav_counts()
        self._update_subtitle()

    def _move_sel(self, delta):
        if not self._require_sel():
            return
        nums = self._selected_numbers()
        new_sel, moved = backend.move_block(self.radio, nums, delta)
        if not moved:
            return
        self._autosave()
        self._reload_channels(select=new_sel)

    def _insert_sel(self):
        if not self._require_sel():
            return
        nums = self._selected_numbers()
        at = min(nums)
        count = len(nums)
        backend.insert_blanks(self.radio, at, count)
        self._autosave()
        self._reload_channels(select=set(range(at, at + count)))

    def _delete_sel(self):
        if not self._require_sel():
            return
        nums = self._selected_numbers()
        if get_flag(CFG_WARN_DELSHIFT, True):
            if not self._confirm(t("del.shift_title"),
                                 t("del.shift_confirm", n=len(nums)),
                                 yes_label=t("del.shift_yes"),
                                 danger=True,
                                 remember_flag=CFG_WARN_DELSHIFT):
                return
        first = min(nums)
        backend.delete_shift_up(self.radio, nums)
        self._autosave()
        self._reload_channels()
        # označ následující řádek (po posunu nahoru je teď na pozici 'first'),
        # ať lze mazat opakovaně
        self._select_row_number(self.model, self.table, first)

    def _select_row_number(self, model, view, number):
        """Označí v tabulce řádek s daným číslem paměti (ořízne do mezí)."""
        if model is None or not model.visible:
            return
        nums = [c.number for c in model.visible]
        number = min(max(number, nums[0]), nums[-1])
        model.set_checked({number})
        for r, c in enumerate(model.visible):
            if c.number == number:
                view.setCurrentIndex(model.index(r, COL_NAME))
                break
        self._update_sel_label()

    def _erase_sel(self):
        if not self._require_sel():
            return
        nums = self._selected_numbers()
        backend.erase_in_place(self.radio, nums)
        self._autosave()
        self._reload_channels(select=nums)

    def _new_list(self):
        # Když je vybraný konkrétní model, vytvoř prázdný obraz PRO NĚJ (jeho
        # počet pamětí i nastavení). Když model prázdný obraz neumí nebo není
        # vybraný, spadni na univerzální generic CSV.
        made_for_model = False
        model_fallback = False       # byl vybrán model, ale prázdný obraz nejde
        try:
            if self.conn_ident:
                radio = backend.new_radio(self.conn_ident)
                channels, features = backend.read_channels(radio)
                if not channels:
                    raise ValueError("model nevrátil žádné paměti")
                self.radio, self.channels, self.features = \
                    radio, channels, features
                name = "Untitled.img"
                made_for_model = True
            else:
                self.radio = backend.new_csv()
                self.channels, self.features = backend.read_channels(self.radio)
                name = "Untitled.csv"
        except Exception as exc:
            LOG.info("nový obraz pro model selhal (%s) – generic CSV", exc)
            model_fallback = bool(self.conn_ident)
            try:
                self.radio = backend.new_csv()
                self.channels, self.features = backend.read_channels(self.radio)
                name = "Untitled.csv"
            except Exception as exc2:
                traceback.print_exc()
                self.notify(t("act.load_error", err=exc2))
                return
        self._is_new = True
        self._hist_start("new")
        self._dirty = False              # nový prázdný seznam = beze změn
        d = paths.docs_dir()
        os.makedirs(d, exist_ok=True)
        self.loaded_path = os.path.join(d, name)
        if made_for_model:
            self.notify(t("act.new_for_model", model=self.conn_label,
                          n=len(self.channels)))
        elif model_fallback:
            self.notify(t("act.new_model_unsupported",
                          model=self.conn_label))
        else:
            self.notify(t("act.new_created",
                          file=os.path.basename(self.loaded_path)))
        self._select_nav(NAV_KANALY)

    def _ensure_model_image(self):
        """Když je vybraný model s pevnou velikostí obrazu a nic není načteno,
        vytvoří pro něj prázdný obraz (aby šlo rovnou zobrazit nastavení/paměti
        bez čtení z rádia). Nepřepisuje už načtený obraz. Vrací True, je-li po
        návratu obraz k dispozici."""
        if self._radio_loaded():
            return True
        ident = self.conn_ident
        if not ident or not backend.model_blankable(ident):
            return False
        try:
            radio = backend.new_radio(ident)
            channels, features = backend.read_channels(radio)
            if not channels:
                raise ValueError("model nevrátil žádné paměti")
        except Exception as exc:
            LOG.info("auto prázdný obraz pro %s selhal: %s", ident, exc)
            return False
        self.radio, self.channels, self.features = radio, channels, features
        self._is_new = True
        self._hist_start("new")
        self._dirty = False
        self._auto_blank_model = True
        d = paths.docs_dir()
        os.makedirs(d, exist_ok=True)
        self.loaded_path = os.path.join(d, "Untitled.img")
        return True

    # ========== čtení/zápis z rádia (sekce Paměti) ==========
    def _confirm(self, title, text, yes_label=None, danger=False,
                 remember_flag=None):
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Warning if danger else QMessageBox.Question)
        box.setWindowTitle(title)
        box.setText(text)
        cb = None
        if remember_flag:
            cb = QCheckBox(t("common.dont_warn"))
            box.setCheckBox(cb)
        yes = box.addButton(yes_label or t("common.yes"),
                            QMessageBox.AcceptRole)
        cancel = box.addButton(t("temp.cancel"), QMessageBox.RejectRole)
        self._style_cancel(cancel)
        box.setEscapeButton(cancel)
        box.setDefaultButton(cancel)
        box.exec()
        ok = box.clickedButton() is yes
        if ok and cb is not None and cb.isChecked():
            set_flag(remember_flag, False)
        return ok

    def _resolve_connection(self, then):
        """Zajistí (ident, device, baud) a zavolá then(...).
        Když nic není vybráno, zkusí automatickou identifikaci."""
        if self.conn_ident and self.conn_device:
            then(self.conn_ident, self.conn_device, self.conn_baud)
            return
        from chirp.okui import comm
        self._set_status(t("conn.auto_running"))

        def job(sig):
            return comm.identify()

        worker = _Worker(job)

        def done(found):
            if not found:
                self.notify(t("rw.no_radio"))
                self._set_status(t("rw.no_radio"))
                return
            det = found[0]
            self.conn_ident = det.ident
            self.conn_label = det.label
            self.conn_baud = det.baud
            self.conn_device = det.device
            self._update_conn_indicator()
            self._save_conn_state()
            self._set_status(
                t("conn.auto_found", label=det.label, dev=det.device))
            then(det.ident, det.device, det.baud)

        worker.signals.done.connect(done)
        worker.signals.error.connect(lambda m: self.notify(t("rw.no_radio")))
        self._start(worker, comm=True, direction=t("comm.dir_detect"))

    def _radio_read_flow(self):
        used = self._used_count()
        if used and get_flag(CFG_CONFIRM_RW, True):
            if not self._confirm(t("rw.read_title"),
                                 t("rw.read_confirm", n=used)):
                return
        # Když bylo poslední spojení přes Bluetooth, čti zase bezdrátově.
        if self._conn_is_ble and self._ble_address:
            self._ble_read(self._ble_address)
        else:
            self._resolve_connection(self._do_radio_read)

    def _do_radio_read(self, ident, device, baud):
        from chirp.okui import comm
        self._set_status(t("conn.read_running", dev=device))

        def job(sig):
            def prog(s):
                try:
                    sig.progress.emit(t("conn.read_progress",
                                        cur=s.cur, max=s.max))
                    _m = getattr(s, "max", 0) or 0
                    sig.progress_pct.emit(int(s.cur * 100 / _m) if _m else -1)
                except Exception:
                    pass
            return comm.read_memories(ident, device, baud, progress=prog)

        worker = _Worker(job)
        worker.signals.progress.connect(self._set_status)

        def done(res):
            channels, info, radio = res
            self._conn_is_ble = False        # čteno po kabelu → zápis po kabelu
            self._conn_load_into_memories(channels, info, self.conn_label,
                                          radio)

        worker.signals.done.connect(done)
        worker.signals.error.connect(
            lambda m: self.notify(t("conn.read_err", err=m)))
        self._start(worker, comm=True, direction=t("comm.dir_read"))

    def _radio_write_flow(self):
        if not self._flush_radio_settings():
            return
        if not self._radio_loaded():
            self.notify(t("save.nothing"))
            return
        used = self._used_count()
        # bez kanálů lze zapsat třeba jen nastavení – ale vždy s dotazem,
        # protože paměti v rádiu se tím vyprázdní
        if not used or get_flag(CFG_CONFIRM_RW, True):
            if not self._confirm_write(used):
                return
        # Když bylo rádio načtené přes Bluetooth, zapíšeme také bezdrátově.
        if self._conn_is_ble and self._ble_address:
            self._do_radio_write_ble()
        else:
            self._resolve_connection(self._do_radio_write)

    def _do_radio_write_ble(self):
        """Nahraje nativní obraz do rádia bezdrátově (BLE)."""
        from chirp.okui import comm
        radio = self.radio
        if radio is None or not hasattr(radio, "sync_out"):
            self.notify(t("rw.write_err", err="BLE: není nativní obraz rádia"))
            return
        address = self._ble_address
        n_used = self._used_count()
        frozen = self._hist.freeze(radio, self.channels)
        self._set_status(t("conn.ble_writing"))

        def job(sig):
            def prog(s):
                try:
                    sig.progress.emit(t("rw.write_progress",
                                        cur=s.cur, max=s.max))
                    _m = getattr(s, "max", 0) or 0
                    sig.progress_pct.emit(int(s.cur * 100 / _m) if _m else -1)
                except Exception:
                    pass
            comm.upload_radio_ble(radio, address, progress=prog)
            return n_used

        worker = _Worker(job)
        worker.signals.progress.connect(self._set_status)

        def done(n):
            self._hist.mark_written(frozen)
            self._hist_refresh()
            self.notify(t("rw.write_ok", n=n))
            self._set_status(t("rw.write_ok", n=n))

        def err(m):
            self.notify(t("rw.write_err", err=m))
            self._set_status(t("rw.write_err", err=m))

        worker.signals.done.connect(done)
        worker.signals.error.connect(err)
        self._start(worker, comm=True, direction=t("comm.dir_write"))

    def _do_radio_write(self, ident, device, baud):
        from chirp.okui import comm
        from chirp import directory
        channels = list(self.channels)
        n_used = self._used_count()
        frozen = self._hist.freeze(self.radio, channels)
        self._set_status(t("rw.writing", dev=device))
        # Když je načtený nativní obraz STEJNÉHO modelu jako připojené rádio,
        # nahraj přímo ten obraz (přesně co je vidět, včetně pozic a nastavení).
        # Jinak přeskládej kanály do čerstvě staženého obrazu.
        radio = self.radio
        try:
            native = (hasattr(radio, "sync_out")
                      and isinstance(radio, directory.get_radio(ident)))
        except Exception:
            native = False

        def job(sig):
            def prog(s):
                try:
                    sig.progress.emit(t("rw.write_progress",
                                        cur=s.cur, max=s.max))
                    _m = getattr(s, "max", 0) or 0
                    sig.progress_pct.emit(int(s.cur * 100 / _m) if _m else -1)
                except Exception:
                    pass
            if native:
                comm.upload_radio(radio, device, baud, progress=prog)
                return n_used
            return comm.write_memories(ident, device, channels, baud,
                                       progress=prog)

        worker = _Worker(job)
        worker.signals.progress.connect(self._set_status)

        def done(n):
            self._hist.mark_written(frozen)
            self._hist_refresh()
            self.notify(t("rw.write_ok", n=n))
            self._set_status(t("rw.write_ok", n=n))

        def err(m):
            low = str(m).lower()
            if ("read-only" in low or "jen pro čtení" in low
                    or "nepodporovan" in low or "unsupported" in low
                    or "upload is disabled" in low):
                self.notify(t("rw.write_readonly"))
                self._set_status(t("rw.write_readonly"))
            else:
                self.notify(t("rw.write_err", err=m))
                self._set_status(t("rw.write_err", err=m))

        worker.signals.done.connect(done)
        worker.signals.error.connect(err)
        self._start(worker, comm=True, direction=t("comm.dir_write"))

    # ================= BLE (bezdrátově) =================
    def _ble_scan(self):
        from chirp.okui import ble, comm
        if not self.conn_ident or not comm.ble_capable(self.conn_ident):
            self.notify(t("conn.ble_need_model"))
            return
        if not ble.available():
            QMessageBox.information(self, t("conn.ble_title"),
                                    t("conn.ble_no_bleak"))
            return
        self._set_status(t("conn.ble_scanning"))
        worker = _Worker(lambda sig: ble.scan())
        worker.signals.done.connect(self._ble_pick)
        worker.signals.error.connect(
            lambda m: self.notify(t("conn.ble_err", err=m)))
        self._start(worker, comm=True, direction=t("conn.ble_dir"))

    def _ble_pick(self, devs):
        if not devs:
            self.notify(t("conn.ble_none"))
            return
        from chirp.okui import ble
        dlg = FramedDialog(self, t("conn.ble_title"))
        lay = QVBoxLayout(dlg.body)
        lay.setContentsMargins(20, 12, 20, 18)
        lay.setSpacing(10)
        info = QLabel(t("conn.ble_found", n=len(devs)))
        info.setObjectName("dim")
        info.setWordWrap(True)
        lay.addWidget(info)

        lst = QListWidget()
        lst.setObjectName("blelist")
        lst.setSpacing(4)
        lst.setSelectionMode(QAbstractItemView.SingleSelection)
        lst.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        for i, d in enumerate(devs):
            it = QListWidgetItem()
            it.setData(Qt.UserRole, i)
            row = self._ble_row_widget(d)
            it.setSizeHint(row.sizeHint())
            lst.addItem(it)
            lst.setItemWidget(it, row)
        lst.setCurrentRow(0)
        lay.addWidget(lst, 1)

        def sel_addr():
            it = lst.currentItem()
            if it is None:
                return None
            return devs[it.data(Qt.UserRole)]["address"]

        def gatt():
            addr = sel_addr()
            if addr:
                dlg.accept()
                self._ble_dump(addr)

        def connect_only():
            addr = sel_addr()
            if addr:
                dlg.accept()
                self._ble_connect_only(addr)

        def rescan():
            dlg.accept()
            self._ble_scan()

        lst.itemDoubleClicked.connect(lambda _it: connect_only())

        pick_hint = QLabel(t("conn.ble_pick_hint"))
        pick_hint.setObjectName("dim")
        pick_hint.setWordWrap(True)
        lay.addWidget(pick_hint)

        bar = QHBoxLayout()
        bar.setSpacing(8)
        bar.addWidget(self._primary_btn(t("conn.ble_connect_btn"), connect_only))
        bar.addWidget(self._btn(t("conn.ble_rescan"), rescan))
        bar.addWidget(self._btn(t("conn.ble_gatt_btn"), gatt))
        bar.addWidget(self._btn(
            t("conn.ble_copy_list"),
            lambda: (QApplication.clipboard().setText(ble.format_devices(devs)),
                     self.notify(t("conn.ble_list_copied")))))
        bar.addStretch(1)
        bar.addWidget(self._btn(t("conn.ble_close"), dlg.reject))
        lay.addLayout(bar)
        dlg.resize(640, 460)
        dlg.exec()

    def _ble_row_widget(self, d):
        """Jeden hezký řádek v BLE seznamu (karta se jménem, MAC, službami)."""
        card = QFrame()
        card.setObjectName("blecard")
        v = QVBoxLayout(card)
        v.setContentsMargins(12, 9, 12, 9)
        v.setSpacing(3)

        top = QHBoxLayout()
        top.setSpacing(8)
        name = d["name"] or t("conn.ble_noname")
        star = "★  " if d["likely"] else ""
        title = QLabel(f"{star}{name}")
        title.setStyleSheet("font-weight:700; font-size:13px;")
        top.addWidget(title)
        top.addStretch(1)
        if d["rssi"] is not None:
            sig = QLabel(f"{self._rssi_bars(d['rssi'])}  {d['rssi']} dBm")
            sig.setObjectName("dim")
            top.addWidget(sig)
        elif d.get("connected"):
            sig = QLabel(t("conn.ble_sysconn"))
            sig.setObjectName("dim")
            top.addWidget(sig)
        v.addLayout(top)

        meta = d["address"]
        if d["vendor"]:
            meta += f"   ·   {d['vendor']}"
        mlbl = QLabel(meta)
        mlbl.setObjectName("dim")
        v.addWidget(mlbl)

        svc = ", ".join(d["services_named"]) if d["services_named"] else "—"
        slbl = QLabel(f"{t('conn.ble_services')}: {svc}")
        slbl.setObjectName("faint")
        slbl.setWordWrap(True)
        v.addWidget(slbl)
        return card

    @staticmethod
    def _rssi_bars(rssi):
        """Jednoduchý ukazatel síly signálu z RSSI (▂▄▆█)."""
        if rssi is None:
            return "▁"
        level = 0 if rssi < -90 else 1 if rssi < -75 else 2 if rssi < -60 else 3
        full = "▁▃▅▇"
        return "".join(full[min(level, k)] if k <= level else "·"
                       for k in range(4))

    def _ble_model(self):
        """(ident, label) vybraného modelu pro BLE. Když není vybraný model
        s podporou BLE, zobrazí hlášku a vrátí (None, None)."""
        from chirp.okui import comm
        ident = self.conn_ident
        if not ident or not comm.ble_capable(ident):
            self.notify(t("conn.ble_need_model"))
            return None, None
        return ident, (self.conn_label or t("conn.model"))

    def _ble_read(self, address):
        from chirp.okui import comm
        ident, label = self._ble_model()
        if not ident:
            return
        self._set_status(t("conn.ble_reading_mem"))

        def job(sig):
            def prog(status):
                try:
                    sig.progress.emit(t("conn.read_progress",
                                        cur=status.cur, max=status.max))
                    _m = getattr(status, "max", 0) or 0
                    sig.progress_pct.emit(
                        int(status.cur * 100 / _m) if _m else -1)
                except Exception:
                    pass
            return comm.read_memories_ble(ident, address, progress=prog)

        worker = _Worker(job)
        worker.signals.progress.connect(self._set_status)

        def done(result):
            channels, info, radio = result
            self._ble_address = address      # pro případný zápis přes BLE
            self._conn_is_ble = True         # zápis půjde také přes BLE
            # NEJDŘÍV načti data (hlavní výsledek) – ať se zobrazí i kdyby
            # uživatel mezitím přepnul sekci a widgety indikátoru byly zrušeny
            self._conn_load_into_memories(channels, info, label, radio)
            try:
                self._conn_set_model(ident, label)
                self._save_conn_state()
            except RuntimeError:
                pass

        worker.signals.done.connect(done)
        worker.signals.error.connect(
            lambda m: self.notify(t("conn.ble_err", err=m)))
        self._start(worker, comm=True, direction=t("conn.ble_dir"))

    def _ble_connect_only(self, address):
        """Jen se připojí k BLE rádiu a ověří spojení – BEZ stahování pamětí.
        Pak jde přes „Zapsat do rádia" nahrát aktuálně načtený obraz."""
        from chirp.okui import comm
        ident, label = self._ble_model()
        if not ident:
            return
        self._set_status(t("conn.ble_connecting"))

        def done(_ver_label):
            self._ble_address = address      # zápis půjde přes BLE
            self._conn_is_ble = True
            try:
                self._conn_set_model(ident, label)
                self._save_conn_state()
            except RuntimeError:
                pass
            self.notify(t("conn.ble_connected"))

        worker = _Worker(lambda sig: comm.connect_ble(ident, address))
        worker.signals.done.connect(done)
        worker.signals.error.connect(
            lambda m: self.notify(t("conn.ble_err", err=m)))
        self._start(worker, comm=True, direction=t("conn.ble_dir"))

    def _ble_dump(self, address):
        from chirp.okui import ble
        self._set_status(t("conn.ble_reading"))
        worker = _Worker(lambda sig: ble.dump_gatt(address))
        worker.signals.done.connect(self._ble_show_result)
        worker.signals.error.connect(
            lambda m: self.notify(t("conn.ble_err", err=m)))
        self._start(worker, comm=True, direction=t("conn.ble_dir"))

    def _ble_show_result(self, text):
        self.notify(t("conn.ble_done"))
        dlg = FramedDialog(self, t("conn.ble_gatt"))
        lay = QVBoxLayout(dlg.body)
        lay.setContentsMargins(20, 12, 20, 18)
        info = QLabel(t("conn.ble_gatt_hint"))
        info.setWordWrap(True)
        lay.addWidget(info)
        view = QPlainTextEdit()
        view.setReadOnly(True)
        view.setPlainText(text)
        view.setMinimumSize(560, 380)
        view.setLineWrapMode(QPlainTextEdit.NoWrap)
        view.setFont(QFont("monospace", 9))
        lay.addWidget(view)
        bar = QHBoxLayout()
        bar.addWidget(self._btn(
            t("about.log_copy"),
            lambda: QApplication.clipboard().setText(text)))
        bar.addStretch(1)
        bar.addWidget(self._btn(t("conn.ble_close"), dlg.accept))
        lay.addLayout(bar)
        dlg.resize(640, 460)
        dlg.exec()

    # ================= připojené rádio =================
    def _conn_panel(self):
        from chirp.okui import comm
        box = QFrame()
        box.setObjectName("card")
        v = QVBoxLayout(box)
        v.setContentsMargins(16, 12, 16, 12)
        v.setSpacing(10)

        head = QLabel(t("conn.heading"))
        head.setObjectName("cardhead")
        v.addWidget(head)

        # řádek: port + obnovit + automaticky identifikovat
        row1 = QHBoxLayout()
        row1.addWidget(QLabel(t("conn.port")))
        self.conn_port = QComboBox()
        self.conn_port.setMinimumWidth(320)
        row1.addWidget(self.conn_port)
        row1.addWidget(self._btn(t("conn.detect_ports"), self._conn_refresh))
        self.conn_auto_btn = self._btn(t("conn.auto"), self._conn_autodetect)
        row1.addWidget(self.conn_auto_btn)
        row1.addStretch(1)
        v.addLayout(row1)

        # řádek: vybraný model
        row2 = QHBoxLayout()
        row2.addWidget(QLabel(t("conn.model")))
        self.conn_model_lbl = QLabel(self.conn_label or t("conn.model_none"))
        self.conn_model_lbl.setObjectName("dim")
        self.conn_model_lbl.setWordWrap(True)
        row2.addWidget(self.conn_model_lbl, 1)
        v.addLayout(row2)

        # řádek: kabelem – jen vyzkoušet komunikaci na vybraném portu
        rowt = QHBoxLayout()
        self.conn_test_btn = self._btn(t("conn.test_btn"), self._conn_test_cable)
        rowt.addWidget(self.conn_test_btn)
        thint = QLabel(t("conn.test_hint"))
        thint.setObjectName("faint")
        thint.setWordWrap(True)
        rowt.addWidget(thint, 1)
        v.addLayout(rowt)

        # (čtení pamětí z rádia je jen v sekci Paměti – „Načíst z rádia")

        # řádek: bezdrátově (BLE) – jen pro vybraný model s podporou BLE
        self.ble_row_w = QWidget()
        rowb = QHBoxLayout(self.ble_row_w)
        rowb.setContentsMargins(0, 0, 0, 0)
        self.ble_btn = self._btn(t("conn.ble_scan"), self._ble_scan)
        look.set_icon(self.ble_btn, "bt", T.ACCENT)
        rowb.addWidget(self.ble_btn)
        bhint = QLabel(t("conn.ble_hint"))
        bhint.setObjectName("faint")
        bhint.setWordWrap(True)
        rowb.addWidget(bhint, 1)
        v.addWidget(self.ble_row_w)
        self.ble_row_w.setVisible(comm.ble_capable(self.conn_ident))

        self.conn_status = QLabel("")
        self.conn_status.setWordWrap(True)
        v.addWidget(self.conn_status)

        self._conn_refresh()
        return box

    def _conn_refresh(self):
        from chirp.okui import comm
        try:
            ports = comm.list_ports(usb_only=True)
        except Exception as exc:
            ports = []
            self.conn_status.setText(str(exc))
        self.conn_port.clear()
        if not ports:
            self.conn_port.addItem(t("conn.no_ports"), None)
            self.conn_port.setEnabled(False)
        else:
            self.conn_port.setEnabled(True)
            for p in ports:
                self.conn_port.addItem(p.label, p.device)
            # předvyber naposledy použitý port, pokud je stále k dispozici
            if self.conn_device:
                idx = self.conn_port.findData(self.conn_device)
                if idx >= 0:
                    self.conn_port.setCurrentIndex(idx)

    @staticmethod
    def _short_port(dev):
        """/dev/ttyACM0 -> ACM0, /dev/cu.usbserial -> usbserial."""
        if not dev:
            return ""
        b = str(dev).rsplit("/", 1)[-1]
        for pre in ("tty", "cu."):
            if b.startswith(pre):
                b = b[len(pre):]
                break
        return b

    def _update_conn_indicator(self):
        """Nahoře vedle názvu ukáže model nastaveného rádia a zkrácený port."""
        lbl = getattr(self, "conn_indicator", None)
        if lbl is None:
            return
        parts = []
        if self.conn_label:
            parts.append(self.conn_label)
        port = self._short_port(self.conn_device)
        if port:
            parts.append(port)
        try:
            lbl.setText(("  ·  " + "  ·  ".join(parts)) if parts else "")
        except RuntimeError:
            pass

    def _save_conn_state(self):
        """Uloží poslední použité spojení (model, port, baud, BLE) přes restart."""
        set_cfg(CFG_CONN_IDENT, self.conn_ident or "")
        set_cfg(CFG_CONN_LABEL, self.conn_label or "")
        set_cfg(CFG_CONN_DEVICE, self.conn_device or "")
        set_cfg(CFG_CONN_BAUD, str(self.conn_baud) if self.conn_baud else "")
        set_cfg(CFG_CONN_BLE, self._ble_address or "")
        set_cfg(CFG_CONN_IS_BLE, "1" if self._conn_is_ble else "")
        self._remember_recent()

    # ---- naposledy použité modely (i s kabel / Bluetooth) ----
    def _recent_models(self):
        import json
        try:
            lst = json.loads(get_cfg(CFG_RECENT_MODELS) or "[]")
        except ValueError:
            lst = []
        return [x for x in lst if isinstance(x, dict) and x.get("ident")][:3]

    def _remember_recent(self):
        """Aktuální model na začátek seznamu posledních (s tím, jak se k němu
        naposledy připojovalo)."""
        import json
        if not self.conn_ident:
            return
        item = {"ident": self.conn_ident, "label": self.conn_label or self.conn_ident,
                "via": "ble" if self._conn_is_ble else "cable",
                "ble": self._ble_address if self._conn_is_ble else None}
        lst = [item] + [x for x in self._recent_models()
                        if x["ident"] != self.conn_ident]
        set_cfg(CFG_RECENT_MODELS, json.dumps(lst[:3], ensure_ascii=False))
        try:
            self._render_recent()
        except RuntimeError:
            pass

    def _render_recent(self):
        lay = getattr(self, "recent_lay", None)
        if lay is None:
            return
        self._clear_layout(lay)
        lst = self._recent_models()
        self.recent_w.setVisible(bool(lst))
        if not lst:
            return
        lbl = QLabel(t("radios.recent").rstrip(" :"))
        lbl.setObjectName("sechead")
        lay.addWidget(lbl)
        for x in lst:
            ble = x.get("via") == "ble"
            via = "Bluetooth" if ble else "USB"
            b = QPushButton(f"{x.get('label') or x['ident']}      {via}")
            b.setObjectName("recent")
            look.set_icon(b, "bt" if ble else "usb", T.ACCENT)
            b.setMaximumWidth(460)
            b.setCursor(Qt.PointingHandCursor)
            b.setToolTip(t("conn.model") + " " + (x.get("label") or x["ident"]))
            b.clicked.connect(lambda _=False, xx=x: self._conn_pick_ident(
                xx["ident"], xx.get("label") or xx["ident"]))
            lay.addWidget(b)

    def _load_conn_state(self):
        """Obnoví poslední použité spojení z konfigurace (voláno při startu)."""
        ident = get_cfg(CFG_CONN_IDENT)
        # ident ověříme až líně při použití (ext ovladače se registrují později)
        self.conn_ident = ident or None
        self.conn_label = get_cfg(CFG_CONN_LABEL)
        self.conn_device = get_cfg(CFG_CONN_DEVICE) or None
        baud = get_cfg(CFG_CONN_BAUD)
        self.conn_baud = int(baud) if baud.isdigit() else None
        self._ble_address = get_cfg(CFG_CONN_BLE) or None
        # poslední spojení přes BLE? (aby tlačítka po restartu věděla kam číst)
        self._conn_is_ble = (get_cfg(CFG_CONN_IS_BLE) == "1"
                             and bool(self._ble_address))
        # starší konfig příznak neukládal: je-li známá jen BLE adresa a žádný
        # sériový port, předpokládej BLE (ať tlačítka fungují i hned po restartu)
        if (not self._conn_is_ble and self._ble_address
                and not self.conn_device):
            self._conn_is_ble = True

    def _conn_sel_port(self):
        if not hasattr(self, "conn_port") or self.conn_port.count() == 0:
            return None
        dev = self.conn_port.currentData()
        if dev:
            self.conn_device = dev
            self._conn_is_ble = False   # vybrán sériový port → čti/zapisuj po kabelu
            self._update_conn_indicator()
            self._save_conn_state()
        return dev

    def _conn_set_model(self, ident, label, baud=None):
        self.conn_ident = ident
        self.conn_label = label
        self.conn_baud = baud
        # widgety indikátoru mohly být zrušeny (přepnutí sekce) – stale reference
        # projde hasattr, ale volání metody spadne na RuntimeError → ošetřit
        try:
            if hasattr(self, "conn_model_lbl"):
                self.conn_model_lbl.setText(label or t("conn.model_none"))
                self.conn_model_lbl.setObjectName("" if ident else "dim")
                self.conn_model_lbl.setStyleSheet("")
        except RuntimeError:
            pass
        try:
            self._update_conn_indicator()
        except RuntimeError:
            pass
        # BLE hledání nabídni jen pro model, který BLE umí
        try:
            from chirp.okui import comm as _comm
            if hasattr(self, "ble_row_w"):
                self.ble_row_w.setVisible(_comm.ble_capable(ident))
        except RuntimeError:
            pass
        self._save_conn_state()

    def _conn_pick_model(self, m):
        """Uživatel klikl na model v seznamu – nastav ho jako aktivní."""
        self._conn_pick_ident(m.ident, m.label)

    def _conn_pick_ident(self, ident, label):
        """Nastaví model jako aktivní; způsob připojení (kabel / Bluetooth)
        vezme z toho, jak se k tomuto modelu připojovalo naposledy."""
        from chirp.okui import comm as _comm
        prev = next((x for x in self._recent_models() if x["ident"] == ident), None)
        if prev is not None:
            if prev.get("via") == "ble" and prev.get("ble"):
                self._conn_is_ble = True
                self._ble_address = prev["ble"]
            elif prev.get("via") == "cable":
                self._conn_is_ble = False
        try:
            if self._conn_is_ble and not _comm.ble_capable(ident):
                self._conn_is_ble = False
        except Exception:
            pass
        self._conn_set_model(ident, label)
        try:
            self.conn_status.setText(t("conn.picked", label=label))
        except RuntimeError:
            pass

    def _conn_test_cable(self):
        """Jen vyzkouší komunikaci s vybraným modelem na zvoleném portu – nic
        nestahuje ani nezapisuje. (U BLE slouží k tomu tlačítko „Připojit".)"""
        from chirp.okui import comm
        dev = self._conn_sel_port()
        if not dev:
            self.notify(t("conn.test_need_port"))
            return
        ident = self.conn_ident
        if not ident:
            # bez vybraného modelu zkus rovnou automatickou identifikaci portu
            self._conn_autodetect()
            return
        baud = self.conn_baud
        self._set_status(t("conn.test_running", port=self._short_port(dev)))
        self.conn_test_btn.setEnabled(False)

        def done(res):
            self.conn_test_btn.setEnabled(True)
            verified, label = res
            if verified:
                self._conn_is_ble = False      # komunikace jede po kabelu
                self.conn_device = dev
                self._save_conn_state()
                self._set_status(t("conn.test_ok", label=label))
                self.notify(t("conn.test_ok", label=label))
            else:
                self._set_status(t("conn.test_ok_port",
                                   port=self._short_port(dev), label=label))
                self.notify(t("conn.test_ok_port",
                             port=self._short_port(dev), label=label))

        def err(m):
            self.conn_test_btn.setEnabled(True)
            self._set_status(t("conn.test_err", err=m))
            self.notify(t("conn.test_err", err=m))

        worker = _Worker(lambda sig: comm.connect_cable(ident, dev, baud))
        worker.signals.done.connect(done)
        worker.signals.error.connect(err)
        self._start(worker, comm=True, direction=t("comm.dir_read"))

    def _conn_autodetect(self):
        from chirp.okui import comm
        dev = self._conn_sel_port()
        devices = [dev] if dev else None
        self.conn_status.setText(t("conn.auto_running"))
        self.conn_auto_btn.setEnabled(False)

        def job(sig):
            return comm.identify(devices=devices)

        worker = _Worker(job)

        def done(found):
            self.conn_auto_btn.setEnabled(True)
            if not found:
                self.conn_status.setText(t("conn.auto_none"))
                return
            det = found[0]
            # nastav port, pokud je mezi nabízenými
            idx = self.conn_port.findData(det.device)
            if idx >= 0:
                self.conn_port.setCurrentIndex(idx)
            self.conn_device = det.device
            self._conn_set_model(det.ident, det.label, det.baud)
            self.conn_status.setText(
                t("conn.auto_found", label=det.label, dev=det.device))

        def err(msg):
            self.conn_auto_btn.setEnabled(True)
            self.conn_status.setText(t("conn.auto_none"))

        worker.signals.done.connect(done)
        worker.signals.error.connect(err)
        self._start(worker, comm=True, direction=t("comm.dir_detect"))

    def _conn_say(self, msg):
        """Zpětná vazba viditelná z obou sekcí: stavový řádek + toast, a když
        je panel Rádio postavený, i jeho štítek conn_status."""
        self.notify(msg)
        lbl = getattr(self, "conn_status", None)
        try:
            if lbl is not None:
                lbl.setText(msg)
        except RuntimeError:
            pass        # widget mohl být zrušen při přepnutí sekce

    def _conn_load_into_memories(self, channels, info, label, radio=None):
        """Načtená data z rádia zpřístupní v sekci Paměti.

        Když dostaneme objekt rádia (``radio``), ponecháme jeho **nativní
        obraz** – stejně jako CHIRP: ukládá se jako .img a zachová všechna
        nastavení rádia. Jinak (záloha) vznikne generický CSV seznam.
        """
        used = [c for c in channels if not c.empty]
        n_used = len(used) + parts.others_used(radio)
        if not n_used:
            self._conn_say(t("conn.read_empty", label=label))
            return
        try:
            d = paths.docs_dir()
            os.makedirs(d, exist_ok=True)
            if radio is not None:
                # nativní obraz rádia (.img)
                self.radio = radio
                self.channels, self.features = backend.read_channels(self.radio)
                self._is_new = False
                model = (info.get("model") or "radio")
                safe = "".join(ch if ch.isalnum() else "_" for ch in model)
                self.loaded_path = os.path.join(d, f"{safe}.img")
            else:
                # záloha: generický CSV seznam
                self.radio = backend.new_csv()
                backend.place_channels_at(self.radio, used, 1)
                self.channels, self.features = backend.read_channels(self.radio)
                self._is_new = True
                self.loaded_path = os.path.join(d, "Untitled.csv")
            self._hist_start("radio")
            self._dirty = True           # nová neuložená data z rádia
        except Exception as exc:
            traceback.print_exc()
            self._conn_say(t("conn.read_err", err=exc))
            return
        self._conn_say(t("conn.read_ok", n=n_used, label=label))
        self._select_nav(NAV_KANALY)

    # ======= sekce připojení k rádiu (vestavěná do Nastavení) =======
    def _build_conn_section(self, lay):
        """Do stránky Nastavení přidá připojení k rádiu, naposledy použité
        modely a výběr modelu."""
        head = QLabel(t("settings.connection"))
        head.setObjectName("sechead")
        lay.addWidget(head)
        lay.addWidget(self._conn_panel())
        lay.addSpacing(12)

        # naposledy použité modely – jedním klikem (i s kabel / Bluetooth)
        self.recent_w = QWidget()
        self.recent_lay = QVBoxLayout(self.recent_w)
        self.recent_lay.setContentsMargins(0, 0, 0, 12)
        self.recent_lay.setSpacing(6)
        lay.addWidget(self.recent_w)
        self._render_recent()

        lay = self._section(lay, t("radios.models_heading"))
        self.radio_search = QLineEdit()
        self.radio_search.setPlaceholderText(t("radios.search_hint"))
        self._style_search(self.radio_search)
        self.radio_search.setText(self._radio_filter)
        self.radio_search.setMaximumWidth(360)
        self.radio_search.textChanged.connect(self._on_radio_search)
        lay.addWidget(self.radio_search)
        self.radio_count = QLabel("")
        self.radio_count.setObjectName("dim")
        lay.addWidget(self.radio_count)
        self.radio_holder = QWidget()
        self.radio_holder_lay = QVBoxLayout(self.radio_holder)
        self.radio_holder_lay.setContentsMargins(0, 0, 0, 0)
        self.radio_holder_lay.setSpacing(6)
        lay.addWidget(self.radio_holder)

        if self._all_models is None:
            self.radio_count.setText(t("radios.loading"))
            self._load_models_async()
        else:
            self._render_radios_view()

    def _load_models_async(self):
        worker = _Worker(lambda sig: backend.list_radio_models())

        def done(models):
            self._all_models = models
            if self._nav == NAV_SETTINGS:
                self._render_radios_view()
            # značky „lze bez rádia" dopočítej zvlášť (může trvat) – seznam
            # modelů se tím nezdržuje
            self._load_blankable_async()

        worker.signals.done.connect(done)
        worker.signals.error.connect(
            lambda msg: self.radio_count.setText(msg))
        self._start(worker)

    def _load_blankable_async(self):
        """Na pozadí zjistí, pro které modely lze vytvořit prázdný obraz bez
        čtení z rádia. Výsledek se cacheuje mezi spuštěními (podle otisku sady
        ovladačů), takže poprvé to chvíli trvá, pak je to hned."""
        if self._blankable_idents is not None:
            return

        def job(sig):
            cur = backend.blankable_signature()
            cached_sig = get_cfg(CFG_BLANK_SIG)
            if cached_sig and cached_sig == cur:
                raw = get_cfg(CFG_BLANK_IDENTS)
                idents = {x for x in raw.split("\n") if x}
                return idents
            # dlouhý průchod všemi ovladači ve vlastním procesu, aby se
            # okno nesekalo; když to nejde, postaru v tomto vlákně
            res = backend.blankable_idents_subprocess()
            if res is not None and res[0] == cur:
                cur, lst = res
            elif backend.blankable_scan_stopped():
                return set()                 # program se zavírá
            else:
                cur, lst = backend.blankable_idents()
            set_cfg(CFG_BLANK_SIG, cur)
            set_cfg(CFG_BLANK_IDENTS, "\n".join(lst))
            return set(lst)

        worker = _Worker(job)

        def done(idents):
            self._blankable_idents = idents
            if self._nav == NAV_SETTINGS:
                self._render_radios_view()

        worker.signals.done.connect(done)
        worker.signals.error.connect(lambda *_: None)
        self._start(worker)

    def _on_radio_search(self, text):
        self._radio_filter = (text or "").strip().lower()
        self._render_radios_view()

    def _radio_holder_clear(self):
        lay = self.radio_holder_lay
        while lay.count():
            item = lay.takeAt(0)
            wdg = item.widget()
            if wdg is not None:
                wdg.setParent(None)
                wdg.deleteLater()
            elif item.layout() is not None:
                self._clear_layout(item.layout())

    @staticmethod
    def _clear_layout(lay):
        while lay.count():
            item = lay.takeAt(0)
            wdg = item.widget()
            if wdg is not None:
                wdg.setParent(None)
                wdg.deleteLater()

    def _render_radios_view(self):
        if self._all_models is None:
            return
        self._radio_holder_clear()
        q = self._radio_filter
        if q:
            terms = q.split()
            models = [m for m in self._all_models
                      if all(w in m.label.lower() for w in terms)]
            self.radio_count.setText(t("radios.count", n=len(models)))
            self._add_blankable_legend(models)
            self.radio_holder_lay.addWidget(self._models_list(models), 1)
        elif self._radio_vendor:
            models = [m for m in self._all_models
                      if m.vendor == self._radio_vendor]
            self.radio_count.setText(t("radios.count", n=len(models)))
            hb = QHBoxLayout()
            hb.addWidget(self._btn("←  " + t("radios.back"), self._radio_back))
            head = QLabel(self._radio_vendor)
            head.setObjectName("cardhead")
            hb.addWidget(head)
            hb.addStretch(1)
            self.radio_holder_lay.addLayout(hb)
            self._add_blankable_legend(models)
            self.radio_holder_lay.addWidget(self._models_list(models), 1)
        else:
            vendors = sorted({m.vendor for m in self._all_models},
                             key=str.lower)
            self.radio_count.setText(t("radios.brand_count", n=len(vendors)))
            self.radio_holder_lay.addWidget(self._brands_grid(vendors), 1)

    def _add_blankable_legend(self, models):
        """Když je mezi zobrazenými modely aspoň jeden „blankovatelný", přidá
        nad seznam drobnou legendu k symbolu ✓."""
        blank = self._blankable_idents or set()
        if not any(m.ident in blank for m in models):
            return
        lbl = QLabel(t("radios.blankable_legend"))
        lbl.setObjectName("faint")
        self.radio_holder_lay.addWidget(lbl)

    def _models_list(self, models):
        lst = QListWidget()
        lst.setObjectName("list")
        blank = self._blankable_idents or set()
        for m in models:
            can_blank = m.ident in blank
            text = (m.label + "   ✓") if can_blank else m.label
            it = QListWidgetItem(text, lst)
            it.setData(Qt.UserRole, m)
            if can_blank:
                it.setToolTip(t("radios.blankable_hint", label=m.label))
            else:
                it.setToolTip(t("conn.model") + " " + m.label)
        lst.itemClicked.connect(self._on_model_clicked)
        return lst

    def _on_model_clicked(self, item):
        m = item.data(Qt.UserRole)
        if m is not None:
            self._conn_pick_model(m)

    def _brands_grid(self, vendors):
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.NoFrame)
        inner = QWidget()
        grid = QGridLayout(inner)
        grid.setSpacing(6)
        grid.setContentsMargins(0, 0, 0, 0)
        cols = 4
        for i, v in enumerate(vendors):
            b = QPushButton(v)
            b.setObjectName("brand")
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, vv=v: self._radio_pick_vendor(vv))
            grid.addWidget(b, i // cols, i % cols)
        for c in range(cols):
            grid.setColumnStretch(c, 1)
        grid.setRowStretch(len(vendors) // cols + 1, 1)
        area.setWidget(inner)
        return area

    def _radio_pick_vendor(self, vendor):
        self._radio_vendor = vendor
        self._render_radios_view()

    def _radio_back(self):
        self._radio_vendor = None
        self._render_radios_view()

    # ================= obrazovka: Dočasný seznam =================
    def _renumber_scratch(self):
        for i, c in enumerate(self.scratch):
            c.number = i + 1

    def _show_scratch(self):
        self.title.setText(t("temp.title"))
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)

        intro = QLabel(t("temp.intro"))
        intro.setObjectName("dim")
        intro.setWordWrap(True)
        lay.addWidget(intro)

        load = QHBoxLayout()
        load.setSpacing(8)
        load_btn = QToolButton()
        load_btn.setText(t("temp.load_menu"))
        look.set_icon(load_btn, "plus", T.ACCENT)
        load_btn.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        load_btn.setObjectName("topaction")
        load_btn.setPopupMode(QToolButton.InstantPopup)
        lmenu = QMenu(load_btn)
        lib_act = lmenu.addAction(t("blk.library"))
        lib_act.triggered.connect(lambda _=False: self._blocks_dialog())
        file_act = lmenu.addAction(t("blk.from_file"))
        file_act.triggered.connect(lambda _=False: self._blocks_dialog(
            open_file=True))
        load_btn.setMenu(lmenu)
        load.addWidget(load_btn)
        import_btn = self._toolbtn(t("temp.import"), self._scratch_import,
                                   "folder", name="topaction", color=T.ACCENT)
        load.addWidget(import_btn)
        load.addSpacing(12)
        # fulltextový filtr – filtruje sám od SCRATCH_FILTER_MIN znaků
        self.scratch_filter = QLineEdit()
        self.scratch_filter.setPlaceholderText(t("temp.filter_hint"))
        self._style_search(self.scratch_filter)
        # šířka podle zástupného textu (překlady jsou různě dlouhé)
        need = (self.scratch_filter.fontMetrics().horizontalAdvance(
            t("temp.filter_hint")) + 48)
        self.scratch_filter.setMinimumWidth(min(max(340, need), 520))
        self.scratch_filter.setMaximumWidth(min(max(380, need), 520))
        self.scratch_filter.setText(self._scratch_filter_text)
        self.scratch_filter.textChanged.connect(self._on_scratch_filter)
        load.addWidget(self.scratch_filter, 1)
        load.addStretch(1)
        self.scratch_count = QLabel("")
        self.scratch_count.setObjectName("dim")
        load.addWidget(self.scratch_count)
        lay.addLayout(load)

        # vložení do seznamu pamětí
        ins = QHBoxLayout()
        ins.setSpacing(6)
        self.scratch_pos = None
        self.scratch_insert_lbl = None
        if self._radio_loaded():
            self.scratch_insert_lbl = QLabel(t("temp.insert"))
            ins.addWidget(self.scratch_insert_lbl)
            self.scratch_pos = QComboBox()
            self.scratch_pos.setEditable(True)
            self.scratch_pos.setInsertPolicy(QComboBox.NoInsert)
            self.scratch_pos.setMinimumWidth(260)
            for c in self.channels:
                nm = c.name if (not c.empty and c.name) else t("temp.pos_empty")
                fr = c.freq_mhz
                label = f"{c.number} — {nm}"
                if fr:
                    label += f"  ·  {fr} MHz"
                self.scratch_pos.addItem(label, c.number)
            # našeptávač s vyhledáváním podle libovolné části (číslo i název)
            comp = self.scratch_pos.completer()
            if comp is not None:
                comp.setCompletionMode(QCompleter.PopupCompletion)
                comp.setFilterMode(Qt.MatchContains)
                comp.setCaseSensitivity(Qt.CaseInsensitive)
            ins.addWidget(self.scratch_pos)
            ins.addWidget(self._primary_btn(t("temp.insert_btn"),
                                            self._scratch_insert_at_pos))
        else:
            note = QLabel(t("temp.need_main"))
            note.setObjectName("warn")
            ins.addWidget(note)
        ins.addStretch(1)
        lay.addLayout(ins)

        # lišta úprav dočasného seznamu
        self.scratch_bar = self._act_bar([
            (t("ed.edit"), "edit", self._scratch_edit),
            (t("ed.move_up"), "mup", lambda: self._scratch_move(-1)),
            (t("ed.move_down"), "mdown", lambda: self._scratch_move(1)),
            (t("ed.delete"), "trash", self._scratch_delete),
            (t("temp.clear"), "erase", self._scratch_clear)])
        lay.addWidget(self.scratch_bar)

        self.scratch_model = ChannelModel(self, self.scratch, inplace=True)
        self.scratch_model.set_filter(
            self._scratch_filter_query(self._scratch_filter_text))
        self.scratch_table = ChannelView()
        self.scratch_table.setModel(self.scratch_model)
        self._configure_table(self.scratch_table)
        lay.addWidget(self.scratch_table, 1)

        self._set_body(w)
        self._restore_view_state(NAV_TEMP, self.scratch_model, self.scratch_table)
        self._scratch_update_count()
        self._update_scratch_insert_label()

    def _scratch_update_count(self):
        if hasattr(self, "scratch_count"):
            m = self.scratch_model
            try:
                if m is not None and m.filter_text:
                    self.scratch_count.setText(t(
                        "temp.count_filtered", shown=len(m.visible),
                        n=len(self.scratch)))
                else:
                    self.scratch_count.setText(
                        t("temp.count", n=len(self.scratch)))
            except RuntimeError:          # widget sekce už zrušen
                pass
        self._update_nav_counts()

    @staticmethod
    def _scratch_filter_query(text) -> str:
        """Kratší dotaz než SCRATCH_FILTER_MIN znaků nefiltruje (u 1–2
        písmen by seznam zbytečně „blikal")."""
        text = (text or "").strip()
        return text if len(text) >= SCRATCH_FILTER_MIN else ""

    def _on_scratch_filter(self, text):
        self._scratch_filter_text = text
        q = self._scratch_filter_query(text)
        m = self.scratch_model
        if m is None:
            return
        if m.normalize_filter(q) != m.filter_text:
            m.set_filter(q)
            self._scratch_update_count()

    def _scratch_refresh(self, keep=None):
        self._renumber_scratch()
        if self.scratch_model is not None:
            self.scratch_model.refresh_inplace()
            self.scratch_model.set_checked(keep or set())
        self._scratch_update_count()

    def _ask_scratch_pos(self):
        """Když už v seznamu něco je, zeptej se kam přidat nově načtené.
        Vrací 'end', 'start', 'replace' nebo None (zrušit)."""
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Question)
        box.setWindowTitle(t("temp.add_title"))
        box.setText(t("temp.add_q", n=len(self.scratch)))
        end_btn = box.addButton(t("temp.add_end"), QMessageBox.AcceptRole)
        start_btn = box.addButton(t("temp.add_start"), QMessageBox.AcceptRole)
        repl_btn = box.addButton(t("temp.add_replace"), QMessageBox.AcceptRole)
        cancel_btn = box.addButton(t("temp.cancel"), QMessageBox.RejectRole)
        self._style_cancel(cancel_btn)
        box.setDefaultButton(end_btn)
        box.exec()
        clicked = box.clickedButton()
        if clicked is end_btn:
            return "end"
        if clicked is start_btn:
            return "start"
        if clicked is repl_btn:
            return "replace"
        return None

    def _scratch_add(self, new_channels):
        """Přidá položky; při neprázdném seznamu se zeptá na konec/začátek."""
        new_channels = list(new_channels)
        if not new_channels:
            return
        if self.scratch:
            pos = self._ask_scratch_pos()
            if pos is None:
                return
            if pos == "replace":
                self.scratch[:] = new_channels
            elif pos == "start":
                self.scratch[:0] = new_channels
            else:
                self.scratch.extend(new_channels)
        else:
            self.scratch.extend(new_channels)
        self._scratch_refresh()

    def _scratch_import(self):
        path, _ = QFileDialog.getOpenFileName(
            self, t("temp.import"), os.path.expanduser("~"),
            "CHIRP / seznam (*.img *.csv *.txt);;Vše (*)")
        if not path:
            return
        try:
            channels, kind = backend.import_channels_file(path)
        except Exception as exc:
            traceback.print_exc()
            self.notify(t("temp.import_err", err=exc))
            return
        if not channels:
            self.notify(t("temp.import_empty"))
            return
        before = len(self.scratch)
        self._scratch_add(channels)
        if len(self.scratch) != before or not before:
            self.notify(t("temp.import_ok", n=len(channels),
                          file=os.path.basename(path)))

    # ================= knihovna bloků (GitHub) =================
    def _block_library(self):
        """Knihovna bloků z lokální cache (načte se líně, bez sítě)."""
        if getattr(self, "_blk_lib", None) is None:
            self._blk_lib = blocks.load_cached()
        return self._blk_lib

    def _blocks_dialog(self, open_file=False):
        """Knihovna bloků: hledání, filtr země/kategorie, náhled kanálů,
        aktualizace z GitHubu a přidání do dočasného seznamu."""
        self._block_library()
        lang = i18n.get_lang()
        local: list = []                     # bloky načtené ze souboru
        dlg = FramedDialog(self, t("blk.title"))
        dlg.resize(1080, 700)
        root = QVBoxLayout(dlg.body)
        root.setContentsMargins(18, 10, 18, 16)
        root.setSpacing(10)

        # --- horní lišta: hledání, země, kategorie, aktualizace ---
        top = QHBoxLayout()
        search = QLineEdit()
        search.setPlaceholderText(t("blk.search_ph"))
        self._style_search(search)
        top.addWidget(search, 1)
        country = QComboBox()
        category = QComboBox()
        top.addWidget(country)
        top.addWidget(category)
        upd_btn = self._btn(t("blk.update"), lambda: None)
        look.set_icon(upd_btn, "refresh", T.ACCENT)
        top.addWidget(upd_btn)
        root.addLayout(top)

        status = QLabel("")
        status.setObjectName("dim")
        status.setWordWrap(True)
        root.addWidget(status)

        # --- seznam bloků | detail ---
        body = QHBoxLayout()
        body.setSpacing(18)
        lst = QListWidget()
        lst.setObjectName("list")
        lst.setMinimumWidth(330)
        lst.setMaximumWidth(420)
        lst.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        lst.setTextElideMode(Qt.ElideRight)
        lst.setWordWrap(False)
        body.addWidget(lst)
        right = QVBoxLayout()
        d_title = QLabel("")
        d_title.setObjectName("bighead")
        d_title.setWordWrap(True)
        d_desc = QLabel("")
        d_desc.setWordWrap(True)
        d_meta = QLabel("")
        d_meta.setObjectName("dim")
        d_meta.setWordWrap(True)
        d_meta.setTextFormat(Qt.RichText)
        d_meta.setOpenExternalLinks(True)
        right.addWidget(d_title)
        right.addWidget(d_desc)
        right.addWidget(d_meta)
        cols = [t("blk.col.name"), t("blk.col.rx"), t("blk.col.tx"),
                t("blk.col.mode"), t("blk.col.tone"), t("blk.col.power"),
                t("blk.col.place"), t("blk.col.note")]
        model = _SimpleModel(cols)
        table = QTableView()
        table.setModel(model)
        table.verticalHeader().setVisible(False)
        table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        table.setSelectionMode(QAbstractItemView.NoSelection)
        table.setShowGrid(False)
        table.setItemDelegate(LineDelegate(table))
        table.verticalHeader().setDefaultSectionSize(34)
        hh = table.horizontalHeader()
        hh.setSectionResizeMode(QHeaderView.Interactive)
        hh.setStretchLastSection(True)
        for i, wdt in enumerate((130, 90, 90, 60, 110, 60, 160)):
            table.setColumnWidth(i, wdt)
        table.nocut = _NoCut(table, {0: None, 1: None, 2: None})
        right.addWidget(table, 1)
        empty = QLabel("")
        empty.setWordWrap(True)
        empty.setAlignment(Qt.AlignCenter)
        empty.setObjectName("dim")
        right.addWidget(empty, 1)
        body.addLayout(right, 1)
        root.addLayout(body, 1)

        # --- spodní lišta ---
        bar = QHBoxLayout()
        add_btn = self._primary_btn(t("blk.add"), lambda: None)
        bar.addWidget(add_btn)
        file_btn = self._btn(t("blk.from_file"), lambda: None)
        bar.addWidget(file_btn)
        how_btn = self._btn(t("blk.howto"), lambda: QDesktopServices.openUrl(
            QUrl(blocks.HOWTO_URL)))
        bar.addWidget(how_btn)
        bar.addStretch(1)
        bar.addWidget(self._btn(t("blk.close"), dlg.reject))
        root.addLayout(bar)

        state = {"shown": []}

        def all_blocks():
            return local + list(self._blk_lib.blocks)

        def fill_filters():
            cur_c = country.currentData() if country.count() else \
                get_cfg(CFG_BLK_COUNTRY)
            cur_k = category.currentData() if category.count() else ""
            country.blockSignals(True)
            category.blockSignals(True)
            country.clear()
            country.addItem(t("blk.country_all"), "")
            codes = set(self._blk_lib.countries())
            for b in local:
                for c in b.countries:
                    if c != "all":
                        codes.update(blockformat.REGIONS.get(c, (c,)))
            for c in sorted(codes):
                country.addItem(c, c)
            i = country.findData(cur_c or "")
            country.setCurrentIndex(max(i, 0))
            category.clear()
            category.addItem(t("blk.cat_all"), "")
            cats = sorted({b.category for b in all_blocks()},
                          key=lambda c: blockformat.CATEGORIES.index(c))
            for c in cats:
                category.addItem(t("blk.cat." + c), c)
            i = category.findData(cur_k or "")
            category.setCurrentIndex(max(i, 0))
            country.blockSignals(False)
            category.blockSignals(False)

        def update_status():
            lib_ = self._blk_lib
            if lib_.empty and not local:
                status.setText(t("blk.status_none"))
                return
            when = ""
            if lib_.fetched_at:
                when = time.strftime("%Y-%m-%d %H:%M",
                                     time.localtime(lib_.fetched_at))
            txt = t("blk.status", n=len(lib_.blocks), date=when or "—")
            if lib_.errors:
                txt += "  ·  " + t("blk.invalid_some", n=len(lib_.errors))
            status.setText(txt)

        def show_detail(block):
            has = block is not None
            table.setVisible(has)
            empty.setVisible(not has)
            add_btn.setEnabled(has)
            if not has:
                d_title.setText("")
                d_desc.setText("")
                d_meta.setText("")
                model.beginResetModel()
                model.rows = []
                model.endResetModel()
                if self._blk_lib.empty and not local:
                    empty.setText(t("blk.empty"))
                else:
                    empty.setText(t("blk.none_found") if not state["shown"]
                                  else t("blk.pick"))
                return
            d_title.setText(block.name_for(lang))
            d_desc.setText(block.description_for(lang))
            esc = _html_escape
            ctry = ", ".join(t("blk.all_countries") if c == "all" else c
                             for c in block.countries)
            meta = [f"<b>{esc(t('blk.countries'))}:</b> {esc(ctry)}",
                    f"<b>{esc(t('blk.category'))}:</b> "
                    f"{esc(t('blk.cat.' + block.category))}",
                    f"<b>{esc(t('blk.channels_lbl'))}:</b> "
                    f"{len(block.channels)}"
                    + (f" ({esc(t('blk.with_pos', n=block.positioned_count))})"
                       if block.positioned_count else "")]
            who = esc(block.author_name)
            contact = block.author_contact
            if contact:
                if contact.startswith(("http://", "https://")):
                    who += (f' – <a style="color:{T.ACCENT}" '
                            f'href="{esc(contact)}">{esc(contact)}</a>')
                elif "@" in contact and " " not in contact:
                    who += (f' – <a style="color:{T.ACCENT}" '
                            f'href="mailto:{esc(contact)}">'
                            f'{esc(contact)}</a>')
                else:
                    who += " – " + esc(contact)
            meta.append(f"<b>{esc(t('blk.author'))}:</b> {who}")
            meta.append(f"<b>{esc(t('blk.created'))}:</b> {esc(block.created)}"
                        f"  ·  <b>{esc(t('blk.updated_on'))}:</b> "
                        f"{esc(block.updated)}")
            if block.source:
                src = esc(block.source)
                if block.source.startswith(("http://", "https://")):
                    src = f'<a style="color:{T.ACCENT}" href="{src}">{src}</a>'
                meta.append(f"<b>{esc(t('blk.source'))}:</b> {src}")
            if block.path:
                meta.append(f"<span>{esc(block.path)}</span>")
            if block.is_dynamic:
                prov = block.dynamic.get("provider", "")
                meta.insert(2, f"<b>{esc(t('blk.online'))}:</b> "
                               f"{esc(prov)}")
            d_meta.setText("<br>".join(meta))
            if block.is_dynamic:
                table.setVisible(False)
                empty.setVisible(True)
                if not block.provider_supported:
                    empty.setText(t("blk.online_unsupported"))
                    add_btn.setEnabled(False)
                else:
                    empty.setText(t("blk.online_info"))
                model.beginResetModel()
                model.rows = []
                model.endResetModel()
                return
            rows = []
            for ch in block.channels:
                tx = ""
                if ch.rx_only:
                    tx = t("blk.rx_only")
                elif ch.tx_hz is not None:
                    tx = f"{ch.tx_hz / 1e6:.5f}"
                place = ch.location
                if ch.has_position:
                    pos = f"📍 {ch.lat:.4f}, {ch.lon:.4f}"
                    place = f"{place}  {pos}" if place else pos
                rows.append([ch.name, f"{ch.rx_hz / 1e6:.5f}", tx,
                             ch.effective_mode, blocks.tone_text(ch),
                             ch.power, place, ch.comment_for(lang)])
            model.beginResetModel()
            model.rows = rows
            model.endResetModel()

        def refresh(select_id=None):
            q = search.text()
            ctry = country.currentData() or ""
            cat = category.currentData() or ""
            shown = [b for b in all_blocks()
                     if b.applies_to(ctry) and (not cat or b.category == cat)
                     and b.matches(q)]
            state["shown"] = shown
            lst.blockSignals(True)
            lst.clear()
            sel_row = 0
            for i, b in enumerate(shown):
                ctxt = ", ".join(t("blk.all_countries") if c == "all" else c
                                 for c in b.countries)
                src = f"  ·  {t('blk.local')}" if b in local else ""
                it = QListWidgetItem(
                    f"{b.name_for(lang)}\n"
                    f"{ctxt}  ·  "
                    + (("🌐 " + t("blk.online")) if b.is_dynamic
                       else t("blk.n_channels", n=len(b.channels))) +
                    f"  ·  {t('blk.cat.' + b.category)}{src}")
                it.setToolTip(b.description_for(lang))
                lst.addItem(it)
                if select_id is not None and b is select_id:
                    sel_row = i
            lst.blockSignals(False)
            if shown:
                lst.setCurrentRow(sel_row)
                show_detail(shown[sel_row])
            else:
                show_detail(None)
            update_status()

        def current_block():
            r = lst.currentRow()
            return state["shown"][r] if 0 <= r < len(state["shown"]) else None

        def on_country():
            set_cfg(CFG_BLK_COUNTRY, country.currentData() or "")
            refresh()

        def do_update():
            upd_btn.setEnabled(False)
            status.setText(t("blk.updating"))

            def job(sig):
                return blocks.update(
                    progress=lambda p: sig.progress_pct.emit(p))

            worker = _Worker(job)

            def done(new_lib):
                self._blk_lib = new_lib
                try:
                    upd_btn.setEnabled(True)
                    fill_filters()
                    refresh()
                except RuntimeError:          # dialog mezitím zavřen
                    pass
                msg = t("blk.updated", n=len(new_lib.blocks))
                if new_lib.errors:
                    msg += "  " + t("blk.invalid_some", n=len(new_lib.errors))
                self.notify(msg)

            def err(m):
                try:
                    upd_btn.setEnabled(True)
                    update_status()
                except RuntimeError:
                    pass
                self.notify(t("blk.update_err", err=m))

            worker.signals.done.connect(done)
            worker.signals.error.connect(err)
            self._start(worker, comm=True, direction=t("blk.dir"))

        def do_add():
            b = current_block()
            if b is None:
                return
            if b.is_dynamic:
                dlg.accept()
                self._blocks_add_dynamic(b)
                return
            chans = blocks.to_channels(b, lang)
            dlg.accept()
            before = len(self.scratch)
            self._scratch_add(chans)
            if len(self.scratch) != before or not before:
                self.notify(t("blk.added", n=len(chans),
                              name=b.name_for(lang)))

        def do_file():
            path, _ = QFileDialog.getOpenFileName(
                dlg, t("blk.file_title"), os.path.expanduser("~"),
                "KREEKET block (*.json);;JSON (*.json)")
            if not path:
                return
            try:
                b = blocks.load_file(path)
            except blockformat.BlockError as exc:
                QMessageBox.warning(dlg, t("blk.file_title"), t(
                    "blk.file_err", err="\n".join(
                        "• " + e for e in exc.errors[:15])))
                return
            except Exception as exc:
                QMessageBox.warning(dlg, t("blk.file_title"), t(
                    "blk.file_err", err=str(exc)))
                return
            local.insert(0, b)
            search.clear()
            fill_filters()
            country.setCurrentIndex(0)
            category.setCurrentIndex(0)
            refresh(select_id=b)
            self.notify(t("blk.file_ok", name=b.name_for(lang)))

        upd_btn.clicked.disconnect()
        upd_btn.clicked.connect(do_update)
        add_btn.clicked.disconnect()
        add_btn.clicked.connect(do_add)
        file_btn.clicked.disconnect()
        file_btn.clicked.connect(do_file)
        search.textChanged.connect(lambda _t: refresh())
        country.currentIndexChanged.connect(lambda _i: on_country())
        category.currentIndexChanged.connect(lambda _i: refresh())
        lst.currentRowChanged.connect(
            lambda r: show_detail(current_block()))
        lst.itemDoubleClicked.connect(lambda _it: do_add())

        fill_filters()
        refresh()
        self._blk_dialog = dlg               # pro testy / snímky obrazovky
        self._blk_widgets = {"search": search, "country": country,
                             "category": category, "list": lst,
                             "table": table, "status": status,
                             "update": do_update, "add": do_add}
        if open_file:
            QTimer.singleShot(0, do_file)
        if getattr(self, "_blk_no_exec", False):  # testy: bez modální smyčky
            dlg.show()
            return dlg
        dlg.exec()
        return dlg

    def _blocks_add_dynamic(self, block):
        """Online blok: stáhne kanály od poskytovatele a přidá je do
        dočasného seznamu."""
        lang = i18n.get_lang()
        name = block.name_for(lang)
        self._set_status(t("blk.online_fetching", name=name))
        ctx = {"rb_token": get_cfg(CFG_RB_TOKEN),
               "rb_contact": get_cfg(CFG_RB_CONTACT)}

        def job(sig):
            return blocks.fetch_dynamic(
                block, ctx, progress=lambda s_, p: sig.progress_pct.emit(p))

        worker = _Worker(job)

        def done(chans):
            self._set_status(t("blk.added", n=len(chans), name=name))
            before = len(self.scratch)
            self._scratch_add(chans)
            if len(self.scratch) != before or not before:
                self.notify(t("blk.added", n=len(chans), name=name))

        def err(m):
            if "RepeaterBook token missing" in str(m):
                self.notify(t("blk.need_rb_token"))
            else:
                self.notify(t("blk.online_err", name=name, err=m))

        worker.signals.done.connect(done)
        worker.signals.error.connect(err)
        self._start(worker, comm=True, direction=t("blk.dir"))

    def _scratch_clear(self):
        if not self.scratch:
            return
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Warning)
        box.setWindowTitle(t("temp.clear_title"))
        box.setText(t("temp.clear_confirm", n=len(self.scratch)))
        yes = box.addButton(t("temp.clear_yes"), QMessageBox.DestructiveRole)
        cancel = box.addButton(t("temp.cancel"), QMessageBox.RejectRole)
        self._style_cancel(cancel)
        box.setDefaultButton(cancel)       # výchozí = Zrušit
        box.setEscapeButton(cancel)
        box.exec()
        if box.clickedButton() is not yes:
            return
        self.scratch.clear()
        self._scratch_refresh()

    def _scratch_selected(self):
        if self.scratch_model is None:
            return set()
        return set(self.scratch_model.checked)

    def _scratch_move(self, delta):
        sel = self._scratch_selected()
        if not sel:
            self.notify(t("ed.need_sel"))
            return
        idxs = sorted(n - 1 for n in sel)   # čísla 1..N -> indexy 0..N-1
        if delta < 0 and idxs[0] <= 0:
            return
        if delta > 0 and idxs[-1] >= len(self.scratch) - 1:
            return
        for i in sorted(idxs, reverse=(delta > 0)):
            self.scratch[i], self.scratch[i + delta] = \
                self.scratch[i + delta], self.scratch[i]
        self._scratch_refresh(keep={i + delta + 1 for i in idxs})

    def _scratch_delete(self):
        sel = self._scratch_selected()
        if not sel:
            self.notify(t("ed.need_sel"))
            return
        first_idx = min(sel) - 1    # čísla 1..N -> index 0..N-1
        self.scratch[:] = [c for c in self.scratch if c.number not in sel]
        self._scratch_refresh()
        if self.scratch:
            # označ následující řádek (nebo poslední), ať lze mazat opakovaně
            target = min(first_idx, len(self.scratch) - 1) + 1
            self._select_row_number(self.scratch_model, self.scratch_table,
                                    target)

    def _scratch_insert_at_pos(self):
        combo = getattr(self, "scratch_pos", None)
        if combo is None:
            return
        pos = combo.currentData()
        if pos is None:
            # uživatel psal do filtru – vytáhni číslo ze začátku textu
            m = re.match(r"\s*(\d+)", combo.currentText())
            if not m:
                self.notify(t("temp.pos_invalid"))
                return
            pos = int(m.group(1))
        self._insert_scratch_at(int(pos))

    def _scratch_to_transfer(self):
        """Které kanály z dočasného seznamu přenést: nic označeno = všechny,
        něco označeno = jen označené (v pořadí seznamu)."""
        checked = self.scratch_model.checked if self.scratch_model else set()
        if checked:
            return [c for c in self.scratch if c.number in checked]
        return list(self.scratch)

    def _scratch_transfer_count(self) -> int:
        return len(self._scratch_to_transfer())

    def _update_scratch_insert_label(self):
        """Do věty „vložit od pozice" promítne počet přenášených kanálů."""
        bar = getattr(self, "scratch_bar", None)
        if bar is not None and self.scratch_model is not None:
            try:
                bar.set_on(bool(self.scratch_model.checked))
            except RuntimeError:
                pass
        lbl = getattr(self, "scratch_insert_lbl", None)
        if lbl is None:
            return
        try:
            lbl.setText(t("temp.insert_n", n=self._scratch_transfer_count()))
        except RuntimeError:
            pass

    def _insert_scratch_at(self, start):
        if not self._radio_loaded() or not self.loaded_path:
            self.notify(t("temp.need_main"))
            return
        items = self._scratch_to_transfer()
        if not items:
            self.notify(t("temp.empty"))
            return
        count = len(items)
        lo, hi = self.features.memory_bounds
        end = start + count - 1
        occupied = sum(1 for c in self.channels
                       if start <= c.number <= min(end, hi) and not c.empty)
        out_of_bounds = end > hi
        # cílové pozice jsou volné a vejde se to -> prostě vlož
        if occupied == 0 and not out_of_bounds:
            self._do_scratch_insert(start, items, shift=False)
            return
        # kolize -> zeptej se co dál
        mode = self._ask_insert_conflict(start, count, occupied,
                                         out_of_bounds, hi)
        if mode == "shift":
            self._do_scratch_insert(start, items, shift=True)
        elif mode == "overwrite":
            self._do_scratch_insert(start, items, shift=False)

    def _ask_insert_conflict(self, start, count, occupied, out_of_bounds, hi):
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Warning)
        box.setWindowTitle(t("temp.conflict_title"))
        if out_of_bounds:
            box.setText(t("temp.conflict_oob", pos=start, count=count, hi=hi))
        else:
            box.setText(t("temp.conflict_msg", pos=start, count=count,
                          n=occupied))
        shift_btn = box.addButton(t("temp.opt_shift"), QMessageBox.AcceptRole)
        over_btn = box.addButton(t("temp.opt_overwrite"),
                                 QMessageBox.DestructiveRole)
        cancel = box.addButton(t("temp.opt_nothing"), QMessageBox.RejectRole)
        self._style_cancel(cancel)
        box.setEscapeButton(cancel)
        box.setDefaultButton(shift_btn)
        box.exec()
        clicked = box.clickedButton()
        if clicked is shift_btn:
            return "shift"
        if clicked is over_btn:
            return "overwrite"
        return None

    def _do_scratch_insert(self, start, items, shift):
        try:
            if shift:
                backend.insert_blanks(self.radio, start, len(items))
            written, warns = backend.place_channels_at(
                self.radio, items, start)
            self._autosave()
            self.channels, self.features = backend.read_channels(self.radio)
        except Exception as exc:
            traceback.print_exc()
            self.notify(t("act.write_error", err=exc))
            return
        msg = t("temp.inserted", n=written, pos=start)
        if warns:
            msg += "  " + " ".join(warns)
        self.notify(msg)
        self._update_nav_counts()
        if self._nav == NAV_KANALY:
            self._show_channels()

    # ================= obrazovka: Nastavení rádia =================
    def _show_radio_settings(self):
        """Obecné nastavení stanice (ne jen paměti) – čte se z ovladače přes
        get_settings() a zapisuje přes set_settings() do obrazu rádia."""
        self.title.setText(t("nav.radio_cfg"))
        w = QWidget()
        outer = QVBoxLayout(w)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(10)

        # vybraný model s pevnou velikostí: ukaž nastavení hned (vytvoř prázdný
        # obraz), ať uživatel nemusí nejdřív číst z rádia
        self._ensure_model_image()
        if not self._radio_loaded():
            msg = QLabel(t("rcfg.need_image"))
            msg.setObjectName("dim")
            msg.setWordWrap(True)
            outer.addWidget(msg)
            outer.addStretch(1)
            self._set_body(w)
            return

        rf = self.radio.get_features()
        if not getattr(rf, "has_settings", False):
            msg = QLabel(t("rcfg.unsupported"))
            msg.setObjectName("dim")
            msg.setWordWrap(True)
            outer.addWidget(msg)
            outer.addStretch(1)
            self._set_body(w)
            return

        try:
            self._radio_settings = self.radio.get_settings()
            self._rs_radio = self.radio        # strom patří k tomuto obrazu
            self._rs_pending = False
        except Exception as exc:
            traceback.print_exc()
            msg = QLabel(t("rcfg.read_err", err=exc))
            msg.setObjectName("warn")
            msg.setWordWrap(True)
            outer.addWidget(msg)
            outer.addStretch(1)
            self._set_body(w)
            return

        if self._is_new and getattr(self, "_auto_blank_model", False):
            note = QLabel(t("rcfg.auto_blank",
                            model=self.conn_label or t("conn.model")))
            note.setObjectName("dim")
            note.setWordWrap(True)
            outer.addWidget(note)
        intro = QLabel(t("rcfg.intro"))
        intro.setObjectName("dim")
        intro.setWordWrap(True)
        outer.addWidget(intro)
        warn = QLabel("⚠  " + t("rcfg.warn"))
        warn.setObjectName("warnbox")
        warn.setWordWrap(True)
        outer.addWidget(warn)

        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.NoFrame)
        inner = QWidget()
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(0, 0, 8, 0)
        lay.setSpacing(10)
        # rozbalené skupiny si program pamatuje; poprvé je otevřená první
        if self._rcfg_open is None:
            first = next(iter(self._radio_settings), None)
            self._rcfg_open = {first.get_name()} if first is not None else set()
        for group in self._radio_settings:
            self._render_settings_card(lay, group)
        lay.addStretch(1)
        area.setWidget(inner)
        outer.addWidget(area, 1)

        row = QHBoxLayout()
        row.addWidget(self._primary_btn(t("rcfg.save"),
                                        self._apply_radio_settings))
        row.addStretch(1)
        outer.addLayout(row)
        self._set_body(w)

    def _render_settings_card(self, parent_lay, group):
        """Vykreslí skupinu nastavení jako blok (kartu) s dvousloupcovými položkami."""
        name = group.get_shortname() or group.get_name()
        key = group.get_name()

        def toggled(on):
            (self._rcfg_open.add if on else self._rcfg_open.discard)(key)

        card = Fold(rcfg_tr(name), key in self._rcfg_open, toggled)
        self._render_settings_items(card.items, group)
        parent_lay.addWidget(card)

    def _render_settings_items(self, cl, group):
        """Do layoutu karty poskládá položky skupiny dvousloupcově; podskupiny
        dostanou vlastní podnadpis a vlastní dvousloupcovou mřížku."""
        import chirp.settings as cs
        from chirp.okui import rgbcolor
        pairs = []          # (label, editor) pro přímé RadioSetting
        wides = []          # (label, editor) přes celou šířku (paleta barev)
        subgroups = []
        # jas červená/zelená/modrá → jedna barva s paletou
        trips = rgbcolor.find_rgb(list(group))
        first = {id(t[0]): t for t in trips}
        member = {id(x) for t in trips for x in t}
        for el in group:
            if id(el) in first:
                try:
                    editor = self._rgb_editor(first[id(el)])
                except Exception:
                    LOG.exception("nelze sestavit výběr barvy")
                    editor = None
                if editor is not None:
                    wides.append((QLabel(rcfg_tr(rgbcolor.LABEL) + ":"), editor))
                continue
            if id(el) in member:
                continue
            head = backend.setting_heading(el)   # „===== Nadpis ====“ (F4HWN)
            if head is not None:
                if head:
                    pairs.append((None, head))
                continue
            url = backend.setting_link(el, self.radio)   # „select this box“
            if url:
                link = QLabel(f'<a href="{url}" style="color:{T.ACCENT}; '
                              f'text-decoration:none;">{url.split("://", 1)[1]}</a>')
                link.setOpenExternalLinks(True)
                link.setTextInteractionFlags(Qt.TextBrowserInteraction)
                pairs.append((QLabel("Web:"), link))
                continue
            if isinstance(el, cs.RadioSetting):
                # jedno vadné pole (chyba v ovladači) nesmí shodit celou
                # obrazovku nastavení – takovou položku jen přeskočíme
                try:
                    editor = self._build_setting_editor(el)
                except Exception:
                    LOG.exception("nelze sestavit editor nastavení %r",
                                  el.get_name())
                    editor = None
                if editor is not None:
                    lbl = QLabel(rcfg_tr(el.get_shortname() or el.get_name()) + ":")
                    pairs.append((lbl, editor))
            elif isinstance(el, cs.RadioSettingGroup):
                subgroups.append(el)
        # úseky mřížky oddělené nadpisy ((None, text) v pairs)
        segments: list = [[]]
        for item in pairs:
            if item[0] is None:
                segments.append(item[1])
                segments.append([])
            else:
                segments[-1].append(item)
        for seg in segments:
            if isinstance(seg, str):
                hd = QLabel(seg)
                hd.setObjectName("rcfgsub")
                hd.setWordWrap(True)
                cl.addWidget(hd)
                continue
            if seg:
                self._settings_grid(cl, seg)
        for lbl, editor in wides:
            row = QHBoxLayout()
            row.setContentsMargins(0, 4, 0, 0)
            row.setSpacing(16)
            row.addWidget(lbl)
            row.addWidget(editor, 1)
            cl.addLayout(row)
        for sub in subgroups:
            sub_name = sub.get_shortname() or sub.get_name()
            sub_head = QLabel(rcfg_tr(sub_name))
            sub_head.setObjectName("rcfgsub")
            cl.addWidget(sub_head)
            self._render_settings_items(cl, sub)

    def _settings_grid(self, cl, pairs):
        """Dvousloupcová mřížka popisek–editor:
        [lbl0][ed0][mezera][lbl1][ed1] → sloupce 0,1,2,3,4."""
        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(8)
        grid.setColumnMinimumWidth(2, 20)   # mezera mezi sloupci
        for i, (lbl, editor) in enumerate(pairs):
            row, col = divmod(i, 2)
            if col == 0:
                grid.addWidget(lbl, row, 0)
                grid.addWidget(editor, row, 1)
            else:
                grid.addWidget(lbl, row, 3)
                grid.addWidget(editor, row, 4)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(4, 1)
        cl.addLayout(grid)

    def _rgb_editor(self, trip):
        """Barva podsvícení: paleta vzorků + vlastní barva (QColorDialog)
        nad třemi nastaveními jasu červená/zelená/modrá."""
        from chirp.okui import rgbcolor
        from PySide6.QtWidgets import QColorDialog
        vals = [rgbcolor._int_value(x) for x in trip]
        lo, hi = int(vals[0].get_min()), int(vals[0].get_max())
        box = QWidget()
        hl = QHBoxLayout(box)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.setSpacing(5)
        prev = QFrame()
        prev.setFixedSize(44, 24)
        hl.addWidget(prev)
        hl.addSpacing(6)
        swatches = []
        nums = QLabel()
        nums.setObjectName("dim")

        def cur_hex():
            return rgbcolor.to_hex([v.get_value() for v in vals], lo, hi)

        def show():
            h = cur_hex()
            prev.setStyleSheet(f"background:{h}; border:1px solid {T.LINE};"
                               " border-radius:5px;")
            nums.setText(" / ".join(str(v.get_value()) for v in vals))
            cur = tuple(int(v.get_value()) for v in vals)
            for b, bh in swatches:
                # vybraný vzorek podle skutečných hodnot (hrubší stupnice)
                ring = T.ACCENT if rgbcolor.from_hex(bh, lo, hi) == cur else T.LINE
                b.setStyleSheet(f"background:{bh}; border:2px solid {ring};"
                                " border-radius:11px;")

        def apply(h):
            try:
                rgb = rgbcolor.from_hex(h, lo, hi)
                for v, x in zip(vals, rgb):
                    v.set_value(int(x))
                self._rs_pending = True
            except Exception as exc:
                self.notify(t("rcfg.invalid", err=exc))
            show()

        for name, h in rgbcolor.PALETTE:
            b = QPushButton()
            b.setFixedSize(22, 22)
            b.setCursor(Qt.PointingHandCursor)
            b.setToolTip(rcfg_tr(name))
            b.clicked.connect(lambda _=False, hh=h: apply(hh))
            swatches.append((b, h))
            hl.addWidget(b)

        def custom():
            c = QColorDialog.getColor(QColor(cur_hex()), box,
                                      rcfg_tr(rgbcolor.LABEL))
            if c.isValid():
                apply(c.name())

        hl.addSpacing(6)
        hl.addWidget(self._btn(rcfg_tr(rgbcolor.CUSTOM), custom))
        hl.addSpacing(6)
        hl.addWidget(nums)
        hl.addStretch(1)
        show()
        return box

    def _build_setting_editor(self, setting):
        """Z jednoho RadioSetting udělá editační widget (podle typu hodnoty)."""
        vals = setting.value
        if not isinstance(vals, list):
            vals = [vals]
        widgets = [self._value_widget(v) for v in vals]
        widgets = [x for x in widgets if x is not None]
        if not widgets:
            return None
        if len(widgets) == 1:
            return widgets[0]
        box = QWidget()
        hl = QHBoxLayout(box)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.setSpacing(6)
        for x in widgets:
            hl.addWidget(x)
        hl.addStretch(1)
        return box

    def _value_widget(self, v):
        import chirp.settings as cs
        mutable = True
        try:
            mutable = v.get_mutable()
        except Exception:
            pass
        if isinstance(v, cs.RadioSettingValueBoolean):
            cb = Switch()
            cb.setChecked(bool(v.get_value()))
            cb.toggled.connect(lambda on, vv=v: self._set_rs(vv, bool(on)))
            cb.setEnabled(mutable)
            return cb
        if isinstance(v, cs.RadioSettingValueList):   # i Map
            combo = QComboBox()
            opts = [str(o) for o in v.get_options()]
            combo.addItems(opts)
            cur = str(v.get_value())
            if cur in opts:
                combo.setCurrentIndex(opts.index(cur))
            combo.setMinimumWidth(200)
            combo.currentTextChanged.connect(
                lambda txt, vv=v: self._set_rs(vv, txt))
            combo.setEnabled(mutable)
            return combo
        if isinstance(v, cs.RadioSettingValueInteger):
            sp = QSpinBox()
            sp.setMinimum(int(v.get_min()))
            sp.setMaximum(int(v.get_max()))
            try:
                sp.setSingleStep(int(v.get_step()) or 1)
            except Exception:
                pass
            sp.setValue(int(v.get_value()))
            sp.valueChanged.connect(lambda val, vv=v: self._set_rs(vv, int(val)))
            sp.setEnabled(mutable)
            return sp
        if isinstance(v, cs.RadioSettingValueFloat):
            ds = QDoubleSpinBox()
            lo = v.get_min()
            hi = v.get_max()
            ds.setMinimum(float(lo) if lo is not None else -1e9)
            ds.setMaximum(float(hi) if hi is not None else 1e9)
            ds.setDecimals(4)
            ds.setValue(float(v.get_value()))
            ds.valueChanged.connect(
                lambda val, vv=v: self._set_rs(vv, float(val)))
            ds.setEnabled(mutable)
            return ds
        if isinstance(v, cs.RadioSettingValueString) and not mutable:
            # informace ovladače (verze, nápověda) – jen text, ne šedé pole
            lab = QLabel(str(v.get_value()).rstrip())
            lab.setWordWrap(True)
            lab.setTextInteractionFlags(Qt.TextSelectableByMouse)
            return lab
        if isinstance(v, cs.RadioSettingValueString):
            le = QLineEdit(str(v.get_value()).rstrip())
            try:
                le.setMaxLength(int(v.maxlength))
            except Exception:
                pass
            le.setMinimumWidth(200)
            le.editingFinished.connect(
                lambda vv=v, wd=le: self._set_rs_str(vv, wd))
            le.setEnabled(mutable)
            return le
        # neznámý typ – jen zobraz jako text
        le = QLineEdit(str(v.get_value()))
        le.setReadOnly(True)
        return le

    def _set_rs(self, v, newval):
        try:
            v.set_value(newval)
            self._rs_pending = True
        except Exception as exc:
            self.notify(t("rcfg.invalid", err=exc))

    def _set_rs_str(self, v, widget):
        try:
            v.set_value(widget.text())
            self._rs_pending = True
        except Exception as exc:
            self.notify(t("rcfg.invalid", err=exc))
            try:
                widget.setText(str(v.get_value()).rstrip())
            except Exception:
                pass

    def _apply_radio_settings(self, quiet=False) -> bool:
        rs = getattr(self, "_radio_settings", None)
        if not rs or not self._radio_loaded():
            return False
        try:
            self.radio.set_settings(rs)
        except Exception as exc:
            traceback.print_exc()
            self.notify(t("rcfg.save_err", err=exc))
            return False
        self._rs_pending = False
        self._autosave()
        if not quiet:
            self.notify(t("rcfg.saved"))
        return True

    def _flush_radio_settings(self) -> bool:
        """Neuložené změny v nastavení rádia (a rozepsané políčko v panelu
        kanálu) propíše do obrazu (při odchodu ze
        stránky, před zápisem do rádia, uložením obrazu a zavřením), aby se
        tiše neztratily. False = uložení selhalo (chyba už je oznámená)."""
        self._panel_flush()
        if not getattr(self, "_rs_pending", False):
            return True
        if getattr(self, "_rs_radio", None) is not self.radio:
            self._rs_pending = False           # mezitím jiný obraz – zahodit
            return True
        return self._apply_radio_settings(quiet=True)

    # ================= obrazovka: Nastavení =================
    def _settings_tabs(self, active):
        """Záložky stránky Nastavení: Nastavení programu | O programu."""
        box = QWidget()
        outer = QHBoxLayout(box)
        outer.setContentsMargins(0, 0, 0, 12)
        seg = QFrame()
        seg.setObjectName("segbox")
        outer.addWidget(seg)
        outer.addStretch(1)
        hl = QHBoxLayout(seg)
        hl.setContentsMargins(3, 3, 3, 3)
        hl.setSpacing(2)
        for nav, key in ((NAV_SETTINGS, "nav.settings"), (NAV_ABOUT, "nav.about")):
            b = QPushButton(t(key))
            b.setObjectName("settab")
            b.setCheckable(True)
            b.setChecked(nav == active)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _c=False, n=nav: self._select_nav(n))
            hl.addWidget(b)
        return box

    def _page_column(self, area, width=880):
        """Sloupec obsahu omezené šířky v rolovací ploše."""
        inner = QWidget()
        row = QHBoxLayout(inner)
        row.setContentsMargins(0, 0, 8, 0)
        col = QWidget()
        col.setMaximumWidth(width)
        row.addWidget(col, 10)
        row.addStretch(1)
        lay = QVBoxLayout(col)
        lay.setContentsMargins(0, 0, 0, 12)
        lay.setSpacing(6)
        area.setWidget(inner)
        return lay

    def _section(self, lay, title=""):
        """Nadpis a karta; vrací rozložení uvnitř karty."""
        if title:
            head = QLabel(title)
            head.setObjectName("sechead")
            lay.addWidget(head)
        card = QFrame()
        card.setObjectName("card")
        cl = QVBoxLayout(card)
        cl.setContentsMargins(16, 12, 16, 12)
        cl.setSpacing(10)
        lay.addWidget(card)
        lay.addSpacing(12)
        return cl

    @staticmethod
    def _row(cl, text, widget):
        """Řádek karty: popisek vlevo, prvek vpravo."""
        row = QHBoxLayout()
        row.addWidget(QLabel(text))
        row.addStretch(1)
        row.addWidget(widget)
        cl.addLayout(row)

    def _show_settings(self):
        self.title.setText(t("nav.settings"))
        w = QWidget()
        wrap = QVBoxLayout(w)
        wrap.setContentsMargins(0, 0, 0, 0)
        wrap.setSpacing(0)
        wrap.addWidget(self._settings_tabs(NAV_SETTINGS))
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.NoFrame)
        self._cur_scroll = area        # pro zachování pozice při změně jazyka/motivu
        lay = self._page_column(area)

        # --- Připojení k rádiu (dřív samostatná sekce „Rádio") ---
        self._build_conn_section(lay)

        # --- Vzhled (světlý/tmavý režim) ---
        cl = self._section(lay, t("settings.appearance"))
        self.theme_combo = QComboBox()
        _theme_names = {
            "auto": t("settings.theme_auto"),
            "light": t("settings.theme_light"),
            "dark": t("settings.theme_dark"),
            "contrast": t("settings.theme_contrast"),
        }
        for _name in T.THEME_ORDER:
            label = _theme_names.get(_name) or T.THEME_LABELS.get(_name, _name)
            self.theme_combo.addItem(label, _name)
        _tci = T.THEME_ORDER.index(T.pref) if T.pref in T.THEME_ORDER else 0
        self.theme_combo.setCurrentIndex(_tci)
        self.theme_combo.setFixedWidth(260)
        self.theme_combo.currentIndexChanged.connect(
            lambda i: self._set_theme(self.theme_combo.itemData(i)))
        self._row(cl, t("settings.theme"), self.theme_combo)

        # --- Jazyk ---
        cl = self._section(lay, t("settings.language"))
        self.lang_combo = QComboBox()
        self.lang_combo.addItem(t("settings.lang_auto"), "auto")
        for code, name in i18n.LANGS.items():
            self.lang_combo.addItem(name, code)
        pref = i18n.get_lang_pref()
        if pref == "auto":
            self.lang_combo.setCurrentIndex(0)
        else:
            self.lang_combo.setCurrentIndex(1 + list(i18n.LANGS).index(pref))
        self.lang_combo.setFixedWidth(260)
        self.lang_combo.currentIndexChanged.connect(
            lambda i: self._set_language(self.lang_combo.itemData(i)))
        self._row(cl, t("settings.language"), self.lang_combo)

        # --- Rádio ---
        cl = self._section(lay, t("settings.radio"))
        self.confirm_rw_cb = Switch(t("settings.confirm_rw"))
        self.confirm_rw_cb.setChecked(get_flag(CFG_CONFIRM_RW, True))
        self.confirm_rw_cb.toggled.connect(
            lambda on: set_flag(CFG_CONFIRM_RW, bool(on)))
        cl.addWidget(self.confirm_rw_cb)
        hint = QLabel(t("settings.confirm_rw_hint"))
        hint.setObjectName("dim")
        hint.setWordWrap(True)
        cl.addWidget(hint)

        # --- Převaděče (RepeaterBook) ---
        cl = self._section(lay, t("settings.repeaters"))
        rbhint = QLabel(t("settings.rb_hint"))
        rbhint.setObjectName("dim")
        rbhint.setWordWrap(True)
        rbhint.setTextFormat(Qt.RichText)
        rbhint.setOpenExternalLinks(True)
        cl.addWidget(rbhint)

        rb_form = QGridLayout()
        rb_form.setHorizontalSpacing(8)
        rb_form.addWidget(QLabel(t("settings.rb_token")), 0, 0)
        self.rb_token_edit = QLineEdit(get_cfg(CFG_RB_TOKEN))
        self.rb_token_edit.setPlaceholderText("app_… / rbuapp_…")
        self.rb_token_edit.setMinimumWidth(320)
        self.rb_token_edit.editingFinished.connect(
            lambda: set_cfg(CFG_RB_TOKEN, self.rb_token_edit.text()))
        rb_form.addWidget(self.rb_token_edit, 0, 1)
        rb_form.addWidget(QLabel(t("settings.rb_contact")), 1, 0)
        self.rb_contact_edit = QLineEdit(get_cfg(CFG_RB_CONTACT))
        self.rb_contact_edit.setPlaceholderText(t("settings.rb_contact_ph"))
        self.rb_contact_edit.editingFinished.connect(
            lambda: set_cfg(CFG_RB_CONTACT, self.rb_contact_edit.text()))
        rb_form.addWidget(self.rb_contact_edit, 1, 1)
        rb_form.setColumnStretch(1, 1)
        cl.addLayout(rb_form)
        rbhint2 = QLabel(t("settings.rb_hint2"))
        rbhint2.setObjectName("faint")
        rbhint2.setWordWrap(True)
        cl.addWidget(rbhint2)

        lay.addStretch(1)
        wrap.addWidget(area, 1)
        self._set_body(w)

    def _set_theme(self, mode):
        if (mode != "auto" and mode not in T.THEMES) or mode == T.pref:
            return
        T.set_pref(mode, self._system_color_scheme())
        T.save()
        self._rebuild()

    # ================= obrazovka: O programu =================
    def _show_about(self):
        self.title.setText(t("nav.settings"))
        from chirp.okui import changelog
        w = QWidget()
        outer = QVBoxLayout(w)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(self._settings_tabs(NAV_ABOUT))

        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.NoFrame)
        page = self._page_column(area)
        top = QHBoxLayout()
        top.setSpacing(18)
        self._section(page).addLayout(top)

        logo_path = os.path.join(os.path.dirname(__file__), "assets",
                                 "icon_256.png")
        if os.path.exists(logo_path):
            logo = QLabel()
            logo.setPixmap(QPixmap(logo_path).scaled(
                84, 84, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            top.addWidget(logo, 0, Qt.AlignTop)
        lay = QVBoxLayout()
        lay.setSpacing(4)
        top.addLayout(lay, 1)

        head = QLabel(f"{APP_NAME} {APP_VERSION}")
        head.setObjectName("bighead")
        lay.addWidget(head)
        tag = QLabel(t("about.tagline"))
        lay.addWidget(tag)

        author = QLabel(
            f'{t("about.author")}: OK1SIM &nbsp;·&nbsp; '
            f'<a href="https://ok1sim.cz" style="color:{T.ACCENT}; '
            f'text-decoration:none;">ok1sim.cz</a><br>'
            f'{t("about.coauthor")}: Claude (AI, '
            f'<a href="https://www.anthropic.com" style="color:{T.ACCENT}; '
            f'text-decoration:none;">Anthropic</a>)')
        author.setObjectName("dim")
        author.setTextFormat(Qt.RichText)
        author.setOpenExternalLinks(True)
        lay.addWidget(author)

        ver, bullets = changelog.current_entry()
        lay = self._section(page, t("about.whatsnew", v=ver))
        for b in bullets:
            bl = QLabel("•  " + b)
            bl.setObjectName("dim")
            bl.setWordWrap(True)
            lay.addWidget(bl)
        lay = self._section(page)

        for key in ("about.fork", "about.license"):
            lbl = QLabel(t(key))
            lbl.setObjectName("faint")
            lbl.setWordWrap(True)
            lay.addWidget(lbl)

        # --- Log / diagnostika (skrytý; jen zkopírovat / uložit) ------------
        lay = self._section(page, t("about.log"))
        loghint = QLabel(t("about.log_hint"))
        loghint.setObjectName("dim")
        loghint.setWordWrap(True)
        lay.addWidget(loghint)

        logbtns = QHBoxLayout()
        logbtns.setSpacing(10)
        logbtns.addWidget(self._btn(t("about.log_copy"), self._copy_log))
        logbtns.addWidget(self._btn(t("about.log_save"), self._save_log))
        self.log_show_btn = self._btn(t("about.log_show"),
                                      self._toggle_log_view)
        logbtns.addWidget(self.log_show_btn)
        logbtns.addStretch(1)
        lay.addLayout(logbtns)
        dbg_cb = Switch(t("about.log_debug"))
        dbg_cb.setChecked(get_flag(CFG_DEBUG_LOG, False))
        dbg_cb.toggled.connect(self._toggle_debug_log)
        lay.addWidget(dbg_cb)
        from chirp.okui import applog
        filelog_cb = Switch(t("about.log_file"))
        filelog_cb.setToolTip(t("about.log_file_hint", path=applog.log_path()))
        filelog_cb.setChecked(get_flag(CFG_FILE_LOG, False))
        filelog_cb.toggled.connect(self._toggle_file_log)
        lay.addWidget(filelog_cb)

        # textové pole je skryté, zobrazí se až po „Zobrazit"
        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setFont(QFont("monospace", 9))
        self.log_view.setMinimumHeight(220)
        self.log_view.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.log_view.setVisible(False)
        lay.addWidget(self.log_view)

        page.addStretch(1)
        outer.addWidget(area, 1)

        # oddělení spodní lišty od rolovaného obsahu (jinak tlačítka logu
        # a „Zkontrolovat aktualizace" leží těsně na sobě)
        outer.addSpacing(10)
        sep = QFrame()
        sep.setObjectName("hsep")
        sep.setFixedHeight(1)
        outer.addWidget(sep)
        outer.addSpacing(10)

        # malé tlačítko aktualizace dole + volba beta verzí
        bottom = QHBoxLayout()
        info = getattr(self, "_update", None)
        if info:
            newl = QLabel(t("upd.about_new", v=info.version)
                          + ("  (beta)" if info.is_beta else ""))
            newl.setStyleSheet(f"color:{T.ACCENT}; font-weight:600;")
            bottom.addWidget(newl)
            bottom.addWidget(self._primary_btn(
                t("upd.open"), lambda: self._update_dialog(self._update)))
            bottom.addSpacing(16)
        upd = self._btn(t("about.check_update"),
                        lambda: self._start_update_check(manual=True))
        bottom.addWidget(upd)
        bottom.addSpacing(16)
        beta_cb = QCheckBox(t("about.beta_opt"))
        beta_cb.setChecked(updater.beta_enabled())
        beta_cb.toggled.connect(self._set_beta_opt)
        bottom.addWidget(beta_cb)
        bottom.addStretch(1)
        outer.addLayout(bottom)
        self._set_body(w)

    def _set_beta_opt(self, on):
        updater.set_beta_enabled(bool(on))
        # hned zkontroluj, zda beta verze není k dispozici
        self._start_update_check(manual=True)

    # ---- log / diagnostika ----
    def _refresh_log(self):
        from chirp.okui import applog
        if getattr(self, "log_view", None) is None:
            return
        self.log_view.setPlainText(applog.full_report())
        # posuň na konec (nejnovější záznamy)
        sb = self.log_view.verticalScrollBar()
        sb.setValue(sb.maximum())

    def _copy_log(self):
        from chirp.okui import applog
        QApplication.clipboard().setText(applog.full_report())
        self.notify(t("about.log_copied", n=applog.line_count()))

    def _save_log(self):
        from chirp.okui import applog
        import datetime
        default = os.path.join(
            os.path.expanduser("~"),
            "kreeket-log-" + datetime.datetime.now().strftime("%Y%m%d-%H%M")
            + ".txt")
        path, _ = QFileDialog.getSaveFileName(
            self, t("about.log_save"), default, "Text (*.txt);;Vše (*)")
        if not path:
            return
        if not os.path.splitext(path)[1]:
            path += ".txt"
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write(applog.full_report())
        except Exception as exc:
            self.notify(t("about.log_save_err", err=exc))
            return
        self.notify(t("about.log_saved", file=os.path.basename(path)))

    def _toggle_log_view(self):
        v = getattr(self, "log_view", None)
        if v is None:
            return
        show = not v.isVisible()
        if show:
            self._refresh_log()
        v.setVisible(show)
        if hasattr(self, "log_show_btn"):
            self.log_show_btn.setText(
                t("about.log_hide") if show else t("about.log_show"))

    def _clear_log(self):
        from chirp.okui import applog
        applog.clear()
        self._refresh_log()

    def _toggle_debug_log(self, on):
        from chirp.okui import applog
        set_flag(CFG_DEBUG_LOG, bool(on))
        applog.set_debug(bool(on))
        if getattr(self, "log_view", None) is not None and self.log_view.isVisible():
            self._refresh_log()

    def _toggle_file_log(self, on):
        from chirp.okui import applog
        set_flag(CFG_FILE_LOG, bool(on))
        applog.set_file_logging(bool(on))

    # ================= zápis do radia =================
    def _apply_specs(self, specs, what):
        if not self._radio_loaded() or not self.loaded_path:
            self.notify(t("act.need_image"))
            return
        try:
            written, warns = backend.apply_channels_to_radio(self.radio, specs)
            self._autosave()
            self.channels, self.features = backend.read_channels(self.radio)
        except Exception as exc:
            traceback.print_exc()
            self.notify(t("act.write_error", err=exc))
            return
        msg = t("act.written", n=written, what=what,
                bak=os.path.basename(self.loaded_path) + ".bak")
        if warns:
            msg += t("act.skipped", n=len(warns))
        self.notify(msg)
        self._select_nav(NAV_KANALY)

    # ================= soubory =================
    def _pick_file(self):
        path, _ = QFileDialog.getOpenFileName(
            self, t("app.open_image"), os.path.expanduser("~"),
            "CHIRP (*.img *.csv);;Vše (*)")
        if path:
            self.load_image(path)

    def _save_image(self):
        if self.radio is None:
            self.notify(t("save.nothing"))
            return
        if not self._flush_radio_settings():
            return
        # výchozí přípona podle typu radia (CSV vs binární obraz)
        is_csv = self.loaded_path and self.loaded_path.lower().endswith(".csv")
        is_csv = is_csv or self._is_new
        default_ext = ".csv" if is_csv else ".img"
        start = self.loaded_path or os.path.join(
            os.path.expanduser("~"), "radio" + default_ext)
        if is_csv:
            flt = "CSV (*.csv);;CHIRP obraz (*.img);;Vše (*)"
        else:
            flt = "CHIRP obraz (*.img);;CSV (*.csv);;Vše (*)"
        path, _ = QFileDialog.getSaveFileName(
            self, t("app.save_image"), start, flt)
        if not path:
            return False
        # doplň příponu, pokud chybí
        root, ext = os.path.splitext(path)
        if not ext:
            path += default_ext
        try:
            backend.save_radio(self.radio, path)
            self.loaded_path = path
            self._is_new = False
            self._dirty = False          # uloženo → žádné neuložené změny
        except Exception as exc:
            traceback.print_exc()
            self.notify(t("save.error", err=exc))
            return False
        self._set_status(t("save.ok", file=os.path.basename(path)))
        return True

    def load_image(self, path):
        if not path or not os.path.exists(path):
            self.notify(t("act.file_not_found", file=path))
            return
        try:
            self.radio = backend.open_image(path)
            self.channels, self.features = backend.read_channels(self.radio)
            self.loaded_path = path
            self._is_new = False
            self._hist_start("file")
            self._dirty = False          # čerstvě načteno = beze změn
        except Exception as exc:
            traceback.print_exc()
            self.notify(t("act.load_error", err=exc))
            return
        used = self._used_count()
        self._set_status(t("act.loaded",
                          radio=f"{self.radio.VENDOR} {self.radio.MODEL}",
                          n=used, file=os.path.basename(path)))
        self._select_nav(NAV_KANALY)

    # ================= aktualizace =================
    def _start_update_check(self, manual=False):
        """Najde novější podepsané vydání na GitHubu (na pozadí). Při ručním
        spuštění rovnou otevře dialog aktualizace, nebo oznámí výsledek."""
        if not manual and os.environ.get("KREEKET_NO_UPDATE_CHECK"):
            return              # testy: žádná automatická kontrola přes síť
        if manual:
            self._set_status(t("upd.checking"))

        def job(sig):
            return updater.check(APP_VERSION)

        worker = _Worker(job)

        def done(res):
            self._update = res.info
            self._update_rejected = res.rejected
            self._mark_update_nav()
            if self._nav == NAV_ABOUT and not manual:
                self._show_about()
            if res.info:
                key = ("upd.available_beta" if res.info.is_beta
                       else "upd.available")
                self.notify(t(key, v=res.info.version))
                if manual:
                    if self._nav == NAV_ABOUT:
                        self._show_about()
                    self._update_dialog(res.info)
            elif manual:
                if res.rejected:
                    self.notify(t("upd.rejected", v=res.rejected[0][0]))
                else:
                    self.notify(t("upd.latest"))
                if self._nav == NAV_ABOUT:
                    self._show_about()

        def err(msg):
            if manual:
                self.notify(t("upd.check_err", err=msg))

        worker.signals.done.connect(done)
        worker.signals.error.connect(err)
        self._start(worker)

    def _mark_update_nav(self):
        """Tečka u „O programu", když čeká nová verze."""
        items = getattr(self, "_nav_items", None)
        if not items or self._nav_collapsed:
            return
        try:
            items[NAV_ABOUT].setText(self._nav_text(NAV_ABOUT))
        except RuntimeError:
            pass

    def _show_update_result_from_args(self):
        """Hláška po restartu z aktualizace (předává ji ``run()`` v env)."""
        old = os.environ.pop("KREEKET_UPDATED_FROM", "")
        if old:
            self.notify(t("upd.done_from", old=old, new=APP_VERSION))
        if os.environ.pop("KREEKET_UPDATE_FAILED", ""):
            QMessageBox.warning(self, t("upd.title"),
                                t("upd.failed_restart"))

    def _update_error_text(self, exc) -> str:
        code = getattr(exc, "code", "")
        if code in ("network", "rate_limit", "bad_hash", "bad_archive",
                    "bad_signature", "cancelled"):
            return t("upd.err." + code, err=getattr(exc, "detail", "")
                     or str(exc))
        return t("upd.failed", err=str(exc))

    def _update_dialog(self, info):
        """Dialog aktualizace: co je nového, stažení s ověřením, restart."""
        root = updater.install_root()
        blocker = updater.self_update_blocker(root)
        dlg = FramedDialog(self, t("upd.title"))
        dlg.resize(640, 560)
        lay = QVBoxLayout(dlg.body)
        lay.setContentsMargins(20, 12, 20, 18)
        lay.setSpacing(10)

        head = QLabel(t("upd.versions", cur=APP_VERSION, new=info.version))
        head.setStyleSheet("font-size:15px; font-weight:700;")
        lay.addWidget(head)
        if info.is_beta:
            beta = QLabel(t("upd.is_beta"))
            beta.setObjectName("warn")
            lay.addWidget(beta)

        nh = QLabel(t("upd.notes"))
        nh.setObjectName("sechead")
        lay.addWidget(nh)
        notes = QTextBrowser()
        notes.setOpenExternalLinks(True)
        if info.notes.strip():
            notes.setMarkdown(info.notes)
        else:
            notes.setPlainText(t("upd.no_notes"))
        lay.addWidget(notes, 1)

        secure = QLabel("🔒  " + t("upd.secure"))
        secure.setObjectName("dim")
        secure.setWordWrap(True)
        lay.addWidget(secure)

        status = QLabel(t("upd.blk." + blocker) if blocker else "")
        status.setWordWrap(True)
        if blocker:
            status.setObjectName("warn")
        lay.addWidget(status)
        bar = QProgressBar()
        bar.setRange(0, 1000)
        bar.setValue(0)
        bar.setTextVisible(False)
        bar.setFixedHeight(8)
        bar.setVisible(False)
        lay.addWidget(bar)

        btns = QHBoxLayout()
        page_btn = self._btn(t("upd.page"), lambda: QDesktopServices.openUrl(
            QUrl(info.page_url)))
        btns.addWidget(page_btn)
        btns.addStretch(1)
        later_btn = self._btn(t("upd.later"), dlg.reject)
        btns.addWidget(later_btn)
        install_btn = self._primary_btn(t("upd.install"), lambda: None)
        install_btn.setEnabled(blocker is None)
        btns.addWidget(install_btn)
        lay.addLayout(btns)

        state = {"cancel": False, "busy": False}

        def on_reject():
            state["cancel"] = True
        dlg.rejected.connect(on_reject)

        def start():
            if state["busy"] or not self._confirm_unsaved_for_update():
                return
            state["busy"] = True
            install_btn.setEnabled(False)
            bar.setVisible(True)
            status.setObjectName("")
            status.setStyleSheet("")
            status.setText(t("upd.progress", done="0.0",
                             total=f"{info.size / 1e6:.1f}"))
            staging_parent = os.path.dirname(root)

            def job(sig):
                import tempfile
                tmp = tempfile.mkdtemp(prefix="kreeket-dl-")
                try:
                    last = [0.0]

                    def prog(got, total):
                        now = time.monotonic()
                        if now - last[0] > 0.1 or got >= total:
                            last[0] = now
                            sig.progress.emit(f"{got}/{total}")
                    path = updater.download(
                        info, tmp, progress=prog,
                        cancel=lambda: state["cancel"])
                    sig.progress.emit("verify")
                    return updater.prepare(path, root, info.version)
                finally:
                    import shutil
                    shutil.rmtree(tmp, ignore_errors=True)

            worker = _Worker(job)

            def on_progress(msg):
                try:
                    if msg == "verify":
                        bar.setRange(0, 0)
                        status.setText(t("upd.verifying"))
                        return
                    got, total = (int(x) for x in msg.split("/"))
                    bar.setValue(int(1000 * got / max(1, total)))
                    status.setText(t("upd.progress", done=f"{got / 1e6:.1f}",
                                     total=f"{total / 1e6:.1f}"))
                except RuntimeError:
                    pass

            def on_done(new_top):
                try:
                    status.setText(t("upd.restarting"))
                    updater.apply(new_top, root,
                                  ["--updated-from", APP_VERSION])
                except Exception as exc:          # noqa: BLE001
                    LOG.exception("Aktualizace: výměna selhala")
                    state["busy"] = False
                    bar.setVisible(False)
                    status.setText(self._update_error_text(exc))
                    install_btn.setEnabled(True)
                    return
                LOG.info("Aktualizace na %s připravena – restart",
                         info.version)
                self._dirty = False          # uloženo/zahozeno výše
                dlg.accept()
                QTimer.singleShot(150, QApplication.instance().quit)

            def on_error(msg):
                state["busy"] = False
                try:
                    bar.setRange(0, 1000)
                    bar.setVisible(False)
                    status.setText(self._update_error_text(
                        worker.last_exc or Exception(msg)))
                    install_btn.setEnabled(True)
                except RuntimeError:
                    pass
                updater.cleanup_leftovers(root) if staging_parent else None

            worker.signals.progress.connect(on_progress)
            worker.signals.done.connect(on_done)
            worker.signals.error.connect(on_error)
            self._start(worker)

        install_btn.clicked.disconnect()
        install_btn.clicked.connect(start)
        self._upd_dialog = dlg                       # pro testy
        if not getattr(self, "_upd_no_exec", False):
            dlg.exec()
        return dlg

    def _confirm_unsaved_for_update(self) -> bool:
        """Před restartem: neuložené změny v pamětech uložit / zahodit."""
        if not getattr(self, "_dirty", False):
            return True
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Warning)
        box.setWindowTitle(t("upd.title"))
        box.setText(t("upd.unsaved"))
        save = box.addButton(t("close.save"), QMessageBox.AcceptRole)
        box.addButton(t("close.discard"), QMessageBox.DestructiveRole)
        cancel = box.addButton(t("temp.cancel"), QMessageBox.RejectRole)
        self._style_cancel(cancel)
        box.setDefaultButton(save)
        box.setEscapeButton(cancel)
        box.exec()
        clicked = box.clickedButton()
        if clicked is cancel:
            return False
        if clicked is save:
            return bool(self._save_image())
        return True


class _SimpleModel(QAbstractTableModel):
    """Jen pro čtení – pro tabulky předvoleb."""

    def __init__(self, headers):
        super().__init__()
        self.headers = headers
        self.rows: list[list[str]] = []

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.headers)

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if orientation == Qt.Horizontal and role == Qt.DisplayRole:
            return self.headers[section]
        return None

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid():
            return None
        if role == Qt.DisplayRole:
            return self.rows[index.row()][index.column()]
        if role == Qt.TextAlignmentRole and index.column() == 1:
            return _QT_ALIGN["right"]
        return None


def main(argv=None):
    argv = list(sys.argv if argv is None else argv)
    from chirp.okui import applog
    applog.install()                    # záchyt logu pro sekci O programu
    applog.set_debug(get_flag(CFG_DEBUG_LOG, False))   # podrobný log dle volby
    applog.set_file_logging(get_flag(CFG_FILE_LOG, False))  # zápis do souboru dle volby
    app = QApplication.instance() or QApplication(argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(APP_NAME)
    # sváže okno se systémovým záznamem kreeket.desktop (ikona, název v liště)
    app.setDesktopFileName("kreeket")
    # zavření okna nečeká na průchod ovladači v pomocném procesu
    app.aboutToQuit.connect(backend.stop_blankable_scan)
    try:
        from chirp.okui import ble as _ble
        app.aboutToQuit.connect(_ble.release_all)   # uvolni rádio
    except Exception:
        pass
    win = KreeketWindow()
    win.show()
    QTimer.singleShot(400, win._show_update_result_from_args)
    # volitelně otevřít soubor zadaný na příkazové řádce (asociace souborů)
    for arg in argv[1:]:
        if arg and not arg.startswith("-") and os.path.exists(arg):
            win.load_image(arg)
            break
    return app.exec()
