import os
import sys
import json

class ConfigManager:
    DEFAULT_CONFIG = {
        "mouse_settings": {
            "repeat_count": 1,
            "infinite_loop": True,
            "playback_speed": 1.0
        },
        "keyboard_rules": [
            ['w', 'p', 'd', 0.05],
            ['s', '/', 'd', 0.05],
            ['e', 'p', 'f', 0.05],
            ['c', '/', 'f', 0.05],
            ['l', '/', 'a', 0.05]
        ],
        "position_rules": [
            {
                "trigger_key": "1",
                "pos_x": 500,
                "pos_y": 500,
                "mouse_button": "左鍵",
                "action_mode": "click",
                "click_count": 5,
                "click_interval": 0.05,
                "hold_duration": 1.0,
                "restore_pos": True
            }
        ],
        "image_match_settings": {
            "gallery_region": {"x": 100, "y": 500, "width": 800, "height": 250},
            "sample_region": {"x": 400, "y": 200, "width": 200, "height": 200},
            "hotkey": "space",
            "mouse_action": "move",
            "mouse_speed": 0.0,
            "click_delay_ms": 50,
            "confidence_threshold": 0.45,
            "min_inliers": 6,
            "auto_save_debug": False
        }
    }

    def __init__(self, filename="config.json"):
        if getattr(sys, 'frozen', False):
            base_dir = os.path.dirname(sys.executable)
        else:
            base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self.config_path = os.path.join(base_dir, filename)

    def load_config(self):
        """讀取設定檔，若不存在或損壞則返回預設設定"""
        if not os.path.exists(self.config_path):
            return self._get_default_copy()

        try:
            with open(self.config_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            # 合併預設值以防缺漏欄位
            config = self._get_default_copy()
            if isinstance(data, dict):
                if "mouse_settings" in data and isinstance(data["mouse_settings"], dict):
                    config["mouse_settings"].update(data["mouse_settings"])
                if "keyboard_rules" in data and isinstance(data["keyboard_rules"], list):
                    config["keyboard_rules"] = data["keyboard_rules"]
                if "position_rules" in data and isinstance(data["position_rules"], list):
                    config["position_rules"] = data["position_rules"]
                if "image_match_settings" in data and isinstance(data["image_match_settings"], dict):
                    config["image_match_settings"].update(data["image_match_settings"])
            return config
        except Exception as e:
            print(f"讀取設定檔失敗，使用預設值: {e}")
            return self._get_default_copy()

    def save_config(self, config_data):
        """儲存設定檔"""
        try:
            save_payload = {
                "mouse_settings": config_data.get("mouse_settings", self.DEFAULT_CONFIG["mouse_settings"]),
                "keyboard_rules": config_data.get("keyboard_rules", self.DEFAULT_CONFIG["keyboard_rules"]),
                "position_rules": config_data.get("position_rules", self.DEFAULT_CONFIG["position_rules"]),
                "image_match_settings": config_data.get("image_match_settings", self.DEFAULT_CONFIG["image_match_settings"])
            }
            with open(self.config_path, 'w', encoding='utf-8') as f:
                json.dump(save_payload, f, ensure_ascii=False, indent=2)
            return True
        except Exception as e:
            print(f"儲存設定檔失敗: {e}")
            return False

    def _get_default_copy(self):
        import copy
        return copy.deepcopy(self.DEFAULT_CONFIG)
