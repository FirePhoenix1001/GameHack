# -*- coding: utf-8 -*-
"""
KeyboardMacro.py - 按鍵映射：按下觸發鍵時，依序執行一串「步驟」送出回饋鍵。
觸發鍵用 keyboard 套件偵測；回饋鍵用 pynput 送出（沿用原本對遊戲有效的送鍵方式）。
啟動鍵由 HotkeyManager 統一處理（預設 F6），按下時呼叫 toggle()。
"""

import logging
import threading
import time

from pynput import keyboard as pynput_kb

from src.common import (
    PollingWorker, is_pressed, is_valid_trigger_key, key_label, play_sound, to_pynput_key,
)

log = logging.getLogger(__name__)

# 每個步驟的動作
#   tap（點按）：按下，按住 duration 秒，放開
#   hold（按住到最後）：按下後不放，等全部步驟做完再一起放開（後按的先放），用來做 Shift+A 這種組合
ACTION_LABELS = {"tap": "點按", "hold": "按住到最後"}
DEFAULT_STEP = {"key": "", "action": "tap", "duration": 0.03, "wait": 0.05}
RELEASE_GAP = 0.01     # 最後放開「按住到最後」的鍵時，鍵與鍵之間的間隔


def _num(value, default, lo=0.0, hi=10.0) -> float:
    try:
        return min(hi, max(lo, float(value)))
    except (ValueError, TypeError):
        return default


def normalize_step(step) -> dict:
    if isinstance(step, str):
        step = {"key": step}
    step = step if isinstance(step, dict) else {}
    action = step.get("action", "tap")
    return {
        "key": str(step.get("key", "")).strip(),
        "action": action if action in ACTION_LABELS else "tap",
        "duration": round(_num(step.get("duration"), DEFAULT_STEP["duration"]), 3),
        "wait": round(_num(step.get("wait"), DEFAULT_STEP["wait"]), 3),
    }


def describe_steps(rule: dict) -> str:
    """把步驟寫成一行文字，例如「按住 Shift → A → B」。"""
    parts = [("按住 " if s["action"] == "hold" else "") + key_label(s["key"])
             for s in rule.get("steps", []) if s["key"]]
    return " → ".join(parts) or "（沒有回饋鍵）"


def total_time(rule: dict) -> float:
    """大約要花多少秒才送完。"""
    steps = rule.get("steps", [])
    t = sum((s["duration"] if s["action"] == "tap" else 0) + s["wait"] for s in steps)
    holds = sum(1 for s in steps if s["action"] == "hold")
    return t + RELEASE_GAP * max(0, holds - 1)


class KeyboardMacro:
    def __init__(self):
        self.kb_ctrl = pynput_kb.Controller()
        self.rules = []                 # 只含驗證過的規則
        self._toggle_lock = threading.Lock()
        self.on_status = None           # on_status(text, level)
        self.on_state_changed = None    # on_state_changed()
        self._worker = PollingWorker(self._poll_loop)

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
    # 規則格式：{"trigger": "w", "steps": [{"key": "p", "action": "hold", "duration": 0.03, "wait": 0.05}, ...]}
    @staticmethod
    def normalize_rule(rule) -> dict:
        """
        把設定檔或介面的規則整理成固定格式，並相容兩種舊格式：
          [觸發鍵, 回饋鍵1, 回饋鍵2, 延遲]
          {"trigger", "keys": [...], "mode": "combo"/"sequence", "delay"}
        """
        if isinstance(rule, (list, tuple)):
            items = list(rule) + [""] * 4
            rule = {"trigger": items[0], "keys": [items[1], items[2]], "mode": "combo", "delay": items[3]}
        rule = rule if isinstance(rule, dict) else {}
        if "steps" in rule:
            steps = [normalize_step(s) for s in rule.get("steps") or []]
        else:
            keys = [str(k).strip() for k in rule.get("keys", []) if str(k).strip()]
            delay = _num(rule.get("delay"), 0.05)
            if rule.get("mode") == "sequence":
                # 舊的依序點按：每個鍵點一下，鍵與鍵之間等 delay
                steps = [normalize_step({"key": k, "action": "tap", "wait": delay if i < len(keys) - 1 else 0})
                         for i, k in enumerate(keys)]
            else:
                # 舊的組合鍵：每個鍵按住，之後等 delay，最後一起放開
                steps = [normalize_step({"key": k, "action": "hold", "wait": delay}) for k in keys]
        return {"trigger": str(rule.get("trigger", "")).strip(), "steps": [s for s in steps if s["key"]]}

    @classmethod
    def validate_rule(cls, rule) -> list:
        """回傳錯誤訊息列表（空的代表沒問題）。"""
        r = cls.normalize_rule(rule)
        errors = []
        if not is_valid_trigger_key(r["trigger"]):
            errors.append("請選擇觸發鍵")
        if not r["steps"]:
            errors.append("至少要有一個回饋鍵")
        elif any(to_pynput_key(s["key"]) is None for s in r["steps"]):
            errors.append("回饋鍵名稱無法辨識")
        return errors

    def update_rules(self, rules):
        """只保留驗證通過的規則（可在監測中途即時更新）。"""
        self.rules = [self.normalize_rule(r) for r in rules if not self.validate_rule(r)]

    # ---------- 啟動 / 停止 ----------
    def toggle(self):
        with self._toggle_lock:
            if self.is_running:
                self.stop()
            else:
                self.start()

    def start(self):
        if not self.rules:
            self._status("沒有可用的按鍵映射規則", "warn")
            return
        if self._worker.start():
            play_sound("start")
            self._status(f"按鍵映射已啟動（{len(self.rules)} 條規則）", "ok")
            self._state_changed()

    def stop(self):
        if not self.is_running:
            return
        self._worker.stop()
        play_sound("stop")
        self._status("按鍵映射已停止", "info")
        self._state_changed()

    def shutdown(self):
        self.stop()

    # ---------- 內部 ----------
    def _poll_loop(self, stop_event):
        pressed = set()
        while not stop_event.is_set():
            for idx, rule in enumerate(self.rules):
                key = (idx, rule["trigger"])
                if is_pressed(rule["trigger"]):
                    if key not in pressed:
                        pressed.add(key)
                        threading.Thread(target=self._send, args=(rule,), daemon=True).start()
                else:
                    pressed.discard(key)
            stop_event.wait(0.01)

    def _send(self, rule):
        """依序執行每個步驟；「按住到最後」的鍵在全部做完後反序放開。保證按下的鍵最後都會放開。"""
        held = []
        try:
            for step in rule["steps"]:
                key = to_pynput_key(step["key"])
                self.kb_ctrl.press(key)
                if step["action"] == "hold":
                    held.append(key)
                else:
                    try:
                        time.sleep(step["duration"])
                    finally:
                        self.kb_ctrl.release(key)
                if step["wait"] > 0:
                    time.sleep(step["wait"])
        except Exception as e:
            self._status(f"送出按鍵失敗：{e}", "error")
        finally:
            for i, key in enumerate(reversed(held)):
                try:
                    self.kb_ctrl.release(key)
                except Exception:
                    pass
                if i < len(held) - 1:
                    time.sleep(RELEASE_GAP)
