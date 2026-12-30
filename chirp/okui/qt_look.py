# KREEKET - vzhled počítačové verze (stejný jako Android a web)
# Copyright (C) 2026 OK1SIM
# Licence: GPLv3 (viz COPYING). Fork projektu CHIRP (KK7DS a přispěvatelé).

"""Styl a drobné prvky společného vzhledu: ikony, přepínač, volba
„pilulka“, rozbalovací karta a celý QSS. Barvy bere z :mod:`theme`."""

from __future__ import annotations

import atexit
import os
import shutil
import tempfile

from PySide6.QtCore import QByteArray, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (QCheckBox, QFrame, QHBoxLayout, QPushButton,
                               QToolButton, QVBoxLayout, QWidget)

from chirp.okui import theme as T

# stejné tvary jako web/app/index.html (<symbol id="i-…">), plátno 24×24
ICONS = {
    "mem": '<path d="M4 6h16M4 12h16M4 18h10"/>',
    "radio": '<rect x="6" y="8" width="12" height="13" rx="2.5"/>'
             '<path d="M9.5 8V2.5M10 12h4"/><circle cx="12" cy="17" r="1.2"/>',
    "stack": '<path d="M9 4H7a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2h10a2 2 0 0 0 '
             '2-2V6a2 2 0 0 0-2-2h-2"/><rect x="9" y="2.5" width="6" '
             'height="3.5" rx="1"/><path d="M9 11h6M9 15.5h4"/>',
    "gear": '<path d="M4 7h9M19 7h1M4 17h1M11 17h9"/>'
            '<circle cx="16" cy="7" r="2.6"/><circle cx="8" cy="17" r="2.6"/>',
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "folder": '<path d="M3 7a2 2 0 0 1 2-2h4l2.2 2.5H19a2 2 0 0 1 2 2V17a2 2 '
              '0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
    "save": '<path d="M5 4h11l4 4v11a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V5a1 1 0 0 '
            '1 1-1z"/><path d="M8 4v4.5h7V4M8 20v-6h8v6"/>',
    "down": '<path d="M12 3.5V15M7 10.5l5 5 5-5M5 20h14"/>',
    "up": '<path d="M12 15.5V4M7 9l5-5 5 5M5 20h14"/>',
    "back": '<path d="M20 12H5M11 6l-6 6 6 6"/>',
    "close": '<path d="M6 6l12 12M18 6L6 18"/>',
    "edit": '<path d="M4 20l1-4.5L16 4.5a1.8 1.8 0 0 1 2.6 0l.9.9a1.8 1.8 0 0 '
            '1 0 2.6L8.5 19z"/><path d="M14 6.5l3.5 3.5"/>',
    "undo": '<path d="M9 14L4 9l5-5"/><path d="M4 9h10.5a5.5 5.5 0 0 1 0 '
            '11H11"/>',
    "redo": '<path d="M15 14l5-5-5-5"/><path d="M20 9H9.5a5.5 5.5 0 0 0 0 '
            '11H13"/>',
    "mup": '<path d="M12 19V5M6 11l6-6 6 6"/>',
    "mdown": '<path d="M12 5v14M6 13l6 6 6-6"/>',
    "trash": '<path d="M4.5 7h15M9.5 7V4.5h5V7M6.5 7l.8 12a1.5 1.5 0 0 0 1.5 '
             '1.5h6.4a1.5 1.5 0 0 0 1.5-1.5l.8-12M10 11v5.5M14 11v5.5"/>',
    "check": '<path d="M5 12.5l4.500 4.500L19 7.500"/>',
    "grid": '<rect x="4" y="4" width="6.5" height="6.5" rx="1.5"/>'
            '<rect x="13.5" y="4" width="6.5" height="6.5" rx="1.5"/>'
            '<rect x="4" y="13.5" width="6.5" height="6.5" rx="1.5"/>'
            '<rect x="13.5" y="13.5" width="6.5" height="6.5" rx="1.5"/>',
    # jen počítač
    "insert": '<path d="M4 5h16M4 19h16M12 8.500v7M8.500 12h7"/>',
    "erase": '<rect x="4" y="6" width="16" height="12" rx="2.5"/>'
             '<path d="M9.500 9.500l5 5M14.500 9.500l-5 5"/>',
    "zones": '<circle cx="9" cy="12" r="5.500"/><circle cx="15" cy="12" '
             'r="5.500"/>',
    "side": '<rect x="3.500" y="5" width="17" height="14" rx="2.5"/>'
            '<path d="M9.500 5v14"/>',
    "search": '<circle cx="11" cy="11" r="6.500"/><path d="M16 16l4.500 4.500"/>',
    "refresh": '<path d="M19.500 12a7.500 7.500 0 1 1-2.200-5.300L19.500 9M19.500 '
               '4.500V9H15"/>',
    "bt": '<path d="M7 7.500l10 9-5 4.500V3l5 4.500-10 9"/>',
    "usb": '<path d="M9 3v5M15 3v5M6.500 8h11v3.500a5.500 5.500 0 0 1-11 0zM12 '
           '17v4"/>',
    "chev": '<path d="M6 9.500l6 6 6-6"/>',
    "chevup": '<path d="M6 14.500l6-6 6 6"/>',
}


