# -*- coding: utf-8 -*-
"""
MotionGenerator.py - 依參數產生滑鼠運動軌跡（圓周、垂直來回、水平來回、區塊內隨機）。
產生的事件格式和錄製的一樣：('move', x, y, t) / ('click', x, y, button, pressed, t)，
所以可以直接交給 MouseMacro 播放。所有座標都是實體像素。
"""

import math
import random

from pynput.mouse import Button

PATTERN_LABELS = {
    "ellipse": "橢圓運動",
    "vertical": "垂直來回",
    "horizontal": "水平來回",
    "random": "區塊內隨機",
}
HOLD_LABELS = {"none": "不按", "left": "左鍵", "right": "右鍵"}

STEP = 0.01  # 每 0.01 秒一個點（約 100 Hz）

DEFAULT_SPEC = {
    "type": "ellipse",
    "x": 500, "y": 300, "width": 200, "height": 200,   # 運動範圍
    "cycle_time": 1.0,      # 橢圓：轉一圈的秒數；垂直/水平：來回一趟的秒數
    "clockwise": True,      # 橢圓方向
    "random_speed": False,  # 橢圓/垂直/水平：總時間不變，但過程中忽快忽慢
    "speed_variation": 0.5, # 隨機速度的變化幅度（0.5 = 速度在 0.5～1.5 倍之間變化）
    "points": 8,            # 隨機：每輪經過幾個隨機點
    "segment_time": 0.3,    # 隨機：每段移動秒數
    "hold_button": "none",  # 移動時按住的滑鼠鍵
}


def normalize(spec: dict) -> dict:
    """補齊缺少的欄位並修正不合理的數值。"""
    s = dict(DEFAULT_SPEC)
    s.update(spec or {})
    if s["type"] == "circle":          # 舊版的「圓周運動」改名為橢圓
        s["type"] = "ellipse"
    if s["type"] not in PATTERN_LABELS:
        s["type"] = "ellipse"
    if s["hold_button"] not in HOLD_LABELS:
        s["hold_button"] = "none"
    for key in ("x", "y"):
        s[key] = int(s[key])
    s["width"] = max(1, int(s["width"]))
    s["height"] = max(1, int(s["height"]))
    s["cycle_time"] = max(0.05, float(s["cycle_time"]))
    s["segment_time"] = max(0.02, float(s["segment_time"]))
    s["points"] = max(1, int(s["points"]))
    s["clockwise"] = bool(s["clockwise"])
    s["random_speed"] = bool(s["random_speed"])
    s["speed_variation"] = min(0.9, max(0.1, float(s["speed_variation"])))
    return s


def cycle_duration(spec: dict) -> float:
    s = normalize(spec)
    if s["type"] == "random":
        return s["points"] * s["segment_time"]
    return s["cycle_time"]


def describe(spec: dict) -> str:
    s = normalize(spec)
    area = f"範圍 {s['width']}×{s['height']}"
    hold = "" if s["hold_button"] == "none" else f"・按住{HOLD_LABELS[s['hold_button']]}"
    if s["type"] == "ellipse":
        way = "順時針" if s["clockwise"] else "逆時針"
        detail = f"{s['width']}×{s['height']}・{way}・一圈 {s['cycle_time']:g} 秒"
    elif s["type"] == "random":
        detail = f"{area}・每輪 {s['points']} 點・每段 {s['segment_time']:g} 秒"
    elif s["type"] == "vertical":
        detail = f"距離 {s['height']}・來回 {s['cycle_time']:g} 秒"
    else:
        detail = f"距離 {s['width']}・來回 {s['cycle_time']:g} 秒"
    speed = ""
    if s["random_speed"] and s["type"] != "random":
        speed = f"・隨機速度 ±{round(s['speed_variation'] * 100)}%"
    return f"{PATTERN_LABELS[s['type']]}・{detail}{speed}{hold}"


def _smooth(u: float) -> float:
    """緩入緩出，讓移動在起點、終點比較自然。"""
    return u * u * (3 - 2 * u)


