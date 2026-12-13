# -*- coding: utf-8 -*-
"""settings_page.py - 設定分頁：各分頁的快捷鍵、音效、日誌。（視窗置頂和自動關閉在主視窗底部狀態列）"""

import os

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QCheckBox, QGridLayout, QLabel

from src import HotkeyManager as hkm
from src import applog
from src.gui import theme
from src.gui.key_rule_dialog import KeyCombo
from src.gui.widgets import Card, Page, button, hint, row


class SettingsPage(Page):
    changed = Signal()            # 一般設定變了（音效）
    hotkeys_changed = Signal()    # 快捷鍵設定變了

    def __init__(self, app_settings: dict, hotkey_settings: dict = None, parent=None):
        super().__init__("設定", parent=parent)
        hk = hkm.normalize(hotkey_settings)
        self._keys = dict(hk["keys"])
        self._page_only = dict(hk["page_only"])

        # --- 快捷鍵 ---
        keys_card = Card("快捷鍵")
        keys_card.body.addWidget(hint(
            "沒勾「只在此分頁有效」的分頁：不管程式停在哪個分頁、甚至在遊戲裡，按了都有效。\n"
            "勾了的分頁：只有程式目前停在那個分頁時才有效。兩個分頁都勾了，才可以設同一個鍵。"))

        grid = QGridLayout()
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(6)
        self.combos = {}
        self.page_chks = {}
        last_page = None
        for r, (aid, _page_id, page_name, action, _default) in enumerate(hkm.ACTIONS):
            first = page_name != last_page
            page_lbl = QLabel(page_name if first else "")
            page_lbl.setStyleSheet(f"color: {theme.MUTED};")
            last_page = page_name
            if first:
                chk = QCheckBox("只在此分頁有效")
                chk.setChecked(self._page_only[_page_id])
                chk.toggled.connect(lambda on, pid=_page_id: self._on_page_only_changed(pid, on))
                self.page_chks[_page_id] = chk
                grid.addWidget(chk, r, 3)
            act_lbl = QLabel(action)
            combo = KeyCombo(self._keys[aid], none_label="不使用")
            combo.currentIndexChanged.connect(lambda _i, a=aid: self._on_key_changed(a))
            self.combos[aid] = combo
            grid.addWidget(page_lbl, r, 0)
            grid.addWidget(act_lbl, r, 1)
            grid.addWidget(combo, r, 2)
        grid.setColumnMinimumWidth(0, 72)
        grid.setColumnMinimumWidth(1, 110)
        grid.setColumnStretch(4, 1)
        keys_card.body.addLayout(grid)
        self.hk_error = hint("")
        self.hk_error.setStyleSheet(f"color: {theme.RED};")
        self.hk_error.setVisible(False)
        keys_card.body.addWidget(self.hk_error)
        self.content.addWidget(keys_card)

        # --- 一般 ---
        win = Card("一般")
        self.sound_chk = QCheckBox("開始／停止時播放提示音")
        self.sound_chk.setChecked(bool(app_settings.get("sound_enabled", True)))
        win.body.addWidget(self.sound_chk)
        self.content.addWidget(win)

        logs = Card("日誌")
        logs.body.addWidget(hint(
            "程式會把操作、狀態訊息和錯誤記錄在 logs 資料夾的 gamehack.log；介面卡住超過 5 秒時，"
            "也會記下卡在哪裡。遇到問題時，把這個檔案的內容貼給我就能幫你查原因。"))
        logs.body.addLayout(row(button("開啟日誌資料夾", slot=lambda: os.startfile(applog.LOG_DIR))))
        self.content.addWidget(logs)

        self.finish()

        self.sound_chk.toggled.connect(self.changed)

    # ---------- 快捷鍵 ----------
    def _show_error(self, text: str):
        self.hk_error.setText(text)
        self.hk_error.setVisible(bool(text))

    def _on_key_changed(self, aid: str):
        combo = self.combos[aid]
        new = combo.key()
        other = hkm.conflict(self._keys, self._page_only, aid, new)
        if other:
            # 衝突：改回原本的鍵，並說明原因
            combo.blockSignals(True)
            combo.set_key(self._keys[aid])
            combo.blockSignals(False)
            same_page = hkm.ACTION_PAGE[other] == hkm.ACTION_PAGE[aid]
            self._show_error(f"{hkm.label(new)} 已經設給「{hkm.ACTION_NAME[other]}」了，請先把那邊改掉"
                             + ("。" if same_page else
                                f"，或把「{hkm.PAGE_NAME[hkm.ACTION_PAGE[aid]]}」和"
                                f"「{hkm.PAGE_NAME[hkm.ACTION_PAGE[other]]}」都勾選「只在此分頁有效」。"))
            return
        self._keys[aid] = new
        self._show_error("")
        self.hotkeys_changed.emit()

    def _on_page_only_changed(self, pid: str, on: bool):
        trial = {**self._page_only, pid: on}
        clashes = hkm.all_conflicts(self._keys, trial)
        if clashes:
            # 取消勾選後會和別的分頁撞鍵，不允許
            chk = self.page_chks[pid]
            chk.blockSignals(True)
            chk.setChecked(True)
            chk.blockSignals(False)
            names = "；".join(f"「{hkm.ACTION_NAME[a]}」和「{hkm.ACTION_NAME[b]}」都是 {hkm.label(self._keys[a])}"
                             for a, b in clashes)
            self._show_error(f"不能取消：{names}。請先把重複的鍵改掉。")
            return
        self._page_only = trial
        self._show_error("")
        self.hotkeys_changed.emit()

    def get_hotkeys(self) -> dict:
        return {"page_only": dict(self._page_only), "keys": dict(self._keys)}

    def get_config(self) -> dict:
        return {"sound_enabled": self.sound_chk.isChecked()}
