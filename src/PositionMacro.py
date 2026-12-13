# -*- coding: utf-8 -*-
"""
PositionMacro.py - 定點點擊：按下觸發鍵時，滑鼠移到指定座標點擊或長按。另提供抓取游標座標（快捷鍵預設 F8）。
"""

import ctypes
import threading
import time
from ctypes import wintypes


from src.common import PollingWorker, is_pressed, is_valid_trigger_key, play_sound

_user32 = ctypes.windll.user32

MOUSE_FLAGS = {
    # 按鍵: (按下旗標, 放開旗標)
    "left": (0x0002, 0x0004),
    "right": (0x0008, 0x0010),
    "middle": (0x0020, 0x0040),
}
BUTTON_LABELS = {"left": "左鍵", "right": "右鍵", "middle": "中鍵"}
MODE_LABELS = {"click": "連點", "hold_key": "按住觸發鍵時長按", "hold_duration": "固定時間長按"}


def normalize_button(value) -> str:
    """相容舊設定檔的中文按鍵名稱（左鍵/右鍵/中鍵）。"""
    text = str(value).lower()
    if text == "right" or "右" in text:
        return "right"
    if text == "middle" or "中" in text:
        return "middle"
    return "left"


def get_cursor_pos():
    pt = wintypes.POINT()
    if _user32.GetCursorPos(ctypes.byref(pt)):
        return int(pt.x), int(pt.y)
    return 0, 0


def set_cursor_pos(x, y):
    _user32.SetCursorPos(int(x), int(y))


