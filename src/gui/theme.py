# -*- coding: utf-8 -*-
"""theme.py - 配色與 Qt 樣式表（QSS，寫法類似網頁的 CSS）。要換顏色只改這裡。"""

import os
import tempfile

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QPainter, QPalette, QPixmap, QPolygonF

BG = "#16171b"
SURFACE = "#1d1e23"
SURFACE_2 = "#25262d"
BORDER = "#2f3139"
TEXT = "#e3e4e8"
MUTED = "#868a96"
FAINT = "#5b5e68"
ACCENT = "#7b93ff"
GREEN = "#5cc48b"
RED = "#e5706b"
AMBER = "#dba653"

# 狀態等級 → 顏色（狀態列、日誌、側邊欄圓點共用）
LEVEL_COLORS = {
    "info": MUTED,
    "ok": GREEN,
    "warn": AMBER,
    "error": RED,
    "rec": RED,
    "play": ACCENT,
}

QSS = f"""
* {{
    font-family: "Microsoft JhengHei UI", "Segoe UI";
    font-size: 10pt;
    color: {TEXT};
}}
QMainWindow, QDialog, QWidget#Page, QScrollArea, QWidget#ScrollBody {{ background: {BG}; }}
QLabel {{ background: transparent; }}
QLabel#PageTitle {{ font-size: 16pt; font-weight: 600; }}
QLabel#PageSubtitle, QLabel#Hint {{ color: {MUTED}; }}
QLabel#Hint {{ font-size: 9pt; }}
QLabel#CardTitle {{ color: {MUTED}; font-size: 9pt; font-weight: 600; }}
QLabel#Big {{ font-size: 12pt; }}

QWidget#Sidebar {{ background: {SURFACE}; border-right: 1px solid {BORDER}; }}
QLabel#AppName {{ font-size: 12pt; font-weight: 700; color: {TEXT}; }}
QListWidget#Nav {{ background: transparent; border: none; outline: 0; }}
QListWidget#Nav::item {{ padding: 9px 10px; margin: 1px 8px; border-radius: 6px; color: {MUTED}; }}
QListWidget#Nav::item:hover:!selected {{ background: {SURFACE_2}; }}
QListWidget#Nav::item:selected {{ background: {SURFACE_2}; color: {TEXT}; }}

QListWidget#TrackList {{ background: #18191e; border: 1px solid {BORDER}; border-radius: 6px; outline: 0; padding: 4px; }}
QListWidget#TrackList::item {{ padding: 6px 8px; border-radius: 5px; color: {TEXT}; }}
QListWidget#TrackList::item:hover {{ background: {SURFACE_2}; }}
QListWidget#TrackList::item:selected {{ background: #2c3350; color: {TEXT}; }}
QListWidget#TrackList::item:disabled {{ color: {FAINT}; }}

QFrame#Card {{ background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 10px; }}

QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox {{
    background: {SURFACE_2}; border: 1px solid {BORDER}; border-radius: 6px;
    padding: 4px 8px; min-height: 20px; selection-background-color: {ACCENT};
}}
QAbstractSpinBox::up-button, QAbstractSpinBox::down-button {{ width: 0; border: none; }}
QComboBox::drop-down {{ border: none; width: 26px; }}
QComboBox::down-arrow {{ image: url(__ARROW__); width: 10px; height: 6px; margin-right: 8px; }}
QPushButton[variant="link"] {{ background: transparent; border: none; color: {MUTED}; padding: 2px 6px; }}
QPushButton[variant="link"]:hover {{ color: {ACCENT}; }}
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus {{ border-color: {ACCENT}; }}
QLineEdit:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled {{ color: {FAINT}; }}
QLineEdit[invalid="true"], QComboBox[invalid="true"] {{ border-color: {RED}; }}
QFrame#RuleRow {{ background: #202127; border: 1px solid {BORDER}; border-radius: 8px; }}
QFrame#RuleRow:hover {{ background: {SURFACE_2}; }}
QFrame#RuleRow[invalid="true"] {{ border-color: #6b3a3a; }}
QComboBox QAbstractItemView {{ background: {SURFACE_2}; border: 1px solid {BORDER}; selection-background-color: {ACCENT}; }}

QPushButton {{
    background: {SURFACE_2}; border: 1px solid {BORDER}; border-radius: 6px; padding: 6px 14px;
}}
QPushButton:hover {{ border-color: #444754; }}
QPushButton:pressed {{ background: {BORDER}; }}
QPushButton:disabled {{ color: {FAINT}; }}
QPushButton[variant="primary"] {{ background: {ACCENT}; border-color: {ACCENT}; color: #0f1220; font-weight: 600; }}
QPushButton[variant="primary"]:hover {{ background: #91a5ff; }}
QPushButton[variant="primary"]:disabled {{ background: {SURFACE_2}; border-color: {BORDER}; color: {FAINT}; }}
QPushButton[variant="active"] {{ background: transparent; border-color: {RED}; color: {RED}; font-weight: 600; }}
QPushButton[variant="ghost"] {{ background: transparent; border: none; color: {MUTED}; padding: 4px 8px; }}
QPushButton[variant="ghost"]:hover {{ color: {TEXT}; }}

QCheckBox {{ spacing: 8px; background: transparent; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border-radius: 4px; border: 1px solid #4a4d58; background: {SURFACE_2}; }}
QCheckBox::indicator:checked {{ background: {ACCENT}; border-color: {ACCENT}; }}

QTableWidget {{
    background: {SURFACE}; border: none; gridline-color: transparent;
    selection-background-color: {SURFACE_2}; selection-color: {TEXT}; alternate-background-color: #202127;
}}
QTableWidget::item {{ padding: 4px 6px; border-bottom: 1px solid {BORDER}; }}
QHeaderView::section {{
    background: {SURFACE}; color: {MUTED}; border: none; border-bottom: 1px solid {BORDER};
    padding: 6px; font-size: 9pt; font-weight: 600;
}}

QPlainTextEdit {{
    background: #121317; border: 1px solid {BORDER}; border-radius: 6px;
    font-family: Consolas, "Microsoft JhengHei UI"; font-size: 9pt; color: {MUTED};
}}
QLabel#Preview {{ background: #101114; border: 1px solid {BORDER}; border-radius: 6px; color: {FAINT}; }}

QScrollArea {{ border: none; }}
QScrollBar:vertical {{ background: transparent; width: 8px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: #3a3d47; border-radius: 3px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}

QStatusBar {{ background: {SURFACE}; border-top: 1px solid {BORDER}; }}
QStatusBar QLabel {{ font-size: 9pt; padding: 2px 6px; }}
QStatusBar::item {{ border: none; }}
QCheckBox#BarCheck {{ font-size: 9pt; color: {MUTED}; spacing: 6px; }}
QCheckBox#BarCheck::indicator {{ width: 13px; height: 13px; border-radius: 3px; }}
QSpinBox#BarSpin {{ font-size: 9pt; padding: 1px 6px; min-height: 16px; }}
QToolTip {{ background: {SURFACE_2}; color: {TEXT}; border: 1px solid {BORDER}; padding: 4px; }}
QMessageBox {{ background: {SURFACE}; }}
"""


