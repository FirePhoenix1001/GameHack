import time
import threading
import ctypes
from ctypes import wintypes
import winsound
from pynput import mouse, keyboard as pynput_kb
import keyboard as kb

MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010
MOUSEEVENTF_MIDDLEDOWN = 0x0020
MOUSEEVENTF_MIDDLEUP = 0x0040

class PositionMacro:
    def __init__(self):
        self.is_running = False
        self.mouse_ctrl = mouse.Controller()
        self.thread = None
        self.rules = []
        self.status_callback = None
        self.hotkey_listener = None
        self.on_pos_captured_callback = None
        self.active_holds = set() # 追蹤正在執行的長按規則

    def play_sound(self, sound_type='notice'):
        try:
            if sound_type == 'start':
                winsound.Beep(650, 150)
            elif sound_type == 'stop':
                winsound.Beep(450, 150)
            elif sound_type == 'capture':
                winsound.Beep(800, 100)
            elif sound_type == 'notice':
                winsound.MessageBeep()
        except Exception:
            pass

    def get_mouse_position(self):
        """獲取目前滑鼠游標座標 (整數)"""
        try:
            pt = wintypes.POINT()
            if ctypes.windll.user32.GetCursorPos(ctypes.byref(pt)):
                return int(pt.x), int(pt.y)
        except Exception:
            pass
        try:
            pos = self.mouse_ctrl.position
            if pos is not None:
                return int(round(pos[0])), int(round(pos[1]))
        except Exception:
            pass
        return 0, 0

    def set_mouse_position(self, x, y):
        """設定滑鼠游標座標"""
        try:
            ctypes.windll.user32.SetCursorPos(int(x), int(y))
        except Exception:
            try:
                self.mouse_ctrl.position = (int(x), int(y))
            except Exception:
                pass

    def get_button_flags(self, btn_str):
        btn_str = str(btn_str).lower()
        if btn_str == 'right' or '右' in btn_str:
            return MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP, mouse.Button.right
        elif btn_str == 'middle' or '中' in btn_str:
            return MOUSEEVENTF_MIDDLEDOWN, MOUSEEVENTF_MIDDLEUP, mouse.Button.middle
        return MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP, mouse.Button.left

    def press_mouse(self, down_flag, pynput_btn):
        try:
            ctypes.windll.user32.mouse_event(down_flag, 0, 0, 0, 0)
        except Exception:
            try:
                self.mouse_ctrl.press(pynput_btn)
            except Exception:
                pass

    def release_mouse(self, up_flag, pynput_btn):
        try:
            ctypes.windll.user32.mouse_event(up_flag, 0, 0, 0, 0)
        except Exception:
            try:
                self.mouse_ctrl.release(pynput_btn)
            except Exception:
                pass

    def execute_rule_action(self, rule):
        """執行單條規則的滑鼠動作"""
        rule_id = rule.get('id', id(rule))
        if rule_id in self.active_holds:
            return
        
        self.active_holds.add(rule_id)
        try:
            pos_x = int(rule.get('pos_x', 0))
            pos_y = int(rule.get('pos_y', 0))
            down_flag, up_flag, pynput_btn = self.get_button_flags(rule.get('mouse_button', 'left'))
            action_mode = rule.get('action_mode', 'click')
            restore_pos = rule.get('restore_pos', True)
            
            orig_pos = self.get_mouse_position() if restore_pos else None

            # 移至目標座標
            self.set_mouse_position(pos_x, pos_y)
            time.sleep(0.01)

            if action_mode == 'click':
                click_count = max(1, int(rule.get('click_count', 1)))
                interval = max(0.001, float(rule.get('click_interval', 0.05)))
                for i in range(click_count):
                    if not self.is_running and not rule.get('_is_test', False):
                        break
                    self.press_mouse(down_flag, pynput_btn)
                    time.sleep(0.01)
                    self.release_mouse(up_flag, pynput_btn)
                    if i < click_count - 1:
                        time.sleep(interval)

            elif action_mode == 'hold_duration':
                hold_sec = max(0.05, float(rule.get('hold_duration', 1.0)))
                self.press_mouse(down_flag, pynput_btn)
                time.sleep(hold_sec)
                self.release_mouse(up_flag, pynput_btn)

            elif action_mode == 'hold_key':
                trigger_key = rule.get('trigger_key', '')
                self.press_mouse(down_flag, pynput_btn)
                # 當鍵盤按住時保持長按
                while self.is_running or rule.get('_is_test', False):
                    try:
                        if not kb.is_pressed(trigger_key):
                            break
                    except Exception:
                        break
                    time.sleep(0.01)
                self.release_mouse(up_flag, pynput_btn)

            # 復原滑鼠位置
            if orig_pos is not None:
                time.sleep(0.01)
                self.set_mouse_position(orig_pos[0], orig_pos[1])

        except Exception as e:
            if self.status_callback:
                self.status_callback(f"執行定點動作錯誤: {e}", "red")
        finally:
            self.active_holds.discard(rule_id)

    def run_polling(self):
        """背景監測鍵盤按鍵觸發"""
        pressed_states = {}
        
        while self.is_running:
            try:
                for rule in self.rules:
                    if not rule.get('enabled', True):
                        continue
                    trigger = str(rule.get('trigger_key', '')).strip()
                    if not trigger:
                        continue
                    
                    try:
                        is_down = kb.is_pressed(trigger)
                    except Exception:
                        is_down = False
                    
                    rule_key = f"{rule.get('id', id(rule))}_{trigger}"
                    was_down = pressed_states.get(rule_key, False)
                    
                    if is_down and not was_down:
                        pressed_states[rule_key] = True
                        threading.Thread(
                            target=self.execute_rule_action,
                            args=(rule,),
                            daemon=True
                        ).start()
                    elif not is_down and was_down:
                        pressed_states[rule_key] = False

                time.sleep(0.01)
            except Exception as e:
                if self.status_callback:
                    self.status_callback(f"定點監測異常: {e}", "red")
                break

    def start(self, status_cb=None):
        if not self.is_running:
            self.is_running = True
            self.status_callback = status_cb
            self.play_sound('start')
            self.thread = threading.Thread(target=self.run_polling, daemon=True)
            self.thread.start()
            if self.status_callback:
                self.status_callback("🎯 定點點擊/長按監測已啟動", "#2e7d32")

    def stop(self):
        if self.is_running:
            self.is_running = False
            self.play_sound('stop')
            if self.status_callback:
                self.status_callback("⏹️ 定點監測已停止", "#c62828")

    def update_rules(self, new_rules):
        """更新規則列表"""
        self.rules = list(new_rules)

    def test_rule(self, rule, status_cb=None):
        """測試單筆規則"""
        test_rule_data = dict(rule)
        test_rule_data['_is_test'] = True
        if status_cb:
            status_cb(f"🧪 正在測試規則 ({rule.get('trigger_key', '')} ➔ ({rule.get('pos_x')}, {rule.get('pos_y')}))", "#1565c0")
        threading.Thread(
            target=self.execute_rule_action,
            args=(test_rule_data,),
            daemon=True
        ).start()

    def start_global_hotkey_listener(self, on_f8_pressed=None):
        """啟動全域 F8 座標抓取熱鍵監聽"""
        self.on_pos_captured_callback = on_f8_pressed
        
        def on_press(key):
            try:
                if key == pynput_kb.Key.f8:
                    x, y = self.get_mouse_position()
                    self.play_sound('capture')
                    if self.on_pos_captured_callback:
                        self.on_pos_captured_callback(x, y)
            except Exception:
                pass

        if self.hotkey_listener is None:
            self.hotkey_listener = pynput_kb.Listener(on_press=on_press)
            self.hotkey_listener.start()

    def stop_global_hotkey_listener(self):
        if self.hotkey_listener:
            self.hotkey_listener.stop()
            self.hotkey_listener = None
