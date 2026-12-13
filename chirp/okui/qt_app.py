# ChirpOK - moderní GUI (Qt / PySide6) nad jádrem CHIRP, technický vzhled
# Copyright (C) 2026 OK1SIM
# Licence: GPLv3 (viz COPYING). Fork projektu CHIRP (KK7DS a přispěvatelé).

"""Nativní (Qt) uživatelské rozhraní ChirpOK.

Nahrazuje původní Flet UI – důvodem je rychlost: tabulka kanálů je nativní
``QTableView`` nad modelem, takže tisíce řádků se vykreslují a scrollují
okamžitě, výběr bloků i editace jsou zabudované v Qt.
"""

from __future__ import annotations

import os
import re
import sys
import traceback
from dataclasses import replace

from PySide6.QtCore import (Qt, QAbstractTableModel, QModelIndex, QObject,
                            QRunnable, QThreadPool, Signal, QItemSelectionModel,
                            QSize, QPointF)
from PySide6.QtGui import (QAction, QBrush, QColor, QFont, QIcon, QPixmap,
                           QPainter, QPen, QPolygonF)
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout,
                               QHBoxLayout, QLabel, QPushButton, QToolButton,
                               QMenu, QListWidget, QListWidgetItem, QTableView,
                               QHeaderView, QAbstractItemView, QCheckBox,
                               QLineEdit, QComboBox, QStyledItemDelegate,
                               QFileDialog, QStatusBar, QFrame, QSizePolicy,
                               QGridLayout, QScrollArea, QSpinBox, QMessageBox,
                               QDialog, QFormLayout, QDialogButtonBox,
                               QCompleter)

from chirp.okui import (APP_NAME, APP_VERSION, backend, presets, repeaters,
                        updater, i18n)
from chirp.okui import theme as T
from chirp.okui.i18n import t

NAV_KANALY, NAV_TEMP, NAV_RADIA, NAV_SETTINGS, NAV_ABOUT = range(5)

_PRESET_GROUP_KEY = {
    "Sdílené VKV/UKV": "presets.group.vhf",
    "PMR446 (jen poslech)": "presets.group.pmr",
}

# Sloupce tabulky kanálů: (i18n klíč, zarovnání, monospace, pevná šířka/None)
(COL_NUM, COL_NAME, COL_RX, COL_DUP, COL_OFF, COL_MODE, COL_TONE, COL_CTC,
 COL_COMMENT) = range(9)
CH_COLS = [
    ("ch.col.num", "right", True, 74),
    ("ch.col.name", "left", False, None),   # None = roztáhnout
    ("ch.col.rx", "right", True, 104),
    ("ch.col.duptx", "center", False, 64),
    ("ch.col.offset", "right", True, 96),
    ("ch.col.mode", "center", False, 74),
    ("ch.col.tone", "center", False, 74),
    ("ch.col.ctcss", "right", True, 88),
    ("ch.col.note", "left", False, None),   # None = roztáhnout
]
EDITABLE_COLS = {COL_NAME, COL_RX, COL_DUP, COL_OFF, COL_MODE, COL_TONE,
                 COL_CTC, COL_COMMENT}
COMBO_COLS = {
    COL_DUP: ["", "+", "-", "off"],
    COL_TONE: ["", "Tone", "TSQL"],
}
ROW_H = 30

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


def _glyph_icon(ch, color=None, px=18):
    """Vyrenderuje znak do průhledné ikony; monochromatické glyfy obarví."""
    pm = QPixmap(px, px)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    if color:
        p.setPen(QColor(color))
    f = QFont()
    f.setPixelSize(int(px * 0.82))
    p.setFont(f)
    p.drawText(pm.rect(), Qt.AlignCenter, ch)
    p.end()
    return QIcon(pm)


def _menu_toggle_icon(collapsed, color, px=22):
    """Ikona tlačítka menu: čtyři vodorovné čárky a malá šipka v rohu."""
    pm = QPixmap(px, px)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing, True)
    col = QColor(color)
    pen = QPen(col, max(1.4, px * 0.085))
    pen.setCapStyle(Qt.RoundCap)
    p.setPen(pen)
    n = 4
    left, right = px * 0.16, px * 0.84
    for i in range(n):
        y = px * 0.20 + i * (px * 0.60 / (n - 1))
        p.drawLine(QPointF(left, y), QPointF(right, y))
    # malá vyplněná šipka v pravém dolním rohu (přes čárky)
    p.setPen(Qt.NoPen)
    p.setBrush(col)
    cx, cy, s = px * 0.80, px * 0.80, px * 0.30
    if collapsed:   # rozbalit → šipka doprava
        tri = QPolygonF([QPointF(cx - s * 0.4, cy - s * 0.55),
                         QPointF(cx + s * 0.55, cy),
                         QPointF(cx - s * 0.4, cy + s * 0.55)])
    else:           # sbalit → šipka doleva
        tri = QPolygonF([QPointF(cx + s * 0.4, cy - s * 0.55),
                         QPointF(cx - s * 0.55, cy),
                         QPointF(cx + s * 0.4, cy + s * 0.55)])
    p.drawPolygon(tri)
    p.end()
    return QIcon(pm)


def _doc_plus_icon(color, px=18):
    """Ikona 'nový seznam': list papíru s ohnutým rohem a plus."""
    pm = QPixmap(px, px)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing, True)
    pen = QPen(QColor(color), max(1.2, px * 0.08))
    pen.setJoinStyle(Qt.RoundJoin)
    pen.setCapStyle(Qt.RoundCap)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    x0, y0, w, h = px * 0.22, px * 0.13, px * 0.46, px * 0.62
    fold = px * 0.16
    poly = QPolygonF([QPointF(x0, y0), QPointF(x0 + w - fold, y0),
                      QPointF(x0 + w, y0 + fold), QPointF(x0 + w, y0 + h),
                      QPointF(x0, y0 + h)])
    p.drawPolygon(poly)
    p.drawLine(QPointF(x0 + w - fold, y0), QPointF(x0 + w - fold, y0 + fold))
    p.drawLine(QPointF(x0 + w - fold, y0 + fold), QPointF(x0 + w, y0 + fold))
    cx, cy, s = px * 0.75, px * 0.75, px * 0.15
    p.drawLine(QPointF(cx - s, cy), QPointF(cx + s, cy))
    p.drawLine(QPointF(cx, cy - s), QPointF(cx, cy + s))
    p.end()
    return QIcon(pm)


def _folder_icon(color, px=18):
    """Ikona 'otevřít': složka."""
    pm = QPixmap(px, px)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing, True)
    pen = QPen(QColor(color), max(1.2, px * 0.08))
    pen.setJoinStyle(Qt.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    x0, y0, w, h = px * 0.15, px * 0.30, px * 0.70, px * 0.46
    tab = px * 0.28
    poly = QPolygonF([QPointF(x0, y0), QPointF(x0 + tab * 0.45, y0 - px * 0.11),
                      QPointF(x0 + tab, y0), QPointF(x0 + w, y0),
                      QPointF(x0 + w, y0 + h), QPointF(x0, y0 + h)])
    p.drawPolygon(poly)
    p.end()
    return QIcon(pm)


def _save_icon(color, px=18):
    """Ikona 'uložit': šipka dolů do misky."""
    pm = QPixmap(px, px)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing, True)
    pen = QPen(QColor(color), max(1.2, px * 0.08))
    pen.setJoinStyle(Qt.RoundJoin)
    pen.setCapStyle(Qt.RoundCap)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    cx = px * 0.5
    # svislá šipka dolů
    p.drawLine(QPointF(cx, px * 0.18), QPointF(cx, px * 0.58))
    p.drawPolyline(QPolygonF([QPointF(px * 0.32, px * 0.42),
                              QPointF(cx, px * 0.62),
                              QPointF(px * 0.68, px * 0.42)]))
    # miska (tácek)
    p.drawPolyline(QPolygonF([QPointF(px * 0.20, px * 0.70),
                              QPointF(px * 0.20, px * 0.82),
                              QPointF(px * 0.80, px * 0.82),
                              QPointF(px * 0.80, px * 0.70)]))
    p.end()
    return QIcon(pm)


