# -*- coding: utf-8 -*-
"""keyboard_page.py - 按鍵映射分頁：清單只顯示每條規則的摘要，設定都在「編輯」彈出視窗裡。"""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QLabel, QVBoxLayout

from src.common import key_label
from src.gui import theme
from src.gui.key_rule_dialog import KeyRuleDialog
from src.gui.widgets import Card, Page, button, hint, row, set_invalid, set_variant
from src.KeyboardMacro import KeyboardMacro, describe_steps, total_time


class RuleRow(QFrame):
    """一條規則的摘要：觸發鍵 → 回饋鍵，右邊是編輯和刪除。雙擊也可以編輯。"""
    edit_requested = Signal(object)
    remove_requested = Signal(object)

    def __init__(self, rule: dict):
        super().__init__()
        self.setObjectName("RuleRow")
        self.setCursor(Qt.PointingHandCursor)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 8, 10, 8)

        self.trigger_lbl = QLabel()
        self.trigger_lbl.setMinimumWidth(56)
        self.trigger_lbl.setStyleSheet(f"color: {theme.TEXT}; font-size: 11pt; font-weight: 600;")
        arrow = QLabel("→")
        arrow.setStyleSheet(f"color: {theme.FAINT};")
        self.keys_lbl = QLabel()
        self.keys_lbl.setStyleSheet(f"color: {theme.TEXT};")
        self.meta_lbl = QLabel()
        self.meta_lbl.setStyleSheet(f"color: {theme.MUTED};")
        lay.addLayout(row(self.trigger_lbl, arrow, 10, self.keys_lbl, None, self.meta_lbl, 16,
                          button("編輯", "link", slot=lambda: self.edit_requested.emit(self)),
                          button("刪除", "link", slot=lambda: self.remove_requested.emit(self)),
                          stretch_at_end=False))
        self.set_rule(rule)

    def set_rule(self, rule: dict):
        self._rule = KeyboardMacro.normalize_rule(rule)
        r = self._rule
        self.trigger_lbl.setText(key_label(r["trigger"]) if r["trigger"] else "（未設定）")
        self.keys_lbl.setText(describe_steps(r))
        self.meta_lbl.setText(f"{len(r['steps'])} 步・約 {total_time(r):.2f} 秒")
        problems = KeyboardMacro.validate_rule(r)
        set_invalid(self, bool(problems))
        self.setToolTip(("這條規則不會生效：" + "、".join(problems)) if problems
                        else "雙擊或按「編輯」修改。")

    def rule(self) -> dict:
        return dict(self._rule)

    def mouseDoubleClickEvent(self, e):
        self.edit_requested.emit(self)


class KeyboardPage(Page):
    changed = Signal()

    def __init__(self, logic, rules: list, parent=None):
        super().__init__("按鍵映射", "按下觸發鍵時，自動送出你設定的回饋鍵。", parent)
        self.logic = logic
        self.rows = []

        self.hk = {"keyboard_toggle": "F6"}
        self.toggle_raw = "f6"     # 啟動鍵原始名稱，用來提醒和規則觸發鍵重複

        card = Card("規則")
        self.toggle_btn = button("", slot=self._toggle)
        self.toggle_btn.setMinimumWidth(110)
        card.header.addWidget(button("＋ 新增規則", slot=self._add_new))
        card.header.addWidget(self.toggle_btn)

        self.rows_box = QVBoxLayout()
        self.rows_box.setSpacing(6)
        card.body.addLayout(self.rows_box)
        self.empty_hint = hint("還沒有規則，按右上角「＋ 新增規則」。")
        card.body.addWidget(self.empty_hint)
        card.body.addWidget(hint("「按住 X」代表 X 會一直按著，等後面的鍵都送完才放開。紅框的規則設定不完整，不會生效。"))
        self.content.addWidget(card)
        self.finish()

        for r in rules:
            self._add_row(r)
        self._sync()
        self.refresh_state()

    # ---------- 規則列 ----------
    def _add_row(self, rule: dict) -> RuleRow:
        r = RuleRow(rule)
        r.edit_requested.connect(self._edit_row)
        r.remove_requested.connect(self._remove_row)
        self.rows.append(r)
        self.rows_box.addWidget(r)
        self.empty_hint.setVisible(False)
        return r

    def _used_triggers(self, exclude=None):
        return [r.rule()["trigger"] for r in self.rows if r is not exclude]

    def _add_new(self):
        dlg = KeyRuleDialog(self.window(), None, self._used_triggers(), toggle_key=self.toggle_raw)
        if dlg.exec():
            self._add_row(dlg.rule())
            self._on_changed()

    def _edit_row(self, r):
        dlg = KeyRuleDialog(self.window(), r.rule(), self._used_triggers(exclude=r), editing=True,
                            toggle_key=self.toggle_raw)
        if dlg.exec():
            r.set_rule(dlg.rule())
            self._on_changed()

    def _remove_row(self, r):
        if r in self.rows:
            self.rows.remove(r)
            r.deleteLater()
            self.empty_hint.setVisible(not self.rows)
            self._on_changed()

    def _on_changed(self):
        self._sync()
        self.changed.emit()

    def _sync(self):
        self.logic.update_rules(self.get_config())

    def get_config(self) -> list:
        """存檔用：完全空白的規則不存。"""
        return [r.rule() for r in self.rows if r.rule()["trigger"] or r.rule()["steps"]]

    # ---------- 啟動 / 停止 ----------
    def _toggle(self):
        if self.logic.is_running:
            self.logic.stop()
        else:
            self.logic.start()

    def set_hotkeys(self, labels: dict, raw: dict = None):
        """labels：{動作 id: 按鍵顯示文字}；raw：{動作 id: 原始按鍵名稱}。由主視窗呼叫。"""
        self.hk = dict(labels)
        if raw is not None:
            self.toggle_raw = raw.get("keyboard_toggle", "")
        self.refresh_state()

    def status_color(self):
        return theme.GREEN if self.logic.is_running else None

    def refresh_state(self):
        running = self.logic.is_running
        k = self.hk.get("keyboard_toggle", "")
        self.toggle_btn.setText(("停止" if running else "啟動") + (f"　{k}" if k else ""))
        set_variant(self.toggle_btn, "active" if running else "primary")
