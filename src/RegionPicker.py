# -*- coding: utf-8 -*-
"""
RegionPicker.py - 全螢幕可視化螢幕框選工具
提供使用者透過滑鼠拖曳方式直覺框選「圖庫區塊」或「範例區塊」。
使用 Toplevel 確保與主視窗完全隔離，避免程式意外終止。
"""

import tkinter as tk
from typing import Optional, Dict


class RegionPicker:
    """全螢幕透明框選器"""

    def __init__(self, parent: Optional[tk.Tk] = None, title_text: str = "請按住滑鼠左鍵並拖曳框選區塊 (ESC 或按右鍵取消)"):
        self.parent = parent
        self.title_text = title_text
        self.result: Optional[Dict[str, int]] = None

        self.start_x = 0
        self.start_y = 0
        self.cur_x = 0
        self.cur_y = 0
        self.rect_id = None
        self.text_id = None
        self.badge_bg_id = None
        self.cross_h_id = None
        self.cross_v_id = None

    def start(self) -> Optional[Dict[str, int]]:
        """啟動全螢幕框選覆蓋層"""
        if self.parent is None:
            self.window = tk.Tk()
            is_standalone = True
        else:
            self.window = tk.Toplevel(self.parent)
            is_standalone = False

        self.window.title("螢幕區域選取")
        self.window.attributes("-fullscreen", True)
        self.window.attributes("-topmost", True)
        self.window.attributes("-alpha", 0.35)  # 半透明遮罩
        self.window.config(bg="black", cursor="cross")

        self.canvas = tk.Canvas(self.window, cursor="cross", bg="black", highlightthickness=0)
        self.canvas.pack(fill=tk.BOTH, expand=True)

        sw = self.window.winfo_screenwidth()

        # 頂部提示文字
        self.canvas.create_text(
            sw // 2, 45,
            text=f"【{self.title_text}】\n按住滑鼠左鍵拖曳選取範圍，放開即完成，按 ESC 或滑鼠右鍵取消",
            fill="#00FFCC", font=("Microsoft JhengHei", 15, "bold"), justify=tk.CENTER
        )

        # 事件綁定
        self.canvas.bind("<ButtonPress-1>", self._on_button_press)
        self.canvas.bind("<B1-Motion>", self._on_mouse_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_button_release)
        self.canvas.bind("<Motion>", self._on_mouse_hover)
        self.canvas.bind("<Button-3>", self._on_cancel)  # 右鍵取消
        self.window.bind("<Escape>", self._on_cancel)   # ESC 取消

        if is_standalone:
            self.window.mainloop()
            return self.result
        else:
            self.window.focus_force()
            self.window.grab_set()
            self.window.wait_window(self.window)
            return self.result

    def _on_mouse_hover(self, event):
        """游標移動時繪製輔助十字線"""
        sw = self.window.winfo_screenwidth()
        sh = self.window.winfo_screenheight()

        if self.cross_h_id:
            self.canvas.delete(self.cross_h_id)
        if self.cross_v_id:
            self.canvas.delete(self.cross_v_id)

        self.cross_h_id = self.canvas.create_line(0, event.y, sw, event.y, fill="#55FFFF", dash=(3, 3))
        self.cross_v_id = self.canvas.create_line(event.x, 0, event.x, sh, fill="#55FFFF", dash=(3, 3))

    def _on_button_press(self, event):
        self.start_x = event.x
        self.start_y = event.y

        if self.rect_id:
            self.canvas.delete(self.rect_id)
        if self.text_id:
            self.canvas.delete(self.text_id)
        if self.badge_bg_id:
            self.canvas.delete(self.badge_bg_id)

        self.rect_id = self.canvas.create_rectangle(
            self.start_x, self.start_y, self.start_x, self.start_y,
            outline="#00FFCC", width=2, fill="#00FFCC", stipple="gray25"
        )

    def _on_mouse_drag(self, event):
        self.cur_x = event.x
        self.cur_y = event.y

        if self.rect_id:
            self.canvas.coords(self.rect_id, self.start_x, self.start_y, self.cur_x, self.cur_y)

        x1 = min(self.start_x, self.cur_x)
        y1 = min(self.start_y, self.cur_y)
        w = abs(self.cur_x - self.start_x)
        h = abs(self.cur_y - self.start_y)

        text_str = f" Pos: ({x1}, {y1})  Size: {w} x {h} "

        if self.badge_bg_id:
            self.canvas.delete(self.badge_bg_id)
        if self.text_id:
            self.canvas.delete(self.text_id)

        badge_x = x1
        badge_y = max(10, y1 - 25)

        self.badge_bg_id = self.canvas.create_rectangle(
            badge_x, badge_y, badge_x + len(text_str) * 8, badge_y + 20,
            fill="#000000", outline="#00FFCC"
        )
        self.text_id = self.canvas.create_text(
            badge_x + 5, badge_y + 10,
            text=text_str, fill="#00FFCC", font=("Consolas", 10, "bold"), anchor="w"
        )

    def _on_button_release(self, event):
        self.cur_x = event.x
        self.cur_y = event.y

        x = min(self.start_x, self.cur_x)
        y = min(self.start_y, self.cur_y)
        w = abs(self.cur_x - self.start_x)
        h = abs(self.cur_y - self.start_y)

        if w >= 5 and h >= 5:
            self.result = {"x": x, "y": y, "width": w, "height": h}
        else:
            self.result = None

        self.window.destroy()

    def _on_cancel(self, event=None):
        self.result = None
        self.window.destroy()
