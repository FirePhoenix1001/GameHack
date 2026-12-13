# -*- coding: utf-8 -*-
"""key_rule_dialog.py - 「新增／編輯按鍵映射規則」彈出視窗。每個回饋鍵（步驟）各自設定動作和時間。"""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QComboBox, QDialog, QDoubleSpinBox, QGridLayout, QLabel, QLayout, QVBoxLayout, QWidget

from src.common import KEY_CHOICES, key_label
from src.gui import theme
from src.gui.widgets import Card, button, field_label, hint, row
from src.KeyboardMacro import ACTION_LABELS, DEFAULT_STEP, KeyboardMacro, describe_steps, total_time


class KeyCombo(QComboBox):
    """按鍵下拉清單。不能打字，只能從清單選；設定檔裡有清單外的按鍵時會自動加進去。"""

    def __init__(self, value: str = "", placeholder: str = "選擇按鍵", none_label: str = ""):
        super().__init__()
        self.setMaxVisibleItems(16)
        self.setFixedWidth(120)
        self.setPlaceholderText(placeholder)
        if none_label:                       # 例如「不使用」
            self.addItem(none_label, "")
        for name, label in KEY_CHOICES:
            self.addItem(label, name)
        self.set_key(value)

    def set_key(self, name: str):
        name = (name or "").strip()
        idx = self.findData(name)
        if not name and idx < 0:
            self.setCurrentIndex(-1)
            return
        if idx < 0:
            self.addItem(f"{key_label(name)}（自訂）", name)
            idx = self.count() - 1
        self.setCurrentIndex(idx)

    def key(self) -> str:
        return self.currentData() or ""


def _secs(value: float) -> QDoubleSpinBox:
    s = QDoubleSpinBox()
    s.setRange(0, 10)
    s.setDecimals(3)
    s.setSingleStep(0.01)
    s.setSuffix(" 秒")
    s.setValue(value)
    s.setFixedWidth(96)
    return s