def _arrow_icon(color, px=18, up=False):
    """Šipka do/ze zařízení: dolů = z rádia, nahoru = do rádia."""
    pm = QPixmap(px, px)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing, True)
    pen = QPen(QColor(color), max(1.3, px * 0.09))
    pen.setJoinStyle(Qt.RoundJoin)
    pen.setCapStyle(Qt.RoundCap)
    p.setPen(pen)
    cx = px * 0.5
    if up:
        p.drawLine(QPointF(cx, px * 0.80), QPointF(cx, px * 0.28))
        p.drawPolyline(QPolygonF([QPointF(px * 0.30, px * 0.46),
                                  QPointF(cx, px * 0.24),
                                  QPointF(px * 0.70, px * 0.46)]))
    else:
        p.drawLine(QPointF(cx, px * 0.20), QPointF(cx, px * 0.72))
        p.drawPolyline(QPolygonF([QPointF(px * 0.30, px * 0.54),
                                  QPointF(cx, px * 0.76),
                                  QPointF(px * 0.70, px * 0.54)]))
    p.end()
    return QIcon(pm)


def _down_icon(color, px=18):
    return _arrow_icon(color, px, up=False)


def _up_icon(color, px=18):
    return _arrow_icon(color, px, up=True)


# ikony položek levého menu (pořadí: Paměti, Dočasný, Radia, Nastavení, O programu)
NAV_GLYPHS = ["▤", "▦", "◉", "⚙", "ⓘ"]


# ======================= stylesheet (QSS z palety) =======================

