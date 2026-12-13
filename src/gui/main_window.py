# -*- coding: utf-8 -*-
"""main_window.py - 主視窗：左側導覽、右側分頁、底部狀態列；負責存檔與關閉流程。"""

import logging
import time

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMainWindow, QSpinBox, QStackedWidget, QStatusBar,
    QVBoxLayout, QWidget,
)

from src import HotkeyManager as hkm
from src import applog, common
from src.ConfigManager import ConfigManager
from src.gui import theme
from src.gui.keyboard_page import KeyboardPage
from src.gui.match_page import MatchPage
from src.gui.mouse_page import MousePage
from src.gui.position_page import PositionPage
from src.gui.settings_page import SettingsPage
from src.gui.widgets import Bridge, dot_icon
from src.KeyboardMacro import KeyboardMacro
from src.MatchController import MatchBotController
from src.MouseMacro import MouseMacro
from src.PositionMacro import PositionMacro

STATUS_FADE_MS = 6000
PAGE_IDS = ["mouse", "keyboard", "position", "match", "settings"]   # 和 self.pages 的順序一致
log = logging.getLogger("gamehack.ui")
_LOG_LEVELS = {"error": logging.ERROR, "warn": logging.WARNING}


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("GameHack")
        self.resize(820, 640)
        self.setMinimumSize(720, 520)

        self.config_manager = ConfigManager()
        cfg = self.config_manager.load_config()
        common.sound_enabled = bool(cfg["app_settings"].get("sound_enabled", True))

        # --- 功能模組 ---
        self.bridge = Bridge()
        self.mouse = MouseMacro()
        self.keyboard = KeyboardMacro()
        self.position = PositionMacro()
        self.match = MatchBotController(cfg["image_match_settings"])
        for logic in (self.mouse, self.keyboard, self.position):
            logic.on_status = self.bridge.status.emit
            logic.on_state_changed = self.bridge.state_changed.emit
        self.position.on_position_captured = self.bridge.position_captured.emit
        self.match.on_log = self.bridge.match_log.emit
        self.match.on_result = self.bridge.match_result.emit
        self.match.on_state_changed = self.bridge.state_changed.emit

        # --- 分頁（先全部用設定檔內容建好，之後才開始自動存檔）---
        self.pages = [
            ("滑鼠錄製", MousePage(self.mouse, cfg["mouse_settings"])),
            ("按鍵映射", KeyboardPage(self.keyboard, cfg["keyboard_rules"])),
            ("定點點擊", PositionPage(self.position, cfg["position_rules"])),
            ("圖像定位", MatchPage(self.match, cfg["image_match_settings"])),
            ("設定", SettingsPage(cfg["app_settings"], cfg["hotkey_settings"])),
        ]
        self.mouse_page, self.kb_page, self.pos_page, self.match_page, self.settings_page = [p for _, p in self.pages]
        self._build_layout()

        # --- 訊號連接 ---
        self.bridge.status.connect(self.show_status)
        self.bridge.state_changed.connect(self.refresh_state)
        self.bridge.position_captured.connect(self._on_position_captured)
        self.bridge.match_log.connect(self._on_match_log)
        self.bridge.match_result.connect(self.match_page.on_result)

        self._save_timer = QTimer(self, singleShot=True, interval=500, timeout=self.save_config)
        for _, page in self.pages:
            page.changed.connect(self._save_timer.start)
        self.settings_page.changed.connect(self._apply_app_settings)
        self.settings_page.hotkeys_changed.connect(lambda: self._apply_hotkeys(announce=True))
        self.settings_page.hotkeys_changed.connect(self._save_timer.start)
        self.topmost_chk.setChecked(bool(cfg["app_settings"].get("topmost", False)))
        self.topmost_chk.toggled.connect(self._apply_topmost)
        self.topmost_chk.toggled.connect(self._save_timer.start)

        self._fade_timer = QTimer(self, singleShot=True, timeout=self._fade_status)
        self._close_deadline = None
        # 卡住偵測：介面執行緒每 0.5 秒回報一次還活著
        self.watchdog = applog.FreezeWatchdog()
        self._beat = QTimer(self, interval=500, timeout=self.watchdog.beat)
        self._beat.start()
        self._tick = QTimer(self, interval=1000, timeout=self._update_countdown)
        self._tick.start()
        self._reset_auto_close()
        self._apply_app_settings()
        self._apply_topmost()

        # --- 快捷鍵（全部由 HotkeyManager 註冊，按下時經由 Bridge 回到介面執行緒處理）---
        self.hotkeys = hkm.HotkeyManager()
        self.hotkeys.on_hotkey = self.bridge.hotkey.emit
        self.bridge.hotkey.connect(self._on_hotkey)
        self._apply_hotkeys()
        self.refresh_state()
        self.show_status(self._ready_text(), "info")

    # ---------- 版面 ----------
    def _build_layout(self):
        central = QWidget()
        lay = QHBoxLayout(central)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        sidebar = QWidget()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(176)
        side = QVBoxLayout(sidebar)
        side.setContentsMargins(0, 18, 0, 12)
        name = QLabel("GameHack")
        name.setObjectName("AppName")
        name.setContentsMargins(20, 0, 0, 14)
        side.addWidget(name)

        self.nav = QListWidget()
        self.nav.setObjectName("Nav")
        self.nav.setIconSize(QSize(16, 16))
        self.nav.setFocusPolicy(Qt.NoFocus)
        side.addWidget(self.nav)

        self.stack = QStackedWidget()
        for title, page in self.pages:
            self.nav.addItem(QListWidgetItem(title))
            self.stack.addWidget(page)
        self.nav.currentRowChanged.connect(self.stack.setCurrentIndex)
        self.nav.currentRowChanged.connect(lambda i: log.info("切換到分頁：%s", self.pages[i][0]))
        self.nav.setCurrentRow(0)

        lay.addWidget(sidebar)
        lay.addWidget(self.stack, 1)
        self.setCentralWidget(central)

        bar = QStatusBar()
        bar.setSizeGripEnabled(False)
        self.status_label = QLabel()
        # 視窗置頂放在狀態列右側，隨時可以開關（會存檔）
        self.topmost_chk = QCheckBox("置頂")
        self.topmost_chk.setObjectName("BarCheck")
        self.topmost_chk.setToolTip("讓這個視窗永遠在其他視窗（包括遊戲視窗）上面")
        bar_sep = QLabel("｜")
        bar_sep.setStyleSheet(f"color: {theme.BORDER};")
        # 自動關閉也放在狀態列右側（這一組設定不存檔，每次開啟恢復預設）
        self.auto_close_chk = QCheckBox("自動關閉")
        self.auto_close_chk.setObjectName("BarCheck")
        self.auto_close_chk.setChecked(True)
        self.auto_close_chk.setToolTip("時間到會正常存檔並關閉程式。此設定不會存檔，每次開啟恢復預設。")
        self.minutes_spin = QSpinBox()
        self.minutes_spin.setObjectName("BarSpin")
        self.minutes_spin.setRange(1, 1440)
        self.minutes_spin.setValue(1)
        self.minutes_spin.setSuffix(" 分")
        self.minutes_spin.setFixedWidth(64)
        self.countdown_label = QLabel()
        self.countdown_label.setStyleSheet(f"color: {theme.FAINT};")
        self.countdown_label.setMinimumWidth(42)
        self.auto_close_chk.toggled.connect(self._reset_auto_close)
        self.minutes_spin.valueChanged.connect(self._reset_auto_close)
        bar.addWidget(self.status_label, 1)
        bar.addPermanentWidget(self.topmost_chk)
        bar.addPermanentWidget(bar_sep)
        bar.addPermanentWidget(self.auto_close_chk)
        bar.addPermanentWidget(self.minutes_spin)
        bar.addPermanentWidget(self.countdown_label)
        self.setStatusBar(bar)

    # ---------- 狀態 ----------
    def show_status(self, text: str, level: str = "info"):
        log.log(_LOG_LEVELS.get(level, logging.INFO), "[狀態] %s", text)
        color = theme.LEVEL_COLORS.get(level, theme.MUTED)
        self.status_label.setText(text)
        self.status_label.setStyleSheet(f"color: {color};")
        # 錄製/播放中保持顯示；一般訊息幾秒後淡成灰色
        if level in ("rec", "play"):
            self._fade_timer.stop()
        else:
            self._fade_timer.start(STATUS_FADE_MS)

    def _fade_status(self):
        self.status_label.setStyleSheet(f"color: {theme.FAINT};")

    def refresh_state(self):
        blank = dot_icon("#00000000")
        for i, (_, page) in enumerate(self.pages):
            if hasattr(page, "refresh_state"):
                page.refresh_state()
            color = page.status_color() if hasattr(page, "status_color") else None
            self.nav.item(i).setIcon(dot_icon(color) if color else blank)

    # ---------- 快捷鍵 ----------
    def _apply_hotkeys(self, announce: bool = False):
        s = self.settings_page.get_hotkeys()
        failed = self.hotkeys.apply(s["keys"])
        labels = {a: hkm.label(k) for a, k in s["keys"].items()}
        for page in (self.mouse_page, self.pos_page, self.match_page):
            page.set_hotkeys(labels)
        self.kb_page.set_hotkeys(labels, s["keys"])
        self.mouse.key_hint = {"record": labels["mouse_record"], "play": labels["mouse_play"]}
        if failed:
            self.show_status("這些快捷鍵無法註冊：" + "、".join(hkm.label(k) for k in failed), "error")
        elif announce:
            self.show_status(self._ready_text().replace("就緒", "快捷鍵已更新", 1), "ok")

    def _ready_text(self) -> str:
        keys = self.settings_page.get_hotkeys()["keys"]
        parts = [f"{hkm.label(keys[a])} {name}" for a, name in
                 (("mouse_record", "錄製"), ("mouse_play", "播放"), ("position_capture", "抓座標")) if keys[a]]
        return "就緒" + ("・" + "　".join(parts) if parts else "")

    def _on_hotkey(self, key: str):
        s = self.settings_page.get_hotkeys()
        actions = hkm.active_actions(s["keys"], s["page_only"], key, PAGE_IDS[self.stack.currentIndex()])
        log.info("快捷鍵 %s → %s", key, actions or "（目前分頁沒有對應的功能）")
        run = {
            "mouse_record": self.mouse.toggle_recording,
            "mouse_play": self.mouse.toggle_playback,
            "keyboard_toggle": self.keyboard.toggle,
            "position_toggle": self.pos_page._toggle,
            "position_capture": self.position.capture_position,
            "match_toggle": self.match_page._toggle_listen,
        }
        for a in actions:
            try:
                run[a]()
            except Exception:
                log.exception("執行快捷鍵動作 %s 失敗", a)

    def _on_position_captured(self, x, y):
        self.pos_page.set_position(x, y)
        self.show_status(f"已抓取座標 ({x}, {y})", "ok")

    def _on_match_log(self, text, level):
        if level not in ("ok", "warn", "error"):   # 這三種會經過 show_status 記錄，避免重複
            log.info("[圖像定位] %s", text)
        self.match_page.append_log(text, level)
        if level in ("ok", "warn", "error"):
            self.show_status(text, level)

    # ---------- 設定 ----------
    def _apply_app_settings(self):
        s = self.settings_page.get_config()
        common.sound_enabled = s["sound_enabled"]

    def _apply_topmost(self, *_):
        on = self.topmost_chk.isChecked()
        if bool(self.windowFlags() & Qt.WindowStaysOnTopHint) != on:
            self.setWindowFlag(Qt.WindowStaysOnTopHint, on)
            self.show()   # 改視窗旗標後 Qt 會把視窗藏起來，要再顯示一次
        log.info("視窗置頂：%s", "開" if on else "關")

    def _reset_auto_close(self, *_):
        on = self.auto_close_chk.isChecked()
        self.minutes_spin.setEnabled(on)
        self._close_deadline = time.monotonic() + self.minutes_spin.value() * 60 if on else None
        self._update_countdown()

    def _update_countdown(self):
        if self._close_deadline is None:
            self.countdown_label.setText("")
            return
        left = int(self._close_deadline - time.monotonic())
        if left <= 0:
            self._close_deadline = None
            log.info("自動關閉時間到")
            self.close()
            return
        self.countdown_label.setText(f"{left // 60}:{left % 60:02d}")

    def save_config(self):
        self.config_manager.save_config({
            "app_settings": {**self.settings_page.get_config(), "topmost": self.topmost_chk.isChecked()},
            "mouse_settings": self.mouse_page.get_config(),
            "keyboard_rules": self.kb_page.get_config(),
            "hotkey_settings": self.settings_page.get_hotkeys(),
            "position_rules": self.pos_page.get_config(),
            "image_match_settings": self.match_page.get_config(),
        })

    # ---------- 關閉 ----------
    def closeEvent(self, event):
        """手動關閉和自動關閉都走這裡：存檔、停止所有功能、放開所有按住的滑鼠鍵。"""
        log.info("關閉程式")
        self._save_timer.stop()
        self._tick.stop()
        self._beat.stop()
        self.watchdog.stop()
        self.save_config()
        for action in (self.mouse.shutdown, self.keyboard.shutdown, self.position.stop,
                       self.hotkeys.stop, self.match.stop_hotkey_listener):
            try:
                action()
            except Exception as e:
                log.exception("關閉時發生錯誤：%s", e)
        event.accept()
        QApplication.quit()   # main.py 關掉了「最後一個視窗關閉就結束」，這裡明確結束
