# -*- coding: utf-8 -*-
"""generator_dialog.py - 「新增／編輯運動軌跡」彈出視窗。"""

from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDoubleSpinBox, QLineEdit, QSpinBox, QStackedWidget, QVBoxLayout, QWidget,
)

from src import MotionGenerator
from src.gui.region_picker import RegionEditor, pick_region
from src.gui.widgets import Card, button, field_label, hint, row

TIPS = {
    "ellipse": "沿著框選範圍畫橢圓（正方形範圍就是正圓），從正上方開始。",
    "vertical": "沿範圍的垂直中線，上下來回一趟。",
    "horizontal": "沿範圍的水平中線，左右來回一趟。",
    "random": "在範圍內隨機選點平滑移動，每一輪的路線都不同。",
}


def _wrap(*widgets) -> QWidget:
    w = QWidget()
    lay = row(*widgets)
    lay.setContentsMargins(0, 0, 0, 0)
    w.setLayout(lay)
    return w


def _dspin(lo, hi, value, suffix, decimals=2):
    s = QDoubleSpinBox()
    s.setRange(lo, hi)
    s.setDecimals(decimals)
    s.setSingleStep(0.1)
    s.setValue(value)
    s.setSuffix(suffix)
    s.setFixedWidth(110)
    return s


class GeneratorDialog(QDialog):
    """
    用法：
        dlg = GeneratorDialog(parent, spec, name)
        if dlg.exec():
            dlg.spec()   # 設定好的參數
            dlg.name()   # 名稱（可能是空字串）
    """

    def __init__(self, parent, spec: dict, name: str = "", editing: bool = False):
        super().__init__(parent)
        self.setWindowTitle("編輯運動軌跡" if editing else "新增運動軌跡")
        self.setMinimumWidth(620)
        spec = MotionGenerator.normalize(spec)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 18, 18, 16)
        outer.setSpacing(12)
        card = Card()
        outer.addWidget(card)

        self.name_edit = QLineEdit(name)
        self.name_edit.setPlaceholderText("選填：填了會一併存進軌跡庫")
        self.name_edit.setFixedWidth(260)
        card.body.addLayout(row(field_label("名稱"), self.name_edit))

        self.type_combo = QComboBox()
        for key, label in MotionGenerator.PATTERN_LABELS.items():
            self.type_combo.addItem(label, key)
        self.type_combo.setFixedWidth(150)
        self.hold_combo = QComboBox()
        for key, label in MotionGenerator.HOLD_LABELS.items():
            self.hold_combo.addItem(label, key)
        self.hold_combo.setFixedWidth(100)
        card.body.addLayout(row(field_label("類型"), self.type_combo, 16,
                                field_label("移動時按住", 80), self.hold_combo))

        self.region = RegionEditor(spec, self._refresh)
        card.body.addLayout(row(field_label("範圍"), *self.region.widgets(), 8,
                                button("框選", slot=self._pick_area), spacing=6))

        # 依類型切換的參數
        self.cycle_spin = _dspin(0.05, 600, spec["cycle_time"], " 秒")
        self.ccw_chk = QCheckBox("逆時針")
        self.ccw_chk.setChecked(not spec["clockwise"])
        self.trip_spin = _dspin(0.05, 600, spec["cycle_time"], " 秒")
        self.points_spin = QSpinBox()
        self.points_spin.setRange(1, 999)
        self.points_spin.setValue(spec["points"])
        self.points_spin.setSuffix(" 點")
        self.points_spin.setFixedWidth(110)
        self.segment_spin = _dspin(0.02, 60, spec["segment_time"], " 秒")
        self.param_stack = QStackedWidget()
        self.param_stack.addWidget(_wrap(field_label("一圈時間"), self.cycle_spin, 16, self.ccw_chk))
        self.param_stack.addWidget(_wrap(field_label("來回一趟"), self.trip_spin))
        self.param_stack.addWidget(_wrap(field_label("每輪點數"), self.points_spin, 16,
                                         field_label("每段時間", 64), self.segment_spin))
        card.body.addWidget(self.param_stack)

        self.random_speed_chk = QCheckBox("隨機速度")
        self.random_speed_chk.setChecked(spec["random_speed"])
        self.random_speed_chk.setToolTip("總時間不變，但過程中會有一段快、一段慢，每一輪的快慢都不同")
        self.variation_spin = QSpinBox()
        self.variation_spin.setRange(10, 90)
        self.variation_spin.setSingleStep(10)
        self.variation_spin.setValue(round(spec["speed_variation"] * 100))
        self.variation_spin.setPrefix("± ")
        self.variation_spin.setSuffix(" %")
        self.variation_spin.setFixedWidth(110)
        self.speed_row = _wrap(field_label("速度"), self.random_speed_chk, 16,
                               field_label("變化幅度", 64), self.variation_spin)
        card.body.addWidget(self.speed_row)

        self.summary = hint("")
        card.body.addWidget(self.summary)

        self.ok_btn = button("套用", "primary", slot=self.accept)
        self.ok_btn.setDefault(True)
        outer.addLayout(row(None, button("取消", "link", slot=self.reject), self.ok_btn, stretch_at_end=False))

        self.type_combo.setCurrentIndex(max(0, self.type_combo.findData(spec["type"])))
        self.hold_combo.setCurrentIndex(max(0, self.hold_combo.findData(spec["hold_button"])))
        for sig in (self.type_combo.currentIndexChanged, self.hold_combo.currentIndexChanged,
                    self.cycle_spin.valueChanged, self.trip_spin.valueChanged, self.ccw_chk.toggled,
                    self.points_spin.valueChanged, self.segment_spin.valueChanged,
                    self.random_speed_chk.toggled, self.variation_spin.valueChanged):
            sig.connect(self._refresh)
        # 「一圈時間」和「來回一趟」共用同一個參數，保持同步
        self.cycle_spin.valueChanged.connect(lambda v: self._sync(self.trip_spin, v))
        self.trip_spin.valueChanged.connect(lambda v: self._sync(self.cycle_spin, v))
        self._refresh()

    @staticmethod
    def _sync(spin, value):
        if abs(spin.value() - value) > 1e-9:
            spin.blockSignals(True)
            spin.setValue(value)
            spin.blockSignals(False)

    def _refresh(self, *_):
        kind = self.type_combo.currentData()
        self.param_stack.setCurrentIndex({"ellipse": 0, "vertical": 1, "horizontal": 1, "random": 2}[kind])
        self.speed_row.setVisible(kind != "random")
        self.variation_spin.setEnabled(self.random_speed_chk.isChecked())
        self.summary.setText(TIPS[kind] + "\n" + MotionGenerator.describe(self.spec()))

    def _pick_area(self):
        result = pick_region(self, "框選運動範圍")
        if result:
            self.region.set(result)
            self._refresh()

    def spec(self) -> dict:
        s = {"type": self.type_combo.currentData(), "hold_button": self.hold_combo.currentData(),
             "cycle_time": self.cycle_spin.value(), "clockwise": not self.ccw_chk.isChecked(),
             "points": self.points_spin.value(), "segment_time": self.segment_spin.value(),
             "random_speed": self.random_speed_chk.isChecked(),
             "speed_variation": self.variation_spin.value() / 100}
        s.update(self.region.get())
        return MotionGenerator.normalize(s)

    def name(self) -> str:
        return self.name_edit.text().strip()
