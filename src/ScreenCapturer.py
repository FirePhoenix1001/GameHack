# -*- coding: utf-8 -*-
"""
ScreenCapturer.py - 高速螢幕截圖模組（mss）。
座標一律為實體像素。DPI 感知由 Qt 在 main.py 建立 QApplication 時設定。
"""

import logging
import threading
from typing import Optional

import cv2
import mss
import numpy as np

_MSS_FACTORY = getattr(mss, "MSS", None) or mss.mss
log = logging.getLogger(__name__)


class ScreenCapturer:
    """高速螢幕截圖器。mss 物件不能跨執行緒共用，所以每條執行緒各建一個。"""

    def __init__(self):
        self._local = threading.local()

    def _sct(self):
        sct = getattr(self._local, "sct", None)
        if sct is None:
            sct = _MSS_FACTORY()
            self._local.sct = sct
        return sct

    def capture_region(self, x: int, y: int, width: int, height: int) -> Optional[np.ndarray]:
        """截取螢幕矩形區域，回傳 BGR 格式影像；失敗回傳 None。"""
        monitor = {"left": int(x), "top": int(y), "width": max(1, int(width)), "height": max(1, int(height))}
        try:
            shot = self._sct().grab(monitor)
            return np.ascontiguousarray(np.array(shot, dtype=np.uint8)[:, :, :3])
        except Exception as e:
            log.error("截圖錯誤 %s：%s", monitor, e)
            return None


def imwrite_utf8(path: str, img: np.ndarray) -> bool:
    """支援中文路徑的 OpenCV 存圖函式"""
    try:
        ext = path.rsplit(".", 1)[-1]
        ok, buffer = cv2.imencode(f".{ext}", img)
        if ok:
            with open(path, "wb") as f:
                f.write(buffer)
        return bool(ok)
    except Exception as e:
        log.error("儲存圖片失敗 %s：%s", path, e)
        return False
