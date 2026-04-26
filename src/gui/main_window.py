# 主窗口模块 - 币安量化交易系统的图形界面主窗口
# 功能：整合币种管理面板、实时监控面板、系统日志面板、回测系统面板
# 技术栈：Python Tkinter (ttk主题控件)

import tkinter as tk
from tkinter import ttk, messagebox
from typing import Dict, Any, List, Optional
from ..config_manager import ConfigManager
from ..logger import TradingLogger
from .backtest_panel import BacktestPanel


class MainWindow:
    """
    主窗口类 - 整合所有GUI面板
    
    职责：
    - 创建主窗口和菜单栏、工具栏
    - 整合三个主要面板：币种管理、实时监控、系统日志
    - 处理用户交互事件（添加/删除/修改币种、启动/停止监控）
    - 通过回调函数与后端业务模块通信
    
    使用方式：
        window = MainWindow()
        window.run()  # 进入主循环显示窗口
    """
    
    def __init__(self):
        """初始化主窗口"""
        self.root = tk.Tk()
        self.config = ConfigManager()
        self.logger = TradingLogger()

        # 设置窗口基本属性
        self._setup_window()

        # 创建UI组件（按从上到下的顺序）
        self._create_menu_bar()
        self._create_toolbar()

        # 创建Notebook用于切换实盘交易/回测系统
        self.main_notebook = ttk.Notebook(self.root)
        self.main_notebook.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        # ===== Tab 1: 实盘交易（原有功能）=====
        self.trading_frame = ttk.Frame(self.main_notebook)
        self.main_notebook.add(self.trading_frame, text="  实盘交易  ")

        # 在trading_frame中创建原有面板
        self._create_coin_panel(parent=self.trading_frame)
        self._create_monitor_panel(parent=self.trading_frame)
        self._create_log_panel(parent=self.trading_frame)

        # ===== Tab 2: 回测系统（新增功能）=====
        self.backtest_frame = BacktestPanel(self.main_notebook)
        self.main_notebook.add(self.backtest_frame, text="  回测系统  ")

        # 设置日志GUI回调（让日志能实时显示在界面上）
        self.logger.set_gui_callback(self._on_log_message)

        self.logger.info("主窗口初始化完成（含回测系统）", module="gui")
    
    def _setup_window(self):
        """配置窗口标题、大小、位置等属性"""
        gui_config = self.config.global_config.get("gui", {})
        
        title = gui_config.get("window_title", "币安量化交易系统 v1.0")
        size = gui_config.get("window_size", [1200, 800])
        
        self.root.title(title)
        self.root.geometry(f"{size[0]}x{size[1]}")
        self.root.minsize(1024, 600)
        
        # 居中显示窗口
        self.root.update_idletasks()
        w = self.root.winfo_width()
        h = self.root.winfo_height()
        x = (self.root.winfo_screenwidth() // 2) - (w // 2)
        y = (self.root.winfo_screenheight() // 2) - (h // 2)
        self.root.geometry(f'{w}x{h}+{x}+{y}')
        
        # 关闭窗口时的处理
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
    
    def _create_menu_bar(self):
        """创建顶部菜单栏"""
        menubar = tk.Menu(self.root)

        file_menu = tk.Menu(menubar, tearoff=0)
        file_menu.add_command(label="添加币种...", command=self._show_add_dialog, accelerator="Ctrl+A")
        file_menu.add_separator()
        file_menu.add_command(label="退出", command=self._on_close, accelerator="Alt+F4")
        menubar.add_cascade(label="文件(F)", menu=file_menu)

        help_menu = tk.Menu(menubar, tearoff=0)
        help_menu.add_command(label="关于", command=self._show_about)
        help_menu.add_command(label="使用说明", command=self._show_help)
        menubar.add_cascade(label="帮助(H)", menu=help_menu)

        self.root.config(menu=menubar)
    
    def _create_toolbar(self):
        """创建工具栏：启动/停止监控按钮 + 状态显示"""
        toolbar = ttk.Frame(self.root, padding="5")
        toolbar.pack(side=tk.TOP, fill=tk.X)
        
        self.start_btn = ttk.Button(toolbar, text="▶ 启动监控", command=self._on_start, width=14)
        self.start_btn.pack(side=tk.LEFT, padx=5)
        
        self.stop_btn = ttk.Button(toolbar, text="⏹ 停止监控", command=self._on_stop, state=tk.DISABLED, width=14)
        self.stop_btn.pack(side=tk.LEFT, padx=5)
        
        ttk.Separator(toolbar, orient=tk.VERTICAL).pack(side=tk.LEFT, fill=tk.Y, padx=10)
        
        self.status_label = ttk.Label(toolbar, text="状态: 未启动", foreground="gray")
        self.status_label.pack(side=tk.LEFT, padx=10)
        
        ttk.Button(toolbar, text="✖ 退出程序", command=self._on_close).pack(side=tk.RIGHT, padx=5)
    
    def _create_coin_panel(self, parent=None):
        """创建币种管理面板（表格 + 操作按钮）"""
        if parent is None:
            parent = self.root

        coin_frame = ttk.LabelFrame(parent, text="  交易币种管理  ", padding="10")
        coin_frame.pack(side=tk.TOP, fill=tk.BOTH, expand=False, padx=10, pady=5)
        
        # 按钮行
        btn_frame = ttk.Frame(coin_frame)
        btn_frame.pack(side=tk.TOP, fill=tk.X, pady=(0, 8))
        
        ttk.Button(btn_frame, text="添加币种", command=self._show_add_dialog, width=12).pack(side=tk.LEFT, padx=3)
        ttk.Button(btn_frame, text="移除币种", command=self._on_remove_coin, width=12).pack(side=tk.LEFT, padx=3)
        ttk.Button(btn_frame, text="修改参数", command=self._on_edit_coin, width=12).pack(side=tk.LEFT, padx=3)
        ttk.Button(btn_frame, text="刷新列表", command=self._refresh_coin_table, width=12).pack(side=tk.LEFT, padx=3)

        # 数据表格
        columns = ("symbol", "breakthrough", "current_price", "stop_loss", "status", "position_size", "margin_mode", "leverage")
        self.coin_tree = ttk.Treeview(coin_frame, columns=columns, show="headings", height=6)

        # 表头设置
        self.coin_tree.heading("symbol", text="币种名称")
        self.coin_tree.heading("breakthrough", text="突破价格 (美元)")
        self.coin_tree.heading("current_price", text="当前价格 (美元)")
        self.coin_tree.heading("stop_loss", text="止损价格 (美元)")
        self.coin_tree.heading("status", text="状态")
        self.coin_tree.heading("position_size", text="金额 (USDT)")
        self.coin_tree.heading("margin_mode", text="保证金模式")
        self.coin_tree.heading("leverage", text="杠杆")

        # 列宽设置
        self.coin_tree.column("symbol", width=110, anchor=tk.CENTER)
        self.coin_tree.column("breakthrough", width=110, anchor=tk.CENTER)
        self.coin_tree.column("current_price", width=110, anchor=tk.CENTER)
        self.coin_tree.column("stop_loss", width=110, anchor=tk.CENTER)
        self.coin_tree.column("status", width=90, anchor=tk.CENTER)
        self.coin_tree.column("position_size", width=90, anchor=tk.CENTER)
        self.coin_tree.column("margin_mode", width=100, anchor=tk.CENTER)
        self.coin_tree.column("leverage", width=60, anchor=tk.CENTER)
        
        # 滚动条
        scrollbar = ttk.Scrollbar(coin_frame, orient=tk.VERTICAL, command=self.coin_tree.yview)
        self.coin_tree.configure(yscrollcommand=scrollbar.set)
        
        self.coin_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        
        # 配置行的背景色标签（不同状态用不同颜色）
        self.coin_tree.tag_configure("active", background="#e8f5e9")   # 浅绿色-持仓中
        self.coin_tree.tag_configure("waiting", background="#fff3e0")  # 浅橙色-待观察
        self.coin_tree.tag_configure("blocked", background="#ffebee")  # 浅红色-已限制
        
        # 加载已有数据
        self._refresh_coin_table()
    
    def _create_monitor_panel(self, parent=None):
        """创建实时监控面板（显示价格和统计信息）"""
        if parent is None:
            parent = self.root

        monitor_frame = ttk.LabelFrame(parent, text="  实时监控面板  ", padding="10")
        monitor_frame.pack(side=tk.TOP, fill=tk.X, padx=10, pady=5)

        self.monitor_label = ttk.Label(monitor_frame, text="等待启动监控...", font=("Microsoft YaHei UI", 10))
        self.monitor_label.pack(side=tk.LEFT)
    
    def _create_log_panel(self, parent=None):
        """创建系统日志面板（带过滤和清空功能）"""
        if parent is None:
            parent = self.root

        log_frame = ttk.LabelFrame(parent, text="  系统日志  ", padding="10")
        log_frame.pack(side=tk.BOTTOM, fill=tk.BOTH, expand=True, padx=10, pady=5)

        # 工具栏
        toolbar = ttk.Frame(log_frame)
        toolbar.pack(side=tk.TOP, fill=tk.X, pady=(0, 8))

        ttk.Label(toolbar, text="级别过滤:").pack(side=tk.LEFT)
        self.log_filter_var = tk.StringVar(value="全部")
        filter_combo = ttk.Combobox(
            toolbar, 
            textvariable=self.log_filter_var,
            values=["全部", "INFO", "WARNING", "ERROR", "SUCCESS"],
            state="readonly",
            width=10
        )
        filter_combo.pack(side=tk.LEFT, padx=(5, 15))
        filter_combo.bind("<<ComboboxSelected>>", lambda e: self.logger.info(f"日志过滤切换为: {self.log_filter_var.get()}", module="gui"))
        
        self.auto_scroll_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(toolbar, text="自动滚动", variable=self.auto_scroll_var).pack(side=tk.LEFT)
        
        ttk.Button(toolbar, text="清空日志", command=self._clear_logs).pack(side=tk.RIGHT)
        
        # 日志文本框（带滚动条）
        text_frame = ttk.Frame(log_frame)
        text_frame.pack(fill=tk.BOTH, expand=True)
        
        self.log_text = tk.Text(
            text_frame,
            wrap=tk.WORD,
            height=12,
            font=("Consolas", 9),
            bg="#fafafa",
            relief=tk.FLAT
        )
        scrollbar = ttk.Scrollbar(text_frame, orient=tk.VERTICAL, command=self.log_text.yview)
        self.log_text.configure(yscrollcommand=scrollbar.set)
        
        self.log_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        
        # 配置日志文本的颜色标签（根据级别显示不同颜色）
        self.log_text.tag_configure("INFO", foreground="#333333")
        self.log_text.tag_configure("WARNING", foreground="#ff9800")     # 橙色
        self.log_text.tag_configure("ERROR", foreground="#f44336")       # 红色
        self.log_text.tag_configure("SUCCESS", foreground="#4caf50")     # 绿色
        self.log_text.tag_configure("DEBUG", foreground="#9e9e9e")      # 灰色
        self.log_text.tag_configure("CRITICAL", foreground="#9c27b0")   # 紫色
    
    # ==================== 事件处理方法 ====================
    
    def _on_start(self):
        """启动监控按钮点击事件"""
        self.start_btn.config(state=tk.DISABLED)
        self.stop_btn.config(state=tk.NORMAL)
        self.status_label.config(text="状态: 运行中", foreground="green")
        self.monitor_label.config(text="正在连接交易所...")
        self.logger.info("用户点击 [启动监控] 按钮", module="gui")

    def _on_stop(self):
        """停止监控按钮点击事件"""
        self.start_btn.config(state=tk.NORMAL)
        self.stop_btn.config(state=tk.DISABLED)
        self.status_label.config(text="状态: 已停止", foreground="red")
        self.monitor_label.config(text="监控已停止")
        self.logger.info("用户点击 [停止监控] 按钮", module="gui")

    def _on_close(self):
        """关闭窗口事件（程序退出）"""
        if messagebox.askokcancel("确认退出", "确定要退出量化交易系统吗？\n\n提示：活跃持仓不会自动平仓。"):
            self.logger.info("用户关闭程序，正在退出...", module="gui")
            self.root.destroy()
    
    def _show_add_dialog(self):
        """显示添加币种对话框"""
        dialog = tk.Toplevel(self.root)
        dialog.title("添加交易币种")
        dialog.geometry("450x460")
        dialog.resizable(False, False)
        dialog.transient(self.root)
        dialog.grab_set()

        # 居中显示对话框
        dialog.update_idletasks()
        x = self.root.winfo_x() + (self.root.winfo_width() // 2) - 225
        y = self.root.winfo_y() + (self.root.winfo_height() // 2) - 230
        dialog.geometry(f'+{x}+{y}')

        frame = ttk.Frame(dialog, padding="25")
        frame.pack(fill=tk.BOTH, expand=True)

        # 表单字段
        row = 0
        ttk.Label(frame, text="交易对名称 *", font=("Microsoft YaHei UI", 10)).grid(row=row, column=0, sticky=tk.W, pady=8)
        symbol_entry = ttk.Entry(frame, width=32, font=("Consolas", 11))
        symbol_entry.grid(row=row, column=1, pady=8)
        symbol_entry.insert(0, "BTCUSDT")

        row += 1
        ttk.Label(frame, text="突破价格 (美元) *", font=("Microsoft YaHei UI", 10)).grid(row=row, column=0, sticky=tk.W, pady=8)
        price_entry = ttk.Entry(frame, width=32, font=("Consolas", 11))
        price_entry.grid(row=row, column=1, pady=8)

        row += 1
        ttk.Label(frame, text="开仓金额 (USDT) *", font=("Microsoft YaHei UI", 10)).grid(row=row, column=0, sticky=tk.W, pady=8)
        amount_entry = ttk.Entry(frame, width=32, font=("Consolas", 11))
        amount_entry.grid(row=row, column=1, pady=8)
        amount_entry.insert(0, "300")

        row += 1
        ttk.Label(frame, text="保证金模式", font=("Microsoft YaHei UI", 10)).grid(row=row, column=0, sticky=tk.W, pady=8)
        margin_var = tk.StringVar(value="ISOLATED")
        margin_frame = ttk.Frame(frame)
        margin_frame.grid(row=row, column=1, pady=8, sticky=tk.W)
        ttk.Radiobutton(margin_frame, text="逐仓 (ISOLATED)", variable=margin_var, value="ISOLATED").pack(side=tk.LEFT, padx=5)
        ttk.Radiobutton(margin_frame, text="全仓 (CROSSED)", variable=margin_var, value="CROSSED").pack(side=tk.LEFT, padx=5)

        row += 1
        ttk.Label(frame, text="杠杆倍数", font=("Microsoft YaHei UI", 10)).grid(row=row, column=0, sticky=tk.W, pady=8)
        leverage_var = tk.StringVar(value="10")
        leverage_combo = ttk.Combobox(frame, textvariable=leverage_var, values=["1", "2", "3", "5", "10", "20", "25", "50", "75", "100", "125"], width=15, state="readonly")
        leverage_combo.grid(row=row, column=1, pady=8, sticky=tk.W)

        row += 1
        ttk.Label(frame, text="止盈策略", font=("Microsoft YaHei UI", 10)).grid(row=row, column=0, sticky=tk.W, pady=8)
        strategy_var = tk.StringVar(value="1")
        strategy_combo = ttk.Combobox(
            frame,
            textvariable=strategy_var,
            values=[
                "1 - 保守型(+10%全部止盈)",
                "2 - 激进型(10%/30%/50%阶梯)",
                "3 - 平衡型(10%/50%两级)",
                "4 - 长线型(+50%全部止盈)"
            ],
            width=28,
            state="readonly"
        )
        strategy_combo.grid(row=row, column=1, pady=8, sticky=tk.W)

        # 提示信息
        hint_text = (
            "使用说明:\n"
            "• 价格达到或超过突破价格时自动开多单\n"
            "• 止损线 = 突破价 × 99% (下跌1%)\n"
            "• 止盈线 = 突破价 × 110% (上涨10%)\n"
            "• 逐仓：只使用该仓位保证金，爆仓不影响其他仓位\n"
            "• 全仓：使用账户所有余额，风险更高"
        )
        hint_label = ttk.Label(frame, text=hint_text, foreground="gray", justify=tk.LEFT, font=("Microsoft YaHei UI", 9))
        hint_label.grid(row=row+1, column=0, columnspan=2, sticky=tk.W, pady=10)

        # 按钮区
        btn_frame = ttk.Frame(frame)
        btn_frame.grid(row=row+2, column=0, columnspan=2, pady=15)

        def on_confirm():
            symbol = symbol_entry.get().strip().upper()

            try:
                price = float(price_entry.get())
                amount = float(amount_entry.get())
                leverage = int(leverage_var.get())
                take_profit_strategy = int(strategy_var.get().split()[0])
            except ValueError:
                messagebox.showerror("输入错误", "请输入有效的数字！", parent=dialog)
                return

            if not symbol:
                messagebox.showerror("输入错误", "交易对名称不能为空！", parent=dialog)
                return

            if price <= 0 or amount <= 0:
                messagebox.showerror("输入错误", "突破价格和开仓金额必须大于0！", parent=dialog)
                return

            margin_mode = margin_var.get()
            success, msg = self.config.add_coin(symbol, price, amount, margin_mode, leverage, take_profit_strategy)
            if success:
                messagebox.showinfo("成功", f"已成功添加 {symbol}", parent=dialog)
                self._refresh_coin_table()
                self.logger.info(f"用户添加新币种: {symbol} | 模式:{margin_mode} | 杠杆:{leverage}x | 止盈策略:{take_profit_strategy}", module="gui")
                dialog.destroy()
            else:
                messagebox.showerror("失败", msg, parent=dialog)

        ttk.Button(btn_frame, text="确认添加", command=on_confirm, width=14).pack(side=tk.LEFT, padx=8)
        ttk.Button(btn_frame, text="取消", command=dialog.destroy, width=14).pack(side=tk.LEFT, padx=8)
        
        # 绑定回车键提交
        dialog.bind('<Return>', lambda e: on_confirm())
    
    def _on_remove_coin(self):
        """移除选中的币种"""
        selected = self.coin_tree.selection()
        if not selected:
            messagebox.showwarning("提示", "请先在表格中选择要移除的币种！")
            return

        item = self.coin_tree.item(selected[0])
        symbol = item['values'][0]
        status = item['values'][3]

        warning_msg = f"确定要移除 {symbol} 吗？"
        if "持仓中" in status:
            warning_msg += "\n\n警告：该币种当前有活跃持仓！"

        if not messagebox.askyesno("确认移除", warning_msg):
            return

        success, msg, _ = self.config.remove_coin(symbol)
        if success:
            messagebox.showinfo("成功", msg)
            self._refresh_coin_table()
            self.logger.warning(f"用户手动移除币种: {symbol}", module="gui")
        else:
            messagebox.showerror("失败", msg)
    
    def _on_edit_coin(self):
        """编辑选中币种的参数（支持在监控运行时实时修改）"""
        selected = self.coin_tree.selection()
        if not selected:
            messagebox.showwarning("提示", "请先选择要修改的币种！")
            return

        item = self.coin_tree.item(selected[0])
        symbol = item['values'][0]
        coin = self.config.get_coin(symbol)

        if not coin:
            return

        dialog = tk.Toplevel(self.root)
        dialog.title(f"修改参数 - {symbol}")
        dialog.geometry("480x520")
        dialog.resizable(False, False)
        dialog.transient(self.root)
        dialog.grab_set()

        dialog.update_idletasks()
        x = self.root.winfo_x() + (self.root.winfo_width() // 2) - 240
        y = self.root.winfo_y() + (self.root.winfo_height() // 2) - 260
        dialog.geometry(f'+{x}+{y}')

        frame = ttk.Frame(dialog, padding="25")
        frame.pack(fill=tk.BOTH, expand=True)

        # 币种名称（只读显示）
        row = 0
        ttk.Label(frame, text="币种: ", font=("Microsoft YaHei UI", 10, "bold")).grid(row=row, column=0, sticky=tk.W, pady=8)
        ttk.Label(frame, text=symbol, font=("Consolas", 11, "bold"), foreground="blue").grid(row=row, column=1, sticky=tk.W, pady=8)

        # 当前状态（只读显示）
        row += 1
        status_map = {
            "monitoring": "监控中",
            "active": "持仓中",
            "waiting": "待观察",
            "completed": "已完成",
            "blocked": "已限制"
        }
        current_status = coin.get("status", "monitoring")
        ttk.Label(frame, text="当前状态:", font=("Microsoft YaHei UI", 10)).grid(row=row, column=0, sticky=tk.W, pady=8)
        ttk.Label(frame, text=status_map.get(current_status, current_status), font=("Microsoft YaHei UI", 10)).grid(row=row, column=1, sticky=tk.W, pady=8)

        # 可编辑字段
        row += 1
        ttk.Label(frame, text="突破价格 (美元):", font=("Microsoft YaHei UI", 10)).grid(row=row, column=0, sticky=tk.W, pady=8)
        price_entry = ttk.Entry(frame, width=30, font=("Consolas", 11))
        price_entry.grid(row=row, column=1, pady=8)
        price_entry.insert(0, f"{coin['breakthrough_price']:.6f}")

        row += 1
        ttk.Label(frame, text="开仓金额 (USDT):", font=("Microsoft YaHei UI", 10)).grid(row=row, column=0, sticky=tk.W, pady=8)
        amount_entry = ttk.Entry(frame, width=30, font=("Consolas", 11))
        amount_entry.grid(row=row, column=1, pady=8)
        amount_entry.insert(0, str(coin["position_size"]))

        row += 1
        ttk.Label(frame, text="保证金模式:", font=("Microsoft YaHei UI", 10)).grid(row=row, column=0, sticky=tk.W, pady=8)
        margin_var = tk.StringVar(value=coin.get("margin_mode", "ISOLATED"))
        margin_frame = ttk.Frame(frame)
        margin_frame.grid(row=row, column=1, pady=8, sticky=tk.W)
        ttk.Radiobutton(margin_frame, text="逐仓 (ISOLATED)", variable=margin_var, value="ISOLATED").pack(side=tk.LEFT, padx=5)
        ttk.Radiobutton(margin_frame, text="全仓 (CROSSED)", variable=margin_var, value="CROSSED").pack(side=tk.LEFT, padx=5)

        row += 1
        ttk.Label(frame, text="杠杆倍数:", font=("Microsoft YaHei UI", 10)).grid(row=row, column=0, sticky=tk.W, pady=8)
        leverage_var = tk.StringVar(value=str(coin.get("leverage", 10)))
        leverage_combo = ttk.Combobox(
            frame,
            textvariable=leverage_var,
            values=["1", "2", "3", "5", "10", "20", "25", "50", "75", "100", "125"],
            width=15,
            state="readonly"
        )
        leverage_combo.grid(row=row, column=1, pady=8, sticky=tk.W)

        row += 1
        ttk.Label(frame, text="止盈策略:", font=("Microsoft YaHei UI", 10)).grid(row=row, column=0, sticky=tk.W, pady=8)
        current_strategy = coin.get("take_profit_strategy", 1)
        strategy_var = tk.StringVar(value=str(current_strategy))
        strategy_combo = ttk.Combobox(
            frame,
            textvariable=strategy_var,
            values=[
                "1 - 保守型(+10%全部止盈)",
                "2 - 激进型(10%/30%/50%阶梯)",
                "3 - 平衡型(10%/50%两级)",
                "4 - 长线型(+50%全部止盈)"
            ],
            width=28,
            state="readonly"
        )
        strategy_combo.grid(row=row, column=1, pady=8, sticky=tk.W)

        # 提示信息
        hint_text = (
            "使用说明:\n"
            "• 修改后立即生效，无需重启监控\n"
            "• 如果正在持仓，修改突破价不会影响当前持仓的止损止盈线"
        )
        hint_label = ttk.Label(frame, text=hint_text, foreground="gray", justify=tk.LEFT, font=("Microsoft YaHei UI", 9))
        hint_label.grid(row=row+1, column=0, columnspan=2, sticky=tk.W, pady=10)

        def on_save():
            try:
                new_price = float(price_entry.get())
                new_amount = float(amount_entry.get())
                new_margin_mode = margin_var.get()
                new_leverage = int(leverage_var.get())
                new_strategy = int(strategy_var.get().split()[0])

                if new_price <= 0 or new_amount <= 0:
                    raise ValueError("价格和金额必须大于0")

                if new_leverage < 1 or new_leverage > 125:
                    raise ValueError("杠杆必须在1-125之间")

                # 更新配置（所有参数一次性保存）
                success, msg = self.config.update_coin(
                    symbol,
                    breakthrough_price=new_price,
                    position_size=new_amount,
                    margin_mode=new_margin_mode,
                    leverage=new_leverage,
                    take_profit_strategy=new_strategy
                )

                if success:
                    messagebox.showinfo("成功", msg, parent=dialog)
                    self._refresh_coin_table()
                    self.logger.info(
                        f"用户修改 {symbol} 参数 | "
                        f"突破价=${new_price:.6f} | "
                        f"金额=${new_amount} | "
                        f"模式={new_margin_mode} | "
                        f"杠杆={new_leverage}x | "
                        f"止盈策略={new_strategy}",
                        module="gui"
                    )
                    dialog.destroy()
                else:
                    messagebox.showerror("失败", msg, parent=dialog)

            except ValueError as e:
                messagebox.showerror("输入错误", f"{e}", parent=dialog)
            except Exception as e:
                messagebox.showerror("错误", f"保存失败: {str(e)}", parent=dialog)

        btn_frame = ttk.Frame(frame)
        btn_frame.grid(row=row+2, column=0, columnspan=2, pady=15)
        ttk.Button(btn_frame, text="保存修改", command=on_save, width=14).pack(side=tk.LEFT, padx=8)
        ttk.Button(btn_frame, text="取消", command=dialog.destroy, width=14).pack(side=tk.LEFT, padx=8)

    def _clear_logs(self):
        """清空日志面板"""
        if messagebox.askyesno("确认清空", "确定要清空所有日志记录吗？"):
            self.log_text.delete(1.0, tk.END)
            self.logger.clear_history()
            self.logger.info("日志已被用户清空", module="gui")
    
    def _on_log_message(self, message: str, level: str):
        """
        日志回调函数 - 由TradingLogger调用以在界面上显示日志
        
        参数：
            message: 格式化后的完整日志消息文本
            level: 日志级别字符串 (INFO/WARNING/ERROR/SUCCESS等)
        """
        current_filter = self.log_filter_var.get()
        
        if current_filter != "全部" and level != current_filter:
            return
        
        self.log_text.insert(tk.END, message + "\n", level)
        
        if self.auto_scroll_var.get():
            self.log_text.see(tk.END)
    
    def _refresh_coin_table(self):
        """刷新币种列表表格的数据（保持选中状态）"""
        # 关键修复：保存当前选中的币种，刷新后恢复
        selected_symbol = None
        selected_items = self.coin_tree.selection()
        if selected_items:
            item = self.coin_tree.item(selected_items[0])
            if item and item['values']:
                selected_symbol = item['values'][0]  # 第一列是symbol

        # 清空并重建表格
        for item in self.coin_tree.get_children():
            self.coin_tree.delete(item)

        coins = self.config.get_all_coins()

        status_map = {
            "monitoring": "监控中",
            "active": "持仓中",
            "waiting": "待观察",
            "completed": "已完成",
            "blocked": "已限制"
        }

        margin_mode_map = {
            "ISOLATED": "逐仓",
            "CROSSED": "全仓"
        }

        # 记录需要重新选中的行ID
        item_to_select = None

        for coin in coins:
            status = coin["status"]
            current_price = coin.get("current_price", 0)
            margin_mode = coin.get("margin_mode", "ISOLATED")
            leverage = coin.get("leverage", 10)

            # 计算止损价格：使用历史最高点（last_breakthrough_price）或初始突破价格
            base_price = coin.get("last_breakthrough_price") or coin.get("breakthrough_price", 0)
            stop_loss_price = base_price * 0.99 if base_price > 0 else 0

            values = (
                coin["symbol"],
                f"${coin['breakthrough_price']:,.6f}",
                f"${current_price:,.6f}" if current_price and current_price > 0 else "--",
                f"${stop_loss_price:,.6f}" if stop_loss_price > 0 else "--",
                status_map.get(status, status),
                f"{coin['position_size']:,.0f}",
                margin_mode_map.get(margin_mode, margin_mode),
                f"{leverage}x"
            )

            tag = ""
            if status == "active":
                tag = "active"
            elif status == "waiting":
                tag = "waiting"
            elif status == "blocked":
                tag = "blocked"

            item_id = self.coin_tree.insert("", tk.END, values=values, tags=(tag,))

            # 如果这是之前选中的币种，记录它的ID
            if selected_symbol and coin["symbol"] == selected_symbol:
                item_to_select = item_id

        # 恢复选中状态
        if item_to_select:
            self.coin_tree.selection_set(item_to_select)
            self.coin_tree.see(item_to_select)  # 确保可见
    
    def update_monitor_display(self, price_data: List[Dict]):
        """
        更新实时监控面板的价格显示（由PriceMonitor回调调用）

        参数：
            price_data: 价格数据列表，每个元素包含:
                - symbol: 币种名称
                - current_price: 当前价格
                - change_percent: 距离突破价的百分比变化
                - status: 当前状态 (monitoring/active/error/api_error/connection_error)
                - error_message: 错误信息（可选）
        """
        if not price_data:
            self.monitor_label.config(text="没有活跃的监控币种 | 请先添加交易币种")
            return

        # 检查是否有系统错误
        for data in price_data:
            status = data.get("status", "")

            if status in ["error", "api_error", "connection_error"]:
                error_msg = data.get("error_message", "未知错误")
                self.monitor_label.config(
                    text=f"连接失败\n{error_msg}\n\n请检查：\n1. API Key是否正确配置？\n2. 网络连接是否正常？\n3. 是否需要开启VPN？",
                    foreground="red"
                )
                return

        # 关键修复：刷新币种表格以显示最新当前价格
        self._refresh_coin_table()
        
        parts = []
        active_count = 0
        
        for data in price_data:
            symbol = data["symbol"]
            
            # 跳过系统消息（非币种数据）
            if symbol in ["SYSTEM", "ERROR", "CONNECTION_ERROR"]:
                continue
            
            price = data["current_price"]
            change_pct = data.get("change_percent", 0)
            status = data.get("status", "")
            
            arrow = "↑" if change_pct >= 0 else "↓"
            color_info = "+" if change_pct >= 0 else ""
            
            parts.append(f"{symbol}: ${price:,.6f} ({arrow}{color_info}{abs(change_pct):.2f}%)")
            
            if status == "active":
                active_count += 1
        
        if not parts:
            self.monitor_label.config(text="正在获取价格数据...", foreground="blue")
        else:
            display_text = " | ".join(parts)
            display_text += f"\n   活跃持仓: {active_count}个 | 监控币种总数: {len(price_data)}个"

            self.monitor_label.config(text=display_text, foreground="black")
        
        self._refresh_coin_table()
    
    def _show_about(self):
        """显示关于对话框"""
        about_text = (
            "币安永续合约半自动化量化交易系统 v1.0\n\n"
            "━━━ 核心功能 ━━━\n"
            "- 图形化币种管理（添加/删除/修改）\n"
            "- 实时价格监控与突破检测\n"
            "- 自动开多单（市价单）\n"
            "- 动态止损（1%）和止盈（10%）\n"
            "- 止损后创新高重新开仓\n"
            "- 连续6次止损风控保护\n"
            "- 邮件通知（开仓/止损/止盈/风控）\n"
            "- 详细日志记录与显示\n\n"
            "━━━ 技术信息 ━━━\n"
            "开发语言: Python 3.8+\n"
            "GUI框架: Tkinter (ttk)\n"
            "交易接口: Binance Futures API\n"
            "架构模式: 多线程 + 单例模式\n\n"
            "免责声明:\n"
            "本软件仅供学习和研究使用，\n"
            "投资有风险，入市需谨慎！"
        )
        messagebox.showinfo("关于", about_text)

    def _show_help(self):
        """显示使用说明"""
        help_text = (
            "快速使用指南\n\n"
            "【第一步】配置API密钥\n"
            "打开 config/config.yaml 文件，\n"
            "填写您的币安API Key和Secret。\n\n"
            "【第二步】添加交易币种\n"
            "点击「添加币种」按钮，输入：\n"
            "  - 交易对名称（如 BTCUSDT）\n"
            "  - 突破价格（达到此价格时开仓）\n"
            "  - 开仓金额（USDT）\n\n"
            "【第三步】启动监控\n"
            "点击「启动监控」按钮开始运行。\n"
            "系统将自动：\n"
            "  - 监控价格变动\n"
            "  - 触发突破时开仓\n"
            "  - 自动止损/止盈\n"
            "  - 发送邮件通知\n\n"
            "【交易规则】\n"
            "  - 止损线 = 突破价 × 99%\n"
            "  - 止盈线 = 突破价 × 110%\n"
            "  - 连续止损6次后停止该币种\n"
            "  - 止盈后移除该币种\n\n"
            "更多问题请查看README文档"
        )
        messagebox.showinfo("使用说明", help_text)
    
    def run(self):
        """运行主循环（显示窗口并进入事件循环）"""
        self.logger.info("GUI主窗口已显示，等待用户操作...", module="gui")
        self.root.mainloop()


def create_main_window() -> MainWindow:
    """工厂函数：创建并返回主窗口实例"""
    return MainWindow()