class PositionMacro:
    def __init__(self):
        self.rules = []
        self.on_status = None           # on_status(text, level)
        self.on_state_changed = None    # on_state_changed()
        self.on_position_captured = None  # on_position_captured(x, y)，抓座標快捷鍵觸發
        self._worker = PollingWorker(self._poll_loop)
        self._busy_rules = set()        # 正在執行中的規則 id，避免重複觸發
        self._held_buttons = set()      # 目前被程式按住的滑鼠鍵，停止時全部放開
        self._lock = threading.Lock()

    # ---------- 狀態 ----------
    @property
    def is_running(self) -> bool:
        return self._worker.running

    def _status(self, text, level="info"):
        if self.on_status:
            self.on_status(text, level)

    def _state_changed(self):
        if self.on_state_changed:
            self.on_state_changed()

    # ---------- 規則 ----------
    @staticmethod
    def normalize_rule(data: dict) -> dict:
        """把任意來源（設定檔、介面）的規則整理成固定格式。"""
        def num(key, default, cast):
            try:
                return cast(data.get(key, default))
            except (ValueError, TypeError):
                return default

        mode = data.get("action_mode", "click")
        if mode not in MODE_LABELS:
            mode = "click"
        return {
            "trigger_key": str(data.get("trigger_key", "")).strip(),
            "pos_x": num("pos_x", 0, int),
            "pos_y": num("pos_y", 0, int),
            "mouse_button": normalize_button(data.get("mouse_button", "left")),
            "action_mode": mode,
            "click_count": max(1, num("click_count", 1, int)),
            "click_interval": max(0.001, num("click_interval", 0.05, float)),
            "hold_duration": max(0.05, num("hold_duration", 1.0, float)),
            "restore_pos": bool(data.get("restore_pos", True)),
        }

    @staticmethod
    def describe_action(rule: dict) -> str:
        mode = rule["action_mode"]
        if mode == "click":
            return f"連點 {rule['click_count']} 次・間隔 {rule['click_interval']:g}s"
        if mode == "hold_key":
            return "按住觸發鍵時長按"
        return f"長按 {rule['hold_duration']:g}s"

    def update_rules(self, rules):
        self.rules = [dict(r, _id=i) for i, r in enumerate(rules) if is_valid_trigger_key(r.get("trigger_key", ""))]

    # ---------- 啟動 / 停止 ----------
    def start(self):
        if not self.rules:
            self._status("沒有可用的定點規則", "warn")
            return
        if self._worker.start():
            play_sound("start")
            self._status(f"定點點擊已啟動（{len(self.rules)} 條規則）", "ok")
            self._state_changed()

    def stop(self):
        was_running = self.is_running
        self._worker.stop()
        self.release_all()
        if was_running:
            play_sound("stop")
            self._status("定點點擊已停止", "info")
            self._state_changed()

    def release_all(self):
        """放開所有被程式按住的滑鼠鍵（停止、關閉程式時呼叫，避免按鍵卡住）。"""
        with self._lock:
            buttons = list(self._held_buttons)
            self._held_buttons.clear()
        for btn in buttons:
            _user32.mouse_event(MOUSE_FLAGS[btn][1], 0, 0, 0, 0)

    def test_rule(self, rule: dict):
        """不需啟動監測，直接執行一次規則。長按模式改為長按 0.5 秒。"""
        rule = dict(rule, _id=f"test-{id(rule)}")
        if rule["action_mode"] == "hold_key":
            rule["action_mode"] = "hold_duration"
            rule["hold_duration"] = 0.5
        self._status(f"測試規則：{rule['trigger_key']} → ({rule['pos_x']}, {rule['pos_y']})", "info")
        threading.Thread(target=self._execute, args=(rule, None), daemon=True).start()

    # ---------- 內部 ----------
    def _press(self, btn):
        with self._lock:
            self._held_buttons.add(btn)
        _user32.mouse_event(MOUSE_FLAGS[btn][0], 0, 0, 0, 0)

    def _release(self, btn):
        _user32.mouse_event(MOUSE_FLAGS[btn][1], 0, 0, 0, 0)
        with self._lock:
            self._held_buttons.discard(btn)

    def _poll_loop(self, stop_event):
        pressed = set()
        while not stop_event.is_set():
            for rule in self.rules:
                rid = rule["_id"]
                if is_pressed(rule["trigger_key"]):
                    if rid not in pressed:
                        pressed.add(rid)
                        threading.Thread(target=self._execute, args=(rule, stop_event), daemon=True).start()
                else:
                    pressed.discard(rid)
            stop_event.wait(0.01)

    def _execute(self, rule, stop_event):
        """執行一條規則。stop_event 為 None 代表測試模式。"""
        rid = rule["_id"]
        with self._lock:
            if rid in self._busy_rules:
                return
            self._busy_rules.add(rid)

        def stopped():
            return stop_event is not None and stop_event.is_set()

        btn = rule["mouse_button"]
        try:
            orig = get_cursor_pos() if rule["restore_pos"] else None
            set_cursor_pos(rule["pos_x"], rule["pos_y"])
            time.sleep(0.01)

            mode = rule["action_mode"]
            if mode == "click":
                for i in range(rule["click_count"]):
                    if stopped():
                        break
                    self._press(btn)
                    time.sleep(0.01)
                    self._release(btn)
                    if i < rule["click_count"] - 1:
                        time.sleep(rule["click_interval"])
            elif mode == "hold_duration":
                self._press(btn)
                end = time.time() + rule["hold_duration"]
                while time.time() < end and not stopped():
                    time.sleep(0.01)
                self._release(btn)
            elif mode == "hold_key":
                self._press(btn)
                while not stopped() and is_pressed(rule["trigger_key"]):
                    time.sleep(0.01)
                self._release(btn)

            if orig is not None:
                time.sleep(0.01)
                set_cursor_pos(*orig)
        except Exception as e:
            self._status(f"定點動作失敗：{e}", "error")
        finally:
            if btn in self._held_buttons:
                self._release(btn)
            with self._lock:
                self._busy_rules.discard(rid)

    # ---------- 抓座標（快捷鍵由 HotkeyManager 處理，預設 F8）----------
    def capture_position(self):
        x, y = get_cursor_pos()
        play_sound("capture")
        if self.on_position_captured:
            self.on_position_captured(x, y)