def qss() -> str:
    return f"""
    QWidget {{ background: {T.BG}; color: {T.TEXT};
               font-size: 13px; }}
    QLabel {{ background: transparent; }}
    QLabel#title {{ font-size: 15px; font-weight: 600; color: {T.TEXT}; }}
    QLabel#dim {{ color: {T.DIM}; }}
    QLabel#faint {{ color: {T.FAINT}; font-size: 11px; }}
    QLabel#mark {{ font-weight: 700; color: {T.TEXT}; }}
    QLabel#ver {{ color: {T.FAINT}; font-size: 10px; }}
    QLabel#warn {{ color: {T.WARNING}; }}

    QFrame#sidebar {{ background: {T.PANEL};
                      border-right: 1px solid {T.LINE}; }}
    QFrame#topbar {{ background: {T.HEADER};
                     border-bottom: 1px solid {T.LINE}; }}
    QFrame#titlebar {{ border-bottom: 1px solid {T.LINE}; }}

    QListWidget#nav {{ background: {T.PANEL}; border: none; outline: 0; }}
    QListWidget#nav::item {{ padding: 10px 12px; color: {T.DIM};
                             border-left: 3px solid transparent; }}
    QListWidget#nav::item:hover {{ background: {T.HOVER}; color: {T.TEXT}; }}
    QListWidget#nav::item:selected {{ background: {T.ACCENT_BG};
                                      color: {T.TEXT};
                                      border-left: 3px solid {T.ACCENT}; }}

    QTableView {{ background: {T.PANEL}; color: {T.TEXT};
                  gridline-color: {T.LINE_SOFT};
                  border: 1px solid {T.LINE}; border-radius: {T.RADIUS}px;
                  alternate-background-color: {T.LINE_SOFT};
                  selection-background-color: {T.ACCENT_BG};
                  selection-color: {T.TEXT};
                  outline: 0; }}
    QTableView::item {{ padding: 0px 6px; }}
    QHeaderView::section {{ background: {T.HEADER}; color: {T.DIM};
                            border: none; border-bottom: 1px solid {T.LINE};
                            padding: 4px 6px; font-size: 11px;
                            font-weight: 600; }}
    QTableCornerButton::section {{ background: {T.HEADER};
                                   border: none; }}

    QListWidget#list {{ background: {T.PANEL}; border: 1px solid {T.LINE};
                        border-radius: {T.RADIUS}px; outline: 0; }}
    QListWidget#list::item {{ padding: 7px 12px; color: {T.TEXT}; }}
    QListWidget#list::item:alternate {{ background: {T.LINE_SOFT}; }}
    QListWidget#list::item:hover {{ background: {T.HOVER}; }}

    QPushButton {{ background: {T.ELEV}; color: {T.TEXT};
                   border: 1px solid {T.LINE}; border-radius: {T.RADIUS}px;
                   padding: 6px 12px; }}
    QPushButton:hover {{ border-color: {T.ACCENT}; color: {T.TEXT}; }}
    QPushButton#primary {{ background: {T.ACCENT_BG}; color: {T.ACCENT};
                           border: 1px solid {T.ACCENT}; }}

    QLineEdit, QComboBox {{ background: {T.PANEL}; color: {T.TEXT};
                            border: 1px solid {T.LINE};
                            border-radius: {T.RADIUS}px; padding: 4px 6px;
                            selection-background-color: {T.ACCENT_BG};
                            selection-color: {T.TEXT}; }}
    QLineEdit:focus, QComboBox:focus {{ border-color: {T.ACCENT}; }}
    QComboBox QAbstractItemView {{ background: {T.PANEL}; color: {T.TEXT};
                                   border: 1px solid {T.LINE};
                                   selection-background-color: {T.ACCENT_BG};
                                   selection-color: {T.TEXT};
                                   outline: 0; padding: 2px; }}
    QComboBox::drop-down {{ subcontrol-origin: padding;
                            subcontrol-position: center right;
                            width: 20px; border: 0;
                            border-left: 1px solid {T.LINE}; }}
    QComboBox::down-arrow {{ width: 0; height: 0;
                             border-left: 4px solid transparent;
                             border-right: 4px solid transparent;
                             border-top: 5px solid {T.DIM};
                             margin-right: 6px; }}
    QComboBox::down-arrow:on {{ border-top: 0;
                               border-bottom: 5px solid {T.ACCENT}; }}

    QFrame#card {{ background: {T.PANEL}; border: 1px solid {T.LINE};
                   border-radius: {T.RADIUS}px; padding: 4px 8px; }}
    QFrame#hline {{ border: 0; border-top: 1px solid {T.LINE};
                    max-height: 1px; }}

    QPushButton#cancelbtn {{ background: {T.HOVER}; color: {T.TEXT};
                             border: 1px solid {T.LINE};
                             border-radius: {T.RADIUS}px; padding: 6px 14px; }}
    QPushButton#cancelbtn:hover {{ background: {T.LINE};
                                   border-color: {T.DIM}; }}
    QPushButton#cancelbtn:pressed {{ background: {T.ELEV}; }}

    QCheckBox {{ color: {T.DIM}; spacing: 6px; }}
    QCheckBox::indicator {{ width: 15px; height: 15px;
                            border: 1px solid {T.LINE};
                            border-radius: {T.RADIUS}px;
                            background: {T.PANEL}; }}
    QCheckBox::indicator:checked {{ background: {T.ACCENT};
                                    border-color: {T.ACCENT}; }}

    QToolButton {{ color: {T.DIM}; padding: 6px 8px;
                   border-radius: {T.RADIUS}px; border: none;
                   background: transparent; }}
    QToolButton:hover {{ background: {T.HOVER}; color: {T.TEXT}; }}
    QToolButton::menu-indicator {{ image: none; }}
    QToolButton#topaction {{ color: {T.TEXT}; border: 1px solid {T.LINE};
        border-radius: {T.RADIUS}px; padding: 5px 10px; margin: 0 2px; }}
    QToolButton#topaction:hover {{ background: {T.HOVER};
        border-color: {T.ACCENT}; }}
    QToolButton#navtoggle {{ font-size: 16px; padding: 4px 8px; }}
    QToolButton#winctrl, QToolButton#winclose {{ color: {T.DIM};
        padding: 6px 11px; font-size: 13px; }}
    QToolButton#winctrl:hover {{ background: {T.HOVER}; color: {T.TEXT}; }}
    QToolButton#winclose:hover {{ background: {T.ERROR}; color: #ffffff; }}

    QMenu {{ background: {T.PANEL}; color: {T.TEXT};
             border: 1px solid {T.LINE}; border-radius: {T.RADIUS}px; }}
    QMenu::item {{ padding: 6px 18px; }}
    QMenu::item:selected {{ background: {T.ACCENT_BG}; }}

    QStatusBar {{ background: {T.HEADER}; color: {T.DIM};
                  border-top: 1px solid {T.LINE}; }}
    QStatusBar QLabel {{ color: {T.DIM}; font-size: 12px; }}
    QStatusBar::item {{ border: none; }}

    QScrollBar:vertical {{ background: {T.PANEL}; width: 12px; margin: 0; }}
    QScrollBar::handle:vertical {{ background: {T.LINE};
                                   border-radius: 4px; min-height: 24px; }}
    QScrollBar::handle:vertical:hover {{ background: {T.ACCENT}; }}
    QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
    """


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
        self.filter_text = ""          # fulltextový filtr (název/frekvence/pozn.)
        self._sort_col = COL_NUM
        self._sort_desc = False
        self.visible = self._rebuild_visible()

    # --- data ---
    def _filtered(self):
        rows = self.all if self.show_empty else [c for c in self.all
                                                 if not c.empty]
        q = self.filter_text
        if q:
            terms = q.split()
            rows = [c for c in rows
                    if all(term in f"{c.name} {c.freq_mhz} {c.comment}".lower()
                           for term in terms)]
        return rows

    def _sort_key(self, c):
        col = self._sort_col
        if col == COL_RX:
            return c.freq or 0
        if col == COL_OFF:
            return c.offset or 0
        if col == COL_CTC:
            return c.rtone if c.tmode in ("Tone", "TSQL") else -1.0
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
        self.filter_text = (text or "").strip().lower()
        self.visible = self._rebuild_visible()
        self.endResetModel()

    def set_data(self, channels):
        self.beginResetModel()
        self.all = list(channels)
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
        return 0 if parent.isValid() else len(CH_COLS)

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if orientation == Qt.Horizontal and role == Qt.DisplayRole:
            return t(CH_COLS[section][0])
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
            return "—" if c.duplex == "off" else (c.duplex or "")
        if col == COL_OFF:
            return c.offset_mhz
        if col == COL_MODE:
            return c.mode or ""
        if col == COL_TONE:
            return c.tmode or ""
        if col == COL_CTC:
            return f"{c.rtone:g}" if c.tmode in ("Tone", "TSQL") else ""
        if col == COL_COMMENT:
            return c.comment or ""
        return ""

    def _edit_value(self, c, col):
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
            return f"{c.rtone:g}" if c.tmode in ("Tone", "TSQL") else ""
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
        if role == Qt.TextAlignmentRole:
            return _QT_ALIGN[CH_COLS[col][1]]
        if role == Qt.FontRole and CH_COLS[col][2]:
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
        if index.column() == COL_NUM:
            return base | Qt.ItemIsUserCheckable
        if index.column() in EDITABLE_COLS:
            return base | Qt.ItemIsEditable
        return base

    def _emit_check_refresh(self):
        if self.visible:
            self.dataChanged.emit(
                self.index(0, 0),
                self.index(len(self.visible) - 1, len(CH_COLS) - 1),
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

    def set_hover(self, row):
        if row == self._hover:
            return
        old = self._hover
        self._hover = row
        for r in (old, row):
            if 0 <= r < len(self.visible):
                self.dataChanged.emit(self.index(r, 0),
                                      self.index(r, len(CH_COLS) - 1),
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
                self.index(index.row(), len(CH_COLS) - 1),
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
                if text and new.rtone <= 0:
                    new.rtone = new.ctone = 88.5
            elif col == COL_CTC:
                tone = float((text or "88.5").replace(",", "."))
                new.rtone = new.ctone = tone
            elif col == COL_COMMENT:
                new.comment = text
        except ValueError:
            app.notify(t("ed.bad_freq"))
            return False

        return self._commit_channel(index.row(), c, new)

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
                self.index(row, 0), self.index(row, len(CH_COLS) - 1))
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
            backend.save_radio(app.radio, app.loaded_path)
        except Exception as exc:
            app.notify(t("act.write_error", err=exc))
            return False

        fresh = backend.read_one(app.radio, num)
        for i, x in enumerate(self.all):
            if x is c:
                self.all[i] = fresh
                break
        # aktualizuj i viditelný seznam (může být filtrovaný/seřazený)
        self.visible[row] = fresh
        self.dataChanged.emit(self.index(row, 0),
                              self.index(row, len(CH_COLS) - 1))
        app.notify(t("ed.saved", n=num))
        app._update_nav_counts()
        return True


# ======================= pohled + delegát =======================

class ChannelView(QTableView):
    def __init__(self):
        super().__init__()
        self.setMouseTracking(True)
        self._anchor = -1
        self._presel = None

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
            # vrať výběr do stavu před kliknutím a otevři editor buňky
            if self._presel is not None:
                m.set_checked(self._presel)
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
            item("↑ " + t("ed.move_up"), lambda: app._move_sel(-1))
            item("↓ " + t("ed.move_down"), lambda: app._move_sel(1))
            item(t("ed.insert"), app._insert_sel)
            item(t("ed.delete"), app._delete_sel)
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
        return None

    def createEditor(self, parent, option, index):
        opts = self._options(index.column())
        if opts is None:
            return super().createEditor(parent, option, index)
        cb = QComboBox(parent)
        cb.addItems([o or "—" for o in opts])
        cb._opts = opts
        return cb

    def setEditorData(self, editor, index):
        if isinstance(editor, QComboBox):
            val = index.data(Qt.EditRole) or ""
            try:
                editor.setCurrentIndex(editor._opts.index(val))
            except ValueError:
                editor.setCurrentIndex(0)
        else:
            super().setEditorData(editor, index)

    def setModelData(self, editor, model, index):
        if isinstance(editor, QComboBox):
            model.setData(index, editor._opts[editor.currentIndex()],
                          Qt.EditRole)
        else:
            super().setModelData(editor, model, index)


# ======================= editační dialog kanálu =======================

class ChannelEditDialog(QDialog):
    """Kompletní úprava jednoho kanálu ve formuláři (všechna pole)."""

    def __init__(self, parent, app, channel):
        super().__init__(parent)
        self.app = app
        self.setWindowTitle(t("edit.title", n=channel.number))
        self.setMinimumWidth(360)
        form = QFormLayout(self)

        modes = list(getattr(app.features, "valid_modes", None)
                     or ["FM", "NFM", "AM"])

        self.e_name = QLineEdit(channel.name or "")
        self.e_freq = QLineEdit(channel.freq_mhz)   # už hotový řetězec / ""
        self.e_dup = QComboBox()
        self.e_dup.addItems([o or "—" for o in COMBO_COLS[COL_DUP]])
        self._set_combo(self.e_dup, COMBO_COLS[COL_DUP], channel.duplex or "")
        self.e_off = QLineEdit(channel.offset_mhz)   # už hotový řetězec / ""
        self.e_mode = QComboBox()
        self.e_mode.addItems(modes)
        self._set_combo(self.e_mode, modes, channel.mode or "FM")
        self.e_tone = QComboBox()
        self.e_tone.addItems([o or "—" for o in COMBO_COLS[COL_TONE]])
        self._set_combo(self.e_tone, COMBO_COLS[COL_TONE], channel.tmode or "")
        self.e_ctc = QLineEdit(f"{channel.rtone:.1f}" if channel.rtone else "")
        self.e_comment = QLineEdit(channel.comment or "")

        form.addRow(t("ch.col.name"), self.e_name)
        form.addRow(t("edit.freq"), self.e_freq)
        form.addRow(t("ch.col.duptx"), self.e_dup)
        form.addRow(t("edit.offset"), self.e_off)
        form.addRow(t("ch.col.mode"), self.e_mode)
        form.addRow(t("ch.col.tone"), self.e_tone)
        form.addRow(t("ch.col.ctcss"), self.e_ctc)
        form.addRow(t("ch.col.note"), self.e_comment)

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
        form.addRow(bb)

    @staticmethod
    def _set_combo(cb, opts, value):
        try:
            cb.setCurrentIndex(opts.index(value))
        except ValueError:
            cb.setCurrentIndex(0)

    def result_channel(self, base):
        """Vrátí nový Channel dle formuláře (None při chybné frekvenci)."""
        new = replace(base)
        new.name = self.e_name.text().strip()
        freq_txt = self.e_freq.text().strip()
        try:
            new.freq = _parse_mhz(freq_txt) if freq_txt else None
            off_txt = self.e_off.text().strip()
            new.offset = _parse_mhz(off_txt) or 0 if off_txt else 0
            ctc_txt = self.e_ctc.text().strip()
            if ctc_txt:
                new.rtone = new.ctone = float(ctc_txt.replace(",", "."))
        except ValueError:
            return None
        new.duplex = COMBO_COLS[COL_DUP][self.e_dup.currentIndex()]
        new.mode = self.e_mode.currentText() or "FM"
        new.tmode = COMBO_COLS[COL_TONE][self.e_tone.currentIndex()]
        new.comment = self.e_comment.text().strip()
        return new


# ======================= pracovní vlákna =======================

class _Signals(QObject):
    done = Signal(object)
    error = Signal(str)
    progress = Signal(str)


class _Worker(QRunnable):
    def __init__(self, fn):
        super().__init__()
        self.fn = fn
        self.signals = _Signals()

    def run(self):
        try:
            result = self.fn(self.signals)
        except Exception as exc:  # noqa: BLE001
            traceback.print_exc()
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


# ======================= hlavní okno =======================

class ChirpOKWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.radio = None
        self.features = None
        self.channels: list[backend.Channel] = []
        self.loaded_path: str | None = None
        self.repeater_channels: list[backend.Channel] = []
        self.scratch: list[backend.Channel] = []   # dočasný seznam pamětí
        self.scratch_model: ChannelModel | None = None
        self._all_models: list[backend.RadioModel] | None = None
        self._radio_filter = ""
        self._radio_vendor: str | None = None
        self.conn_ident: str | None = None   # ident ovladače vybraného rádia
        self.conn_label: str = ""            # čitelný název vybraného rádia
        self.conn_baud: int | None = None
        self.conn_device: str | None = None  # naposledy zvolený/nalezený port
        self._show_empty = True
        self._is_new = False
        self._nav = NAV_KANALY
        self._update = None
        self.model: ChannelModel | None = None
        self.table: ChannelView | None = None
        self.pool = QThreadPool.globalInstance()
        self._workers: set = set()
        self._nav_collapsed = False

        i18n.load_saved_lang()
        T.load_saved()

        # bezrámové okno -> vlastní tmavá lišta (nativní titulek bývá světlý)
        self.setWindowFlag(Qt.FramelessWindowHint, True)
        icon_path = os.path.join(os.path.dirname(__file__), "assets",
                                 "icon.png")
        if os.path.exists(icon_path):
            self.setWindowIcon(QIcon(icon_path))
        self.setMinimumSize(900, 560)
        self.resize(1120, 680)

        self._build_ui()
        self._apply_theme()
        self._select_nav(NAV_KANALY)
        self._start_update_check()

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

        titlebar = QFrame()
        titlebar.setObjectName("titlebar")
        tlay = QHBoxLayout(titlebar)
        tlay.setContentsMargins(12, 10, 16, 8)
        self.nav_toggle_btn = QToolButton()
        self.nav_toggle_btn.setObjectName("navtoggle")
        self.nav_toggle_btn.setIconSize(QSize(22, 22))
        self.nav_toggle_btn.setIcon(
            _menu_toggle_icon(self._nav_collapsed, T.TEXT))
        self.nav_toggle_btn.setToolTip(t("app.toggle_menu"))
        self.nav_toggle_btn.clicked.connect(self._toggle_nav)
        tlay.addWidget(self.nav_toggle_btn)
        tlay.addSpacing(8)
        self.title = QLabel("")
        self.title.setObjectName("title")
        tlay.addWidget(self.title)
        tlay.addStretch(1)
        rlay.addWidget(titlebar)

        self.body = QWidget()
        self.body_lay = QVBoxLayout(self.body)
        self.body_lay.setContentsMargins(16, 12, 16, 12)
        self.body_lay.setSpacing(0)
        rlay.addWidget(self.body, 1)

        mid.addWidget(right, 1)
        root.addLayout(mid, 1)

        self.setCentralWidget(central)

        # status bar (s úchytem pro změnu velikosti okna)
        sb = QStatusBar()
        sb.setSizeGripEnabled(True)
        self.status = QLabel(t("status.ready"))
        self.status_right = QLabel("")
        sb.addWidget(self.status)
        sb.addPermanentWidget(self.status_right)
        self.setStatusBar(sb)

    def _topbar(self):
        bar = TitleBar(self)
        bar.setObjectName("topbar")
        bar.setFixedHeight(44)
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
        lay.addSpacing(12)
        lay.addStretch(1)

        lay.addWidget(self._toolbtn(t("app.new"), self._new_list,
                                    _doc_plus_icon(T.TEXT), name="topaction"))
        lay.addWidget(self._toolbtn(t("app.open_image"), self._pick_file,
                                    _folder_icon(T.TEXT), name="topaction"))
        lay.addWidget(self._toolbtn(t("app.save_image"), self._save_image,
                                    _save_icon(T.TEXT), name="topaction"))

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

    def _toolbtn(self, text, cb, icon=None, name=None):
        b = QToolButton()
        b.setText(text)
        if name:
            b.setObjectName(name)
        if icon is not None:
            b.setIcon(icon)
            b.setIconSize(QSize(18, 18))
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
        self.nav.setIconSize(QSize(18, 18))
        # pořadí musí odpovídat NAV_* konstantám
        self._nav_labels = [t("nav.channels"), t("nav.temp"), t("nav.radios"),
                            t("nav.settings"), t("nav.about")]
        self._nav_items = []
        for i, (label, glyph) in enumerate(zip(self._nav_labels, NAV_GLYPHS)):
            it = QListWidgetItem(_glyph_icon(glyph, T.DIM),
                                 self._nav_text(i), self.nav)
            it.setToolTip(label)
            self._nav_items.append(it)
        self.nav.setCurrentRow(self._nav)
        self.nav.currentRowChanged.connect(self._select_nav)
        lay.addWidget(self.nav)
        self._apply_nav_collapsed()
        return frame

    def _nav_text(self, i):
        """Popisek položky menu; u Pamětí a Dočasného seznamu s počtem
        obsazených řádků v závorce."""
        label = self._nav_labels[i]
        if i == NAV_KANALY:
            n = sum(1 for c in self.channels if not c.empty)
            return f"{label} ({n})"
        if i == NAV_TEMP:
            n = sum(1 for c in self.scratch if not c.empty)
            return f"{label} ({n})"
        return label

    def _update_nav_counts(self):
        """Obnoví počty v závorkách u Pamětí a Dočasného seznamu."""
        items = getattr(self, "_nav_items", None)
        if not items or self._nav_collapsed:
            return
        for i in (NAV_KANALY, NAV_TEMP):
            items[i].setText(self._nav_text(i))

    def _apply_nav_collapsed(self):
        collapsed = self._nav_collapsed
        self.sidebar_frame.setFixedWidth(52 if collapsed else 180)
        for i, it in enumerate(self._nav_items):
            it.setText("" if collapsed else self._nav_text(i))
        if getattr(self, "nav_toggle_btn", None) is not None:
            self.nav_toggle_btn.setIcon(_menu_toggle_icon(collapsed, T.TEXT))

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
            app.setStyleSheet(qss())

    def _toggle_theme(self):
        T.apply("light" if T.mode == "dark" else "dark")
        T.save()
        self._rebuild()

    def _set_language(self, code):
        i18n.set_lang(code)
        self._rebuild()

    def _rebuild(self):
        self._build_ui()
        self._apply_theme()
        self._select_nav(self._nav)

    # ---- pomocné ----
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

    def _start(self, worker):
        """Spustí worker a podrží referenci, dokud nedoběhne."""
        self._workers.add(worker)
        worker.signals.done.connect(lambda *_: self._workers.discard(worker))
        worker.signals.error.connect(lambda *_: self._workers.discard(worker))
        self.pool.start(worker)

    def _primary_btn(self, text, cb):
        b = QPushButton(text)
        b.setObjectName("primary")
        b.clicked.connect(lambda: cb())
        return b

    def _btn(self, text, cb):
        b = QPushButton(text)
        b.clicked.connect(lambda: cb())
        return b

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
    def _select_nav(self, index):
        if index < 0:
            return
        self._nav = index
        if self.nav.currentRow() != index:
            self.nav.setCurrentRow(index)
        if index == NAV_KANALY:
            self._show_channels()
        elif index == NAV_RADIA:
            self._show_radios()
        elif index == NAV_TEMP:
            self._show_scratch()
        elif index == NAV_SETTINGS:
            self._show_settings()
        else:
            self._show_about()
        self._update_status_right()
        self._update_nav_counts()

    # ================= obrazovka: Kanály =================
    def _show_channels(self):
        if not self._radio_loaded():
            self.title.setText(t("nav.channels"))
            w = QWidget()
            lay = QVBoxLayout(w)
            lay.setContentsMargins(0, 0, 0, 0)
            lbl = QLabel(t("ch.none_loaded"))
            lbl.setObjectName("dim")
            lay.addWidget(lbl)
            lay.addSpacing(12)
            row = QHBoxLayout()
            row.addWidget(self._primary_btn(t("app.open_image"),
                                            self._pick_file))
            row.addWidget(self._btn(t("app.new"), self._new_list))
            row.addStretch(1)
            lay.addLayout(row)
            lay.addStretch(1)
            self._set_body(w)
            self.model = None
            self.table = None
            return

        used = [c for c in self.channels if not c.empty]
        if self._is_new:
            self.title.setText(t("ch.new_title", n=len(self.channels)))
        else:
            self.title.setText(t(
                "ch.title", radio=f"{self.radio.VENDOR} {self.radio.MODEL}",
                n=len(used)))

        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)

        top = QHBoxLayout()
        self.ch_filter = QLineEdit()
        self.ch_filter.setPlaceholderText(t("ch.filter_hint"))
        self.ch_filter.setClearButtonEnabled(True)
        self.ch_filter.textChanged.connect(
            lambda s: self.model.set_filter(s) if self.model else None)
        self.ch_filter.setMaximumWidth(320)
        top.addWidget(self.ch_filter, 1)
        top.addStretch(1)
        hint = QLabel(t("ed.hint_qt"))
        hint.setObjectName("faint")
        top.addWidget(hint)
        lay.addLayout(top)

        # řádek komunikace s rádiem
        rr = QHBoxLayout()
        rr.setSpacing(6)
        rr.addWidget(self._toolbtn(t("rw.read"), self._radio_read_flow,
                                   _down_icon(T.TEXT), name="topaction"))
        rr.addWidget(self._toolbtn(t("rw.write"), self._radio_write_flow,
                                   _up_icon(T.TEXT), name="topaction"))
        rr.addStretch(1)
        lay.addLayout(rr)

        tb = QHBoxLayout()
        tb.setSpacing(4)
        for text, cb in [
            (t("ed.edit"), self._edit_selected),
            ("↑ " + t("ed.move_up"), lambda: self._move_sel(-1)),
            ("↓ " + t("ed.move_down"), lambda: self._move_sel(1)),
            (t("ed.insert"), self._insert_sel),
            (t("ed.delete"), self._delete_sel),
            (t("ed.erase"), self._erase_sel),
        ]:
            tb.addWidget(self._btn(text, cb))
        tb.addStretch(1)
        self.sel_label = QLabel(t("ed.selected", n=0))
        self.sel_label.setObjectName("dim")
        tb.addWidget(self.sel_label)
        tb.addWidget(self._btn(t("ed.clear_sel"), self._clear_sel))
        lay.addLayout(tb)

        self.model = ChannelModel(self, self.channels)
        self.table = ChannelView()
        self.table.setModel(self.model)
        self._configure_table(self.table)
        lay.addWidget(self.table, 1)

        self._set_body(w)
        self._update_sel_label()

    def _configure_table(self, view):
        view.setSelectionBehavior(QAbstractItemView.SelectRows)
        view.setSelectionMode(QAbstractItemView.NoSelection)
        view.setAlternatingRowColors(True)
        view.setShowGrid(True)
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
        hh.setFixedHeight(32)
        combo = ComboDelegate(self, view)
        for col in (COL_DUP, COL_TONE, COL_MODE):
            view.setItemDelegateForColumn(col, combo)
        for col, spec in enumerate(CH_COLS):
            width = spec[3]
            if width is None:
                hh.setSectionResizeMode(col, QHeaderView.Stretch)
            else:
                hh.setSectionResizeMode(col, QHeaderView.Interactive)
                view.setColumnWidth(col, width)
        view.setSortingEnabled(True)
        hh.setSortIndicator(COL_NUM, Qt.AscendingOrder)
        hh.setSortIndicatorShown(True)

    def _on_toggle_empty(self, value):
        self._show_empty = bool(value)
        if self.model is not None:
            self.model.set_show_empty(self._show_empty)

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
                self.sel_label.setText(t("ed.selected",
                                         n=len(self.model.checked)))
            except RuntimeError:
                pass    # widget už byl nahrazen (jiná obrazovka)

    def _clear_sel(self):
        if self.model is not None:
            self.model.set_checked(set())
            self._update_sel_label()

    def _require_sel(self):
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

    def _edit_selected(self):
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
    def _reload_channels(self, select=None):
        self.channels, self.features = backend.read_channels(self.radio)
        if self.model is not None:
            self.model.set_data(self.channels)
            self._select_numbers(select or set())
        self._update_sel_label()
        self._update_nav_counts()
        used = [c for c in self.channels if not c.empty]
        if not self._is_new:
            self.title.setText(t(
                "ch.title", radio=f"{self.radio.VENDOR} {self.radio.MODEL}",
                n=len(used)))

    def _move_sel(self, delta):
        if not self._require_sel():
            return
        nums = self._selected_numbers()
        new_sel, moved = backend.move_block(self.radio, nums, delta)
        if not moved:
            return
        backend.save_radio(self.radio, self.loaded_path)
        self._reload_channels(select=new_sel)

    def _insert_sel(self):
        if not self._require_sel():
            return
        nums = self._selected_numbers()
        at = min(nums)
        count = len(nums)
        backend.insert_blanks(self.radio, at, count)
        backend.save_radio(self.radio, self.loaded_path)
        self._reload_channels(select=set(range(at, at + count)))

    def _delete_sel(self):
        if not self._require_sel():
            return
        first = min(self._selected_numbers())
        backend.delete_shift_up(self.radio, self._selected_numbers())
        backend.save_radio(self.radio, self.loaded_path)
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
        backend.save_radio(self.radio, self.loaded_path)
        self._reload_channels(select=nums)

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
            self.notify(t("act.load_error", err=exc))
            return
        self.notify(t("act.new_created",
                      file=os.path.basename(self.loaded_path)))
        self._select_nav(NAV_KANALY)

    # ========== čtení/zápis z rádia (sekce Paměti) ==========
    def _confirm(self, title, text, yes_label=None, danger=False):
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Warning if danger else QMessageBox.Question)
        box.setWindowTitle(title)
        box.setText(text)
        yes = box.addButton(yes_label or t("common.yes"),
                            QMessageBox.AcceptRole)
        cancel = box.addButton(t("temp.cancel"), QMessageBox.RejectRole)
        self._style_cancel(cancel)
        box.setEscapeButton(cancel)
        box.setDefaultButton(cancel)
        box.exec()
        return box.clickedButton() is yes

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
            self._set_status(
                t("conn.auto_found", label=det.label, dev=det.device))
            then(det.ident, det.device, det.baud)

        worker.signals.done.connect(done)
        worker.signals.error.connect(lambda m: self.notify(t("rw.no_radio")))
        self._start(worker)

    def _radio_read_flow(self):
        used = [c for c in self.channels if not c.empty] if self.channels \
            else []
        if used:
            if not self._confirm(t("rw.read_title"),
                                 t("rw.read_confirm", n=len(used))):
                return
        self._resolve_connection(self._do_radio_read)

    def _do_radio_read(self, ident, device, baud):
        from chirp.okui import comm
        self._set_status(t("conn.read_running", dev=device))

        def job(sig):
            def prog(s):
                try:
                    sig.progress.emit(t("conn.read_progress",
                                        cur=s.cur, max=s.max))
                except Exception:
                    pass
            return comm.read_memories(ident, device, baud, progress=prog)

        worker = _Worker(job)
        worker.signals.progress.connect(self._set_status)

        def done(res):
            channels, info = res
            self._conn_load_into_memories(channels, info, self.conn_label)

        worker.signals.done.connect(done)
        worker.signals.error.connect(
            lambda m: self.notify(t("conn.read_err", err=m)))
        self._start(worker)

    def _radio_write_flow(self):
        used = [c for c in self.channels if not c.empty] if self.channels \
            else []
        if not used:
            self.notify(t("rw.write_empty"))
            return
        if not self._confirm(t("rw.write_title"),
                             t("rw.write_confirm", n=len(used)),
                             yes_label=t("rw.write_yes"), danger=True):
            return
        self._resolve_connection(self._do_radio_write)

    def _do_radio_write(self, ident, device, baud):
        from chirp.okui import comm
        channels = list(self.channels)
        self._set_status(t("rw.writing", dev=device))

        def job(sig):
            def prog(s):
                try:
                    sig.progress.emit(t("rw.write_progress",
                                        cur=s.cur, max=s.max))
                except Exception:
                    pass
            return comm.write_memories(ident, device, channels, baud,
                                       progress=prog)

        worker = _Worker(job)
        worker.signals.progress.connect(self._set_status)

        def done(n):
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
        self._start(worker)

    # ================= připojené rádio =================
    def _conn_panel(self):
        from chirp.okui import comm
        box = QFrame()
        box.setObjectName("card")
        v = QVBoxLayout(box)
        v.setSpacing(6)

        head = QLabel(t("conn.heading"))
        head.setStyleSheet("font-weight:600;")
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

        # řádek: načíst paměti
        row3 = QHBoxLayout()
        self.conn_read_btn = self._btn(t("conn.read"), self._conn_read)
        row3.addWidget(self.conn_read_btn)
        row3.addStretch(1)
        v.addLayout(row3)

        hint = QLabel(t("conn.hint"))
        hint.setObjectName("dim")
        hint.setWordWrap(True)
        v.addWidget(hint)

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

    def _conn_sel_port(self):
        if not hasattr(self, "conn_port") or self.conn_port.count() == 0:
            return None
        return self.conn_port.currentData()

    def _conn_set_model(self, ident, label, baud=None):
        self.conn_ident = ident
        self.conn_label = label
        self.conn_baud = baud
        if hasattr(self, "conn_model_lbl"):
            self.conn_model_lbl.setText(label or t("conn.model_none"))
            self.conn_model_lbl.setObjectName("" if ident else "dim")
            self.conn_model_lbl.setStyleSheet(
                "" if ident else "")

    def _conn_pick_model(self, m):
        """Uživatel klikl na model v seznamu – nastav ho jako aktivní."""
        self._conn_set_model(m.ident, m.label)
        self.conn_status.setText(t("conn.picked", label=m.label))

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
        self._start(worker)

    def _conn_read(self):
        from chirp.okui import comm
        if not self.conn_ident:
            self.conn_status.setText(t("conn.need_model"))
            return
        dev = self._conn_sel_port()
        if not dev:
            self.conn_status.setText(t("conn.need_port"))
            return
        self.conn_device = dev
        ident = self.conn_ident
        label = self.conn_label
        baud = self.conn_baud
        self.conn_status.setText(t("conn.read_running", dev=dev))
        self.conn_read_btn.setEnabled(False)

        def job(sig):
            def prog(status):
                try:
                    sig.progress.emit(t("conn.read_progress",
                                        cur=status.cur, max=status.max))
                except Exception:
                    pass
            return comm.read_memories(ident, dev, baud, progress=prog)

        worker = _Worker(job)

        def on_prog(text):
            self.conn_status.setText(text)

        def done(result):
            self.conn_read_btn.setEnabled(True)
            channels, info = result
            self._conn_load_into_memories(channels, info, label)

        def err(msg):
            self.conn_read_btn.setEnabled(True)
            self.conn_status.setText(t("conn.read_err", err=msg))

        worker.signals.progress.connect(on_prog)
        worker.signals.done.connect(done)
        worker.signals.error.connect(err)
        self._start(worker)

    def _conn_load_into_memories(self, channels, info, label):
        """Načtená data z rádia vloží do editovatelného seznamu Pamětí."""
        used = [c for c in channels if not c.empty]
        if not used:
            self.conn_status.setText(t("conn.read_empty", label=label))
            return
        try:
            self.radio = backend.new_csv()
            backend.place_channels_at(self.radio, used, 1)
            self.channels, self.features = backend.read_channels(self.radio)
            self._is_new = True
            d = os.path.expanduser("~/ChirpOK")
            os.makedirs(d, exist_ok=True)
            self.loaded_path = os.path.join(d, "Untitled.csv")
        except Exception as exc:
            traceback.print_exc()
            self.conn_status.setText(t("conn.read_err", err=exc))
            return
        self.conn_status.setText(
            t("conn.read_ok", n=len(used), label=label))
        self._set_status(t("conn.read_ok", n=len(used), label=label))
        self._select_nav(NAV_KANALY)

    # ================= obrazovka: Radia (nejdřív značky) =================
    def _show_radios(self):
        self.title.setText(t("radios.title"))
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)

        # --- panel připojeného rádia ---
        lay.addWidget(self._conn_panel())
        line = QFrame()
        line.setObjectName("hline")
        line.setFrameShape(QFrame.HLine)
        lay.addWidget(line)

        mh = QLabel(t("radios.models_heading"))
        mh.setStyleSheet("font-weight:600;")
        lay.addWidget(mh)

        self.radio_search = QLineEdit()
        self.radio_search.setPlaceholderText(t("radios.search_hint"))
        self.radio_search.setClearButtonEnabled(True)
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
        lay.addWidget(self.radio_holder, 1)
        self._set_body(w)

        if self._all_models is None:
            self.radio_count.setText(t("radios.loading"))
            self._load_models_async()
        else:
            self._render_radios_view()

    def _load_models_async(self):
        worker = _Worker(lambda sig: backend.list_radio_models())

        def done(models):
            self._all_models = models
            if self._nav == NAV_RADIA:
                self._render_radios_view()

        worker.signals.done.connect(done)
        worker.signals.error.connect(
            lambda msg: self.radio_count.setText(msg))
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
            self.radio_holder_lay.addWidget(self._models_list(models), 1)
        elif self._radio_vendor:
            models = [m for m in self._all_models
                      if m.vendor == self._radio_vendor]
            self.radio_count.setText(t("radios.count", n=len(models)))
            hb = QHBoxLayout()
            hb.addWidget(self._btn("←  " + t("radios.back"), self._radio_back))
            head = QLabel(self._radio_vendor)
            head.setStyleSheet("font-weight:600;")
            hb.addWidget(head)
            hb.addStretch(1)
            self.radio_holder_lay.addLayout(hb)
            self.radio_holder_lay.addWidget(self._models_list(models), 1)
        else:
            vendors = sorted({m.vendor for m in self._all_models},
                             key=str.lower)
            self.radio_count.setText(t("radios.brand_count", n=len(vendors)))
            self.radio_holder_lay.addWidget(self._brands_grid(vendors), 1)

    def _models_list(self, models):
        lst = QListWidget()
        lst.setObjectName("list")
        lst.setAlternatingRowColors(True)
        for m in models:
            it = QListWidgetItem(m.label, lst)
            it.setData(Qt.UserRole, m)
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
    @staticmethod
    def _preset_to_channel(p, num):
        dup = "off" if getattr(p, "rx_only", False) else (p.duplex or "")
        return backend.Channel(
            number=num, name=p.name, freq=p.freq, duplex=dup,
            offset=p.offset or 0, mode=p.mode or "FM",
            tmode=p.tmode or "", rtone=p.rtone, ctone=p.rtone,
            comment=p.note or "")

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
        load.setSpacing(4)
        load_btn = QToolButton()
        load_btn.setText("＋  " + t("temp.load_menu"))
        load_btn.setObjectName("topaction")
        load_btn.setPopupMode(QToolButton.InstantPopup)
        lmenu = QMenu(load_btn)
        for label, items in [
            (t("temp.load_vhf"), presets.VHF_UHF_SHARED),
            (t("temp.load_pmr"), presets.PMR446),
            (t("temp.load_cb"), presets.CB_27MHZ),
        ]:
            act = lmenu.addAction(label)
            act.triggered.connect(
                lambda _=False, it=items: self._scratch_load_presets(it))
        lmenu.addSeparator()
        rep_act = lmenu.addAction(t("temp.load_rep"))
        rep_act.triggered.connect(lambda _=False: self._scratch_load_repeaters())
        load_btn.setMenu(lmenu)
        load.addWidget(load_btn)
        import_btn = self._toolbtn(t("temp.import"), self._scratch_import,
                                   _folder_icon(T.TEXT), name="topaction")
        load.addWidget(import_btn)
        load.addWidget(self._btn(t("temp.clear"), self._scratch_clear))
        load.addStretch(1)
        self.scratch_count = QLabel("")
        self.scratch_count.setObjectName("dim")
        load.addWidget(self.scratch_count)
        lay.addLayout(load)

        # vložení do seznamu pamětí
        ins = QHBoxLayout()
        ins.setSpacing(6)
        self.scratch_pos = None
        if self._radio_loaded():
            ins.addWidget(QLabel(t("temp.insert")))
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
        tb = QHBoxLayout()
        tb.setSpacing(4)
        tb.addWidget(self._btn(t("ed.edit"), self._scratch_edit))
        tb.addWidget(self._btn("↑ " + t("ed.move_up"),
                               lambda: self._scratch_move(-1)))
        tb.addWidget(self._btn("↓ " + t("ed.move_down"),
                               lambda: self._scratch_move(1)))
        tb.addWidget(self._btn(t("ed.delete"), self._scratch_delete))
        tb.addStretch(1)
        hint = QLabel(t("ed.hint_qt"))
        hint.setObjectName("faint")
        tb.addWidget(hint)
        lay.addLayout(tb)

        self.scratch_model = ChannelModel(self, self.scratch, inplace=True)
        self.scratch_table = ChannelView()
        self.scratch_table.setModel(self.scratch_model)
        self._configure_table(self.scratch_table)
        lay.addWidget(self.scratch_table, 1)

        self._set_body(w)
        self._scratch_update_count()

    def _scratch_update_count(self):
        if hasattr(self, "scratch_count"):
            self.scratch_count.setText(t("temp.count", n=len(self.scratch)))
        self._update_nav_counts()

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

    def _scratch_load_presets(self, items):
        self._scratch_add(self._preset_to_channel(p, 0) for p in items)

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

    def _scratch_load_repeaters(self):
        self._set_status(t("rep.downloading"))

        def job(sig):
            return repeaters.fetch_czech_repeaters(
                progress=lambda s, p: sig.progress.emit(f"{s} ({p}%)"))

        worker = _Worker(job)
        worker.signals.progress.connect(self._set_status)

        def done(res):
            if res.ok:
                self._set_status(t("rep.downloaded", n=len(res.channels)))
                self._scratch_add(res.channels)
            else:
                self.notify(t("rep.failed", err=res.error))

        worker.signals.done.connect(done)
        worker.signals.error.connect(
            lambda msg: self.notify(t("rep.failed", err=msg)))
        self._start(worker)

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

    def _insert_scratch_at(self, start):
        if not self._radio_loaded() or not self.loaded_path:
            self.notify(t("temp.need_main"))
            return
        if not self.scratch:
            self.notify(t("temp.empty"))
            return
        count = len(self.scratch)
        lo, hi = self.features.memory_bounds
        end = start + count - 1
        occupied = sum(1 for c in self.channels
                       if start <= c.number <= min(end, hi) and not c.empty)
        out_of_bounds = end > hi
        # cílové pozice jsou volné a vejde se to -> prostě vlož
        if occupied == 0 and not out_of_bounds:
            self._do_scratch_insert(start, shift=False)
            return
        # kolize -> zeptej se co dál
        mode = self._ask_insert_conflict(start, count, occupied,
                                         out_of_bounds, hi)
        if mode == "shift":
            self._do_scratch_insert(start, shift=True)
        elif mode == "overwrite":
            self._do_scratch_insert(start, shift=False)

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

    def _do_scratch_insert(self, start, shift):
        try:
            if shift:
                backend.insert_blanks(self.radio, start, len(self.scratch))
            written, warns = backend.place_channels_at(
                self.radio, self.scratch, start)
            backend.save_radio(self.radio, self.loaded_path)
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

    # ================= obrazovka: Předvolby =================
    def _show_presets(self):
        self.title.setText(t("presets.title"))
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        intro = QLabel(t("presets.intro"))
        intro.setObjectName("dim")
        intro.setWordWrap(True)
        lay.addWidget(intro)
        if self._radio_loaded():
            lay.addWidget(self._primary_btn(
                t("presets.apply"),
                lambda: self._apply_specs(presets.all_presets(),
                                          t("what.presets"))))
        else:
            need = QLabel(t("presets.need_image"))
            need.setObjectName("dim")
            lay.addWidget(need)
        warn = QLabel("⚠  " + t("presets.pmr_warn"))
        warn.setObjectName("warn")
        warn.setWordWrap(True)
        lay.addWidget(warn)
        for title, items in presets.GROUPS.items():
            label = t(_PRESET_GROUP_KEY.get(title, "")) or title
            head = QLabel(label)
            head.setStyleSheet("font-weight:600;")
            lay.addWidget(head)
            lay.addWidget(self._preset_table(items))
        lay.addStretch(1)
        self._set_body(w)

    def _preset_table(self, items):
        view = QTableView()
        cols = [t("presets.col.name"), t("presets.col.freq"),
                t("presets.col.mode"), "", t("presets.col.note")]
        model = _SimpleModel(cols)
        for p in items:
            rx = t("presets.rx_only") if p.rx_only else ""
            model.rows.append([p.name, f"{p.freq/1_000_000:.5f}", p.mode, rx,
                               p.note or ""])
        view.setModel(model)
        view.verticalHeader().setVisible(False)
        view.setEditTriggers(QAbstractItemView.NoEditTriggers)
        view.setSelectionMode(QAbstractItemView.NoSelection)
        view.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        view.setFixedHeight(32 + ROW_H * len(items) + 2)
        return view

    # ================= obrazovka: Repeatery =================
    def _show_repeaters(self):
        self.title.setText(t("rep.title"))
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        intro = QLabel(t("rep.intro"))
        intro.setObjectName("dim")
        intro.setWordWrap(True)
        lay.addWidget(intro)
        row = QHBoxLayout()
        row.addWidget(self._primary_btn(t("rep.download"),
                                        self._fetch_repeaters))
        row.addStretch(1)
        lay.addLayout(row)
        if self.repeater_channels:
            found = QLabel(t("rep.found", n=len(self.repeater_channels)))
            found.setStyleSheet("font-weight:600;")
            lay.addWidget(found)
            if self._radio_loaded():
                lay.addWidget(self._btn(
                    t("rep.add"),
                    lambda: self._apply_specs(self.repeater_channels,
                                              t("what.repeaters"))))
            lay.addWidget(self._simple_channel_table(self.repeater_channels),
                          1)
        else:
            lay.addStretch(1)
        self._set_body(w)

    def _simple_channel_table(self, channels):
        view = QTableView()
        model = ChannelModel(self, channels)
        view.setModel(model)
        self._configure_table(view)
        view.setEditTriggers(QAbstractItemView.NoEditTriggers)
        view.setSelectionMode(QAbstractItemView.NoSelection)
        return view

    def _fetch_repeaters(self):
        self._set_status(t("rep.downloading"))

        def job(sig):
            return repeaters.fetch_czech_repeaters(
                progress=lambda s, p: sig.progress.emit(f"{s} ({p}%)"))

        worker = _Worker(job)
        worker.signals.progress.connect(self._set_status)

        def done(res):
            if res.ok:
                self.repeater_channels = res.channels
                self._set_status(t("rep.downloaded", n=len(res.channels)))
            else:
                self.repeater_channels = []
                self.notify(t("rep.failed", err=res.error))
            if self._nav == NAV_REPEATERY:
                self._show_repeaters()

        worker.signals.done.connect(done)
        worker.signals.error.connect(
            lambda msg: self.notify(t("rep.failed", err=msg)))
        self._start(worker)

    # ================= obrazovka: Nastavení =================
    def _show_settings(self):
        self.title.setText(t("nav.settings"))
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(18)

        # --- Vzhled (světlý/tmavý režim) ---
        lay.addWidget(self._settings_heading(t("settings.appearance")))
        theme_row = QHBoxLayout()
        theme_row.setSpacing(8)
        theme_row.addWidget(QLabel(t("settings.theme")))
        self.theme_combo = QComboBox()
        self.theme_combo.addItem(t("settings.theme_light"), "light")
        self.theme_combo.addItem(t("settings.theme_dark"), "dark")
        self.theme_combo.setCurrentIndex(1 if T.mode == "dark" else 0)
        self.theme_combo.setFixedWidth(200)
        self.theme_combo.currentIndexChanged.connect(
            lambda i: self._set_theme(self.theme_combo.itemData(i)))
        theme_row.addWidget(self.theme_combo)
        theme_row.addStretch(1)
        lay.addLayout(theme_row)

        # --- Jazyk ---
        lay.addWidget(self._settings_heading(t("settings.language")))
        lang_row = QHBoxLayout()
        lang_row.setSpacing(8)
        lang_row.addWidget(QLabel(t("settings.language")))
        self.lang_combo = QComboBox()
        for code, name in i18n.LANGS.items():
            self.lang_combo.addItem(name, code)
        cur = list(i18n.LANGS).index(i18n.get_lang())
        self.lang_combo.setCurrentIndex(cur)
        self.lang_combo.setFixedWidth(200)
        self.lang_combo.currentIndexChanged.connect(
            lambda i: self._set_language(self.lang_combo.itemData(i)))
        lang_row.addWidget(self.lang_combo)
        lang_row.addStretch(1)
        lay.addLayout(lang_row)

        lay.addStretch(1)
        self._set_body(w)

    def _settings_heading(self, text):
        lbl = QLabel(text)
        lbl.setStyleSheet("font-size:14px; font-weight:700;")
        return lbl

    def _set_theme(self, mode):
        if mode not in ("light", "dark") or mode == T.mode:
            return
        T.apply(mode)
        T.save()
        self._rebuild()

    # ================= obrazovka: O programu =================
    def _show_about(self):
        self.title.setText(t("nav.about"))
        from chirp.okui import changelog
        w = QWidget()
        outer = QVBoxLayout(w)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.NoFrame)
        inner = QWidget()
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(0, 0, 8, 0)
        lay.setSpacing(4)

        head = QLabel(f"{APP_NAME} {APP_VERSION}")
        head.setStyleSheet("font-size:16px; font-weight:700;")
        lay.addWidget(head)
        tag = QLabel(t("about.tagline"))
        lay.addWidget(tag)

        author = QLabel(
            f'{t("about.author")}: OK1SIM &nbsp;·&nbsp; '
            f'<a href="https://ok1sim.cz" style="color:{T.ACCENT}; '
            f'text-decoration:none;">ok1sim.cz</a>')
        author.setObjectName("dim")
        author.setTextFormat(Qt.RichText)
        author.setOpenExternalLinks(True)
        lay.addWidget(author)
        lay.addSpacing(10)

        ver, bullets = changelog.current_entry()
        whead = QLabel(t("about.whatsnew", v=ver))
        whead.setStyleSheet("font-weight:600;")
        lay.addWidget(whead)
        for b in bullets:
            bl = QLabel("•  " + b)
            bl.setObjectName("dim")
            bl.setWordWrap(True)
            lay.addWidget(bl)
        lay.addSpacing(12)

        for key in ("about.fork", "about.license"):
            lbl = QLabel(t(key))
            lbl.setObjectName("faint")
            lbl.setWordWrap(True)
            lay.addWidget(lbl)
        lay.addStretch(1)
        area.setWidget(inner)
        outer.addWidget(area, 1)

        # malé tlačítko aktualizace dole + volba beta verzí
        bottom = QHBoxLayout()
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

    # ================= zápis do radia =================
    def _apply_specs(self, specs, what):
        if not self._radio_loaded() or not self.loaded_path:
            self.notify(t("act.need_image"))
            return
        try:
            written, warns = backend.apply_channels_to_radio(self.radio, specs)
            backend.save_radio(self.radio, self.loaded_path)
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
            return
        # doplň příponu, pokud chybí
        root, ext = os.path.splitext(path)
        if not ext:
            path += default_ext
        try:
            backend.save_radio(self.radio, path)
            self.loaded_path = path
            self._is_new = False
        except Exception as exc:
            traceback.print_exc()
            self.notify(t("save.error", err=exc))
            return
        self._set_status(t("save.ok", file=os.path.basename(path)))

    def load_image(self, path):
        if not path or not os.path.exists(path):
            self.notify(t("act.file_not_found", file=path))
            return
        try:
            self.radio = backend.open_image(path)
            self.channels, self.features = backend.read_channels(self.radio)
            self.loaded_path = path
            self._is_new = False
        except Exception as exc:
            traceback.print_exc()
            self.notify(t("act.load_error", err=exc))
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

        def job(sig):
            return updater.check_for_update(APP_VERSION)

        worker = _Worker(job)

        def done(info):
            if info:
                self._update = info
                key = "upd.available_beta" if info.is_beta else "upd.available"
                self.notify(t(key, v=info.version))
            elif manual:
                self.notify(t("upd.latest"))

        worker.signals.done.connect(done)
        self._start(worker)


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
    app = QApplication.instance() or QApplication(argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(APP_NAME)
    # sváže okno se systémovým záznamem chirpok.desktop (ikona, název v liště)
    app.setDesktopFileName("chirpok")
    win = ChirpOKWindow()
    win.show()
    # volitelně otevřít soubor zadaný na příkazové řádce (asociace souborů)
    for arg in argv[1:]:
        if arg and not arg.startswith("-") and os.path.exists(arg):
            win.load_image(arg)
            break
    return app.exec()
