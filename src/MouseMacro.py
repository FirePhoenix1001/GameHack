# -*- coding: utf-8 -*-
"""
MouseMacro.py - 滑鼠軌跡錄製與播放。快捷鍵由 HotkeyManager 統一處理（預設 F10 錄製、F9 播放）。
"""

import threading
import time

from pynput import mouse

from src import MotionGenerator
from src.common import play_sound


class MouseMacro:
    def __init__(self):
        self.mouse_ctrl = mouse.Controller()
        self.config = {"repeat_count": 1, "infinite_loop": True, "playback_speed": 1.0}
        self.recorded_events = []   # ('move', x, y, t) 或 ('click', x, y, button, pressed, t)
        self.pattern = None         # 運動產生器參數；不是 None 時播放它，而不是 recorded_events
        self.source_name = ""       # 目前內容的名稱（從軌跡庫載入時）
        self.is_recording = False
        self.on_status = None           # on_status(text, level)
        self.on_state_changed = None    # on_state_changed()

        self._record_listener = None
        self.key_hint = {"record": "F10", "play": "F9"}   # 狀態訊息裡顯示的快捷鍵，由介面更新
        self._record_start = 0.0
        self._play_stop = None          # 目前播放執行緒的 stop event
        self._play_thread = None
        self._held_buttons = set()

    # ---------- 狀態 ----------
    @property
    def is_playing(self) -> bool:
        return self._play_thread is not None and self._play_thread.is_alive() and not self._play_stop.is_set()

    @property
    def duration(self) -> float:
        if self.pattern is not None:
            return MotionGenerator.cycle_duration(self.pattern)
        return self.recorded_events[-1][-1] if self.recorded_events else 0.0

    @property
    def has_content(self) -> bool:
        return self.pattern is not None or bool(self.recorded_events)

    def describe(self) -> str:
        if self.pattern is not None:
            return MotionGenerator.describe(self.pattern)
        return f"錄製・{len(self.recorded_events)} 個節點・{self.duration:.1f} 秒"

    def set_events(self, events, name: str = ""):
        """換成一段錄製內容（例如從軌跡庫載入）。播放或錄製中不能換。"""
        if self.is_playing or self.is_recording:
            return False
        self.recorded_events = list(events)
        self.pattern = None
        self.source_name = name
        self._state_changed()
        return True

    def set_pattern(self, spec: dict, name: str = ""):
        """換成運動產生器的軌跡。播放或錄製中不能換。"""
        if self.is_playing or self.is_recording:
            return False
        self.pattern = MotionGenerator.normalize(spec)
        self.source_name = name
        self._state_changed()
        return True

    def update_config(self, key, value):
        self.config[key] = value

    def _status(self, text, level="info"):
        if self.on_status:
            self.on_status(text, level)

    def _state_changed(self):
        if self.on_state_changed:
            self.on_state_changed()

    # ---------- 錄製 ----------
    def _hint(self, which: str) -> str:
        key = self.key_hint.get(which, "")
        return f"（{key} 停止）" if key else ""

    def toggle_recording(self):
        if self.is_recording:
            self.stop_recording()
        else:
            self.start_recording()

    def start_recording(self):
        if self.is_recording:
            return
        if self.is_playing:
            self._status("播放中無法錄製，請先停止播放", "warn")
            return
        self.recorded_events = []
        self.pattern = None
        self.source_name = ""
        self._record_start = time.time()
        self.is_recording = True

        def on_move(x, y):
            if self.is_recording:
                self.recorded_events.append(("move", x, y, time.time() - self._record_start))

        def on_click(x, y, button, pressed):
            if self.is_recording:
                self.recorded_events.append(("click", x, y, button, pressed, time.time() - self._record_start))

        self._record_listener = mouse.Listener(on_move=on_move, on_click=on_click)
        self._record_listener.start()
        play_sound("start")
        self._status(f"錄製中…{self._hint('record')}", "rec")
        self._state_changed()

    def stop_recording(self):
        if not self.is_recording:
            return
        self.is_recording = False
        if self._record_listener:
            self._record_listener.stop()
            self._record_listener = None
        self._drop_unmatched_presses()
        play_sound("stop")
        self._status(f"錄製完成：{len(self.recorded_events)} 個節點，{self.duration:.1f} 秒", "ok")
        self._state_changed()

    def _drop_unmatched_presses(self):
        """
        移除「有按下、沒放開」的點擊（通常是用滑鼠點停止按鈕時留下的）。
        不移除的話，播放結束時滑鼠鍵會一直卡在按下狀態。
        """
        open_press = {}
        drop = set()
        for i, ev in enumerate(self.recorded_events):
            if ev[0] != "click":
                continue
            button, pressed = ev[3], ev[4]
            if pressed:
                open_press[button] = i
            elif button in open_press:
                del open_press[button]
            else:
                drop.add(i)  # 只有放開沒有按下（錄製開始前就按著的鍵）
        drop.update(open_press.values())
        if drop:
            self.recorded_events = [ev for i, ev in enumerate(self.recorded_events) if i not in drop]

    # ---------- 播放 ----------
    def toggle_playback(self):
        if self.is_playing:
            self.stop_playback()
        else:
            self.play_recording()

    def play_recording(self):
        if self.is_recording:
            self._status("錄製中無法播放，請先停止錄製", "warn")
            return
        if not self.has_content:
            self._status("還沒有可播放的軌跡：先錄製，或新增運動軌跡、從軌跡庫載入", "warn")
            return
        if self.is_playing:
            return
        self._play_stop = threading.Event()
        self._play_thread = threading.Thread(target=self._play_loop, args=(self._play_stop,), daemon=True)
        self._play_thread.start()
        play_sound("start")
        self._state_changed()

    def stop_playback(self):
        if self._play_stop is not None:
            self._play_stop.set()

    def _play_loop(self, stop_event):
        recorded = list(self.recorded_events)
        pattern = dict(self.pattern) if self.pattern is not None else None
        infinite = bool(self.config.get("infinite_loop", True))
        repeat = max(1, int(self.config.get("repeat_count", 1)))
        speed = float(self.config.get("playback_speed", 1.0))
        if speed <= 0:
            speed = 1.0

        count = 0
        try:
            while not stop_event.is_set():
                count += 1
                self._status(f"播放中 {count}/{'∞' if infinite else repeat}{self._hint('play')}", "play")
                if pattern is not None:
                    # 每一輪重新產生（隨機軌跡每輪都不同），並從目前游標位置接續
                    events = MotionGenerator.generate(pattern, start=self.mouse_ctrl.position)
                else:
                    events = recorded
                start = time.perf_counter()
                for ev in events:
                    target = ev[-1] / speed
                    while not stop_event.is_set():
                        remaining = target - (time.perf_counter() - start)
                        if remaining <= 0:
                            break
                        time.sleep(min(remaining, 0.005))
                    if stop_event.is_set():
                        break
                    if ev[0] == "move":
                        self.mouse_ctrl.position = (ev[1], ev[2])
                    else:
                        _, x, y, button, pressed, _t = ev
                        self.mouse_ctrl.position = (x, y)
                        if pressed:
                            self.mouse_ctrl.press(button)
                            self._held_buttons.add(button)
                        else:
                            self.mouse_ctrl.release(button)
                            self._held_buttons.discard(button)
                if not infinite and count >= repeat:
                    break
        except Exception as e:
            self._status(f"播放失敗：{e}", "error")
        finally:
            self.release_all()
            stop_event.set()
            play_sound("stop")
            self._status(f"播放結束（共 {count} 次）", "info")
            self._state_changed()

    def release_all(self):
        """放開播放中被按住的滑鼠鍵，避免中途停止時按鍵卡住。"""
        for button in list(self._held_buttons):
            try:
                self.mouse_ctrl.release(button)
            except Exception:
                pass
        self._held_buttons.clear()

    def shutdown(self):
        self.stop_playback()
        if self._play_thread is not None:
            self._play_thread.join(timeout=0.5)
        self.release_all()
        if self.is_recording:
            self.is_recording = False
            if self._record_listener:
                self._record_listener.stop()
