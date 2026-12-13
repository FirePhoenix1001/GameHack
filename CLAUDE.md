# GameHack 專案說明（給 Claude 的工作筆記）

這是 Windows 上的單機遊戲輔助工具，用 Python + PySide6（Qt）寫成的桌面程式。最初由 Gemini 產生，介面原本是 Tkinter；2026-12 改成 PySide6 並把介面拆成多個檔案。需求的演變記錄在 `AI紀錄.md`。

## 執行與打包

```
pip install -r requirements.txt
python src/main.py              # 從專案根目錄執行
pyinstaller main.spec --clean   # 產生 dist/GameHack.exe（onefile、沒有主控台，約 100 MB）
```

- 只支援 Windows（用到 `winsound`、`ctypes.windll`、`keyboard` 全域鉤子）。
- 沒有自動化測試。測快捷鍵要送「真的」按鍵：用 pynput 的 `Controller` 送 F13／F14（沒有程式會回應這兩個鍵），送之前先等約 0.8 秒讓 keyboard 套件的監聽執行緒就緒；`keyboard.press()` 送出的鍵 keyboard 自己的 hook 收不到，不能拿來測。直接呼叫處理函式測不出註冊方式的問題。
- 改完要實際打開介面操作；想看畫面，可以寫腳本用 `window.grab().save(...)` 截圖（不要設 `QT_QPA_PLATFORM=offscreen`，那樣中文字型會變成方塊）。
- 本機 Python 版本為 3.14。
- onefile 的 exe 執行時會有兩個同名 process：沒有視窗的那個是解壓縮用的外殼，有視窗的才是本體。

## 檔案結構

| 檔案 | 職責 |
|---|---|
| `src/main.py` | 進入點。**先建立 QApplication，才 import 介面模組**（原因見規則 3） |
| `src/common.py` | 共用工具：提示音（在背景執行緒播放）、`KEY_CHOICES`（下拉清單的按鍵，名稱採 pynput 寫法；`to_keyboard_name()` 會轉成 keyboard 套件的寫法）、按鍵名稱驗證、`PollingWorker`（可以安全地重複啟動和停止的背景執行緒） |
| `src/applog.py` | 日誌：`logs/gamehack.log`（自動換檔）、`logs/crash.log`，以及介面卡住超過 5 秒時記錄各執行緒位置的 `FreezeWatchdog` |
| `src/HotkeyManager.py` | 所有分頁的啟動鍵（`ACTIONS` 列出每個動作、所屬分頁、預設鍵），用 `keyboard.hook()` 自己看原始按鍵事件：按下時觸發一次，按住時的自動重複會被忽略。**不要用 `keyboard.add_hotkey(..., trigger_on_release=True)`**，0.13.5 版這樣註冊完全不會觸發。`page_only` 是每個分頁各自的設定 `{分頁 id: bool}`，預設全部 True：勾了的分頁，它的鍵只在程式停在該分頁時有效。兩個不同分頁要共用同一個鍵，兩邊都必須勾選；同分頁的兩個動作永遠不能共用（規則在 `_clash()`）。按下時只回報按鍵，要執行哪個動作由 `MainWindow._on_hotkey` 決定 |
| `src/ConfigManager.py` | 讀寫 `config.json`。**預設值只放在 `DEFAULT_CONFIG` 這一個地方**。存檔時先寫暫存檔再取代原檔 |
| `src/MouseMacro.py` | 滑鼠錄製和播放（pynput）。快捷鍵由 HotkeyManager 處理（預設 F10 錄製、F9 播放），`key_hint` 只用來在狀態訊息裡顯示按鍵。目前的軌跡可能是錄製的事件（`recorded_events`），也可能是產生器參數（`pattern`）；如果是產生器參數，每一輪播放都會重新產生 |
| `src/MotionGenerator.py` | 依參數產生運動軌跡：橢圓（填滿框選範圍；舊的 `circle` 會自動轉成 `ellipse`）、垂直來回、水平來回、區塊內隨機。橢圓、垂直、水平可以開「隨機速度」：用 `_progress()` 重新分配時間，總時間不變但中間忽快忽慢。產生的事件格式和錄製的相同 |
| `src/TrackLibrary.py` | 軌跡庫：一條軌跡存成一個 `tracks/<名稱>.json` 檔，放在 config.json 旁邊 |
| `src/KeyboardMacro.py` | 按鍵映射：用 `keyboard` 套件偵測觸發鍵，用 pynput 送出回饋鍵。規則格式為 `{trigger, steps:[{key, action: tap/hold, duration, wait}]}`：tap 是點按 duration 秒，hold 是按住到全部步驟做完再反序放開，wait 是這步之後等幾秒。`normalize_rule()` 會把兩種舊格式（`[觸發, 回饋1, 回饋2, 延遲]` 和 `{keys, mode, delay}`）自動轉換。啟動鍵由 HotkeyManager 處理，按下時呼叫 `toggle()` |
| `src/PositionMacro.py` | 定點點擊（ctypes `SetCursorPos`/`mouse_event`），`capture_position()` 抓座標（快捷鍵預設 F8） |
| `src/MatchController.py` | 圖像定位流程：快捷鍵 → 截圖 → 比對 → 滑鼠動作（pydirectinput/pyautogui） |
| `src/Matcher.py` | 影像比對，依序試 SIFT → ORB → 多尺度模板比對 |
| `src/ScreenCapturer.py` | mss 截圖；每條執行緒各自建立一個 mss 物件 |
| `src/gui/main_window.py` | 主視窗：側邊欄、分頁、狀態列（右側有「置頂」勾選框（會存檔），以及自動關閉的勾選框、分鐘數和倒數（不存檔））、延遲存檔、關閉流程 |
| `src/gui/*_page.py` | 每個分頁一個檔案（mouse / keyboard / position / match / settings）。按鍵映射分頁的每條規則只顯示一行摘要（`RuleRow`），設定都在彈出視窗裡 |
| `src/gui/key_rule_dialog.py` | 「新增／編輯按鍵映射規則」彈出視窗，每個回饋鍵一列，各自設定動作、按住多久、之後等待。按鍵一律用 `KeyCombo` 下拉清單選，不能打字；設定不完整時「套用」不能按。外層版面設了 `SetFixedSize`，視窗大小永遠跟著內容走；彈出視窗內容會動態增減時都要這樣做，否則新加的列會被擠扁 |
| `src/gui/generator_dialog.py` | 「新增／編輯運動軌跡」彈出視窗，從滑鼠分頁軌跡庫的「＋ 新增運動軌跡」開啟 |
| `src/gui/widgets.py` | 共用元件：`Bridge`（訊號橋）、`Card`、`Page`、`button()`、`row()` |
| `src/gui/theme.py` | 配色和 QSS 樣式表，**改外觀只改這個檔案** |
| `src/gui/region_picker.py` | 全螢幕框選（回傳實體像素座標）、`pick_region()`（框選時把所有視窗設成完全透明；不能用 hide()，因為隱藏正在 exec() 的對話框等於按取消）、`RegionEditor`（X/Y/寬/高輸入框） |
| `main.spec` | PyInstaller 打包設定 |

