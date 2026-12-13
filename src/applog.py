# -*- coding: utf-8 -*-
"""
applog.py - 日誌（log）。

- logs/gamehack.log：一般紀錄（狀態訊息、操作、錯誤）。超過 1 MB 會換新檔，最多保留 3 個舊檔。
- logs/crash.log：程式整個當掉（例如底層函式庫崩潰）時，Python 的最後狀態。
- FreezeWatchdog：介面超過 FREEZE_SECONDS 秒沒有回應時，把每條執行緒正在執行的位置寫進日誌，
  方便事後知道卡在哪裡。
"""

import faulthandler
import logging
import os
import sys
import threading
import time
import traceback
from logging.handlers import RotatingFileHandler

from src.ConfigManager import app_dir

LOG_DIR = os.path.join(app_dir(), "logs")
LOG_FILE = os.path.join(LOG_DIR, "gamehack.log")
CRASH_FILE = os.path.join(LOG_DIR, "crash.log")
FREEZE_SECONDS = 5.0

log = logging.getLogger("gamehack")
_crash_fp = None


def setup():
    """程式一開始呼叫一次。"""
    global _crash_fp
    os.makedirs(LOG_DIR, exist_ok=True)
    fmt = logging.Formatter("%(asctime)s.%(msecs)03d [%(levelname)s] (%(threadName)s) %(name)s: %(message)s",
                            "%Y-%m-%d %H:%M:%S")
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    fh = RotatingFileHandler(LOG_FILE, maxBytes=1_000_000, backupCount=3, encoding="utf-8")
    fh.setFormatter(fmt)
    root.addHandler(fh)
    if sys.stderr is not None:          # 從終端機執行時也顯示在終端機；打包的 exe 沒有主控台
        sh = logging.StreamHandler()
        sh.setFormatter(fmt)
        root.addHandler(sh)

    # 沒被接住的錯誤：寫進日誌，而不是只印在看不到的主控台
    def excepthook(exc_type, exc, tb):
        log.error("未處理的錯誤", exc_info=(exc_type, exc, tb))

    def thread_excepthook(args):
        log.error("背景執行緒 %s 發生未處理的錯誤", args.thread.name if args.thread else "?",
                  exc_info=(args.exc_type, args.exc_value, args.exc_traceback))

    sys.excepthook = excepthook
    threading.excepthook = thread_excepthook

    try:
        _crash_fp = open(CRASH_FILE, "a", encoding="utf-8")
        _crash_fp.write(f"\n===== {time.strftime('%Y-%m-%d %H:%M:%S')} 啟動 =====\n")
        _crash_fp.flush()
        faulthandler.enable(_crash_fp, all_threads=True)
    except Exception:
        log.exception("無法開啟 crash.log")

    log.info("===== GameHack 啟動 =====（Python %s，%s）", sys.version.split()[0],
             "exe" if getattr(sys, "frozen", False) else "原始碼")


def dump_threads() -> str:
    """把每條執行緒目前執行到哪裡整理成文字。"""
    names = {t.ident: t.name for t in threading.enumerate()}
    parts = []
    for ident, frame in sys._current_frames().items():
        stack = "".join(traceback.format_stack(frame))
        parts.append(f"--- 執行緒 {names.get(ident, ident)} ---\n{stack}")
    return "\n".join(parts)


class FreezeWatchdog:
    """
    介面執行緒定期呼叫 beat()（由 MainWindow 的 QTimer 負責）。
    背景執行緒發現太久沒有 beat，就判定介面卡住並記錄所有執行緒的位置；恢復時也會記錄卡了多久。
    """

    def __init__(self):
        self._last = time.monotonic()
        self._frozen_since = None
        self._stop = threading.Event()
        threading.Thread(target=self._watch, name="FreezeWatchdog", daemon=True).start()

    def beat(self):
        now = time.monotonic()
        if self._frozen_since is not None:
            log.warning("介面恢復回應（卡住約 %.1f 秒）", now - self._frozen_since)
            self._frozen_since = None
        self._last = now

    def stop(self):
        self._stop.set()

    def _watch(self):
        while not self._stop.wait(1.0):
            idle = time.monotonic() - self._last
            if idle > FREEZE_SECONDS and self._frozen_since is None:
                self._frozen_since = self._last
                log.warning("介面已經 %.1f 秒沒有回應，以下是各執行緒目前的位置：\n%s", idle, dump_threads())
