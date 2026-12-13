# -*- coding: utf-8 -*-
"""
region_picker.py - 全螢幕框選工具（Qt 版）。
在游標所在的螢幕上蓋一層半透明遮罩，拖曳框選後回傳「實體像素」座標，可直接給 mss 截圖使用。
"""

import ctypes
import logging
import time
from typing import Optional

import keyboard
from PySide6.QtCore import QEventLoop, QPoint, QRect, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QCursor, QFont, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import QApplication, QLabel, QSpinBox, QWidget

from src.gui import theme

log = logging.getLogger(__name__)
IDLE_TIMEOUT_MS = 60_000   # 這麼久沒有任何滑鼠動作就自動取消，避免遮罩一直蓋著螢幕


class RegionPicker(QWidget):
    _global_cancel = Signal()   # 全域 Esc（從 keyboard 套件的執行緒發出，經由訊號回到介面執行緒）

    def __init__(self, title: str):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setCursor(Qt.CrossCursor)
        self.setMouseTracking(True)
        self.title = title
        self.screen_ = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        self.setGeometry(self.screen_.geometry())
        self._start: Optional[QPoint] = None
        self._cur: Optional[QPoint] = None
        self._hover = QPoint(-1, -1)
        self._result = None
        self._done = False
        self._loop = QEventLoop()
        self._esc_hook = None
        self._idle = QTimer(self, singleShot=True, interval=IDLE_TIMEOUT_MS,
                            timeout=lambda: self._finish(None, "閒置過久，自動取消"))
        self._global_cancel.connect(lambda: self._finish(None, "按下 Esc"))

    def pick(self) -> Optional[dict]:
        """顯示遮罩並等待使用者完成框選。取消回傳 None。"""
        log.info("開啟框選遮罩「%s」，螢幕 %s，縮放 %.2f", self.title, self.screen_.geometry(),
                 self.screen_.devicePixelRatio())
        self.show()
        self.raise_()
        self.activateWindow()
        try:
            # 把遮罩帶到最前面並取得鍵盤焦點（主視窗剛被隱藏時，Windows 不一定會自動給焦點）
            ctypes.windll.user32.SetForegroundWindow(int(self.winId()))
        except Exception:
            log.exception("SetForegroundWindow 失敗")
        try:
            # 全域 Esc：就算遮罩沒拿到鍵盤焦點也能取消
            self._esc_hook = keyboard.add_hotkey("esc", self._global_cancel.emit)
        except Exception:
            log.exception("註冊全域 Esc 失敗")
        self._idle.start()
        self._loop.exec()
        return self._result

    def _finish(self, result, reason: str = ""):
        if self._done:
            return
        self._done = True
        self._idle.stop()
        if self._esc_hook is not None:
            try:
                keyboard.remove_hotkey(self._esc_hook)
            except Exception:
                pass
        log.info("框選結束：%s %s", result, reason)
        self._result = result
        self.close()
        self._loop.quit()

    def _to_physical(self, rect: QRect) -> dict:
        """
        Qt 的座標是「邏輯像素」（已除以縮放比例），截圖要的是「實體像素」。
        Qt 在 Windows 上以螢幕左上角為原點縮放，所以：實體 = 螢幕原點 + (邏輯 - 螢幕原點) × 縮放比例。
        """
        geo = self.screen_.geometry()
        dpr = self.screen_.devicePixelRatio()
        x = geo.x() + rect.x() * dpr
        y = geo.y() + rect.y() * dpr
        return {"x": round(x), "y": round(y), "width": round(rect.width() * dpr), "height": round(rect.height() * dpr)}

    def _rect(self) -> QRect:
        return QRect(self._start, self._cur).normalized()

    # ---------- 事件 ----------
    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self._finish(None, "按下 Esc")

    def mousePressEvent(self, e):
        self._idle.start()
        if e.button() == Qt.RightButton:
            self._finish(None, "按下右鍵")
        elif e.button() == Qt.LeftButton:
            self._start = self._cur = e.position().toPoint()
            self.update()

    def mouseMoveEvent(self, e):
        self._hover = e.position().toPoint()
        self._idle.start()
        if self._start is not None:
            self._cur = self._hover
        self.update()

    def mouseReleaseEvent(self, e):
        if e.button() != Qt.LeftButton or self._start is None:
            return
        self._cur = e.position().toPoint()
        r = self._rect()
        self._finish(self._to_physical(r) if r.width() >= 5 and r.height() >= 5 else None,
                     "放開左鍵" if r.width() >= 5 and r.height() >= 5 else "範圍太小")

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor(0, 0, 0, 110))

        accent = QColor(theme.ACCENT)
        if self._start is not None:
            r = self._rect()
            p.setCompositionMode(QPainter.CompositionMode_Clear)
            p.fillRect(r, Qt.transparent)
            p.setCompositionMode(QPainter.CompositionMode_SourceOver)
            p.fillRect(r, QColor(255, 255, 255, 12))  # 保留一點點顏色，否則透明區域收不到滑鼠事件
            p.setPen(QPen(accent, 1.5))
            p.drawRect(r)
            phys = self._to_physical(r)
            label = f"{phys['width']} × {phys['height']}"
            p.setFont(QFont("Segoe UI", 9))
            p.setPen(QColor(theme.TEXT))
            p.drawText(r.x(), max(14, r.y() - 6), label)
        elif self._hover.x() >= 0:
            p.setPen(QPen(QColor(255, 255, 255, 60), 1, Qt.DashLine))
            p.drawLine(0, self._hover.y(), self.width(), self._hover.y())
            p.drawLine(self._hover.x(), 0, self._hover.x(), self.height())

        # 頂部說明
        p.setFont(QFont("Microsoft JhengHei UI", 11))
        p.setPen(QColor(theme.TEXT))
        p.drawText(QRect(0, 24, self.width(), 30), Qt.AlignCenter,
                   f"{self.title}　・　拖曳框選，放開完成　・　Esc 或右鍵取消")


