# -*- coding: utf-8 -*-
"""
ScreenCapturer.py - 高速螢幕截圖模組
支援 Windows 高 DPI 螢幕感知與 mss 毫秒級截圖。
"""

import sys
import ctypes
import numpy as np
import cv2
import mss

# 設定 Windows Per-Monitor DPI 感知，避免高解析度螢幕座標偏移
if sys.platform == "win32":
    try:
        # 嘗試使用 SetProcessDpiAwareness (Windows 8.1+)
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # PROCESS_PER_MONITOR_DPI_AWARE
    except Exception:
        try:
            # 備援使用 SetProcessDPIAware (Windows Vista+)
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


class ScreenCapturer:
    """高速螢幕截圖器"""

    def __init__(self):
        self.sct = mss.mss()

    def get_monitor_info(self, monitor_index: int = 1) -> dict:
        """取得螢幕解析度資訊"""
        if 0 <= monitor_index < len(self.sct.monitors):
            return self.sct.monitors[monitor_index]
        return self.sct.monitors[0]

    def capture_region(self, x: int, y: int, width: int, height: int) -> np.ndarray:
        """
        截取指定螢幕矩形區塊
        :param x: 左上角 X 座標
        :param y: 左上角 Y 座標
        :param width: 寬度
        :param height: 高度
        :return: BGR 格式的 numpy.ndarray (OpenCV 格式)
        """
        width = max(1, int(width))
        height = max(1, int(height))
        x = int(x)
        y = int(y)

        monitor = {"left": x, "top": y, "width": width, "height": height}
        try:
            sct_img = self.sct.grab(monitor)
            img_bgr = np.array(sct_img, dtype=np.uint8)[:, :, :3]
            return np.ascontiguousarray(img_bgr)
        except Exception as e:
            print(f"[ScreenCapture] 截圖錯誤 ({x}, {y}, {width}, {height}): {e}")
            return np.zeros((height, width, 3), dtype=np.uint8)

    def capture_fullscreen(self, monitor_index: int = 1) -> np.ndarray:
        """截取全螢幕畫面"""
        monitor = self.get_monitor_info(monitor_index)
        sct_img = self.sct.grab(monitor)
        img_bgr = np.array(sct_img, dtype=np.uint8)[:, :, :3]
        return np.ascontiguousarray(img_bgr)


def imread_utf8(path: str) -> np.ndarray:
    """支援中文/Unicode 路徑的 OpenCV 讀圖函式"""
    try:
        return cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_COLOR)
    except Exception as e:
        print(f"[ImageIO] 讀取圖片失敗 {path}: {e}")
        return None


def imwrite_utf8(path: str, img: np.ndarray) -> bool:
    """支援中文/Unicode 路徑的 OpenCV 存圖函式"""
    try:
        ext = path.split(".")[-1]
        is_success, buffer = cv2.imencode(f".{ext}", img)
        if is_success:
            with open(path, "wb") as f:
                f.write(buffer)
            return True
        return False
    except Exception as e:
        print(f"[ImageIO] 儲存圖片失敗 {path}: {e}")
        return False
