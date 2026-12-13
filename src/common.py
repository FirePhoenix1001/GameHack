# -*- coding: utf-8 -*-
"""
common.py - 各功能模組共用的小工具：音效、按鍵名稱驗證、背景輪詢執行緒。
"""

import threading
import winsound

import keyboard as kb
from pynput.keyboard import Key as PynputKey

# ---------------- 音效 ----------------
# 由設定頁控制是否播放
sound_enabled = True

_SOUNDS = {
    "start": (650, 120),
    "stop": (440, 120),
    "capture": (820, 80),
    "error": (300, 200),
}


def play_sound(kind: str = "start"):
    """在背景播放提示音，不會卡住呼叫端（winsound.Beep 本身會阻塞）。"""
    if not sound_enabled or kind not in _SOUNDS:
        return
    freq, dur = _SOUNDS[kind]

    def _beep():
        try:
            winsound.Beep(freq, dur)
        except Exception:
            pass

    threading.Thread(target=_beep, daemon=True).start()


# ---------------- 按鍵名稱 ----------------
# 下拉清單用的按鍵：(名稱, 顯示文字)。名稱採 pynput 的寫法，存進設定檔的也是這個名稱。
KEY_CHOICES = (
    [(c, c.upper()) for c in "abcdefghijklmnopqrstuvwxyz"]
    + [(c, c) for c in "0123456789"]
    + [(c, c) for c in "/,.;'[]-=`\\"]
    + [("space", "空白鍵"), ("enter", "Enter"), ("tab", "Tab"), ("esc", "Esc"), ("backspace", "Backspace"),
       ("shift", "Shift"), ("ctrl", "Ctrl"), ("alt", "Alt"), ("caps_lock", "Caps Lock"),
       ("up", "↑"), ("down", "↓"), ("left", "←"), ("right", "→"),
       ("insert", "Insert"), ("delete", "Delete"), ("home", "Home"), ("end", "End"),
       ("page_up", "Page Up"), ("page_down", "Page Down")]
    + [(f"f{i}", f"F{i}") for i in range(1, 13)]
)
KEY_LABELS = dict(KEY_CHOICES)

# pynput 名稱 → keyboard 套件名稱（不同的才列）
_KEYBOARD_NAMES = {"page_up": "page up", "page_down": "page down", "caps_lock": "caps lock"}


def key_label(name: str) -> str:
    return KEY_LABELS.get(name, name)


def to_keyboard_name(name: str) -> str:
    name = (name or "").strip()
    return _KEYBOARD_NAMES.get(name.lower(), name)


def is_valid_trigger_key(name: str) -> bool:
    """觸發鍵用 keyboard 套件偵測；可傳 pynput 寫法（page_up）或 keyboard 寫法（page up）。"""
    name = to_keyboard_name(name)
    if not name:
        return False
    try:
        kb.key_to_scan_codes(name)
        return True
    except (ValueError, KeyError):
        return False


def to_pynput_key(name: str):
    """把按鍵名稱轉成 pynput 可送出的按鍵；單一字元直接用，其餘查 pynput 的 Key 名稱。無法轉換回傳 None。"""
    name = (name or "").strip()
    if not name:
        return None
    if len(name) == 1:
        return name
    return getattr(PynputKey, name.lower(), None)


def is_pressed(name: str) -> bool:
    try:
        return kb.is_pressed(to_keyboard_name(name))
    except Exception:
        return False


# ---------------- 背景輪詢執行緒 ----------------
class PollingWorker:
    """
    可安全重複啟動/停止的背景執行緒。
    每次啟動都建立新的 stop_event，舊執行緒看到自己的 event 被設定就會結束，
    避免「停止後馬上啟動」造成兩條執行緒同時在跑。
    """

    def __init__(self, target):
        self._target = target          # target(stop_event)
        self._stop_event = None
        self._thread = None

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive() and not self._stop_event.is_set()

    def start(self) -> bool:
        if self.running:
            return False
        self._stop_event = threading.Event()
        self._thread = threading.Thread(target=self._target, args=(self._stop_event,), daemon=True)
        self._thread.start()
        return True

    def stop(self, wait: float = 0.5):
        if self._stop_event is not None:
            self._stop_event.set()
        if self._thread is not None and self._thread is not threading.current_thread():
            self._thread.join(timeout=wait)
        self._thread = None
