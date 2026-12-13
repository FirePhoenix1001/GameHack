# -*- coding: utf-8 -*-
"""widgets.py - 各分頁共用的介面元件。"""

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea, QSizePolicy, QVBoxLayout, QWidget,
)


class Bridge(QObject):
    """
    背景執行緒 → 介面執行緒的橋樑。
    功能模組的 callback 可能在任何執行緒被呼叫，這裡一律轉成 Qt 訊號（Signal），
    Qt 會自動把它排到介面執行緒執行，所以不會有 Tkinter 那種跨執行緒改介面的問題。
    """
    status = Signal(str, str)          # 文字, 等級
    state_changed = Signal()
    position_captured = Signal(int, int)
    hotkey = Signal(str)               # 快捷鍵被按下（按鍵名稱）
    match_log = Signal(str, str)
    match_result = Signal(object, object)


def set_variant(button: QPushButton, variant: str):
    """切換按鈕樣式（對應 theme.py 裡的 QPushButton[variant=...]）。"""
    button.setProperty("variant", variant)
    button.style().unpolish(button)
    button.style().polish(button)


def set_invalid(widget: QWidget, invalid: bool, tip: str = ""):
    widget.setProperty("invalid", "true" if invalid else "false")
    widget.setToolTip(tip if invalid else "")
    widget.style().unpolish(widget)
    widget.style().polish(widget)


def button(text: str, variant: str = "", slot=None) -> QPushButton:
    btn = QPushButton(text)
    btn.setCursor(Qt.PointingHandCursor)
    if variant:
        btn.setProperty("variant", variant)
    if slot:
        btn.clicked.connect(slot)
    return btn


def dot_icon(color: str, size: int = 8) -> QIcon:
    """側邊欄用的小圓點。"""
    pm = QPixmap(size * 2, size * 2)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(color))
    p.drawEllipse(size // 2, size // 2, size, size)
    p.end()
    return QIcon(pm)


def hint(text: str) -> QLabel:
    lbl = QLabel(text)
    lbl.setObjectName("Hint")
    lbl.setWordWrap(True)
    return lbl


class Card(QFrame):
    """有標題的圓角區塊。內容放在 self.body（QVBoxLayout）。"""

    def __init__(self, title: str = "", parent=None):
        super().__init__(parent)
        self.setObjectName("Card")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 12, 16, 14)
        outer.setSpacing(10)
        if title:
            head = QHBoxLayout()
            lbl = QLabel(title)
            lbl.setObjectName("CardTitle")
            head.addWidget(lbl)
            head.addStretch()
            self.header = head
            outer.addLayout(head)
        else:
            self.header = None
        self.body = QVBoxLayout()
        self.body.setSpacing(10)
        outer.addLayout(self.body)


def row(*widgets, stretch_at_end=True, spacing=8) -> QHBoxLayout:
    lay = QHBoxLayout()
    lay.setSpacing(spacing)
    for w in widgets:
        if isinstance(w, int):
            lay.addSpacing(w)
        elif w is None:
            lay.addStretch()
        elif isinstance(w, QWidget):
            lay.addWidget(w)
        else:
            lay.addLayout(w)
    if stretch_at_end:
        lay.addStretch()
    return lay


def field_label(text: str, width: int = 72) -> QLabel:
    lbl = QLabel(text)
    lbl.setFixedWidth(width)
    lbl.setStyleSheet("color: #868a96;")
    return lbl


class Page(QWidget):
    """分頁骨架：上方標題 + 副標題，下方可捲動的內容區（self.content）。"""

    def __init__(self, title: str, subtitle: str = "", parent=None):
        super().__init__(parent)
        self.setObjectName("Page")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        body = QWidget()
        body.setObjectName("ScrollBody")
        scroll.setWidget(body)
        outer.addWidget(scroll)

        self.content = QVBoxLayout(body)
        self.content.setContentsMargins(28, 22, 28, 22)
        self.content.setSpacing(14)

        t = QLabel(title)
        t.setObjectName("PageTitle")
        self.content.addWidget(t)
        if subtitle:
            s = QLabel(subtitle)
            s.setObjectName("PageSubtitle")
            s.setWordWrap(True)
            self.content.addWidget(s)
        self.content.addSpacing(4)

    def finish(self, stretch: bool = True):
        if stretch:
            self.content.addStretch()


def expanding(widget: QWidget) -> QWidget:
    widget.setSizePolicy(QSizePolicy.Expanding, widget.sizePolicy().verticalPolicy())
    return widget