依賴方向是 `main → gui.main_window → gui.*_page → 功能模組 → common / ConfigManager`。功能模組不能 import `gui`。

## 執行緒模型

- Qt 介面跑在主執行緒。
- 在背景執行緒跑的有：`keyboard` 套件的快捷鍵鉤子（HotkeyManager 的各分頁啟動鍵、圖像定位的比對快捷鍵）、按鍵映射和定點點擊的輪詢、滑鼠播放、每次觸發各開一條。
- 功能模組只透過 callback 對外通知：`on_status(text, level)`、`on_state_changed()` 等。MainWindow 把這些 callback 接到 `Bridge` 的 Qt Signal，Qt 會自動把它們排回主執行緒執行。
- 狀態的 level 有 `info`、`ok`、`warn`、`error`、`rec`、`play`，對應的顏色定義在 `theme.LEVEL_COLORS`。

## 規則

1. **背景執行緒絕對不能直接操作介面元件**，一定要經過 `Bridge` 的 Signal。
2. 功能邏輯放在功能模組，`gui/` 只負責介面。每個分頁都提供 `changed` 訊號、`get_config()`、`refresh_state()`、`status_color()`；有啟動鍵的分頁另外提供 `set_hotkeys(labels)`，按鈕和說明文字裡的按鍵一律從這裡取，不要寫死。新增快捷鍵動作時，在 `HotkeyManager.ACTIONS` 加一筆，並在 `MainWindow._on_hotkey` 的 `run` 加上對應函式。
3. `pyautogui` 一被 import 就會呼叫 `SetProcessDPIAware`，所以任何會 import 它的模組（MatchController 和整個 gui）都必須在 QApplication 建立之後才 import。DPI 感知交給 Qt 處理，不要再自己呼叫 ctypes 設定。
4. 座標一律使用**實體像素**。Qt 的邏輯座標要轉換成實體像素，做法參考 `region_picker._to_physical`。
5. 模擬「按下」的滑鼠或鍵盤動作，在停止、發生例外、關閉程式時都要保證有對應的「放開」（參考 `release_all()` 和 `try/finally` 的寫法）。
6. 新增設定欄位時，要在 `ConfigManager.DEFAULT_CONFIG` 加預設值，並在對應分頁的 `get_config()` 加上這個欄位。存檔由 MainWindow 在設定變更後延遲 0.5 秒統一執行，介面完全建好之前不會存檔。
7. 介面文字、註解、狀態訊息都用繁體中文（台灣用語）。使用者回饋的風格要低調：狀態列訊息幾秒後會淡成灰色，側邊欄用小圓點表示功能是否在執行，不用 emoji，也不用鮮豔的大色塊。
8. 打包後沒有主控台，`print` 的內容看不到。要讓使用者知道的事情，要顯示在狀態列或圖像定位分頁的紀錄裡；要留給除錯的資訊用 `logging` 寫進日誌。
9. 在 `src/` 新增模組時，要一起加進 `main.spec` 的 `hiddenimports`。
10. `build/`、`dist/` 是打包產物，不要修改，也不要提交。

## 尚未處理的已知限制

- 剛錄好、還沒存進軌跡庫的內容，關閉程式後就會消失。
- 框選只能在游標所在的那個螢幕上進行。
- 不同功能之間的按鍵可能互相觸發。例如按鍵映射送出的 `d`、`a`，剛好也是定點點擊的觸發鍵。
- 滑鼠控制仍然混用 pynput、ctypes、pydirectinput 三種方式，原因是各功能沿用原本在遊戲裡測試有效的做法。