def mix(a: str, b: str, part: float) -> str:
    """Barva ``part`` dílu a ve zbytku b (jako CSS color-mix)."""
    ca, cb = QColor(a), QColor(b)
    return QColor(*(round(x * part + y * (1 - part)) for x, y in zip(
        ca.getRgb()[:3], cb.getRgb()[:3]))).name()


def pixmap(name: str, color: str, px: int = 18, ratio: float = 2.0,
           width: float = 1.9, gap: int = 0) -> QPixmap:
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" '
           f'fill="none" stroke="{color}" stroke-width="{width}" '
           f'stroke-linecap="round" stroke-linejoin="round">{ICONS[name]}</svg>')
    side = round(px * ratio)
    pm = QPixmap(side + round(gap * ratio), side)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    QSvgRenderer(QByteArray(svg.encode())).render(
        p, QRectF(0, 0, side, side))
    p.end()
    pm.setDevicePixelRatio(ratio)
    return pm


def icon(name: str, color: str | None = None, px: int = 18,
         selected: str | None = None, gap: int = 0) -> QIcon:
    """Čárová ikona; ``selected`` = barva ve vybrané položce menu,
    ``gap`` = mezera vpravo (Qt dává ikonu těsně k textu)."""
    ic = QIcon(pixmap(name, color or T.TEXT, px, gap=gap))
    ic.addPixmap(pixmap(name, T.FAINT, px, gap=gap), QIcon.Disabled)
    if selected:
        ic.addPixmap(pixmap(name, selected, px), QIcon.Selected)
    return ic


GAP = 5


def set_icon(btn, name: str, color: str | None = None, px: int = 18) -> None:
    """Ikona do tlačítka s textem (i s mezerou mezi nimi)."""
    btn.setIcon(icon(name, color, px, gap=GAP))
    btn.setIconSize(QSize(px + GAP, px))


# --- obrázky pro QSS (šipky, háček): QSS umí jen soubor ------------------
_tmp: str | None = None


def _qss_image(name: str, color: str, px: int, width: float = 2.4) -> str:
    """Uloží ikonu do dočasné složky (i pro displeje 2×), vrátí url(…).
    Když to nejde, vrátí none – prvek zůstane bez obrázku."""
    global _tmp
    try:
        if _tmp is None or not os.path.isdir(_tmp):
            _tmp = tempfile.mkdtemp(prefix="kreeket-ui-")
            atexit.register(shutil.rmtree, _tmp, ignore_errors=True)
        base = os.path.join(_tmp, f"{name}-{color.lstrip('#')}-{px}")
        if not os.path.exists(base + ".png"):
            for suffix, ratio in (("@2x", 2.0), ("", 1.0)):
                pm = pixmap(name, color, px, ratio, width)
                pm.setDevicePixelRatio(1.0)
                if not pm.save(base + suffix + ".png"):
                    return "none"
        return 'url("' + base.replace("\\", "/") + '.png")'
    except OSError:
        return "none"


def tile() -> str:
    """Podklad tlačítek, polí a čísel (jako --tile v mobile.css)."""
    return mix(T.TEXT, T.PANEL, 0.08)


# ======================= prvky =======================

