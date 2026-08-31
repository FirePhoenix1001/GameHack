# -*- coding: utf-8 -*-
"""
MatchController.py - 主控制器模組
整合螢幕截圖、特徵匹配、全域快捷鍵與滑鼠自動控制工作流。
"""

import time
import threading
import pyautogui
import pydirectinput
import keyboard
from typing import Callable, Optional, Dict, Any

from src.ConfigManager import ConfigManager
from src.ScreenCapturer import ScreenCapturer, imwrite_utf8
from src.Matcher import ImageMatcher, MatchResult

# 降低 pyautogui 安全延遲以提高反應速度
pyautogui.PAUSE = 0.01
pydirectinput.PAUSE = 0.01


class MatchBotController:
    """自動辨識與滑鼠定位機器人控制器"""

    def __init__(self, config: Optional[dict] = None):
        self.config_manager = ConfigManager()
        if config is not None:
            self.config = config
        else:
            loaded = self.config_manager.load_config()
            self.config = loaded.get("image_match_settings", {})

        self.capturer = ScreenCapturer()
        self.matcher = ImageMatcher(
            min_inliers=self.config.get("min_inliers", 6),
            confidence_threshold=self.config.get("confidence_threshold", 0.45)
        )

        self.is_listening = False
        self.is_processing = False
        self._current_hotkey = None
        self._lock = threading.Lock()

        # 回呼函式
        self.on_log_callback: Optional[Callable[[str], None]] = None
        self.on_result_callback: Optional[Callable[[MatchResult, Dict[str, Any]], None]] = None

    def update_config(self, new_config: dict):
        """更新設定"""
        self.config.update(new_config)
        self.matcher.min_inliers = self.config.get("min_inliers", 6)
        self.matcher.confidence_threshold = self.config.get("confidence_threshold", 0.45)

    def log(self, message: str):
        """記錄日誌並通知 GUI"""
        print(f"[Controller] {message}")
        if self.on_log_callback:
            try:
                self.on_log_callback(message)
            except Exception:
                pass

    def start_hotkey_listener(self) -> bool:
        """啟動全域快捷鍵監聽"""
        with self._lock:
            if self.is_listening:
                return True

            hotkey = self.config.get("hotkey", "space").strip()
            if not hotkey:
                self.log("❌ 快捷鍵未設定，無法啟動監聽。")
                return False

            try:
                if self._current_hotkey:
                    try:
                        keyboard.remove_hotkey(self._current_hotkey)
                    except Exception:
                        pass

                keyboard.add_hotkey(hotkey, self._on_hotkey_pressed)
                self._current_hotkey = hotkey
                self.is_listening = True
                self.log(f"🟢 全域快捷鍵 [{hotkey}] 監聽已啟動！")
                return True
            except Exception as e:
                self.log(f"❌ 註冊快捷鍵 [{hotkey}] 失敗: {e}")
                self.is_listening = False
                return False

    def stop_hotkey_listener(self):
        """停止全域快捷鍵監聽"""
        with self._lock:
            if not self.is_listening:
                return

            try:
                if self._current_hotkey:
                    keyboard.remove_hotkey(self._current_hotkey)
                    self._current_hotkey = None
            except Exception as e:
                self.log(f"⚠️ 移除快捷鍵警告: {e}")
            finally:
                self.is_listening = False
                self.log("🔴 全域快捷鍵監聽已停止。")

    def _on_hotkey_pressed(self):
        """快捷鍵觸發回呼"""
        threading.Thread(target=self.execute_match_and_move, args=("快捷鍵",), daemon=True).start()

    def execute_match_and_move(self, trigger_source: str = "手動測試") -> MatchResult:
        """
        執行完整的「截圖 -> 比對 -> 換算座標 -> 移動滑鼠」流程
        """
        if self.is_processing:
            self.log("⚠️ 前次辨識動作尚在執行中，跳過本次請求。")
            return MatchResult(success=False, message="忙碌中")

        self.is_processing = True
        total_start = time.perf_counter()

        try:
            gallery_reg = self.config.get("gallery_region", {})
            sample_reg = self.config.get("sample_region", {})

            gx, gy, gw, gh = gallery_reg.get("x", 0), gallery_reg.get("y", 0), gallery_reg.get("width", 100), gallery_reg.get("height", 100)
            sx, sy, sw, sh = sample_reg.get("x", 0), sample_reg.get("y", 0), sample_reg.get("width", 100), sample_reg.get("height", 100)

            self.log(f"⚡ [{trigger_source}] 開始截圖與辨識...")

            # 1. 高速截圖
            cap_start = time.perf_counter()
            gallery_img = self.capturer.capture_region(gx, gy, gw, gh)
            sample_img = self.capturer.capture_region(sx, sy, sw, sh)
            cap_elapsed = (time.perf_counter() - cap_start) * 1000

            # 2. 演算法比對
            match_start = time.perf_counter()
            result = self.matcher.match(gallery_img, sample_img)
            match_elapsed = (time.perf_counter() - match_start) * 1000

            action_data = {
                "trigger_source": trigger_source,
                "gallery_img": gallery_img,
                "sample_img": sample_img,
                "cap_time_ms": cap_elapsed,
                "match_time_ms": match_elapsed,
                "target_screen_x": None,
                "target_screen_y": None
            }

            if result.success:
                target_screen_x = int(gx + result.center_x)
                target_screen_y = int(gy + result.center_y)
                action_data["target_screen_x"] = target_screen_x
                action_data["target_screen_y"] = target_screen_y

                total_elapsed = (time.perf_counter() - total_start) * 1000

                self.log(
                    f"✅ 辨識成功！演算法: [{result.algorithm}] | "
                    f"目標座標: ({target_screen_x}, {target_screen_y}) | "
                    f"截圖: {cap_elapsed:.1f}ms, 比對: {match_elapsed:.1f}ms, 總耗時: {total_elapsed:.1f}ms"
                )

                self._perform_mouse_action(target_screen_x, target_screen_y)

                if self.config.get("auto_save_debug", False) and result.debug_image is not None:
                    imwrite_utf8("last_match_debug.png", result.debug_image)

            else:
                total_elapsed = (time.perf_counter() - total_start) * 1000
                self.log(f"❌ 辨識未命中: {result.message} (總耗時: {total_elapsed:.1f}ms)")

            if self.on_result_callback:
                try:
                    self.on_result_callback(result, action_data)
                except Exception as e:
                    print(f"[Controller] GUI 回呼異常: {e}")

            return result

        except Exception as e:
            self.log(f"❌ 執行過程發生未預期錯誤: {e}")
            return MatchResult(success=False, message=str(e))
        finally:
            self.is_processing = False

    def _perform_mouse_action(self, target_x: int, target_y: int):
        action = self.config.get("mouse_action", "move")
        speed = float(self.config.get("mouse_speed", 0.0))
        delay_ms = int(self.config.get("click_delay_ms", 50))

        try:
            if speed > 0:
                pyautogui.moveTo(target_x, target_y, duration=speed)
            else:
                try:
                    pydirectinput.moveTo(target_x, target_y)
                except Exception:
                    pyautogui.moveTo(target_x, target_y)

            if action == "click":
                if delay_ms > 0:
                    time.sleep(delay_ms / 1000.0)
                try:
                    pydirectinput.click()
                except Exception:
                    pyautogui.click()
            elif action == "double_click":
                if delay_ms > 0:
                    time.sleep(delay_ms / 1000.0)
                try:
                    pydirectinput.doubleClick()
                except Exception:
                    pyautogui.doubleClick()

        except Exception as e:
            self.log(f"⚠️ 滑鼠操作異常: {e}")
