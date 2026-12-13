# -*- coding: utf-8 -*-
"""
TrackLibrary.py - 軌跡庫：把滑鼠軌跡存成 tracks/ 資料夾裡的 JSON 檔（和 config.json 放在同一層）。
一個檔案存一條軌跡，內容是「錄製的事件」或「運動產生器的參數」其中一種。
"""

import json
import os
import re
import time

from pynput.mouse import Button

from src import MotionGenerator
from src.ConfigManager import app_dir

TRACK_DIR = os.path.join(app_dir(), "tracks")


def _path(name: str) -> str:
    safe = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip(" .") or "未命名"
    return os.path.join(TRACK_DIR, safe + ".json")


def _encode(events) -> list:
    out = []
    for ev in events:
        if ev[0] == "move":
            out.append(["m", int(ev[1]), int(ev[2]), round(ev[3], 4)])
        else:
            out.append(["c", int(ev[1]), int(ev[2]), ev[3].name, bool(ev[4]), round(ev[5], 4)])
    return out


def _decode(data) -> list:
    events = []
    for ev in data:
        if ev[0] == "m":
            events.append(("move", ev[1], ev[2], ev[3]))
        else:
            events.append(("click", ev[1], ev[2], getattr(Button, ev[3], Button.left), ev[4], ev[5]))
    return events


def exists(name: str) -> bool:
    return os.path.exists(_path(name))


def save_track(name: str, events=None, pattern=None):
    """events 與 pattern 擇一。同名會覆蓋。"""
    os.makedirs(TRACK_DIR, exist_ok=True)
    payload = {"name": name, "saved_at": time.strftime("%Y-%m-%d %H:%M")}
    if pattern is not None:
        payload["pattern"] = MotionGenerator.normalize(pattern)
    else:
        payload["events"] = _encode(events or [])
    path = _path(name)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False)
    os.replace(tmp, path)


def load_track(name: str) -> dict:
    """回傳 {"events": [...]} 或 {"pattern": {...}}。"""
    with open(_path(name), "r", encoding="utf-8") as f:
        data = json.load(f)
    if "pattern" in data:
        return {"pattern": MotionGenerator.normalize(data["pattern"])}
    return {"events": _decode(data.get("events", []))}


def delete_track(name: str):
    path = _path(name)
    if os.path.exists(path):
        os.remove(path)


def list_tracks() -> list:
    """回傳 [{"name", "summary", "saved_at"}]，依名稱排序。壞掉的檔案略過。"""
    if not os.path.isdir(TRACK_DIR):
        return []
    items = []
    for fn in os.listdir(TRACK_DIR):
        if not fn.endswith(".json"):
            continue
        try:
            with open(os.path.join(TRACK_DIR, fn), "r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception:
            continue
        name = data.get("name") or fn[:-5]
        if "pattern" in data:
            summary = MotionGenerator.describe(data["pattern"])
        else:
            ev = data.get("events", [])
            summary = f"錄製・{len(ev)} 個節點・{(ev[-1][-1] if ev else 0):.1f} 秒"
        items.append({"name": name, "summary": summary, "saved_at": data.get("saved_at", "")})
    return sorted(items, key=lambda d: d["name"])
