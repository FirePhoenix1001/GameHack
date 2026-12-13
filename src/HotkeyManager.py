# -*- coding: utf-8 -*-
"""
HotkeyManager.py - 所有分頁的啟動鍵（全域快捷鍵）集中在這裡註冊。

- 每個「動作」（例如滑鼠錄製、按鍵映射啟動）對應一個按鍵，可以設成空字串代表不使用。
- page_only 是「每個分頁各自」的設定：{分頁 id: True/False}。
  True（預設）：只有程式切到那個分頁時才有效。
  False：這個分頁的鍵在任何地方按都有效。
- 同一個鍵可以給兩個不同分頁用，條件是「兩個分頁都勾選只在該分頁有效」，這樣它們永遠不會同時生效；
  只要其中一個是全域的，就會在另一個分頁同時觸發，所以不允許。同一個分頁裡的兩個動作永遠不能同一個鍵。
- 這個模組只負責「哪個鍵被按了」，透過 on_hotkey(key) 通知；要執行哪個動作由介面決定
  （因為 page_only 需要知道目前在哪個分頁）。
"""

import logging

import keyboard

from src.common import key_label, to_keyboard_name

log = logging.getLogger(__name__)

# (動作 id, 所屬分頁 id, 分頁名稱, 動作說明, 預設按鍵)
ACTIONS = [
    ("mouse_record", "mouse", "滑鼠錄製", "開始／停止錄製", "f10"),
    ("mouse_play", "mouse", "滑鼠錄製", "開始／停止播放", "f9"),
    ("keyboard_toggle", "keyboard", "按鍵映射", "啟動／停止", "f6"),
    ("position_toggle", "position", "定點點擊", "啟動／停止", "f7"),
    ("position_capture", "position", "定點點擊", "抓取游標座標", "f8"),
    ("match_toggle", "match", "圖像定位", "開始／停止監聽", ""),
]
ACTION_PAGE = {a[0]: a[1] for a in ACTIONS}
ACTION_NAME = {a[0]: f"{a[2]}・{a[3]}" for a in ACTIONS}
PAGES = list(dict.fromkeys((a[1], a[2]) for a in ACTIONS))    # [(分頁 id, 分頁名稱)]，依出現順序
PAGE_NAME = dict(PAGES)
DEFAULT_SETTINGS = {"page_only": {pid: True for pid, _ in PAGES}, "keys": {a[0]: a[4] for a in ACTIONS}}


def normalize(settings) -> dict:
    settings = settings if isinstance(settings, dict) else {}
    keys = dict(DEFAULT_SETTINGS["keys"])
    if isinstance(settings.get("keys"), dict):
        for aid in keys:
            if aid in settings["keys"]:
                keys[aid] = str(settings["keys"][aid] or "").strip()
    page_only = dict(DEFAULT_SETTINGS["page_only"])
    raw = settings.get("page_only", True)
    if isinstance(raw, dict):
        for pid in page_only:
            page_only[pid] = bool(raw.get(pid, True))
    else:   # 舊版是一個總開關
        page_only = {pid: bool(raw) for pid in page_only}
    return {"page_only": page_only, "keys": keys}


def _clash(a: str, b: str, page_only: dict) -> bool:
    """動作 a、b 用同一個鍵時是否衝突。"""
    pa, pb = ACTION_PAGE[a], ACTION_PAGE[b]
    return pa == pb or not (page_only.get(pa) and page_only.get(pb))


def conflict(keys: dict, page_only: dict, action_id: str, key: str):
    """如果把 action_id 設成 key 會和別的動作衝突，回傳那個動作的 id；沒衝突回傳 None。"""
    if not key:
        return None
    for other, k in keys.items():
        if other == action_id or k != key:
            continue
        if _clash(action_id, other, page_only):
            return other
    return None


def all_conflicts(keys: dict, page_only: dict) -> list:
    """回傳所有衝突的 (動作 a, 動作 b)。"""
    ids = list(keys)
    out = []
    for i, a in enumerate(ids):
        for b in ids[i + 1:]:
            if keys[a] and keys[a] == keys[b] and _clash(a, b, page_only):
                out.append((a, b))
    return out


def active_actions(keys: dict, page_only: dict, key: str, current_page: str) -> list:
    """按下 key 時，在目前分頁 current_page 應該執行的動作。"""
    return [a for a, k in keys.items()
            if k == key and (not page_only.get(ACTION_PAGE[a]) or ACTION_PAGE[a] == current_page)]


def label(key: str) -> str:
    return key_label(key) if key else ""


class HotkeyManager:
    """
    用 keyboard 套件的全域鍵盤事件自己判斷快捷鍵。
    不用 keyboard.add_hotkey，因為它的 trigger_on_release=True 在 0.13.5 版完全不會觸發
    （放開時套件先把按鍵移出「按下中」清單，才去比對快捷鍵，所以永遠比對不到）。
    規則：按下時觸發一次；按住不放時鍵盤自動重複的「按下」會被忽略，放開後才能再觸發。
    按住 Shift、Ctrl 等修飾鍵時也照樣觸發（和舊版 pynput 的行為一樣）。
    """

    def __init__(self):
        self.on_hotkey = None      # on_hotkey(key)，在 keyboard 套件的執行緒呼叫
        self._by_scan = {}         # 掃描碼 -> 按鍵名稱
        self._down = set()         # 目前按著的掃描碼（用來忽略自動重複）
        self._hook = None

    def apply(self, keys: dict) -> list:
        """依照 {動作: 按鍵} 重新設定。回傳無法辨識的按鍵。"""
        failed = []
        by_scan = {}
        for key in sorted({k for k in keys.values() if k}):
            try:
                for code in keyboard.key_to_scan_codes(to_keyboard_name(key)):
                    by_scan[code] = key
            except Exception as e:
                log.error("快捷鍵「%s」無法辨識：%s", key, e)
                failed.append(key)
        self._by_scan = by_scan
        if self._hook is None:
            try:
                self._hook = keyboard.hook(self._on_event)
            except Exception as e:
                log.error("無法監聽鍵盤：%s", e)
                return sorted({k for k in keys.values() if k})
        log.info("快捷鍵：%s", {a: k for a, k in keys.items() if k})
        return failed

    def _on_event(self, event):
        code = event.scan_code
        if event.event_type == keyboard.KEY_DOWN:
            if code in self._down:
                return              # 按住不放的自動重複
            self._down.add(code)
            key = self._by_scan.get(code)
            if key and self.on_hotkey:
                self.on_hotkey(key)
        else:
            self._down.discard(code)

    def stop(self):
        if self._hook is not None:
            try:
                keyboard.unhook(self._hook)
            except Exception:
                pass
            self._hook = None
        self._by_scan = {}
        self._down.clear()