_picking = False


def pick_region(window: QWidget, title: str) -> Optional[dict]:
    """
    讓使用者框選螢幕區域。框選期間把所有顯示中的視窗變成完全透明，避免被框進畫面。
    注意：不能用 hide() 隱藏視窗，因為正在 exec() 的對話框一被隱藏，就等於按了「取消」。
    """
    global _picking
    if _picking:          # 避免連點「框選」開出兩層遮罩
        return None
    _picking = True
    shown = [(w, w.windowOpacity()) for w in QApplication.topLevelWidgets() if w.isVisible()]
    for w, _ in shown:
        w.setWindowOpacity(0.0)
    QApplication.processEvents()
    time.sleep(0.15)
    try:
        return RegionPicker(title).pick()
    except Exception:
        log.exception("框選時發生錯誤")
        return None
    finally:
        for w, opacity in shown:
            w.setWindowOpacity(opacity)
        window.raise_()
        window.activateWindow()
        _picking = False


class RegionEditor:
    """一組 X / Y / W / H 輸入框。"""

    def __init__(self, data: dict, on_change):
        self.spins = {}
        for key, lo, hi in (("x", -20000, 20000), ("y", -20000, 20000), ("width", 1, 20000), ("height", 1, 20000)):
            s = QSpinBox()
            s.setRange(lo, hi)
            s.setValue(int(data.get(key, lo if lo > 0 else 0)))
            s.setFixedWidth(64)
            s.setButtonSymbols(QSpinBox.NoButtons)
            s.setAlignment(Qt.AlignCenter)
            s.valueChanged.connect(on_change)
            self.spins[key] = s

    def widgets(self):
        out = []
        for key, label in (("x", "X"), ("y", "Y"), ("width", "寬"), ("height", "高")):
            lbl = QLabel(label)
            lbl.setStyleSheet(f"color: {theme.MUTED};")
            out += [lbl, self.spins[key]]
        return out

    def get(self) -> dict:
        return {k: s.value() for k, s in self.spins.items()}

    def set(self, reg: dict):
        for k, s in self.spins.items():
            s.blockSignals(True)
            s.setValue(int(reg[k]))
            s.blockSignals(False)
