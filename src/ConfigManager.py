# -*- coding: utf-8 -*-
"""
ConfigManager.py - 讀寫 config.json。
所有設定的預設值只放在這裡（DEFAULT_CONFIG），其他模組不要再自己寫一份。
"""

import copy
import json
import logging
import os
import sys

from src import HotkeyManager, MotionGenerator

log = logging.getLogger(__name__)


def app_dir() -> str:
    """開發時為專案根目錄，打包成 exe 後為 exe 所在資料夾。"""
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class ConfigManager:
    DEFAULT_CONFIG = {
        "app_settings": {
            "sound_enabled": True,
            "topmost": False,
        },
        "mouse_settings": {
            "repeat_count": 1,
            "infinite_loop": True,
            "playback_speed": 1.0,
            "generator": dict(MotionGenerator.DEFAULT_SPEC),  # 運動產生器上次的參數
        },
        # 各分頁的啟動鍵；page_only：只在目前分頁有效（這時不同分頁可以共用同一個鍵）
        "hotkey_settings": HotkeyManager.normalize(None),
        # 觸發鍵 → 依序執行 steps。action: tap（點按 duration 秒）/ hold（按住到全部做完）；wait: 這步之後等幾秒
        "keyboard_rules": [
            {"trigger": "w", "steps": [{"key": "p", "action": "hold", "duration": 0.03, "wait": 0.05}, {"key": "d", "action": "hold", "duration": 0.03, "wait": 0.05}]},
            {"trigger": "s", "steps": [{"key": "/", "action": "hold", "duration": 0.03, "wait": 0.05}, {"key": "d", "action": "hold", "duration": 0.03, "wait": 0.05}]},
            {"trigger": "e", "steps": [{"key": "p", "action": "hold", "duration": 0.03, "wait": 0.05}, {"key": "f", "action": "hold", "duration": 0.03, "wait": 0.05}]},
            {"trigger": "c", "steps": [{"key": "/", "action": "hold", "duration": 0.03, "wait": 0.05}, {"key": "f", "action": "hold", "duration": 0.03, "wait": 0.05}]},
            {"trigger": "l", "steps": [{"key": "/", "action": "hold", "duration": 0.03, "wait": 0.05}, {"key": "a", "action": "hold", "duration": 0.03, "wait": 0.05}]},
        ],
        "position_rules": [],
        "image_match_settings": {
            "gallery_region": {"x": 100, "y": 500, "width": 800, "height": 250},
            "sample_region": {"x": 400, "y": 200, "width": 200, "height": 200},
            "hotkey": "space",
            "mouse_action": "move",
            "mouse_speed": 0.0,
            "click_delay_ms": 50,
            "confidence_threshold": 0.45,
            "min_inliers": 6,
            "auto_save_debug": False,
        },
    }

    DICT_SECTIONS = ("app_settings", "mouse_settings", "hotkey_settings", "image_match_settings")
    LIST_SECTIONS = ("keyboard_rules", "position_rules")

    def __init__(self, filename: str = "config.json"):
        self.config_path = os.path.join(app_dir(), filename)

    @classmethod
    def defaults(cls) -> dict:
        return copy.deepcopy(cls.DEFAULT_CONFIG)

    def load_config(self) -> dict:
        """讀取設定檔；檔案不存在或損壞時回傳預設值。缺少的欄位用預設值補上。"""
        config = self.defaults()
        if not os.path.exists(self.config_path):
            return config
        try:
            with open(self.config_path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception as e:
            log.error("讀取設定檔失敗，改用預設值：%s", e)
            return config

        if not isinstance(data, dict):
            return config
        for key in self.DICT_SECTIONS:
            if isinstance(data.get(key), dict):
                config[key].update(data[key])
        # 舊版只有按鍵映射有啟動鍵，存在 keyboard_settings.toggle_key
        old_kb = data.get("keyboard_settings")
        if "hotkey_settings" not in data and isinstance(old_kb, dict) and "toggle_key" in old_kb:
            config["hotkey_settings"]["keys"]["keyboard_toggle"] = str(old_kb["toggle_key"] or "")
        config["hotkey_settings"] = HotkeyManager.normalize(config["hotkey_settings"])
        for key in self.LIST_SECTIONS:
            # 只要檔案裡有這個欄位就照用，即使是空清單（使用者清空規則後不會被預設值填回）
            if isinstance(data.get(key), list):
                config[key] = data[key]
        return config

    def save_config(self, config_data: dict) -> bool:
        """儲存設定檔。先寫到暫存檔再取代，避免寫到一半當掉造成檔案損壞。"""
        payload = {}
        for key in self.DICT_SECTIONS + self.LIST_SECTIONS:
            payload[key] = config_data.get(key, self.DEFAULT_CONFIG[key])
        tmp_path = self.config_path + ".tmp"
        try:
            with open(tmp_path, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False, indent=2)
            os.replace(tmp_path, self.config_path)
            return True
        except Exception as e:
            log.error("儲存設定檔失敗：%s", e)
            return False
