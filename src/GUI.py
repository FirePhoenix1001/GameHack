import tkinter as tk
from tkinter import ttk
from src.MouseMacro import MouseMacro
from src.KeyboardMacro import KeyboardMacro
from src.PositionMacro import PositionMacro
from src.ConfigManager import ConfigManager

class IntegratedGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("GameClicker Pro")
        self.root.geometry("580x750")
        self.root.minsize(520, 680)
        self.root.configure(bg="#f0f0f0")
        
        # 點擊空白處取消選取文字框
        self.root.bind("<1>", lambda event: self.clear_focus(event))
        
        # 設置樣式
        self.style = ttk.Style()
        self.style.theme_use('clam')
        self.style.configure("TNotebook", background="#f0f0f0")
        self.style.configure("TFrame", background="#f0f0f0")
        
        self.config_manager = ConfigManager()
        self.config_data = self.config_manager.load_config()
        
        self.mouse_logic = MouseMacro()
        self.keyboard_logic = KeyboardMacro()
        self.position_logic = PositionMacro()
        
        # 套用讀取到的滑鼠設定
        mouse_cfg = self.config_data.get("mouse_settings", {})
        self.mouse_logic.update_config('repeat_count', float(mouse_cfg.get('repeat_count', 1)))
        self.mouse_logic.update_config('infinite_loop', bool(mouse_cfg.get('infinite_loop', True)))
        self.mouse_logic.update_config('playback_speed', float(mouse_cfg.get('playback_speed', 1.0)))

        # 變數定義
        self.infinite_var = tk.BooleanVar(value=mouse_cfg.get("infinite_loop", True))
        self.repeat_val_var = tk.StringVar(value=str(int(mouse_cfg.get("repeat_count", 1))))
        self.speed_val_var = str(mouse_cfg.get("playback_speed", 1.0))
        
        # 系統自動化：不儲存至設定檔，預設維持預設值
        self.auto_close_var = tk.BooleanVar(value=True) 
        self.close_minutes_var = tk.StringVar(value="1")
        self.topmost_var = tk.BooleanVar(value=False)
        self.timer_job = None
        
        # 鍵盤規則 UI 相關
        self.kb_rule_rows = []
        
        # 定點點擊規則 UI 相關
        self.pos_rule_list = []
        self.pos_rule_frames = []
        self.pos_rule_counter = 0

        self.setup_ui()
        
        # 啟動全域監聽器
        self.mouse_logic.start_listener()
        self.position_logic.start_global_hotkey_listener(self.on_f8_pos_captured)
        self.update_timer() # 初始化計時器

        # 關閉視窗處理
        self.root.protocol("WM_DELETE_WINDOW", self.on_closing)

    def clear_focus(self, event):
        if not isinstance(event.widget, tk.Entry) and not isinstance(event.widget, ttk.Combobox):
            self.root.focus()

    def toggle_topmost(self):
        is_top = self.topmost_var.get()
        self.root.attributes("-topmost", is_top)

    def on_closing(self):
        try:
            self.save_current_config()
            self.mouse_logic.stop_listener()
            self.position_logic.stop_global_hotkey_listener()
            self.position_logic.stop()
            self.keyboard_logic.stop()
        except Exception:
            pass
        self.root.destroy()

    def setup_ui(self):
        # 1. 頂部標題
        title_label = tk.Label(self.root, text="GameClicker Pro", font=("Microsoft JhengHei", 18, "bold"), 
                               bg="#3f51b5", fg="white", pady=10)
        title_label.pack(side="top", fill="x")

        # 2. 底部公用狀態列 (固定在最底部)
        self.status_frame = tk.Frame(self.root, bg="#e0e0e0", height=30)
        self.status_frame.pack(side="bottom", fill="x")
        self.status_label = tk.Label(self.status_frame, text="狀態：待命", fg="#1a237e", bg="#e0e0e0", font=("Microsoft JhengHei", 10))
        self.status_label.pack(side="left", padx=10)

        # 3. 底部全域設定 (系統自動化 / 定時關閉 / 視窗置頂 - 固定在狀態列上方)
        global_frame = tk.LabelFrame(self.root, text=" 系統自動化 ", font=("Microsoft JhengHei", 10, "bold"))
        global_frame.pack(side="bottom", fill="x", padx=15, pady=(2, 5))
        
        f = tk.Frame(global_frame)
        f.pack(fill="x", padx=10, pady=5)
        
        tk.Checkbutton(f, text="保持開啟 (不自動關閉)", variable=self.auto_close_var, 
                      onvalue=False, offvalue=True, command=self.update_timer).pack(side="left", padx=(0, 10))

        tk.Checkbutton(f, text="📌 視窗置頂", variable=self.topmost_var, 
                      command=self.toggle_topmost).pack(side="left", padx=5)
        
        self.timer_entry_frame = tk.Frame(f)
        self.timer_entry_frame.pack(side="right")
        tk.Label(self.timer_entry_frame, text="關閉倒數(分):").pack(side="left")
        entry = tk.Entry(self.timer_entry_frame, textvariable=self.close_minutes_var, width=5)
        entry.pack(side="left", padx=5)
        self.close_minutes_var.trace_add("write", lambda *args: self.update_timer())

        # 4. 中間分頁控制 (填滿中間剩餘空間)
        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(side="top", expand=True, fill="both", padx=15, pady=5)
        
        # 建立分頁
        self.mouse_tab = ttk.Frame(self.notebook)
        self.keyboard_tab = ttk.Frame(self.notebook)
        self.position_tab = ttk.Frame(self.notebook)
        
        self.notebook.add(self.mouse_tab, text=" 🖱️ 滑鼠錄製 ")
        self.notebook.add(self.keyboard_tab, text=" ⌨️ 鍵盤監測 ")
        self.notebook.add(self.position_tab, text=" 🎯 定點點擊/長按 ")
        
        self.setup_mouse_tab()
        self.setup_keyboard_tab()
        self.setup_position_tab()

    # ---------------- 1. 滑鼠錄製分頁 ----------------
    def setup_mouse_tab(self):
        # 播放設定區
        settings_frame = tk.LabelFrame(self.mouse_tab, text=" 播放設定 ", font=("Microsoft JhengHei", 10, "bold"))
        settings_frame.pack(fill="x", padx=10, pady=10)
        
        rep_row = tk.Frame(settings_frame)
        rep_row.pack(fill="x", padx=8, pady=5)
        tk.Label(rep_row, text="重複次數:", width=10, anchor="w", font=("Microsoft JhengHei", 9)).pack(side="left")
        
        self.repeat_entry = tk.Entry(rep_row, textvariable=self.repeat_val_var, font=("Consolas", 10), width=15)
        self.repeat_entry.pack(side="left", padx=5)
        self.repeat_entry.bind("<KeyRelease>", lambda e: self.sync_config('repeat_count', self.repeat_entry.get()))
        
        tk.Checkbutton(rep_row, text="重複無限次", variable=self.infinite_var, 
                      command=self.sync_infinite).pack(side="left", padx=10)
        
        self.create_input(settings_frame, "播放倍速:", str(self.speed_val_var), 'playback_speed')
        self.sync_infinite() 

        # 錄製控制區
        record_frame = tk.LabelFrame(self.mouse_tab, text=" 滑鼠錄製與播放 ", font=("Microsoft JhengHei", 10, "bold"))
        record_frame.pack(fill="x", padx=10, pady=10)
        
        m_btn_frame = tk.Frame(record_frame)
        m_btn_frame.pack(fill="x", pady=15)
        
        self.m_record_btn = tk.Button(m_btn_frame, text="⏺️ 錄製 (F10)", command=self.mouse_logic.toggle_recording,
                                     bg="#ff9800", fg="white", font=("Microsoft JhengHei", 10, "bold"), pady=15)
        self.m_record_btn.pack(side="left", expand=True, padx=10)
        
        self.m_play_btn = tk.Button(m_btn_frame, text="▶️ 播放 (F9)", command=self.mouse_logic.toggle_playback,
                                   bg="#2196f3", fg="white", font=("Microsoft JhengHei", 10, "bold"), pady=15)
        self.m_play_btn.pack(side="left", expand=True, padx=10)

        self.mouse_logic.status_callback = self.update_status

    # ---------------- 2. 鍵盤監測分頁 ----------------
    def setup_keyboard_tab(self):
        mon_frame = tk.LabelFrame(self.keyboard_tab, text=" 鍵盤監測控制 ", font=("Microsoft JhengHei", 10, "bold"))
        mon_frame.pack(fill="both", expand=True, padx=10, pady=5)

        # 按鈕區
        btn_panel = tk.Frame(mon_frame)
        btn_panel.pack(fill="x", padx=10, pady=5)

        tk.Button(btn_panel, text="➕ 新增監測", command=self.add_rule_row, bg="#e3f2fd").pack(side="left", padx=2)
        tk.Button(btn_panel, text="➖ 刪除最後", command=self.remove_last_rule_row, bg="#ffebee").pack(side="left", padx=2)

        self.kb_start_btn = tk.Button(btn_panel, text=" ▶️ 啟動監測  ", command=self.start_keyboard, 
                                     bg="#4caf50", fg="white", font=("Microsoft JhengHei", 9, "bold"))
        self.kb_start_btn.pack(side="right", padx=5)
        
        self.kb_stop_btn = tk.Button(btn_panel, text=" ⏹️ 停止  ", command=self.stop_keyboard, 
                                    bg="#f44336", fg="white", font=("Microsoft JhengHei", 9, "bold"), 
                                    state="disabled")
        self.kb_stop_btn.pack(side="right", padx=5)

        # --- 表格容器 ---
        table_container = tk.Frame(mon_frame)
        table_container.pack(fill="both", expand=True, padx=10, pady=(10, 5))

        header_frame = tk.Frame(table_container, bg="#e0e0e0")
        header_frame.pack(fill="x")
        
        for i in range(4):
            header_frame.columnconfigure(i, weight=1, uniform="kb_table")
        header_frame.columnconfigure(4, minsize=20)

        headers = ["觸發按鍵", "回饋鍵 1", "回饋鍵 2", "延遲(秒)"]
        for i, text in enumerate(headers):
            tk.Label(header_frame, text=text, font=("Microsoft JhengHei", 9, "bold"), 
                     bg="#e0e0e0", pady=8, anchor="center", justify="center").grid(row=0, column=i, sticky="nsew")

        # 滾動區域
        canvas_box = tk.Frame(table_container)
        canvas_box.pack(fill="both", expand=True)
        
        self.kb_canvas = tk.Canvas(canvas_box, bg="#fff", highlightthickness=0, borderwidth=0)
        self.kb_scrollbar = ttk.Scrollbar(canvas_box, orient="vertical", command=self.kb_canvas.yview)
        self.kb_scrollable_frame = tk.Frame(self.kb_canvas, bg="#fff")

        def update_scroll_region(event):
            self.kb_canvas.configure(scrollregion=self.kb_canvas.bbox("all"))

        self.kb_scrollable_frame.bind("<Configure>", update_scroll_region)
        self.kb_canvas_window = self.kb_canvas.create_window((0, 0), window=self.kb_scrollable_frame, anchor="nw")
        
        def sync_width(event):
            self.kb_canvas.itemconfig(self.kb_canvas_window, width=event.width)
        
        self.kb_canvas.bind("<Configure>", sync_width)
        self.kb_canvas.configure(yscrollcommand=self.kb_scrollbar.set)

        def _on_mousewheel(event):
            self.kb_canvas.yview_scroll(int(-1*(event.delta/120)), "units")
            
        self.kb_canvas.bind_all("<MouseWheel>", _on_mousewheel)

        self.kb_canvas.pack(side="left", fill="both", expand=True)
        self.kb_scrollbar.pack(side="right", fill="y")

        # 初始化載入已儲存或預設之規則
        saved_kb_rules = self.config_data.get("keyboard_rules", [])
        if not saved_kb_rules:
            saved_kb_rules = [['w', 'p', 'd', 0.05], ['s', '/', 'd', 0.05], ['e', 'p', 'f', 0.05], ['c', '/', 'f', 0.05], ['l', '/', 'a', 0.05]]
        
        for rule in saved_kb_rules:
            self.add_rule_row(rule)
        self.sync_kb_rules()

    def add_rule_row(self, data=None):
        if data is None:
            data = ['', '', '', '0.05']
            
        row_frame = tk.Frame(self.kb_scrollable_frame, bg="#fff", pady=2)
        row_frame.pack(fill="x", expand=True)
        
        v_trigger = tk.StringVar(value=str(data[0]))
        v_res1 = tk.StringVar(value=str(data[1]))
        v_res2 = tk.StringVar(value=str(data[2]))
        v_delay = tk.StringVar(value=str(data[3]))
        
        for i in range(4):
            row_frame.columnconfigure(i, weight=1, uniform="kb_table")

        e_trigger = tk.Entry(row_frame, textvariable=v_trigger, width=8, justify="center")
        e_trigger.grid(row=0, column=0, sticky="ew", padx=1)
        e_trigger.bind("<KeyRelease>", lambda e: self.on_kb_field_change())
        
        e_res1 = tk.Entry(row_frame, textvariable=v_res1, width=8, justify="center")
        e_res1.grid(row=0, column=1, sticky="ew", padx=1)
        e_res1.bind("<KeyRelease>", lambda e: self.on_kb_field_change())
        
        e_res2 = tk.Entry(row_frame, textvariable=v_res2, width=8, justify="center")
        e_res2.grid(row=0, column=2, sticky="ew", padx=1)
        e_res2.bind("<KeyRelease>", lambda e: self.on_kb_field_change())
        
        e_delay = tk.Entry(row_frame, textvariable=v_delay, width=8, justify="center")
        e_delay.grid(row=0, column=3, sticky="ew", padx=1)
        e_delay.bind("<KeyRelease>", lambda e: self.on_kb_field_change())
        
        self.kb_rule_rows.append({
            'frame': row_frame,
            'vars': [v_trigger, v_res1, v_res2, v_delay]
        })

    def on_kb_field_change(self):
        self.sync_kb_rules()

    def remove_last_rule_row(self):
        if self.kb_rule_rows:
            last_row = self.kb_rule_rows.pop()
            last_row['frame'].destroy()
            self.sync_kb_rules()

    def get_current_kb_rules(self):
        rules = []
        for row in self.kb_rule_rows:
            v = [var.get().strip() for var in row['vars']]
            if v[0]:
                try:
                    rules.append([v[0], v[1], v[2], float(v[3])])
                except ValueError:
                    rules.append([v[0], v[1], v[2], 0.05])
        return rules

    def sync_kb_rules(self):
        rules = self.get_current_kb_rules()
        self.keyboard_logic.update_rules(rules)
        self.save_current_config()

    def start_keyboard(self):
        self.sync_kb_rules()
        self.keyboard_logic.start(self.update_status)
        self.kb_start_btn.config(state="disabled")
        self.kb_stop_btn.config(state="normal")

    def stop_keyboard(self):
        self.keyboard_logic.stop()
        self.kb_start_btn.config(state="normal")
        self.kb_stop_btn.config(state="disabled")

    # ---------------- 3. 定點點擊與長按分頁 ----------------
    def setup_position_tab(self):
        # 1. 規則設定面板
        config_frame = tk.LabelFrame(self.position_tab, text=" 🎯 規則設定 (鍵盤觸發 ➔ 定點滑鼠動作) ", font=("Microsoft JhengHei", 10, "bold"))
        config_frame.pack(fill="x", padx=10, pady=5)

        # 列 1: 觸發按鍵、座標與擷取按鈕
        r1 = tk.Frame(config_frame, bg="#f0f0f0")
        r1.pack(fill="x", padx=8, pady=4)

        tk.Label(r1, text="觸發按鍵:", bg="#f0f0f0", font=("Microsoft JhengHei", 9)).pack(side="left")
        self.pos_trigger_var = tk.StringVar(value="1")
        tk.Entry(r1, textvariable=self.pos_trigger_var, width=5, justify="center", font=("Consolas", 10, "bold")).pack(side="left", padx=(2, 10))

        tk.Label(r1, text="X:", bg="#f0f0f0", font=("Microsoft JhengHei", 9)).pack(side="left")
        self.pos_x_var = tk.StringVar(value="500")
        tk.Entry(r1, textvariable=self.pos_x_var, width=6, justify="center", font=("Consolas", 10)).pack(side="left", padx=2)

        tk.Label(r1, text="Y:", bg="#f0f0f0", font=("Microsoft JhengHei", 9)).pack(side="left", padx=(5, 0))
        self.pos_y_var = tk.StringVar(value="500")
        tk.Entry(r1, textvariable=self.pos_y_var, width=6, justify="center", font=("Consolas", 10)).pack(side="left", padx=2)

        btn_capture = tk.Button(r1, text="📍 抓取當前游標 (F8)", command=self.capture_current_mouse_pos,
                                bg="#00897b", fg="white", font=("Microsoft JhengHei", 9, "bold"), padx=5)
        btn_capture.pack(side="right", padx=2)

        # 列 2: 滑鼠按鍵、模式與參數
        r2 = tk.Frame(config_frame, bg="#f0f0f0")
        r2.pack(fill="x", padx=8, pady=4)

        tk.Label(r2, text="滑鼠鍵:", bg="#f0f0f0", font=("Microsoft JhengHei", 9)).pack(side="left")
        self.pos_btn_var = tk.StringVar(value="左鍵")
        btn_combo = ttk.Combobox(r2, textvariable=self.pos_btn_var, values=["左鍵", "右鍵", "中鍵"], width=5, state="readonly")
        btn_combo.pack(side="left", padx=(2, 10))

        tk.Label(r2, text="動作模式:", bg="#f0f0f0", font=("Microsoft JhengHei", 9)).pack(side="left")
        self.pos_mode_var = tk.StringVar(value="點擊次數模式")
        mode_combo = ttk.Combobox(r2, textvariable=self.pos_mode_var, 
                                  values=["點擊次數模式", "按住鍵盤長按", "固定時間長按"], 
                                  width=13, state="readonly")
        mode_combo.pack(side="left", padx=(2, 10))
        mode_combo.bind("<<ComboboxSelected>>", self.on_pos_mode_changed)

        # 列 3: 動態參數欄位
        self.param_frame = tk.Frame(config_frame, bg="#f0f0f0")
        self.param_frame.pack(fill="x", padx=8, pady=4)

        self.lbl_param1 = tk.Label(self.param_frame, text="點擊次數:", bg="#f0f0f0", font=("Microsoft JhengHei", 9))
        self.lbl_param1.pack(side="left")
        self.pos_param1_var = tk.StringVar(value="5")
        self.entry_param1 = tk.Entry(self.param_frame, textvariable=self.pos_param1_var, width=6, justify="center", font=("Consolas", 10))
        self.entry_param1.pack(side="left", padx=(2, 10))

        self.lbl_param2 = tk.Label(self.param_frame, text="間隔(秒):", bg="#f0f0f0", font=("Microsoft JhengHei", 9))
        self.lbl_param2.pack(side="left")
        self.pos_param2_var = tk.StringVar(value="0.05")
        self.entry_param2 = tk.Entry(self.param_frame, textvariable=self.pos_param2_var, width=6, justify="center", font=("Consolas", 10))
        self.entry_param2.pack(side="left", padx=2)

        # 列 4: 復原游標位置與加入按鈕
        r4 = tk.Frame(config_frame, bg="#f0f0f0")
        r4.pack(fill="x", padx=8, pady=6)

        self.pos_restore_var = tk.BooleanVar(value=True)
        tk.Checkbutton(r4, text="執行後移回原游標位置", variable=self.pos_restore_var, bg="#f0f0f0", font=("Microsoft JhengHei", 9)).pack(side="left")

        btn_add = tk.Button(r4, text=" ➕ 加入規則清單 ", command=self.add_pos_rule_from_inputs, 
                            bg="#1976d2", fg="white", font=("Microsoft JhengHei", 9, "bold"), padx=10)
        btn_add.pack(side="right", padx=2)

        # 2. 規則列表清單
        list_frame = tk.LabelFrame(self.position_tab, text=" 📋 已設定規則清單 ", font=("Microsoft JhengHei", 10, "bold"))

        # 底部提示文字 (先 pack 在底部)
        tip_lbl = tk.Label(self.position_tab, text="💡 提示：啟動監控後，按下設定之鍵盤觸發鍵立即執行定點動作；隨時按 F8 抓取游標座標", 
                           fg="#555", bg="#f0f0f0", font=("Microsoft JhengHei", 8))
        tip_lbl.pack(side="bottom", fill="x", padx=10, pady=2)

        # 中間規則清單區塊 (展開填滿中間)
        list_frame.pack(side="top", fill="both", expand=True, padx=10, pady=(2, 5))

        # 清單頂部工具列：清空規則 + 獨立的「啟動定點監控」與「停止」按鈕
        list_btn_bar = tk.Frame(list_frame, bg="#f0f0f0")
        list_btn_bar.pack(fill="x", padx=8, pady=4)

        tk.Button(list_btn_bar, text="🗑️ 清空所有規則", command=self.clear_all_pos_rules, 
                  bg="#ffebee", font=("Microsoft JhengHei", 9)).pack(side="left", padx=2)

        self.pos_stop_btn = tk.Button(list_btn_bar, text=" ⏹️ 停止  ", command=self.stop_position_macro, 
                                      bg="#f44336", fg="white", font=("Microsoft JhengHei", 9, "bold"), 
                                      state="disabled")
        self.pos_stop_btn.pack(side="right", padx=3)

        self.pos_start_btn = tk.Button(list_btn_bar, text=" ▶️ 啟動定點監控  ", command=self.start_position_macro, 
                                       bg="#4caf50", fg="white", font=("Microsoft JhengHei", 9, "bold"))
        self.pos_start_btn.pack(side="right", padx=3)

        # 表頭
        header_frame = tk.Frame(list_frame, bg="#e0e0e0")
        header_frame.pack(fill="x", padx=5)

        header_frame.columnconfigure(0, weight=2, uniform="pos_table") # 觸發
        header_frame.columnconfigure(1, weight=3, uniform="pos_table") # 座標
        header_frame.columnconfigure(2, weight=2, uniform="pos_table") # 按鍵
        header_frame.columnconfigure(3, weight=5, uniform="pos_table") # 動作設定
        header_frame.columnconfigure(4, weight=2, uniform="pos_table") # 復原
        header_frame.columnconfigure(5, weight=3, uniform="pos_table") # 操作
        header_frame.columnconfigure(6, minsize=18) # 滾動條預留

        headers = ["觸發鍵", "目標座標", "按鍵", "動作設定", "復原游標", "操作"]
        for i, text in enumerate(headers):
            tk.Label(header_frame, text=text, font=("Microsoft JhengHei", 9, "bold"), 
                     bg="#e0e0e0", pady=6, anchor="center").grid(row=0, column=i, sticky="nsew")

        # 滾動表格容器
        pos_canvas_box = tk.Frame(list_frame)
        pos_canvas_box.pack(fill="both", expand=True, padx=5, pady=(0, 5))

        self.pos_canvas = tk.Canvas(pos_canvas_box, bg="#fff", highlightthickness=0, borderwidth=0)
        self.pos_scrollbar = ttk.Scrollbar(pos_canvas_box, orient="vertical", command=self.pos_canvas.yview)
        self.pos_scrollable_frame = tk.Frame(self.pos_canvas, bg="#fff")

        self.pos_scrollable_frame.bind("<Configure>", lambda e: self.pos_canvas.configure(scrollregion=self.pos_canvas.bbox("all")))
        self.pos_canvas_window = self.pos_canvas.create_window((0, 0), window=self.pos_scrollable_frame, anchor="nw")
        
        self.pos_canvas.bind("<Configure>", lambda e: self.pos_canvas.itemconfig(self.pos_canvas_window, width=e.width))
        self.pos_canvas.configure(yscrollcommand=self.pos_scrollbar.set)

        self.pos_canvas.pack(side="left", fill="both", expand=True)
        self.pos_scrollbar.pack(side="right", fill="y")

        # 初始化載入已儲存或預設之定點規則
        saved_pos_rules = self.config_data.get("position_rules", [])
        if not saved_pos_rules:
            saved_pos_rules = [{
                'trigger_key': '1',
                'pos_x': 500,
                'pos_y': 500,
                'mouse_button': '左鍵',
                'action_mode': 'click',
                'click_count': 5,
                'click_interval': 0.05,
                'hold_duration': 1.0,
                'restore_pos': True
            }]
            
        for rule in saved_pos_rules:
            self.add_pos_rule(rule)
        self.sync_pos_rules()

    def on_pos_mode_changed(self, event=None):
        mode = self.pos_mode_var.get()
        if mode == "點擊次數模式":
            self.lbl_param1.config(text="點擊次數:")
            self.pos_param1_var.set("5")
            self.entry_param1.config(state="normal")
            self.lbl_param2.config(text="間隔(秒):")
            self.pos_param2_var.set("0.05")
            self.entry_param2.config(state="normal")
        elif mode == "按住鍵盤長按":
            self.lbl_param1.config(text="長按模式:")
            self.pos_param1_var.set("隨按鍵按住")
            self.entry_param1.config(state="disabled")
            self.lbl_param2.config(text="-")
            self.pos_param2_var.set("-")
            self.entry_param2.config(state="disabled")
        elif mode == "固定時間長按":
            self.lbl_param1.config(text="長按秒數:")
            self.pos_param1_var.set("1.0")
            self.entry_param1.config(state="normal")
            self.lbl_param2.config(text="-")
            self.pos_param2_var.set("-")
            self.entry_param2.config(state="disabled")

    def capture_current_mouse_pos(self):
        x, y = self.position_logic.get_mouse_position()
        self.pos_x_var.set(str(x))
        self.pos_y_var.set(str(y))
        self.position_logic.play_sound('capture')
        self.update_status(f"📍 已抓取目前游標座標: ({x}, {y})", "#00796b")

    def on_f8_pos_captured(self, x, y):
        # 由於 F8 由背景線程觸發，透過 root.after 安全更新 UI
        self.root.after(0, lambda: self._apply_f8_coords(x, y))

    def _apply_f8_coords(self, x, y):
        self.pos_x_var.set(str(x))
        self.pos_y_var.set(str(y))
        self.update_status(f"📍 全域快捷鍵 F8 抓取座標: ({x}, {y})", "#00796b")

    def add_pos_rule_from_inputs(self):
        trigger = self.pos_trigger_var.get().strip()
        if not trigger:
            self.update_status("⚠️ 請輸入觸發按鍵", "orange")
            return
        
        try:
            x = int(self.pos_x_var.get().strip())
            y = int(self.pos_y_var.get().strip())
        except ValueError:
            self.update_status("⚠️ 座標 X 和 Y 必須為整數", "orange")
            return

        mode_str = self.pos_mode_var.get()
        if mode_str == "點擊次數模式":
            mode = "click"
            try:
                c_count = int(self.pos_param1_var.get().strip())
            except ValueError:
                c_count = 1
            try:
                c_intv = float(self.pos_param2_var.get().strip())
            except ValueError:
                c_intv = 0.05
            h_dur = 1.0
        elif mode_str == "按住鍵盤長按":
            mode = "hold_key"
            c_count = 1
            c_intv = 0.05
            h_dur = 0
        else: # 固定時間長按
            mode = "hold_duration"
            c_count = 1
            c_intv = 0.05
            try:
                h_dur = float(self.pos_param1_var.get().strip())
            except ValueError:
                h_dur = 1.0

        rule = {
            'trigger_key': trigger,
            'pos_x': x,
            'pos_y': y,
            'mouse_button': self.pos_btn_var.get(),
            'action_mode': mode,
            'click_count': c_count,
            'click_interval': c_intv,
            'hold_duration': h_dur,
            'restore_pos': self.pos_restore_var.get()
        }

        self.add_pos_rule(rule)
        self.update_status(f"✅ 已新增定點規則: 按鍵 [{trigger}] ➔ ({x}, {y})", "#2e7d32")

    def add_pos_rule(self, rule_data):
        self.pos_rule_counter += 1
        rule_id = self.pos_rule_counter
        rule = dict(rule_data)
        rule['id'] = rule_id

        row_frame = tk.Frame(self.pos_scrollable_frame, bg="#fff", pady=3)
        row_frame.pack(fill="x", expand=True)

        row_frame.columnconfigure(0, weight=2, uniform="pos_table")
        row_frame.columnconfigure(1, weight=3, uniform="pos_table")
        row_frame.columnconfigure(2, weight=2, uniform="pos_table")
        row_frame.columnconfigure(3, weight=5, uniform="pos_table")
        row_frame.columnconfigure(4, weight=2, uniform="pos_table")
        row_frame.columnconfigure(5, weight=3, uniform="pos_table")

        # 動作描述字串
        mode = rule['action_mode']
        if mode == 'click':
            action_desc = f"連點 {rule['click_count']} 次 ({rule['click_interval']}s)"
        elif mode == 'hold_key':
            action_desc = "按住長按"
        else:
            action_desc = f"長按 {rule['hold_duration']} 秒"

        tk.Label(row_frame, text=rule['trigger_key'], bg="#fff", font=("Consolas", 10, "bold"), anchor="center").grid(row=0, column=0, sticky="nsew")
        tk.Label(row_frame, text=f"({rule['pos_x']}, {rule['pos_y']})", bg="#fff", font=("Consolas", 9), anchor="center").grid(row=0, column=1, sticky="nsew")
        tk.Label(row_frame, text=rule['mouse_button'], bg="#fff", font=("Microsoft JhengHei", 9), anchor="center").grid(row=0, column=2, sticky="nsew")
        tk.Label(row_frame, text=action_desc, bg="#fff", font=("Microsoft JhengHei", 9), anchor="center").grid(row=0, column=3, sticky="nsew")
        tk.Label(row_frame, text="✅" if rule['restore_pos'] else "❌", bg="#fff", anchor="center").grid(row=0, column=4, sticky="nsew")

        # 操作按鈕 (測試 / 刪除)
        btn_box = tk.Frame(row_frame, bg="#fff")
        btn_box.grid(row=0, column=5, sticky="nsew")
        
        btn_test = tk.Button(btn_box, text="🧪", command=lambda r=rule: self.position_logic.test_rule(r, self.update_status),
                             bg="#e3f2fd", font=("Segoe UI Emoji", 8), padx=2, pady=0)
        btn_test.pack(side="left", padx=2)

        btn_del = tk.Button(btn_box, text="❌", command=lambda r_id=rule_id: self.delete_pos_rule(r_id),
                            bg="#ffebee", font=("Segoe UI Emoji", 8), padx=2, pady=0)
        btn_del.pack(side="left", padx=2)

        self.pos_rule_list.append(rule)
        self.pos_rule_frames.append({'id': rule_id, 'frame': row_frame})
        self.sync_pos_rules()

    def delete_pos_rule(self, rule_id):
        self.pos_rule_list = [r for r in self.pos_rule_list if r['id'] != rule_id]
        for item in list(self.pos_rule_frames):
            if item['id'] == rule_id:
                item['frame'].destroy()
                self.pos_rule_frames.remove(item)
                break
        self.sync_pos_rules()

    def clear_all_pos_rules(self):
        for item in self.pos_rule_frames:
            item['frame'].destroy()
        self.pos_rule_list.clear()
        self.pos_rule_frames.clear()
        self.sync_pos_rules()
        self.update_status("🗑️ 已清空定點規則清單", "#616161")

    def sync_pos_rules(self):
        self.position_logic.update_rules(self.pos_rule_list)
        self.save_current_config()

    def start_position_macro(self):
        if not self.pos_rule_list:
            self.update_status("⚠️ 尚未設定任何定點規則", "orange")
            return
        self.sync_pos_rules()
        self.position_logic.start(self.update_status)
        self.pos_start_btn.config(state="disabled")
        self.pos_stop_btn.config(state="normal")

    def stop_position_macro(self):
        self.position_logic.stop()
        self.pos_start_btn.config(state="normal")
        self.pos_stop_btn.config(state="disabled")

    # ---------------- 通用方法 ----------------
    def sync_infinite(self):
        is_inf = self.infinite_var.get()
        self.mouse_logic.update_config('infinite_loop', is_inf)
        if is_inf:
            self.repeat_entry.config(state="disabled")
        else:
            self.repeat_entry.config(state="normal")
        self.save_current_config()

    def update_timer(self):
        if self.timer_job:
            self.root.after_cancel(self.timer_job)
            self.timer_job = None
            
        if self.auto_close_var.get():
            try:
                mins = float(self.close_minutes_var.get())
                if mins > 0:
                    self.timer_job = self.root.after(int(mins * 60 * 1000), self.root.destroy)
            except ValueError:
                pass

    def create_input(self, parent, label_text, default_val, config_key):
        frame = tk.Frame(parent, bg="#f0f0f0")
        frame.pack(fill="x", padx=8, pady=5)
        tk.Label(frame, text=label_text, width=10, anchor="w", bg="#f0f0f0", font=("Microsoft JhengHei", 9)).pack(side="left")
        
        var = tk.StringVar(value=default_val)
        entry = tk.Entry(frame, textvariable=var, font=("Consolas", 10), width=15)
        entry.pack(side="left", padx=5)
        
        var.trace_add("write", lambda *args: self.sync_config(config_key, var.get()))
        return entry

    def sync_config(self, key, value):
        try:
            self.mouse_logic.update_config(key, float(value))
            self.save_current_config()
        except ValueError:
            pass

    def save_current_config(self):
        """自動儲存目前的滑鼠、鍵盤與定點點擊規則到 config.json (不儲存定時關閉設定)"""
        try:
            repeat_c = self.repeat_val_var.get().strip()
            try:
                repeat_int = int(repeat_c)
            except ValueError:
                repeat_int = 1

            mouse_settings = {
                "repeat_count": repeat_int,
                "infinite_loop": bool(self.infinite_var.get()),
                "playback_speed": float(self.mouse_logic.config.get('playback_speed', 1.0))
            }
            kb_rules = self.get_current_kb_rules()
            pos_rules = []
            for r in self.pos_rule_list:
                pos_rules.append({
                    "trigger_key": str(r.get('trigger_key', '')),
                    "pos_x": int(r.get('pos_x', 0)),
                    "pos_y": int(r.get('pos_y', 0)),
                    "mouse_button": str(r.get('mouse_button', '左鍵')),
                    "action_mode": str(r.get('action_mode', 'click')),
                    "click_count": int(r.get('click_count', 1)),
                    "click_interval": float(r.get('click_interval', 0.05)),
                    "hold_duration": float(r.get('hold_duration', 1.0)),
                    "restore_pos": bool(r.get('restore_pos', True))
                })
            self.config_manager.save_config({
                "mouse_settings": mouse_settings,
                "keyboard_rules": kb_rules,
                "position_rules": pos_rules
            })
        except Exception as e:
            pass

    def update_status(self, text, color="#1a237e"):
        self.status_label.config(text=f"狀態：{text}", fg=color)

if __name__ == "__main__":
    root = tk.Tk()
    app = IntegratedGUI(root)
    root.mainloop()