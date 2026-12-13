# -*- coding: utf-8 -*-
"""match_page.py - 圖像定位分頁。"""

import time

import numpy as np
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import QComboBox, QLabel, QLineEdit, QPlainTextEdit, QSpinBox

from src.common import is_valid_trigger_key
from src.gui import theme
from src.gui.region_picker import RegionEditor, pick_region
from src.gui.widgets import Card, Page, button, field_label, hint, row, set_invalid, set_variant
from src.MatchController import MOUSE_ACTION_LABELS, MOUSE_SPEED_LABELS


class MatchPage(Page):
    changed = Signal()

    def __init__(self, controller, settings: dict, parent=None):
        super().__init__("圖像定位", "在「搜尋範圍」裡找出和「目標樣本」一樣的圖案，按快捷鍵時把滑鼠移過去（可選擇是否點擊）。", parent)
        self.hk = {"match_toggle": ""}
        self.ctrl = controller
        self.settings = dict(settings)

        # --- 區域 ---
        reg = Card("辨識區域")
        self.gallery = RegionEditor(settings.get("gallery_region", {}), self._emit_changed)
        self.sample = RegionEditor(settings.get("sample_region", {}), self._emit_changed)
        for label, editor, pick_title in (("搜尋範圍", self.gallery, "框選搜尋範圍"), ("目標樣本", self.sample, "框選目標樣本")):
            reg.body.addLayout(row(
                field_label(label), *editor.widgets(), None,
                button("框選", slot=lambda _=False, e=editor, t=pick_title: self._pick(e, t)),
                button("預覽", "link", slot=lambda _=False, e=editor, l=label: self._preview(e, l)),
                stretch_at_end=False, spacing=6))
        reg.body.addWidget(hint("搜尋範圍：要在哪裡找（大範圍）。目標樣本：要找的圖案長什麼樣子（小範圍）。"))
        self.content.addWidget(reg)

        # --- 行為 ---
        beh = Card("行為")
        self.hotkey_edit = QLineEdit(settings.get("hotkey", "space"))
        self.hotkey_edit.setFixedWidth(130)
        self.hotkey_edit.textChanged.connect(self._on_hotkey_changed)
        beh.body.addLayout(row(field_label("快捷鍵"), self.hotkey_edit, hint("例：space、f、ctrl+q")))

        self.action_combo = QComboBox()
        for key, label in MOUSE_ACTION_LABELS.items():
            self.action_combo.addItem(label, key)
        self.action_combo.setCurrentIndex(max(0, self.action_combo.findData(settings.get("mouse_action", "move"))))
        self.speed_combo = QComboBox()
        for key, label in MOUSE_SPEED_LABELS.items():
            self.speed_combo.addItem(label, key)
        speed = float(settings.get("mouse_speed", 0.0))
        nearest = min(MOUSE_SPEED_LABELS, key=lambda k: abs(k - speed))
        self.speed_combo.setCurrentIndex(self.speed_combo.findData(nearest))
        for c in (self.action_combo, self.speed_combo):
            c.setFixedWidth(170)
            c.currentIndexChanged.connect(self._emit_changed)
        beh.body.addLayout(row(field_label("命中後"), self.action_combo, 16, field_label("移動方式"), self.speed_combo))
        self.content.addWidget(beh)

        # --- 執行與結果 ---
        run = Card("執行")
        self.listen_btn = button("", slot=self._toggle_listen)
        self.listen_btn.setMinimumWidth(150)
        run.header.addWidget(button("測試一次", slot=lambda: self.ctrl.run_async("手動測試")))
        run.header.addWidget(self.listen_btn)

        self.preview_info = hint("尚未執行辨識")
        self.preview = QLabel("按快捷鍵或「測試一次」後，這裡會顯示比對結果")
        self.preview.setObjectName("Preview")
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setMinimumHeight(190)
        self._last_image = None
        run.body.addWidget(self.preview_info)
        run.body.addWidget(self.preview)

        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setFixedHeight(110)
        self.log.setMaximumBlockCount(300)
        log_head = row(hint("紀錄"), None, button("清除", "ghost", slot=self.log.clear), stretch_at_end=False)
        run.body.addLayout(log_head)
        run.body.addWidget(self.log)
        self.content.addWidget(run)
        self.finish()

        self._push_config()
        self.refresh_state()

    # ---------- 設定 ----------
    def _on_hotkey_changed(self):
        text = self.hotkey_edit.text().strip()
        ok = all(is_valid_trigger_key(part) for part in text.split("+")) if text else False
        set_invalid(self.hotkey_edit, not ok, "快捷鍵名稱無法辨識")
        if ok:
            self._emit_changed()

    def _emit_changed(self, *_):
        self._push_config()
        self.changed.emit()

    def get_config(self) -> dict:
        cfg = dict(self.settings)
        hotkey = self.hotkey_edit.text().strip()
        cfg.update({
            "gallery_region": self.gallery.get(),
            "sample_region": self.sample.get(),
            "hotkey": hotkey if self.hotkey_edit.property("invalid") != "true" else self.ctrl.config.get("hotkey", "space"),
            "mouse_action": self.action_combo.currentData(),
            "mouse_speed": self.speed_combo.currentData(),
        })
        return cfg

    def _push_config(self):
        self.ctrl.update_config(self.get_config())

    # ---------- 框選 / 預覽 ----------
    def _pick(self, editor: RegionEditor, title: str):
        result = pick_region(self.window(), title)
        if result:
            editor.set(result)
            self._emit_changed()
            self._preview(editor, "已更新區域")

    def _preview(self, editor: RegionEditor, label: str):
        r = editor.get()
        img = self.ctrl.capturer.capture_region(r["x"], r["y"], r["width"], r["height"])
        if img is None:
            self.append_log("截圖失敗，請確認座標是否在螢幕範圍內", "error")
            return
        self.show_image(img, f"{label}・{r['width']} × {r['height']}")

    def show_image(self, img_bgr: np.ndarray, info: str):
        h, w = img_bgr.shape[:2]
        qimg = QImage(img_bgr.data, w, h, img_bgr.strides[0], QImage.Format_BGR888).copy()
        self._last_image = QPixmap.fromImage(qimg)
        self.preview_info.setText(info)
        self._fit_preview()

    def _fit_preview(self):
        if self._last_image is not None:
            size = self.preview.contentsRect().size()
            self.preview.setPixmap(self._last_image.scaled(size, Qt.KeepAspectRatio, Qt.SmoothTransformation))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._fit_preview()

    # ---------- 結果 / 紀錄 ----------
    def on_result(self, result, data):
        if result.debug_image is not None:
            total = data["cap_time_ms"] + data["match_time_ms"]
            conf = f"・信心度 {result.confidence:.2f}" if result.success else ""
            self.show_image(result.debug_image, f"{result.algorithm}{conf}・{total:.0f} ms")

    def append_log(self, text: str, level: str = "info"):
        color = theme.LEVEL_COLORS.get(level, theme.MUTED)
        stamp = time.strftime("%H:%M:%S")
        self.log.appendHtml(f'<span style="color:{theme.FAINT}">{stamp}</span>&nbsp; '
                            f'<span style="color:{color}">{text}</span>')

    # ---------- 監聽 ----------
    def _toggle_listen(self):
        if self.ctrl.is_listening:
            self.ctrl.stop_hotkey_listener()
        else:
            self._push_config()
            self.ctrl.start_hotkey_listener()

    def status_color(self):
        return theme.GREEN if self.ctrl.is_listening else None

    # ---------- 快捷鍵顯示 ----------
    def set_hotkeys(self, labels: dict):
        """labels：{動作 id: 按鍵顯示文字（空字串代表不使用）}，由主視窗在快捷鍵設定改變時呼叫。"""
        self.hk = dict(labels)
        self.refresh_state()

    def _k(self, action: str, prefix: str = "　") -> str:
        key = self.hk.get(action, "")
        return f"{prefix}{key}" if key else ""

    def refresh_state(self):
        on = self.ctrl.is_listening
        self.listen_btn.setText((f"停止監聽「{self.ctrl.config.get('hotkey')}」" if on else "開始監聽快捷鍵")
                                + self._k("match_toggle"))
        set_variant(self.listen_btn, "active" if on else "primary")