def _progress(n: int, s: dict, rng) -> list:
    """
    回傳長度 n+1 的進度表 p[0]=0 … p[n]=1，代表第 i 個時間點走到全程的幾成。
    一般是等速（i/n）；開啟隨機速度時，速度在 1±變化幅度 之間平滑地忽快忽慢，
    但總時間不變（最後一定剛好走完）。每次呼叫的快慢分布都不同。
    """
    if not s["random_speed"]:
        return [i / n for i in range(n + 1)]
    k = rng.randint(3, 6)                       # 一個週期內有幾段快慢變化
    ctrl = [1 + s["speed_variation"] * rng.uniform(-1, 1) for _ in range(k)]
    ctrl.append(ctrl[0])                        # 頭尾速度相同，連續播放時銜接自然
    speeds = []
    for i in range(n):
        pos = (i + 0.5) / n * k
        j = min(int(pos), k - 1)
        f = _smooth(pos - j)
        speeds.append(ctrl[j] * (1 - f) + ctrl[j + 1] * f)
    total = sum(speeds)
    p, acc = [0.0], 0.0
    for v in speeds:
        acc += v
        p.append(acc / total)
    p[-1] = 1.0
    return p


def generate(spec: dict, start=None, rng=None) -> list:
    """
    產生一輪的事件。
    start：上一輪結束時的位置（只有「隨機」會用到，讓每輪銜接不跳點）。
    """
    s = normalize(spec)
    rng = rng or random.Random()
    x, y, w, h = s["x"], s["y"], s["width"], s["height"]
    points = []  # [(t, x, y)]

    if s["type"] == "ellipse":
        # 填滿框選範圍的橢圓：水平半徑 = 寬/2，垂直半徑 = 高/2
        cx, cy, rx, ry = x + w / 2, y + h / 2, w / 2, h / 2
        n = max(8, int(s["cycle_time"] / STEP))
        prog = _progress(n, s, rng)
        sign = 1 if s["clockwise"] else -1   # 螢幕 y 軸向下，角度遞增 = 順時針
        for i in range(n + 1):
            a = -math.pi / 2 + sign * 2 * math.pi * prog[i]   # 從正上方開始
            points.append((i * s["cycle_time"] / n, cx + rx * math.cos(a), cy + ry * math.sin(a)))

    elif s["type"] in ("vertical", "horizontal"):
        half = s["cycle_time"] / 2
        n = max(2, int(half / STEP))
        if s["type"] == "vertical":
            a, b = (x + w / 2, y), (x + w / 2, y + h)
        else:
            a, b = (x, y + h / 2), (x + w, y + h / 2)
        for leg, (p0, p1) in enumerate(((a, b), (b, a))):
            prog = _progress(n, s, rng)   # 去程、回程各自有不同的快慢
            for i in range(0 if leg == 0 else 1, n + 1):
                u = _smooth(prog[i])
                points.append((leg * half + i * half / n,
                               p0[0] + (p1[0] - p0[0]) * u, p0[1] + (p1[1] - p0[1]) * u))

    else:  # random
        def rand_point():
            return x + rng.random() * w, y + rng.random() * h

        cur = start if start and x <= start[0] <= x + w and y <= start[1] <= y + h else rand_point()
        points.append((0.0, *cur))
        n = max(2, int(s["segment_time"] / STEP))
        t0 = 0.0
        for _ in range(s["points"]):
            nxt = rand_point()
            for i in range(1, n + 1):
                u = _smooth(i / n)
                points.append((t0 + i * s["segment_time"] / n,
                               cur[0] + (nxt[0] - cur[0]) * u, cur[1] + (nxt[1] - cur[1]) * u))
            t0 += s["segment_time"]
            cur = nxt

    events = [("move", int(round(px)), int(round(py)), t) for t, px, py in points]
    if s["hold_button"] != "none" and events:
        btn = Button.left if s["hold_button"] == "left" else Button.right
        first, last = events[0], events[-1]
        events.insert(1, ("click", first[1], first[2], btn, True, first[3]))
        events.append(("click", last[1], last[2], btn, False, last[3]))
    return events