class Switch(QCheckBox):
    """Přepínač místo zaškrtávátka: text vlevo, posuvník vpravo."""
    W, H = 38, 22

    def sizeHint(self):
        fm = self.fontMetrics()
        w = self.W + 2
        if self.text():
            w += fm.horizontalAdvance(self.text()) + 14
        return QSize(w, max(self.H + 4, fm.height() + 8))

    def minimumSizeHint(self):
        return QSize(self.W + 2 + (60 if self.text() else 0),
                     self.sizeHint().height())

    def hitButton(self, pos):
        if self.text():
            return self.rect().contains(pos)
        return pos.x() >= self.width() - self.W - 6

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if not self.isEnabled():
            p.setOpacity(0.45)
        on = self.isChecked()
        x, y = self.width() - self.W - 1, (self.height() - self.H) / 2
        if self.text():
            p.setPen(QColor(T.TEXT))
            r = self.rect().adjusted(0, 0, -self.W - 12, 0)
            p.drawText(r, int(Qt.AlignVCenter | Qt.AlignLeft),
                       self.fontMetrics().elidedText(
                           self.text(), Qt.ElideRight, r.width()))
        track = QRectF(x + 1, y + 1, self.W - 2, self.H - 2)
        pen = p.pen()
        pen.setWidthF(1.8)
        pen.setColor(QColor(T.ACCENT if on else T.FAINT))
        p.setPen(pen)
        p.setBrush(QColor(T.ACCENT) if on else Qt.NoBrush)
        p.drawRoundedRect(track, track.height() / 2, track.height() / 2)
        p.setPen(Qt.NoPen)
        d = 14.0 if on else 11.0
        cx = track.right() - self.H / 2 + 1 if on else track.left() + self.H / 2 - 1
        p.setBrush(QColor(T.BG if on else T.FAINT))
        p.drawEllipse(QRectF(cx - d / 2, self.height() / 2 - d / 2, d, d))
        if self.hasFocus():
            pen.setColor(QColor(T.ACCENT))
            pen.setWidthF(1.0)
            p.setPen(pen)
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(track.adjusted(-1.5, -1.5, 1.5, 1.5), 11, 11)
        p.end()


class Chip(QPushButton):
    """Zapínací „pilulka“ (Skrýt prázdné řádky, Další údaje)."""

    def __init__(self, text, parent=None):
        super().__init__(text, parent)
        self.setObjectName("chip")
        self.setCheckable(True)
        self.setAutoDefault(False)
        self.setCursor(Qt.PointingHandCursor)


class ActBar(QFrame):
    """Lišta s tlačítky, která se při nedostatku místa smrsknou na ikony
    (text zůstane v bublině) – dlouhé překlady tak nerozšíří okno."""

    def __init__(self, name=""):
        super().__init__()
        self.setObjectName(name)
        self._btns: list = []      # (tlačítko, celý text)
        self._soft: list = []      # (popisek, nejmenší šířka) – umí se zkrátit
        self._compact = False

    def add_btn(self, btn):
        self._btns.append((btn, btn.text()))
        if not btn.toolTip():
            btn.setToolTip(btn.text())
        self.layout().addWidget(btn)
        return btn

    def add_soft(self, label, least=40, stretch=1):
        self._soft.append((label, least))
        self.layout().addWidget(label, stretch)

    def set_on(self, on):
        """Podbarvení při výběru řádků."""
        if self.property("on") != bool(on):
            self.setProperty("on", bool(on))
            for w in [self, *self.findChildren(QWidget)]:
                w.style().unpolish(w)
                w.style().polish(w)

    def _apply(self, compact):
        self._compact = compact
        for b, text in self._btns:
            b.setText("" if compact else text)
            if isinstance(b, QToolButton):
                b.setToolButtonStyle(Qt.ToolButtonIconOnly if compact
                                     else Qt.ToolButtonTextBesideIcon)

    def fit(self):
        if not self.isVisible():         # šířka ještě není známá
            return
        if self._compact:
            self._apply(False)
        need = self.layout().sizeHint().width()
        for lbl, least in self._soft:
            if not lbl.isHidden():
                need -= max(0, lbl.sizeHint().width() - least)
        if need > self.width():
            self._apply(True)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.fit()

    def showEvent(self, e):
        super().showEvent(e)
        self.fit()

    def minimumSizeHint(self):
        return QSize(120, super().minimumSizeHint().height())


