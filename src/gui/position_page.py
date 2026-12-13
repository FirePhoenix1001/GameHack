# -*- coding: utf-8 -*-
"""position_page.py - 定點點擊分頁。"""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QDoubleSpinBox, QHBoxLayout, QHeaderView, QLineEdit,
    QMessageBox, QSpinBox, QStackedWidget, QTableWidget, QTableWidgetItem, QWidget,
)

from src.common import is_valid_trigger_key
from src.gui import theme
from src.gui.widgets import Card, Page, button, field_label, hint, row, set_invalid, set_variant
from src.PositionMacro import BUTTON_LABELS, MODE_LABELS, PositionMacro, get_cursor_pos

HEADERS = ["觸發鍵", "座標", "按鍵", "動作", "復原游標", ""]


class PositionPage(Page):
    changed = Signal()

    def __init__(self, logic, rules: list, parent=None):
        super().__init__("定點點擊", "按下觸發鍵時，滑鼠移到指定座標點擊或長按。", parent)
        self.hk = {"position_toggle": "F7", "position_capture": "F8"}
        self.logic = logic
        self.rules = [PositionMacro.normalize_rule(r) for r in rules]

        # --- 新增規則 ---
        form = Card("新增規則")
        self.trigger_edit = QLineEdit()
        self.trigger_edit.setPlaceholderText("例：a、1、space")
        self.trigger_edit.setFixedWidth(130)
        self.trigger_edit.textChanged.connect(lambda: set_invalid(self.trigger_edit, False))

        self.x_spin, self.y_spin = QSpinBox(), QSpinBox()
        for s in (self.x_spin, self.y_spin):
            s.setRange(-20000, 20000)
            s.setFixedWidth(90)
        x, y = get_cursor_pos()
        self.x_spin.setValue(x)
        self.y_spin.setValue(y)
        form.body.addLayout(row(field_label("觸發鍵"), self.trigger_edit, 16,
                                field_label("座標", 36), self.x_spin, self.y_spin,
                                self._capture_hint()))

        self.btn_combo = QComboBox()
        for key, label in BUTTON_LABELS.items():
            self.btn_combo.addItem(label, key)
        self.btn_combo.setFixedWidth(130)
        self.mode_combo = QComboBox()
        for key, label in MODE_LABELS.items():
            self.mode_combo.addItem(label, key)
        form.body.addLayout(row(field_label("滑鼠鍵"), self.btn_combo, 16, field_label("動作", 36), self.mode_combo))

        # 依動作模式切換的參數區
        self.count_spin = QSpinBox()
        self.count_spin.setRange(1, 9999)
        self.count_spin.setValue(5)
        self.count_spin.setSuffix(" 次")
        self.interval_spin = QDoubleSpinBox()
        self.interval_spin.setRange(0.001, 60)
        self.interval_spin.setDecimals(3)
        self.interval_spin.setValue(0.05)
        self.interval_spin.setSuffix(" 秒")
        self.hold_spin = QDoubleSpinBox()
        self.hold_spin.setRange(0.05, 3600)
        self.hold_spin.setDecimals(2)
        self.hold_spin.setValue(1.0)
        self.hold_spin.setSuffix(" 秒")
        for s in (self.count_spin, self.interval_spin, self.hold_spin):
            s.setFixedWidth(130)

        self.param_stack = QStackedWidget()
        self.param_stack.addWidget(self._wrap(field_label("點擊次數"), self.count_spin, 16,
                                              field_label("間隔", 36), self.interval_spin))
        self.param_stack.addWidget(self._wrap(hint("按住觸發鍵期間持續按住滑鼠，放開即放開。")))
        self.param_stack.addWidget(self._wrap(field_label("長按時間"), self.hold_spin))
        self.mode_combo.currentIndexChanged.connect(self.param_stack.setCurrentIndex)
        form.body.addWidget(self.param_stack)

        self.restore_chk = QCheckBox("完成後把游標移回原位")
        self.restore_chk.setChecked(True)
        form.body.addLayout(row(self.restore_chk, None, button("加入規則", "primary", slot=self._add_from_form),
                                stretch_at_end=False))
        self.content.addWidget(form)

        # --- 規則清單 ---
        lst = Card("規則清單")
        self.toggle_btn = button("", slot=self._toggle)
        self.toggle_btn.setMinimumWidth(110)
        lst.header.addWidget(button("全部清除", "ghost", slot=self._clear_all))
        lst.header.addWidget(self.toggle_btn)

        self.table = QTableWidget(0, len(HEADERS))
        self.table.setHorizontalHeaderLabels(HEADERS)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(3, QHeaderView.Stretch)
        hh.setSectionResizeMode(5, QHeaderView.Fixed)
        self.table.setColumnWidth(5, 120)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(38)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionMode(QAbstractItemView.NoSelection)
        self.table.setFocusPolicy(Qt.NoFocus)
        self.table.setMinimumHeight(200)
        lst.body.addWidget(self.table)
        self.content.addWidget(lst)
        self.finish()

        self._rebuild_table()
        self.refresh_state()

    @staticmethod
    def _wrap(*widgets) -> QWidget:
        w = QWidget()
        lay = row(*widgets)
        lay.setContentsMargins(0, 0, 0, 0)
        w.setLayout(lay)
        return w

    # ---------- 表單 ----------
    def set_position(self, x, y):
        self.x_spin.setValue(x)
        self.y_spin.setValue(y)

    def _add_from_form(self):
        trigger = self.trigger_edit.text().strip()
        if not is_valid_trigger_key(trigger):
            set_invalid(self.trigger_edit, True, "請輸入有效的按鍵名稱")
            self.trigger_edit.setFocus()
            return
        rule = PositionMacro.normalize_rule({
            "trigger_key": trigger,
            "pos_x": self.x_spin.value(),
            "pos_y": self.y_spin.value(),
            "mouse_button": self.btn_combo.currentData(),
            "action_mode": self.mode_combo.currentData(),
            "click_count": self.count_spin.value(),
            "click_interval": self.interval_spin.value(),
            "hold_duration": self.hold_spin.value(),
            "restore_pos": self.restore_chk.isChecked(),
        })
        self.rules.append(rule)
        self.trigger_edit.clear()
        self._rebuild_table()
        self.changed.emit()

    # ---------- 清單 ----------
    def _rebuild_table(self):
        self.table.setRowCount(0)
        for i, rule in enumerate(self.rules):
            self.table.insertRow(i)
            cells = [
                rule["trigger_key"],
                f"{rule['pos_x']}, {rule['pos_y']}",
                BUTTON_LABELS[rule["mouse_button"]],
                PositionMacro.describe_action(rule),
                "是" if rule["restore_pos"] else "否",
            ]
            for c, text in enumerate(cells):
                item = QTableWidgetItem(text)
                item.setTextAlignment(Qt.AlignCenter)
                if c == 0 and not is_valid_trigger_key(text):
                    item.setForeground(Qt.red)
                    item.setToolTip("按鍵名稱無法辨識，這條規則不會生效")
                self.table.setItem(i, c, item)

            actions = QWidget()
            lay = QHBoxLayout(actions)
            lay.setContentsMargins(4, 0, 4, 0)
            lay.setSpacing(2)
            lay.addWidget(button("測試", "link", slot=lambda _=False, r=rule: self.logic.test_rule(r)))
            lay.addWidget(button("刪除", "link", slot=lambda _=False, idx=i: self._delete(idx)))
            self.table.setCellWidget(i, 5, actions)
        self.logic.update_rules(self.rules)

    def _delete(self, idx):
        if 0 <= idx < len(self.rules):
            del self.rules[idx]
            self._rebuild_table()
            self.changed.emit()

    def _clear_all(self):
        if not self.rules:
            return
        if QMessageBox.question(self, "全部清除", f"確定要刪除全部 {len(self.rules)} 條規則？") != QMessageBox.Yes:
            return
        self.rules.clear()
        self._rebuild_table()
        self.changed.emit()

    def get_config(self) -> list:
        return [dict(r) for r in self.rules]

    # ---------- 啟動 / 停止 ----------
    def _toggle(self):
        if self.logic.is_running:
            self.logic.stop()
        else:
            self.logic.start()

    def status_color(self):
        return theme.GREEN if self.logic.is_running else None

    # ---------- 快捷鍵顯示 ----------
    def set_hotkeys(self, labels: dict):
        """labels：{動作 id: 按鍵顯示文字（空字串代表不使用）}，由主視窗在快捷鍵設定改變時呼叫。"""
        self.hk = dict(labels)
        self.refresh_state()

    def _k(self, action: str, prefix: str = "　") -> str:
        key = self.hk.get(action, "")
        return f"{prefix}{key}" if key else ""

    def _capture_hint(self):
        self.capture_lbl = hint("")
        return self.capture_lbl

    def refresh_state(self):
        running = self.logic.is_running
        key = self.hk.get("position_capture", "")
        self.capture_lbl.setText(f"{key} 抓取游標座標" if key else "")
        self.toggle_btn.setText(("停止" if running else "啟動") + self._k("position_toggle"))
        set_variant(self.toggle_btn, "active" if running else "primary")
