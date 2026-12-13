# -*- coding: utf-8 -*-
"""mouse_page.py - 滑鼠錄製分頁：錄製與播放（含播放設定）、軌跡庫（含新增運動軌跡的彈出視窗）。"""

import logging

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox, QDoubleSpinBox, QFrame, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QSpinBox,
)

from src import MotionGenerator, TrackLibrary
from src.gui import theme
from src.gui.generator_dialog import GeneratorDialog
from src.gui.widgets import Card, Page, button, field_label, hint, row, set_variant

log = logging.getLogger("gamehack.ui")


class MousePage(Page):
    changed = Signal()

    def __init__(self, logic, settings: dict, parent=None):
        super().__init__("滑鼠錄製", "錄下滑鼠移動與點擊，或產生固定的運動軌跡，再照樣重播。在遊戲裡也可以直接用熱鍵操作。", parent)
        self.hk = {"mouse_record": "F10", "mouse_play": "F9"}
        self.logic = logic

        self.last_spec = MotionGenerator.normalize(settings.get("generator", {}))  # 彈出視窗上次的參數
        self._build_player(settings)
        self._build_library()
        self.finish()

        self._apply_settings()
        self.reload_library()
        self.refresh_state()

    # ================= 錄製與播放 =================
    def _build_player(self, settings: dict):
        card = Card("錄製與播放")
        self.state_label = QLabel()
        self.state_label.setObjectName("Big")
        self.detail_label = hint("")
        card.body.addWidget(self.state_label)
        card.body.addWidget(self.detail_label)

        self.rec_btn = button("", slot=self.logic.toggle_recording)
        self.play_btn = button("", slot=self.logic.toggle_playback)
        for b in (self.rec_btn, self.play_btn):
            b.setMinimumWidth(150)
        card.body.addLayout(row(self.rec_btn, self.play_btn))

        line = QFrame()
        line.setFrameShape(QFrame.HLine)
        line.setStyleSheet(f"color: {theme.BORDER};")
        card.body.addWidget(line)
        self._build_options(card, settings)
        self.content.addWidget(card)

    # ================= 運動軌跡彈出視窗 =================
    def _open_generator(self, spec=None, name: str = "", editing: bool = False):
        log.info("開啟運動軌跡視窗（%s）", f"編輯「{name}」" if editing else "新增")
        dlg = GeneratorDialog(self.window(), spec or self.last_spec, name, editing)
        if not dlg.exec():
            log.info("運動軌跡視窗：取消")
            return
        spec, name = dlg.spec(), dlg.name()
        log.info("運動軌跡視窗：套用 名稱=%r 參數=%s", name, spec)
        self.last_spec = spec
        self.changed.emit()
        if name:
            overwrite_ok = editing and name == self._editing_name
            if TrackLibrary.exists(name) and not overwrite_ok and QMessageBox.question(
                    self, "覆蓋軌跡", f"「{name}」已經存在，要覆蓋嗎？") != QMessageBox.Yes:
                return
            try:
                TrackLibrary.save_track(name, pattern=spec)
            except OSError as e:
                self.logic._status(f"儲存失敗：{e}", "error")
                return
            self.reload_library(select=name)
        if self.logic.set_pattern(spec, name):
            self.logic._status(f"目前軌跡：{MotionGenerator.describe(spec)}{self._play_tip()}", "ok")
        else:
            self.logic._status("播放或錄製中，已儲存但沒有切換目前軌跡", "warn")

    def _edit_selected(self):
        name = self._selected_name()
        if not name:
            return
        try:
            data = TrackLibrary.load_track(name)
        except Exception as e:
            self.logic._status(f"讀取失敗：{e}", "error")
            return
        if "pattern" not in data:
            self.logic._status("錄製的軌跡沒有參數可以編輯，只有產生的運動軌跡可以編輯", "warn")
            return
        self._editing_name = name
        try:
            self._open_generator(data["pattern"], name, editing=True)
        finally:
            self._editing_name = None

    # ================= 軌跡庫 =================
    def _build_library(self):
        card = Card("軌跡庫")
        self._editing_name = None
        self.new_btn = button("＋ 新增運動軌跡", slot=lambda: self._open_generator())
        self.new_btn.setToolTip("橢圓、垂直、水平、區塊內隨機運動")
        card.header.addWidget(self.new_btn)
        self.track_list = QListWidget()
        self.track_list.setObjectName("TrackList")
        self.track_list.setMinimumHeight(150)
        self.track_list.itemDoubleClicked.connect(lambda _: self._load_selected())
        card.body.addWidget(self.track_list)

        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("輸入名稱")
        self.name_edit.setFixedWidth(200)
        self.name_edit.returnPressed.connect(self._save_current)
        self.save_btn = button("儲存目前軌跡", slot=self._save_current)
        self.load_btn = button("載入", "primary", slot=self._load_selected)
        self.delete_btn = button("刪除", "link", slot=self._delete_selected)
        self.edit_btn = button("編輯", "link", slot=self._edit_selected)
        card.body.addLayout(row(self.name_edit, self.save_btn, None, self.delete_btn, self.edit_btn,
                                self.load_btn, stretch_at_end=False))
        card.body.addWidget(hint("雙擊清單項目也可以載入。「編輯」可以修改產生的運動軌跡。"
                                 "軌跡存在程式旁邊的 tracks 資料夾，可以直接複製給別台電腦。"))
        self.content.addWidget(card)

    def reload_library(self, select: str = ""):
        self.track_list.clear()
        for t in TrackLibrary.list_tracks():
            item = QListWidgetItem(f"{t['name']}\n{t['summary']}")
            item.setData(Qt.UserRole, t["name"])
            item.setToolTip(f"儲存於 {t['saved_at']}")
            self.track_list.addItem(item)
            if t["name"] == select:
                self.track_list.setCurrentItem(item)
        if self.track_list.count() == 0:
            empty = QListWidgetItem("還沒有儲存的軌跡")
            empty.setFlags(Qt.NoItemFlags)
            self.track_list.addItem(empty)

    def _selected_name(self):
        item = self.track_list.currentItem()
        return item.data(Qt.UserRole) if item else None

    def _save_current(self):
        name = self.name_edit.text().strip()
        if not name:
            self.name_edit.setFocus()
            self.logic._status("請先輸入軌跡名稱", "warn")
            return
        if not self.logic.has_content:
            self.logic._status("目前沒有軌跡可以儲存", "warn")
            return
        if TrackLibrary.exists(name) and QMessageBox.question(
                self, "覆蓋軌跡", f"「{name}」已經存在，要覆蓋嗎？") != QMessageBox.Yes:
            return
        try:
            if self.logic.pattern is not None:
                TrackLibrary.save_track(name, pattern=self.logic.pattern)
            else:
                TrackLibrary.save_track(name, events=self.logic.recorded_events)
        except OSError as e:
            self.logic._status(f"儲存失敗：{e}", "error")
            return
        self.logic.source_name = name
        self.name_edit.clear()
        self.reload_library(select=name)
        self.refresh_state()
        self.logic._status(f"已儲存軌跡「{name}」", "ok")

    def _load_selected(self):
        name = self._selected_name()
        if not name:
            return
        try:
            data = TrackLibrary.load_track(name)
        except Exception as e:
            self.logic._status(f"載入失敗：{e}", "error")
            return
        if "pattern" in data:
            ok = self.logic.set_pattern(data["pattern"], name)
        else:
            ok = self.logic.set_events(data["events"], name)
        if ok:
            self.logic._status(f"已載入「{name}」{self._play_tip()}", "ok")

    def _delete_selected(self):
        name = self._selected_name()
        if not name:
            return
        if QMessageBox.question(self, "刪除軌跡", f"確定要刪除「{name}」？") != QMessageBox.Yes:
            return
        TrackLibrary.delete_track(name)
        self.reload_library()
        self.logic._status(f"已刪除「{name}」", "info")

    # ================= 播放設定（放在「錄製與播放」裡） =================
    def _build_options(self, card, settings: dict):
        self.repeat_spin = QSpinBox()
        self.repeat_spin.setRange(1, 99999)
        self.repeat_spin.setValue(max(1, int(settings.get("repeat_count", 1))))
        self.repeat_spin.setSuffix(" 次")
        self.repeat_spin.setFixedWidth(120)
        self.infinite_chk = QCheckBox("無限重複")
        self.infinite_chk.setChecked(bool(settings.get("infinite_loop", True)))
        card.body.addLayout(row(field_label("重複次數"), self.repeat_spin, 12, self.infinite_chk))

        self.speed_spin = QDoubleSpinBox()
        self.speed_spin.setRange(0.1, 10.0)
        self.speed_spin.setSingleStep(0.1)
        self.speed_spin.setDecimals(1)
        self.speed_spin.setSuffix(" ×")
        self.speed_spin.setValue(float(settings.get("playback_speed", 1.0)))
        self.speed_spin.setFixedWidth(120)
        card.body.addLayout(row(field_label("播放倍速"), self.speed_spin))

        self.repeat_spin.valueChanged.connect(self._on_settings)
        self.infinite_chk.toggled.connect(self._on_settings)
        self.speed_spin.valueChanged.connect(self._on_settings)

    def _apply_settings(self):
        self.repeat_spin.setEnabled(not self.infinite_chk.isChecked())
        self.logic.update_config("repeat_count", self.repeat_spin.value())
        self.logic.update_config("infinite_loop", self.infinite_chk.isChecked())
        self.logic.update_config("playback_speed", self.speed_spin.value())

    def _on_settings(self, *_):
        self._apply_settings()
        self.changed.emit()

    def get_config(self) -> dict:
        return {
            "repeat_count": self.repeat_spin.value(),
            "infinite_loop": self.infinite_chk.isChecked(),
            "playback_speed": self.speed_spin.value(),
            "generator": self.last_spec,
        }

    # ================= 狀態 =================
    def status_color(self):
        if self.logic.is_recording:
            return theme.RED
        if self.logic.is_playing:
            return theme.ACCENT
        return None

    # ---------- 快捷鍵顯示 ----------
    def set_hotkeys(self, labels: dict):
        """labels：{動作 id: 按鍵顯示文字（空字串代表不使用）}，由主視窗在快捷鍵設定改變時呼叫。"""
        self.hk = dict(labels)
        self.refresh_state()

    def _k(self, action: str, prefix: str = "　") -> str:
        key = self.hk.get(action, "")
        return f"{prefix}{key}" if key else ""

    def _play_tip(self) -> str:
        key = self.hk.get("mouse_play", "")
        return f"，按 {key} 播放" if key else ""

    def refresh_state(self):
        lg = self.logic
        busy = lg.is_recording or lg.is_playing
        title = f"「{lg.source_name}」" if lg.source_name else ""
        if lg.is_recording:
            self.state_label.setText("● 錄製中")
            self.state_label.setStyleSheet(f"color: {theme.RED};")
            rec = self.hk.get("mouse_record", "")
            self.detail_label.setText(f"按 {rec} 或下方按鈕停止。" if rec else "按下方按鈕停止。")
            self.detail_label.setText(self.detail_label.text() + "用滑鼠點停止按鈕的那一下不會被錄進去。")
        elif lg.is_playing:
            self.state_label.setText(f"▶ 播放中 {title}")
            self.state_label.setStyleSheet(f"color: {theme.ACCENT};")
            play = self.hk.get("mouse_play", "")
            self.detail_label.setText(f"{lg.describe()}　" + (f"按 {play} 或下方按鈕停止。" if play else "按下方按鈕停止。"))
        elif lg.has_content:
            self.state_label.setText(f"目前軌跡 {title}" if title else "目前軌跡")
            self.state_label.setStyleSheet("")
            note = "" if lg.source_name or lg.pattern is not None else "（尚未儲存，關閉程式後會消失）"
            self.detail_label.setText(lg.describe() + note)
        else:
            self.state_label.setText("尚未錄製")
            self.state_label.setStyleSheet(f"color: {theme.MUTED};")
            rec, play = self.hk.get("mouse_record", ""), self.hk.get("mouse_play", "")
            self.detail_label.setText(
                (f"按 {rec} 開始錄製、再按一次結束" if rec else "按「開始錄製」錄下滑鼠動作")
                + "；或在下方軌跡庫新增運動軌跡、載入已儲存的軌跡。" + (f"按 {play} 播放。" if play else ""))

        self.rec_btn.setText(("停止錄製" if lg.is_recording else "開始錄製") + self._k("mouse_record"))
        set_variant(self.rec_btn, "active" if lg.is_recording else "")
        self.rec_btn.setEnabled(not lg.is_playing)

        self.play_btn.setText(("停止播放" if lg.is_playing else "播放") + self._k("mouse_play"))
        set_variant(self.play_btn, "active" if lg.is_playing else "primary")
        self.play_btn.setEnabled(not lg.is_recording and lg.has_content)

        for b in (self.load_btn, self.save_btn):
            b.setEnabled(not busy)