class HeadBar(ActBar):
    """Hlavička stránky: vlevo název a rádio, vpravo tlačítka. Texty vlevo se
    nikdy nekrátí – když není místo, tlačítka se nejdřív smrsknou na ikony
    a pak přejdou na druhý (u dlouhých překladů i třetí) řádek."""

    SLACK = 4       # zaokrouhlení šířek písma

    def __init__(self, left, names):
        super().__init__("titlebar")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 6, 18, 6)
        lay.setSpacing(6)
        self._left, self._names = left, names
        self._boxes = [QWidget(), QWidget()]    # soubory | čtení a zápis
        self._rows = [QHBoxLayout(), QHBoxLayout(), QHBoxLayout()]
        for box in self._boxes:
            b = QHBoxLayout(box)
            b.setContentsMargins(0, 0, 0, 0)
            b.setSpacing(8)
        for row in self._rows:
            row.setSpacing(8)
            lay.addLayout(row)
        self._rows[0].addWidget(left)
        self._rows[0].addWidget(names, 1)
        self._rows[1].addStretch(1)
        self._rows[2].addStretch(1)
        self._at = (0, 0)                       # řádek obou skupin
        for box in self._boxes:
            self._rows[0].addWidget(box)

    def add_btn(self, btn, shrink=True):
        """``shrink`` = při nedostatku místa smí zůstat jen ikona."""
        if shrink:
            self._btns.append((btn, btn.text()))
            if not btn.toolTip():
                btn.setToolTip(btn.text())
        self._boxes[0 if shrink else 1].layout().addWidget(btn)
        return btn

    def _place(self, *at):
        if at == self._at:
            return
        for box, old in zip(self._boxes, self._at):
            self._rows[old].removeWidget(box)
        for box, new in zip(self._boxes, at):
            self._rows[new].addWidget(box)
        self._at = at

    def _need(self):
        """Šířka obou skupin vedle sebe."""
        for box in self._boxes:
            box.layout().invalidate()
        return (sum(b.layout().sizeHint().width() for b in self._boxes)
                + self._rows[0].spacing() + self.SLACK)

    def fit(self):
        if not self.isVisible():
            return
        m = self.layout().contentsMargins()
        width = self.width() - m.left() - m.right()
        beside = (width - self._left.sizeHint().width()
                  - self._names.sizeHint().width() - 2 * self._rows[0].spacing())
        self._apply(False)
        full = self._need()
        if full <= beside:
            self._place(0, 0)
            return
        self._apply(True)
        small = self._need()
        if small <= beside:
            self._place(0, 0)
        elif full <= width:
            self._apply(False)
            self._place(1, 1)
        else:
            self._place(1, 1 if small <= width else 2)


class Fold(QFrame):
    """Karta skupiny nastavení, která se rozbaluje klepnutím na nadpis."""

    def __init__(self, title, opened=False, on_toggle=None):
        super().__init__()
        self.setObjectName("rcfgcard")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 4, 4, 4)
        lay.setSpacing(0)
        self.head = QToolButton()
        self.head.setObjectName("foldhead")
        self.head.setText(title)
        self.head.setCheckable(True)
        self.head.setChecked(opened)
        self.head.setCursor(Qt.PointingHandCursor)
        self.head.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.head.setSizePolicy(self.sizePolicy().Policy.Expanding,
                                self.sizePolicy().Policy.Fixed)
        lay.addWidget(self.head)
        self.body = QWidget()
        self.items = QVBoxLayout(self.body)
        self.items.setContentsMargins(14, 4, 14, 14)
        self.items.setSpacing(8)
        lay.addWidget(self.body)
        self._on_toggle = on_toggle
        self.head.toggled.connect(self._toggled)
        self._show(opened)

    def _show(self, on):
        self.body.setVisible(on)
        set_icon(self.head, "chevup" if on else "chev",
                 T.ACCENT if on else T.DIM, 16)

    def _toggled(self, on):
        self._show(on)
        if self._on_toggle:
            self._on_toggle(on)


# ======================= QSS =======================

