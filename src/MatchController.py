# -*- coding: utf-8 -*-
"""
MatchController.py - 圖像定位流程：快捷鍵 → 截圖 → 比對 → 移動/點擊滑鼠。

注意：pyautogui 在 import 時會呼叫 SetProcessDPIAware，必須在 QApplication 建立之後才 import 本模組。
"""

import os
import threading
import time
from typing import Any, Callable, Dict, Optional

import keyboard
import pyautogui
import pydirectinput

from src.ConfigManager import ConfigManager, app_dir
from src.Matcher import ImageMatcher, MatchResult
from src.ScreenCapturer import ScreenCapturer, imwrite_utf8

# 降低 pyautogui 安全延遲以提高反應速度
pyautogui.PAUSE = 0.01
pydirectinput.PAUSE = 0.01

MOUSE_ACTION_LABELS = {
    "move": "只移動滑鼠",
    "click": "移動並點擊",
    "double_click": "移動並雙擊",
    "none": "只辨識，不動滑鼠",
}
MOUSE_SPEED_LABELS = {
    0.0: "瞬間移動",
    0.05: "平滑・快",
    0.15: "平滑・慢",
}


class MatchBotController:
    def __init__(self, config: Optional[dict] = None):
        self.config = dict(config) if config is not None else ConfigManager.defaults()["image_match_settings"]
        self.capturer = ScreenCapturer()
        self.matcher = ImageMatcher(
            min_inliers=self.config.get("min_inliers", 6),
            confidence_threshold=self.config.get("confidence_threshold", 0.45),
        )
        self.is_listening = False
        self._current_hotkey = None
        self._lock = threading.Lock()
        self._busy = threading.Lock()

        self.on_log: Optional[Callable[[str, str], None]] = None              # on_log(text, level)
        self.on_result: Optional[Callable[[MatchResult, Dict[str, Any]], None]] = None
        self.on_state_changed: Optional[Callable[[], None]] = None

    def update_config(self, new_config: dict):
        old_hotkey = self.config.get("hotkey")
        self.config.update(new_config)
        self.matcher.min_inliers = self.config.get("min_inliers", 6)
        self.matcher.confidence_threshold = self.config.get("confidence_threshold", 0.45)
        # 監聽中修改快捷鍵 → 自動重新註冊
        if self.is_listening and self.config.get("hotkey") != old_hotkey:
            self.stop_hotkey_listener(quiet=True)
            self.start_hotkey_listener()

    def log(self, message: str, level: str = "info"):
        if self.on_log:
            try:
                self.on_log(message, level)
            except Exception:
                pass

    # ---------- 快捷鍵 ----------
    def start_hotkey_listener(self) -> bool:
        with self._lock:
            if self.is_listening:
                return True
            hotkey = str(self.config.get("hotkey", "")).strip()
            if not hotkey:
                self.log("尚未設定快捷鍵", "warn")
                return False
            try:
                keyboard.add_hotkey(hotkey, self.run_async, args=("快捷鍵",))
            except Exception as e:
                self.log(f"快捷鍵「{hotkey}」無法註冊：{e}", "error")
                return False
            self._current_hotkey = hotkey
            self.is_listening = True
        self.log(f"開始監聽快捷鍵「{hotkey}」", "ok")
        if self.on_state_changed:
            self.on_state_changed()
        return True

    def stop_hotkey_listener(self, quiet: bool = False):
        with self._lock:
            if not self.is_listening:
                return
            try:
                if self._current_hotkey:
                    keyboard.remove_hotkey(self._current_hotkey)
            except Exception:
                pass
            self._current_hotkey = None
            self.is_listening = False
        if not quiet:
            self.log("已停止監聽快捷鍵", "info")
            if self.on_state_changed:
                self.on_state_changed()

    # ---------- 比對 ----------
    def run_async(self, trigger_source: str = "手動測試"):
        """在背景執行一次比對，不會卡住介面。"""
        threading.Thread(target=self.execute_match_and_move, args=(trigger_source,), daemon=True).start()

    def execute_match_and_move(self, trigger_source: str = "手動測試") -> MatchResult:
        if not self._busy.acquire(blocking=False):
            self.log("上一次辨識還在進行，略過", "warn")
            return MatchResult(success=False, message="忙碌中")
        try:
            g = self.config.get("gallery_region", {})
            s = self.config.get("sample_region", {})
            gx, gy = g.get("x", 0), g.get("y", 0)

            t0 = time.perf_counter()
            gallery_img = self.capturer.capture_region(gx, gy, g.get("width", 100), g.get("height", 100))
            sample_img = self.capturer.capture_region(s.get("x", 0), s.get("y", 0), s.get("width", 100), s.get("height", 100))
            t1 = time.perf_counter()
            if gallery_img is None or sample_img is None:
                self.log("截圖失敗，請確認區域座標是否在螢幕範圍內", "error")
                return MatchResult(success=False, message="截圖失敗")

            result = self.matcher.match(gallery_img, sample_img)
            t2 = time.perf_counter()

            action_data = {
                "trigger_source": trigger_source,
                "cap_time_ms": (t1 - t0) * 1000,
                "match_time_ms": (t2 - t1) * 1000,
                "target_screen_x": None,
                "target_screen_y": None,
            }

            if result.success:
                tx, ty = int(gx + result.center_x), int(gy + result.center_y)
                action_data["target_screen_x"] = tx
                action_data["target_screen_y"] = ty
                self.log(f"[{trigger_source}] 命中 {result.algorithm}・({tx}, {ty})・{(t2 - t0) * 1000:.0f} ms", "ok")
                self._perform_mouse_action(tx, ty)
                if self.config.get("auto_save_debug", False) and result.debug_image is not None:
                    imwrite_utf8(os.path.join(app_dir(), "last_match_debug.png"), result.debug_image)
            else:
                self.log(f"[{trigger_source}] 未命中：{result.message}", "warn")

            if self.on_result:
                self.on_result(result, action_data)
            return result
        except Exception as e:
            self.log(f"辨識時發生錯誤：{e}", "error")
            return MatchResult(success=False, message=str(e))
        finally:
            self._busy.release()

    def _perform_mouse_action(self, x: int, y: int):
        action = self.config.get("mouse_action", "move")
        if action == "none":
            return
        speed = float(self.config.get("mouse_speed", 0.0))
        delay = int(self.config.get("click_delay_ms", 50)) / 1000.0
        try:
            if speed > 0:
                pyautogui.moveTo(x, y, duration=speed)
            else:
                pydirectinput.moveTo(x, y)
            if action in ("click", "double_click"):
                if delay > 0:
                    time.sleep(delay)
                if action == "click":
                    pydirectinput.click()
                else:
                    pydirectinput.doubleClick()
        except pyautogui.FailSafeException:
            self.log("滑鼠位於螢幕角落，觸發安全保護而中止", "warn")
        except Exception as e:
            self.log(f"滑鼠操作失敗：{e}", "error")
