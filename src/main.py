# -*- coding: utf-8 -*-
"""main.py - 程式進入點。"""

import os
import sys
import traceback

# 讓 `from src.xxx import ...` 在直接執行 python src/main.py 時也能運作
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import logging

from PySide6.QtCore import QtMsgType, qInstallMessageHandler
from PySide6.QtWidgets import QApplication, QMessageBox

from src import applog


def main():
    # 必須先建立 QApplication：Qt 會在這一步設定 Per-Monitor DPI 感知。
    # 介面模組（含 pyautogui）一定要在這之後才 import，否則 pyautogui 會搶先把 DPI 設成別的模式。
    applog.setup()
    qt_log = logging.getLogger("qt")
    qInstallMessageHandler(lambda mode, ctx, msg: qt_log.log(
        logging.ERROR if mode in (QtMsgType.QtCriticalMsg, QtMsgType.QtFatalMsg) else logging.WARNING, msg))
    app = QApplication(sys.argv)
    # 框選時所有視窗會暫時看不見，不能讓 Qt 以為「最後一個視窗關了」就結束程式；改由主視窗關閉時明確結束
    app.setQuitOnLastWindowClosed(False)
    try:
        from src.gui.theme import apply_theme
        from src.gui.main_window import MainWindow

        apply_theme(app)
        window = MainWindow()
        window.show()
    except Exception:
        logging.getLogger("gamehack").exception("啟動失敗")
        # 打包成 exe 後沒有主控台，用對話框顯示錯誤
        QMessageBox.critical(None, "GameHack 啟動失敗", traceback.format_exc())
        return 1
    code = app.exec()
    logging.getLogger("gamehack").info("===== GameHack 結束（%s） =====", code)
    return code


if __name__ == "__main__":
    sys.exit(main())