def apply_theme(app):
    """套用 Fusion 風格 + 深色調色盤 + 樣式表。"""
    app.setStyle("Fusion")
    pal = QPalette()
    for role, color in [
        (QPalette.Window, BG), (QPalette.Base, SURFACE_2), (QPalette.AlternateBase, SURFACE),
        (QPalette.Text, TEXT), (QPalette.WindowText, TEXT), (QPalette.ButtonText, TEXT),
        (QPalette.Button, SURFACE_2), (QPalette.Highlight, ACCENT), (QPalette.HighlightedText, "#0f1220"),
        (QPalette.ToolTipBase, SURFACE_2), (QPalette.ToolTipText, TEXT), (QPalette.PlaceholderText, FAINT),
    ]:
        pal.setColor(role, QColor(color))
    app.setPalette(pal)
    app.setStyleSheet(QSS.replace("__ARROW__", _arrow_image()))


def _arrow_image() -> str:
    """下拉選單箭頭：QSS 無法直接畫三角形，啟動時產生一張小 PNG 放在暫存資料夾。"""
    path = os.path.join(tempfile.gettempdir(), "gamehack_arrow.png").replace("\\", "/")
    pm = QPixmap(20, 12)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(MUTED))
    p.drawPolygon(QPolygonF([QPointF(2, 2), QPointF(18, 2), QPointF(10, 10)]))
    p.end()
    pm.save(path, "PNG")
    return path