class KeyRuleDialog(QDialog):
    """
    用法：
        dlg = KeyRuleDialog(parent, rule, used_triggers)
        if dlg.exec():
            dlg.rule()
    used_triggers：其他規則已經用掉的觸發鍵（和啟動鍵），重複時只提醒、不阻擋。
    """

    def __init__(self, parent, rule: dict = None, used_triggers=(), editing: bool = False, toggle_key: str = ""):
        super().__init__(parent)
        self.setWindowTitle("編輯規則" if editing else "新增規則")
        self.used_triggers = set(used_triggers)
        self.toggle_key = toggle_key
        rule = KeyboardMacro.normalize_rule(rule or {"trigger": "", "steps": []})

        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 18, 18, 16)
        outer.setSpacing(12)
        # 視窗大小永遠跟著內容走：加一列、或「按住多久」出現／消失時，視窗會自己變大，不會把表格擠扁
        outer.setSizeConstraint(QLayout.SetFixedSize)
        card = Card()
        outer.addWidget(card)

        self.trigger = KeyCombo(rule["trigger"])
        card.body.addLayout(row(field_label("觸發鍵"), self.trigger))

        # 步驟表格：一列一個回饋鍵
        self.grid = QGridLayout()
        self.grid.setHorizontalSpacing(10)
        self.grid.setVerticalSpacing(6)
        for col, text in enumerate(["", "回饋鍵", "動作", "按住多久", "之後等待", ""]):
            lbl = QLabel(text)
            lbl.setStyleSheet(f"color: {theme.FAINT};")
            self.grid.addWidget(lbl, 0, col)
        self.grid.setColumnStretch(6, 1)
        self.grid.setColumnMinimumWidth(3, 96)    # 「按住多久」欄固定寬度，切換動作時欄位不會跳動
        self.grid.setColumnMinimumWidth(4, 96)
        card.body.addLayout(self.grid)
        self.step_rows = []
        card.body.addLayout(row(button("＋ 加一個鍵", "ghost", slot=self._add_clicked), 12,
                                button("全部套用第一列的時間", "link", slot=self._copy_first_times)))

        card.body.addWidget(hint(
            "點按：按下、按住一下、放開。按住到最後：按下後不放，等全部步驟做完才一起放開（後按的先放），"
            "例如第一列「Shift 按住到最後」、第二列「A 點按」就是 Shift+A。「之後等待」是做完這一步要等多久才做下一步。"))
        self.summary = hint("")
        self.summary.setWordWrap(True)
        self.summary.setStyleSheet(f"color: {theme.TEXT};")
        card.body.addWidget(self.summary)

        self.ok_btn = button("套用", "primary", slot=self.accept)
        self.ok_btn.setMinimumWidth(80)
        outer.addLayout(row(None, button("取消", "link", slot=self.reject), self.ok_btn, stretch_at_end=False))

        for s in rule["steps"] or [dict(DEFAULT_STEP)]:
            self.add_step(s)
        self.trigger.currentIndexChanged.connect(self._refresh)
        self._refresh()

    # ---------- 步驟列 ----------
    def add_step(self, step: dict, focus: bool = False):
        r = QWidget()   # 只當作容器的「把手」，實際元件放在 grid 裡
        r.num = QLabel()
        r.num.setStyleSheet(f"color: {theme.FAINT};")
        r.key = KeyCombo(step.get("key", ""))
        r.action = QComboBox()
        for k, label in ACTION_LABELS.items():
            r.action.addItem(label, k)
        r.action.setCurrentIndex(max(0, r.action.findData(step.get("action", "tap"))))
        r.action.setFixedWidth(130)
        r.duration = _secs(step.get("duration", DEFAULT_STEP["duration"]))
        r.duration.setToolTip("點按時按住的時間")
        r.held_lbl = QLabel("做完才放開")
        r.held_lbl.setStyleSheet(f"color: {theme.FAINT};")
        r.wait = _secs(step.get("wait", DEFAULT_STEP["wait"]))
        r.wait.setToolTip("做完這一步，等多久才做下一步")
        r.up = button("上移", "link", slot=lambda: self._move_up(r))
        r.rm = button("移除", "link", slot=lambda: self._remove(r))
        r.btns = QWidget()
        lay = row(r.up, r.rm, spacing=4)
        lay.setContentsMargins(0, 0, 0, 0)
        r.btns.setLayout(lay)
        for w in (r.key, r.action):
            w.currentIndexChanged.connect(self._refresh)
        for w in (r.duration, r.wait):
            w.valueChanged.connect(self._refresh)
        self.step_rows.append(r)
        self._relayout()
        if focus:
            r.key.setFocus()
            r.key.showPopup()

    def _widgets(self, r):
        return [r.num, r.key, r.action, r.duration, r.held_lbl, r.wait, r.btns]

    def _relayout(self):
        """依照 step_rows 的順序重新把元件放進表格。"""
        for r in self.step_rows:
            for w in self._widgets(r):
                self.grid.removeWidget(w)
        for i, r in enumerate(self.step_rows, start=1):
            self.grid.addWidget(r.num, i, 0)
            self.grid.addWidget(r.key, i, 1)
            self.grid.addWidget(r.action, i, 2)
            self.grid.addWidget(r.duration, i, 3)
            self.grid.addWidget(r.held_lbl, i, 3)
            self.grid.addWidget(r.wait, i, 4)
            self.grid.addWidget(r.btns, i, 5)
        self._refresh()

    def _add_clicked(self):
        # 新的一列沿用上一列的時間設定，比較省事
        last = self.step_rows[-1] if self.step_rows else None
        step = dict(DEFAULT_STEP)
        if last is not None:
            step.update(action=last.action.currentData(), duration=last.duration.value(), wait=last.wait.value())
        self.add_step(step, focus=True)

    def _move_up(self, r):
        i = self.step_rows.index(r)
        if i > 0:
            self.step_rows[i - 1], self.step_rows[i] = self.step_rows[i], self.step_rows[i - 1]
            self._relayout()

    def _remove(self, r):
        if r in self.step_rows:
            self.step_rows.remove(r)
            for w in self._widgets(r):
                self.grid.removeWidget(w)
                w.hide()          # deleteLater 要等下一輪事件才真的刪掉，先藏起來避免殘影
                w.deleteLater()
            self._relayout()

    def _copy_first_times(self):
        if not self.step_rows:
            return
        first = self.step_rows[0]
        for r in self.step_rows[1:]:
            r.duration.setValue(first.duration.value())
            r.wait.setValue(first.wait.value())

    # ---------- 資料 ----------
    def rule(self) -> dict:
        return KeyboardMacro.normalize_rule({
            "trigger": self.trigger.key(),
            "steps": [{"key": r.key.key(), "action": r.action.currentData(),
                       "duration": r.duration.value(), "wait": r.wait.value()} for r in self.step_rows],
        })

    def _refresh(self, *_):
        for i, r in enumerate(self.step_rows):
            r.num.setText(f"{i + 1}.")
            tap = r.action.currentData() == "tap"
            r.duration.setVisible(tap)
            r.held_lbl.setVisible(not tap)
            r.up.setEnabled(i > 0)
        r = self.rule()
        problems = KeyboardMacro.validate_rule(r)
        if problems:
            text = "還不能套用：" + "、".join(problems)
        else:
            text = f"按下 {key_label(r['trigger'])}：{describe_steps(r)}（約 {total_time(r):.2f} 秒）"
            if r["trigger"] and r["trigger"] == self.toggle_key:
                text += "\n注意：這個鍵也是啟動鍵，按下時會同時切換啟動／停止。"
            elif r["trigger"] in self.used_triggers:
                text += "\n注意：其他規則也用了這個觸發鍵，會一起觸發。"
        self.summary.setText(text)
        self.ok_btn.setEnabled(not problems)