def qss() -> str:
    tl = tile()
    tl_h = mix(T.TEXT, T.PANEL, 0.15)
    rd, rd_h = mix(T.OK, T.PANEL, 0.17), mix(T.OK, T.PANEL, 0.28)
    wr, wr_h = mix(T.ERROR, T.PANEL, 0.15), mix(T.ERROR, T.PANEL, 0.25)
    ac_h = mix(T.ACCENT, T.TEXT, 0.86)
    # vysoký kontrast: prvky zůstanou orámované; světlá témata mají pole s linkou
    hc = T.pref == "contrast" or T.BG == T.CONTRAST["BG"]
    edge = T.LINE if hc else "transparent"
    fedge = T.LINE if hc or T.mode == "light" else "transparent"
    field = T.PANEL if T.mode == "light" else tl
    down = _qss_image("chev", T.DIM, 12)
    up = _qss_image("chevup", T.DIM, 12)
    check = _qss_image("check", T.BG, 14, 3.2)
    return f"""
    QWidget {{ color: {T.TEXT}; font-size: 13px; }}
    QMainWindow, QDialog, QMessageBox {{ background: {T.BG}; }}
    QMainWindow > QWidget {{ background: {T.BG}; }}
    QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; }}
    QLabel {{ background: transparent; }}
    QLabel#title {{ font-size: 20px; font-weight: 700; }}
    QLabel#subtitle {{ color: {T.DIM}; font-size: 12px; }}
    QToolButton#sublink {{ color: {T.WARNING}; font-size: 12px; border: none;
                     background: transparent; padding: 1px 6px;
                     border-radius: 7px; text-decoration: underline; }}
    QToolButton#sublink:hover {{ background: {T.HOVER}; }}
    QLabel#dim {{ color: {T.DIM}; }}
    QLabel#faint {{ color: {T.DIM}; font-size: 12px; }}
    QLabel#mark {{ font-weight: 700; }}
    QLabel#ver {{ color: {T.FAINT}; font-size: 10px; }}
    QLabel#warn {{ color: {T.WARNING}; }}
    QLabel#warnbox {{ color: {T.WARNING}; background: {T.PANEL};
                      border: 1px solid {edge}; border-radius: 12px;
                      padding: 9px 14px; }}
    QLabel#sechead {{ font-size: 13px; font-weight: 700; color: {T.ACCENT};
                      padding-left: 4px; }}
    QLabel#cardhead {{ font-weight: 600; }}
    QLabel#bighead {{ font-size: 18px; font-weight: 700; }}
    QLabel#hello {{ font-size: 16px; }}
    QToolTip {{ background: {T.PANEL}; color: {T.TEXT};
                border: 1px solid {T.LINE}; padding: 4px 6px; }}

    QFrame#sidebar {{ background: {T.BG};
                      border-right: 1px solid {T.LINE_SOFT if not hc else T.LINE}; }}
    QFrame#topbar {{ background: {T.BG}; border: none; }}
    QFrame#titlebar {{ background: {T.BG}; border: none; }}
    QFrame#hsep {{ background: {T.LINE_SOFT}; border: none; }}
    QDialog#framed {{ border: 1px solid {T.LINE}; }}

    QListWidget#nav {{ background: transparent; border: none; outline: 0; }}
    QListWidget#nav::item {{ margin: 2px 8px; padding: 10px 12px;
                             color: {T.DIM}; border-radius: 12px; }}
    QListWidget#nav::item:hover {{ background: {T.HOVER}; color: {T.TEXT}; }}
    QListWidget#nav::item:selected {{ background: {T.ACCENT_BG};
                                      color: {T.TEXT};
                                      border: 1px solid {edge}; }}

    QFrame#segbox {{ background: {T.PANEL}; border: 1px solid {edge};
                     border-radius: 19px; }}
    QPushButton#settab {{ background: transparent; border: none;
                          border-radius: 15px; padding: 7px 20px;
                          color: {T.DIM}; }}
    QPushButton#settab:hover {{ color: {T.TEXT}; }}
    QPushButton#settab:checked {{ background: {T.ACCENT_BG};
                                  color: {T.ACCENT}; }}

    QTableView {{ background: {T.PANEL}; color: {T.TEXT};
                  border: 1px solid {edge}; border-radius: 16px;
                  padding: 5px;
                  gridline-color: transparent;
                  alternate-background-color: {T.PANEL};
                  selection-background-color: {T.ACCENT_BG};
                  selection-color: {T.TEXT}; outline: 0; }}
    QTableView::item {{ padding: 0px 8px; }}
    QTableView QLineEdit, QTableView QComboBox, QTableView QSpinBox {{
                  background: {T.PANEL}; border: 1px solid {T.ACCENT};
                  border-radius: 8px; padding: 2px 6px; }}
    QHeaderView {{ background: {T.PANEL}; border: none; }}
    QHeaderView::section {{ background: {T.PANEL}; color: {T.DIM};
                            border: none;
                            border-bottom: 1px solid {T.LINE};
                            padding: 4px 8px; font-size: 11.5px;
                            font-weight: 600; }}
    QAbstractScrollArea::corner {{ background: transparent; border: none; }}
    QTableCornerButton::section {{ background: {T.PANEL}; border: none; }}

    QListWidget#list, QListWidget#blelist {{ background: {T.PANEL};
                        border: 1px solid {fedge}; border-radius: 14px;
                        outline: 0; padding: 5px; }}
    QListWidget#list::item {{ padding: 8px 10px; color: {T.TEXT};
                              border-radius: 9px; }}
    QListWidget#list::item:hover {{ background: {T.HOVER}; }}
    QListWidget#list::item:selected {{ background: {T.ACCENT_BG};
                                       color: {T.TEXT}; }}
    QListWidget#list::item:disabled {{ color: {T.FAINT}; }}
    QListWidget::indicator {{ width: 16px; height: 16px;
                              border: 1.5px solid {T.FAINT};
                              border-radius: 5px; background: transparent; }}
    QListWidget::indicator:checked {{ background: {T.ACCENT};
                              border-color: {T.ACCENT}; image: {check}; }}
    QListWidget#blelist::item {{ border-radius: 10px; }}
    QListWidget#blelist::item:selected {{ background: {T.ACCENT_BG}; }}
    QListWidget#blelist::item:hover {{ background: {T.HOVER}; }}
    QFrame#blecard {{ background: transparent; border: none;
                      border-radius: 10px; }}

    QPushButton {{ background: {tl}; color: {T.TEXT};
                   border: 1px solid {edge}; border-radius: 10px;
                   padding: 7px 14px; }}
    QPushButton:hover {{ background: {tl_h}; }}
    QPushButton:focus {{ border-color: {T.ACCENT}; }}
    QPushButton:disabled {{ color: {T.FAINT}; }}
    QPushButton#primary {{ background: {T.ACCENT}; color: {T.BG};
                           border: 1px solid {T.ACCENT}; font-weight: 600; }}
    QPushButton#primary:hover {{ background: {ac_h}; }}
    QPushButton#primary:focus {{ border-color: {T.TEXT}; }}
    QPushButton#primary:disabled {{ background: {tl}; color: {T.FAINT};
                                    border-color: {edge}; }}
    QPushButton#danger {{ background: {wr}; color: {T.ERROR}; }}
    QPushButton#danger:hover {{ background: {wr_h}; }}
    QPushButton#recent {{ background: {tl}; text-align: left;
                          padding: 9px 14px; border-radius: 12px; }}
    QPushButton#recent:hover {{ background: {tl_h}; }}
    QPushButton#brand {{ background: {tl}; text-align: left; }}
    QPushButton#brand:hover {{ background: {tl_h}; }}

    QPushButton#hero, QPushButton#heromain {{ background: {T.PANEL};
                   color: {T.TEXT}; border: 1px solid {fedge};
                   border-radius: 16px; padding: 18px 20px; font-size: 15px;
                   font-weight: 600; text-align: left; }}
    QPushButton#hero:hover {{ background: {T.HOVER}; }}
    QPushButton#heromain {{ background: {T.ACCENT}; color: {T.BG};
                            border-color: {T.ACCENT}; }}
    QPushButton#heromain:hover {{ background: {ac_h}; }}

    QPushButton#chip {{ background: transparent; color: {T.DIM};
                        border: 1px solid {T.LINE}; border-radius: 15px;
                        padding: 6px 14px; }}
    QPushButton#chip:hover {{ color: {T.TEXT}; background: {T.HOVER}; }}
    QPushButton#chip:checked {{ background: {T.ACCENT_BG}; color: {T.ACCENT};
                        border-color: {T.ACCENT if hc else T.ACCENT_BG}; }}

    /* panel úprav vpravo od tabulky */
    QFrame#editpanel {{ background: {T.PANEL}; border: 1px solid {edge};
                        border-radius: 16px; }}
    QFrame#editpanel QScrollArea, QFrame#editpanel QWidget#panelbody {{
                        background: transparent; border: none; }}
    QLabel#paneltitle {{ font-size: 15px; font-weight: 700; }}
    QLabel#panelerr {{ color: {T.ERROR}; }}

    /* lišta úprav: při výběru se podbarví jako lišta výběru na telefonu */
    QFrame#selbar {{ background: {T.PANEL}; border: 1px solid {edge};
                     border-radius: 14px; }}
    QFrame#selbar[on="true"] {{ background: {T.ACCENT_BG}; }}
    QFrame#selbar QLabel {{ color: {T.DIM}; }}
    QFrame#selbar[on="true"] QLabel {{ color: {T.ACCENT}; font-weight: 700; }}
    QPushButton#act {{ background: transparent; border: 1px solid transparent;
                       border-radius: 10px; padding: 7px 10px; }}
    QPushButton#act:hover {{ background: {tl_h}; }}

    QLineEdit, QComboBox, QSpinBox, QAbstractSpinBox {{
                            background: {field}; color: {T.TEXT};
                            border: 1px solid {fedge};
                            border-radius: 10px; padding: 6px 10px;
                            selection-background-color: {T.ACCENT};
                            selection-color: {T.BG}; }}
    QLineEdit:focus, QComboBox:focus, QAbstractSpinBox:focus {{
                            border-color: {T.ACCENT}; }}
    QLineEdit:disabled, QComboBox:disabled, QAbstractSpinBox:disabled {{
                            color: {T.FAINT}; }}
    QLineEdit#search {{ border-radius: 17px; padding: 8px 12px 8px 6px; }}
    QComboBox QLineEdit {{ background: transparent; border: none; padding: 0; }}
    QPlainTextEdit, QTextEdit, QTextBrowser {{ background: {T.PANEL};
                            color: {T.TEXT}; border: 1px solid {fedge};
                            border-radius: 12px; padding: 6px;
                            selection-background-color: {T.ACCENT};
                            selection-color: {T.BG}; }}
    QComboBox QAbstractItemView {{ background: {T.PANEL}; color: {T.TEXT};
                                   border: 1px solid {T.LINE};
                                   selection-background-color: {T.ACCENT_BG};
                                   selection-color: {T.TEXT};
                                   outline: 0; padding: 4px; }}
    QComboBox::drop-down {{ subcontrol-origin: padding;
                            subcontrol-position: center right;
                            width: 26px; border: none; }}
    QComboBox::down-arrow {{ image: {down}; width: 12px; height: 12px;
                             margin-right: 8px; }}
    QAbstractSpinBox::up-button, QAbstractSpinBox::down-button {{
                             width: 22px; border: none;
                             background: transparent; }}
    QAbstractSpinBox::up-button:hover, QAbstractSpinBox::down-button:hover {{
                             background: {tl_h}; border-radius: 6px; }}
    QAbstractSpinBox::up-arrow {{ image: {up}; width: 11px; height: 11px; }}
    QAbstractSpinBox::down-arrow {{ image: {down}; width: 11px;
                                    height: 11px; }}

    QFrame#card {{ background: {T.PANEL}; border: 1px solid {edge};
                   border-radius: 16px; }}
    QFrame#hline {{ border: 0; border-top: 1px solid {T.LINE_SOFT};
                    max-height: 1px; }}

    QPushButton#cancelbtn {{ background: {tl}; color: {T.TEXT};
                             border: 1px solid {edge};
                             border-radius: 10px; padding: 7px 16px; }}
    QPushButton#cancelbtn:hover {{ background: {tl_h}; }}

    QCheckBox {{ color: {T.TEXT}; spacing: 8px; background: transparent; }}
    QCheckBox::indicator {{ width: 16px; height: 16px;
                            border: 1.5px solid {T.FAINT};
                            border-radius: 5px; background: transparent; }}
    QCheckBox::indicator:hover {{ border-color: {T.ACCENT}; }}
    QCheckBox::indicator:checked {{ background: {T.ACCENT};
                                    border-color: {T.ACCENT};
                                    image: {check}; }}

    QToolButton {{ color: {T.DIM}; padding: 6px 8px; border-radius: 10px;
                   border: none; background: transparent; }}
    QToolButton:hover {{ background: {T.HOVER}; color: {T.TEXT}; }}
    QToolButton::menu-indicator {{ image: none; }}
    QToolButton#topaction {{ color: {T.TEXT}; background: {tl};
        border: 1px solid {edge}; border-radius: 12px; padding: 8px 13px; }}
    QToolButton#topaction:hover {{ background: {tl_h}; }}
    /* čtení z rádia = zelený nádech, zápis = červený */
    QToolButton#topaction[tint="read"] {{ background: {rd}; color: {T.OK};
        font-weight: 600; }}
    QToolButton#topaction[tint="read"]:hover {{ background: {rd_h}; }}
    QToolButton#topaction[tint="write"] {{ background: {wr}; color: {T.ERROR};
        font-weight: 600; }}
    QToolButton#topaction[tint="write"]:hover {{ background: {wr_h}; }}
    QToolButton#topaction[unsaved="true"] {{ background: {T.ACCENT_BG};
        color: {T.ACCENT}; }}
    QToolButton#navtoggle {{ padding: 7px; }}
    QToolButton#winctrl, QToolButton#winclose {{ color: {T.DIM};
        padding: 6px 11px; font-size: 13px; }}
    QToolButton#winctrl:hover {{ background: {T.HOVER}; color: {T.TEXT}; }}
    QToolButton#winclose:hover {{ background: {T.ERROR}; color: #ffffff; }}

    QMenu {{ background: {T.PANEL}; color: {T.TEXT};
             border: 1px solid {T.LINE}; padding: 5px; }}
    QMenu::item {{ padding: 8px 22px 8px 14px; border-radius: 8px; }}
    QMenu::item:selected {{ background: {T.ACCENT_BG}; }}
    QMenu::item:disabled {{ color: {T.FAINT}; }}
    QMenu::separator {{ height: 1px; background: {T.LINE_SOFT};
                        margin: 4px 8px; }}

    QStatusBar {{ background: {T.BG}; color: {T.DIM}; border: none; }}
    QStatusBar QLabel {{ color: {T.DIM}; font-size: 12px; padding: 0 8px; }}
    QStatusBar::item {{ border: none; }}

    QScrollBar:vertical {{ background: transparent; width: 10px; margin: 0; }}
    QScrollBar::handle:vertical {{ background: {T.LINE}; margin: 1px;
                                   border-radius: 4px; min-height: 30px; }}
    QScrollBar::handle:vertical:hover {{ background: {T.ACCENT}; }}
    QScrollBar:horizontal {{ background: transparent; height: 10px;
                             margin: 0; }}
    QScrollBar::handle:horizontal {{ background: {T.LINE}; margin: 1px;
                                     border-radius: 4px; min-width: 30px; }}
    QScrollBar::handle:horizontal:hover {{ background: {T.ACCENT}; }}
    QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
    QScrollBar::add-page, QScrollBar::sub-page {{ background: none; }}

    /* ukazatel probíhající komunikace – rostoucí čára podle procent */
    QProgressBar#commbar {{ background: {T.LINE}; border: none;
                            border-radius: 4px; }}
    QProgressBar#commbar::chunk {{ border-radius: 4px;
                                   background: {T.ACCENT}; }}
    /* neurčitá fáze (handshake): posuvný blok, ne plná výplň */
    QProgressBar#commbar[busy="true"]::chunk {{ width: 36px; }}
    QLabel#commbusy {{ color: {T.ACCENT}; font-size: 12px; font-weight: 700; }}

    /* Nastavení rádia – skupiny k rozbalení */
    QFrame#rcfgcard {{ background: {T.PANEL}; border: 1px solid {edge};
                       border-radius: 16px; }}
    QToolButton#foldhead {{ font-size: 14px; font-weight: 600;
                       color: {T.TEXT}; padding: 11px 12px;
                       border-radius: 12px; text-align: left; }}
    QToolButton#foldhead:checked {{ color: {T.ACCENT}; }}
    QLabel#rcfghdr {{ font-size: 14px; font-weight: 700; color: {T.ACCENT};
                      padding-bottom: 2px; }}
    QLabel#rcfgsub {{ font-weight: 600; color: {T.ACCENT}; margin-top: 6px; }}
    """
