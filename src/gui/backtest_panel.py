# 回测图形界面面板 - 提供回测参数配置、进度显示和结果展示
# 功能：
#   1. 参数配置区域（时间范围、K线周期、初始资金等）
#   2. 回测进度实时显示
#   3. 结果展示（指标卡片、交易明细表格、图表）
#   4. 导出报告功能
# 使用方式：
#   panel = BacktestPanel(parent)
#   panel.pack(fill='both', expand=True)

import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from datetime import datetime, timedelta
from typing import Dict, Any, Optional
import threading

from ..backtest_engine import BacktestEngine, BacktestResult
from ..backtest_analyzer import BacktestAnalyzer
from ..config_manager import ConfigManager
from ..logger import TradingLogger


class BacktestPanel(ttk.Frame):
    """
    回测系统主面板

    职责：
    - 提供完整的回测参数配置界面
    - 显示回测执行进度
    - 展示回测结果（指标、图表、交易明细）
    - 支持导出CSV报告
    """

    def __init__(self, parent):
        """
        初始化回测面板

        参数：
            parent: 父容器（通常是Notebook或Frame）
        """
        super().__init__(parent)
        self.config = ConfigManager()
        self.logger = TradingLogger()

        # 核心组件
        self.engine: Optional[BacktestEngine] = None
        self.analyzer: Optional[BacktestAnalyzer] = None
        self.current_result: Optional[BacktestResult] = None

        # 创建UI布局
        self._create_param_config()
        self._create_progress_area()
        self._create_result_area()

        self.logger.info("回测面板初始化完成", module="gui_backtest")

    def _create_param_config(self):
        """创建参数配置区域"""
        # 参数配置框架
        param_frame = ttk.LabelFrame(
            self,
            text="回测参数配置",
            padding="10"
        )
        param_frame.pack(fill=tk.X, padx=5, pady=5)

        # 第一行：交易对 + K线周期
        row1 = ttk.Frame(param_frame)
        row1.pack(fill=tk.X, pady=5)

        ttk.Label(row1, text="交易对:").pack(side=tk.LEFT, padx=5)
        self.symbol_var = tk.StringVar(value="BTCUSDT")
        symbol_combo = ttk.Combobox(
            row1,
            textvariable=self.symbol_var,
            values=[
                # 主流币种
                "BTCUSDT", "ETHUSDT", "BNBUSDT",
                "SOLUSDT", "ADAUSDT", "XRPUSDT",
                "DOGEUSDT", "DOTUSDT", "AVAXUSDT",
                "LINKUSDT", "MATICUSDT", "UNIUSDT",
                "LTCUSDT", "ATOMUSDT", "FILUSDT",
                "APTUSDT", "OPUSDT", "ARBUSDT",
                # 其他热门
                "NEARUSDT", "AAVEUSDT", "GRTUSDT",
                "INJUSDT", "TIAUSDT", "SEIUSDT",
                "SUIUSDT", "STXUSDT", "IMXUSDT"
            ],
            width=18,
            state="normal"  # 改为可编辑状态，支持手动输入
        )
        symbol_combo.pack(side=tk.LEFT, padx=5)

        ttk.Label(row1, text="K线周期:").pack(side=tk.LEFT, padx=(20, 5))
        self.interval_var = tk.StringVar(value="1m")
        interval_combo = ttk.Combobox(
            row1,
            textvariable=self.interval_var,
            values=["1m", "5m", "15m", "1h", "4h", "1d"],
            width=8,
            state="readonly"
        )
        interval_combo.pack(side=tk.LEFT, padx=5)

        # 第二行：时间范围（支持精确到秒）
        row2 = ttk.Frame(param_frame)
        row2.pack(fill=tk.X, pady=5)

        ttk.Label(row2, text="开始时间:").pack(side=tk.LEFT, padx=5)
        self.start_date_var = tk.StringVar(
            value=datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        )
        start_entry = ttk.Entry(row2, textvariable=self.start_date_var, width=20)
        start_entry.pack(side=tk.LEFT, padx=5)

        ttk.Label(row2, text="结束时间:").pack(side=tk.LEFT, padx=(20, 5))
        self.end_date_var = tk.StringVar(
            value=datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        )
        end_entry = ttk.Entry(row2, textvariable=self.end_date_var, width=20)
        end_entry.pack(side=tk.LEFT, padx=5)

        # 第三行：资金和费用参数
        row3 = ttk.Frame(param_frame)
        row3.pack(fill=tk.X, pady=5)

        ttk.Label(row3, text="初始资金(USDT):").pack(side=tk.LEFT, padx=5)
        self.balance_var = tk.StringVar(value="600")
        balance_entry = ttk.Entry(row3, textvariable=self.balance_var, width=10)
        balance_entry.pack(side=tk.LEFT, padx=5)

        ttk.Label(row3, text="开仓金额(USDT):").pack(side=tk.LEFT, padx=(20, 5))
        self.position_size_var = tk.StringVar(value="800")
        position_entry = ttk.Entry(
            row3, textvariable=self.position_size_var, width=10
        )
        position_entry.pack(side=tk.LEFT, padx=5)

        ttk.Label(row3, text="突破价格:").pack(side=tk.LEFT, padx=(20, 5))
        self.breakthrough_var = tk.StringVar(value="")
        breakthrough_entry = ttk.Entry(
            row3, textvariable=self.breakthrough_var, width=12
        )
        breakthrough_entry.pack(side=tk.LEFT, padx=5)

        # 第四行：风控参数
        row4 = ttk.Frame(param_frame)
        row4.pack(fill=tk.X, pady=5)

        ttk.Label(row4, text="手续费率:").pack(side=tk.LEFT, padx=5)
        self.commission_var = tk.StringVar(value="0.04%")
        commission_entry = ttk.Entry(
            row4, textvariable=self.commission_var, width=8
        )
        commission_entry.pack(side=tk.LEFT, padx=5)

        ttk.Label(row4, text="滑点:").pack(side=tk.LEFT, padx=(20, 5))
        self.slippage_var = tk.StringVar(value="0")
        slippage_entry = ttk.Entry(
            row4, textvariable=self.slippage_var, width=6
        )
        slippage_entry.pack(side=tk.LEFT, padx=5)

        ttk.Label(row4, text="止盈策略:").pack(side=tk.LEFT, padx=(20, 5))
        self.strategy_var = tk.StringVar(value="1")
        strategy_combo = ttk.Combobox(
            row4,
            textvariable=self.strategy_var,
            values=["1-保守型(+10%全平)",
                    "2-激进型(阶梯止盈)",
                    "3-平衡型(两级止盈)",
                    "4-长线型(+50%全平)"],
            width=18,
            state="readonly"
        )
        strategy_combo.pack(side=tk.LEFT, padx=5)

        # 控制按钮
        btn_frame = ttk.Frame(param_frame)
        btn_frame.pack(fill=tk.X, pady=10)

        self.start_btn = ttk.Button(
            btn_frame,
            text="▶ 开始回测",
            command=self._on_start_backtest,
            width=15
        )
        self.start_btn.pack(side=tk.LEFT, padx=5)

        self.stop_btn = ttk.Button(
            btn_frame,
            text="⏹ 停止回测",
            command=self._on_stop_backtest,
            state=tk.DISABLED,
            width=15
        )
        self.stop_btn.pack(side=tk.LEFT, padx=5)

        self.export_btn = ttk.Button(
            btn_frame,
            text="📊 导出报告(CSV)",
            command=self._on_export_csv,
            state=tk.DISABLED,
            width=15
        )
        self.export_btn.pack(side=tk.RIGHT, padx=5)

    def _create_progress_area(self):
        """创建进度显示区域"""
        progress_frame = ttk.LabelFrame(
            self,
            text="回测进度",
            padding="10"
        )
        progress_frame.pack(fill=tk.X, padx=5, pady=5)

        # 进度条
        self.progress_var = tk.DoubleVar(value=0)
        self.progress_bar = ttk.Progressbar(
            progress_frame,
            variable=self.progress_var,
            maximum=100,
            length=400
        )
        self.progress_bar.pack(fill=tk.X, pady=5)

        # 进度文本
        progress_info = ttk.Frame(progress_frame)
        progress_info.pack(fill=tk.X)

        self.progress_label = ttk.Label(
            progress_info,
            text='准备就绪 - 请配置参数并点击"开始回测"',
            foreground="gray"
        )
        self.progress_label.pack(side=tk.LEFT, padx=5)

        self.stats_label = ttk.Label(
            progress_info,
            text="",
            foreground="blue"
        )
        self.stats_label.pack(side=tk.RIGHT, padx=5)

    def _create_result_area(self):
        """创建结果展示区域（使用Notebook分页）"""
        result_notebook = ttk.Notebook(self)
        result_notebook.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        # ===== 页面1：核心指标 =====
        metrics_frame = ttk.Frame(result_notebook)
        result_notebook.add(metrics_frame, text="📊 核心指标")

        self.metrics_text = tk.Text(
            metrics_frame,
            height=15,
            wrap=tk.WORD,
            font=('Microsoft YaHei', 10),
            state=tk.DISABLED
        )
        self.metrics_text.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        # 添加滚动条
        scrollbar_y = ttk.Scrollbar(
            metrics_frame,
            orient=tk.VERTICAL,
            command=self.metrics_text.yview
        )
        scrollbar_y.pack(side=tk.RIGHT, fill=tk.Y)
        self.metrics_text.config(yscrollcommand=scrollbar_y.set)

        # ===== 页面2：交易明细 =====
        trades_frame = ttk.Frame(result_notebook)
        result_notebook.add(trades_frame, text="📋 交易明细")

        # 创建Treeview表格
        columns = ('序号', '方向', '入场价', '出场价',
                   '盈亏金额', '盈亏比例', '原因', '时间',
                   '下次突破价')
        self.trades_tree = ttk.Treeview(
            trades_frame,
            columns=columns,
            show='headings',
            height=15
        )

        # 设置列标题和宽度
        col_widths = [50, 60, 100, 100, 100, 80, 120, 180, 110]
        for col, width in zip(columns, col_widths):
            self.trades_tree.heading(col, text=col)
            self.trades_tree.column(col, width=width, anchor='center')

        # 添加滚动条
        tree_scroll_y = ttk.Scrollbar(
            trades_frame,
            orient=tk.VERTICAL,
            command=self.trades_tree.yview
        )
        tree_scroll_x = ttk.Scrollbar(
            trades_frame,
            orient=tk.HORIZONTAL,
            command=self.trades_tree.xview
        )

        self.trades_tree.config(
            yscrollcommand=tree_scroll_y.set,
            xscrollcommand=tree_scroll_x.set
        )

        self.trades_tree.grid(
            row=0, column=0,
            sticky='nsew', padx=5, pady=5
        )
        tree_scroll_y.grid(row=0, column=1, sticky='ns')
        tree_scroll_x.grid(row=1, column=0, sticky='ew')

        trades_frame.grid_rowconfigure(0, weight=1)
        trades_frame.grid_columnconfigure(0, weight=1)

        # ===== 页面3：可视化图表 =====
        chart_frame = ttk.Frame(result_notebook)
        result_notebook.add(chart_frame, text="📈 图表分析")

        self.chart_canvas_container = ttk.Frame(chart_frame)
        self.chart_canvas_container.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        # 占位提示
        self.chart_placeholder = ttk.Label(
            self.chart_canvas_container,
            text="完成回测后将在此处显示图表\n"
                 "(权益曲线 | 价格走势 | 回撤曲线 | 月度收益)",
            justify='center',
            foreground='gray'
        )
        self.chart_placeholder.pack(expand=True)

    def _validate_params(self) -> bool:
        """
        验证用户输入的参数合法性

        返回值：
            bool: 参数是否合法
        """
        try:
            # 验证日期格式（支持两种格式：YYYY-MM-DD 或 YYYY-MM-DD HH:MM:SS）
            start_str = self.start_date_var.get().strip()
            end_str = self.end_date_var.get().strip()

            # 尝试解析开始时间
            try:
                start_date = datetime.strptime(start_str, "%Y-%m-%d %H:%M:%S")
            except ValueError:
                try:
                    start_date = datetime.strptime(start_str, "%Y-%m-%d")
                    # 如果只输入了日期，默认从00:00:00开始
                    self.start_date_var.set(start_date.strftime("%Y-%m-%d 00:00:00"))
                except ValueError:
                    raise ValueError(f"开始时间格式错误，应为 'YYYY-MM-DD' 或 'YYYY-MM-DD HH:MM:SS'")

            # 尝试解析结束时间
            try:
                end_date = datetime.strptime(end_str, "%Y-%m-%d %H:%M:%S")
            except ValueError:
                try:
                    end_date = datetime.strptime(end_str, "%Y-%m-%d")
                    # 如果只输入了日期，默认到23:59:59结束
                    self.end_date_var.set(end_date.strftime("%Y-%m-%d 23:59:59"))
                except ValueError:
                    raise ValueError(f"结束时间格式错误，应为 'YYYY-MM-DD' 或 'YYYY-MM-DD HH:MM:SS'")

            if end_date <= start_date:
                messagebox.showerror(
                    "参数错误",
                    "结束日期必须晚于开始日期！"
                )
                return False

            if (end_date - start_date).days > 730:
                messagebox.showwarning(
                    "警告",
                    "回测时间范围超过2年，可能需要较长时间下载数据。\n"
                    "建议缩短时间范围以加快速度。"
                )

            # 验证数值参数
            balance = float(self.balance_var.get())
            if balance <= 0:
                messagebox.showerror("参数错误", "初始资金必须大于0！")
                return False

            position_size = float(self.position_size_var.get())
            if position_size <= 0:
                messagebox.showerror(
                    "参数错误",
                    "开仓金额必须大于0！"
                )
                return False

            # 💡 允许开仓金额大于初始资金（支持杠杆/透支交易）

            # 验证突破价格（必填！）
            breakthrough_str = self.breakthrough_var.get().strip()
            if not breakthrough_str:
                messagebox.showerror(
                    "参数错误",
                    "❌ 突破价格是必填项！\n\n"
                    "请输入有效的突破价格（如：2.50）。\n"
                    "建议设置为当前价格的99%左右，\n"
                    "例如当前价格$2.55，则填2.52左右。"
                )
                return False

            breakthrough = float(breakthrough_str)
            if breakthrough <= 0:
                messagebox.showerror("参数错误", "突破价格必须大于0！")
                return False

            # 验证手续费率
            commission_str = self.commission_var.get().replace('%', '')
            commission = float(commission_str) / 100
            if commission < 0 or commission > 1:
                messagebox.showerror("参数错误", "手续费率必须在0%-100%之间！")
                return False

            return True

        except ValueError as e:
            messagebox.showerror(
                "格式错误",
                f"请检查数值格式是否正确:\n{str(e)}"
            )
            return False

    def _build_backtest_config(self) -> Dict[str, Any]:
        """
        构建回测配置字典

        返回值：
            Dict: 完整的回测配置
        """
        # 解析止盈策略ID
        strategy_val = self.strategy_var.get().split('-')[0]

        # 解析手续费率（去除百分号）
        commission_str = self.commission_var.get().replace('%', '')
        commission_rate = float(commission_str) / 100

        config = {
            'symbol': self.symbol_var.get(),
            'start_date': self.start_date_var.get(),
            'end_date': self.end_date_var.get(),
            'interval': self.interval_var.get(),
            'initial_balance': float(self.balance_var.get()),
            'position_size': float(self.position_size_var.get()),
            'breakthrough_price':
                float(self.breakthrough_var.get())
                if self.breakthrough_var.get().strip() else 0.0,
            'commission_rate': commission_rate,
            'slippage': float(self.slippage_var.get()) / 100,
            'take_profit_strategy': int(strategy_val),
            'max_consecutive_stop_loss': 6
        }

        return config

    def _on_start_backtest(self):
        """
        开始回测按钮事件处理

        在后台线程中运行回测，避免阻塞GUI
        """
        # 验证参数
        if not self._validate_params():
            return

        # 更新UI状态
        self.start_btn.config(state=tk.DISABLED)
        self.stop_btn.config(state=tk.NORMAL)
        self.export_btn.config(state=tk.DISABLED)
        self.progress_var.set(0)
        self.progress_label.config(
            text="正在初始化回测引擎...",
            foreground="blue"
        )

        # 清空之前的结果
        self.metrics_text.config(state=tk.NORMAL)
        self.metrics_text.delete('1.0', tk.END)
        self.metrics_text.config(state=tk.DISABLED)

        for item in self.trades_tree.get_children():
            self.trades_tree.delete(item)

        # 构建配置并启动后台线程
        backtest_config = self._build_backtest_config()

        self.logger.info(
            f"用户点击开始回测 | 配置: {backtest_config}",
            module="gui_backtest"
        )

        def run_backtest_thread():
            """在后台线程中执行回测"""
            self.logger.info(
                "回测线程启动",
                module="gui_backtest"
            )
            try:
                # 初始化引擎和分析器
                self.engine = BacktestEngine()
                self.analyzer = BacktestAnalyzer()

                # 设置进度回调
                self.engine.set_progress_callback(
                    self._on_progress_update
                )

                # 执行回测
                self.current_result = self.engine.run_backtest(
                    backtest_config
                )

                # 更新结果显示（在主线程中）
                self.after(0, self._display_results)

            except Exception as e:
                error_msg = f"回测执行失败: {str(e)}"
                self.logger.error(error_msg, module="gui_backtest")
                self.after(0, lambda: self._show_error(error_msg))

            finally:
                self.after(0, self._on_backtest_finished)

        # 启动后台线程
        thread = threading.Thread(target=run_backtest_thread, daemon=True)
        thread.start()

    def _on_stop_backtest(self):
        """停止回测按钮事件处理"""
        self.logger.info(
            "用户点击停止回测",
            module="gui_backtest"
        )
        if self.engine and self.engine.is_running():
            self.engine.stop()
            self.progress_label.config(
                text="正在停止回测...",
                foreground="orange"
            )

    def _on_progress_update(self, current: int, total: int,
                             stats: Dict[str, Any]):
        """
        进度回调函数

        由回测引擎定期调用，更新进度显示

        参数：
            current: 当前处理的K线索引
            total: 总K线数量
            stats: 统计信息字典
        """
        # 计算百分比
        percentage = (current / total * 100) if total > 0 else 0
        self.progress_var.set(percentage)

        # 更新文本
        progress_text = (
            f"正在回测... {current}/{total} "
            f"({percentage:.1f}%) | 当前时间: {stats.get('current_time', '')}"
        )
        self.progress_label.config(text=progress_text)

        # 更新统计信息
        stats_text = (
            f"余额: ${stats.get('balance', 0):,.2f} | "
            f"交易次数: {stats.get('trades_count', 0)} | "
            f"状态: {stats.get('status', '')}"
        )
        self.stats_label.config(text=stats_text)

    def _display_results(self):
        """展示回测结果"""
        if not self.current_result:
            return

        result = self.current_result

        # 1. 显示核心指标
        metrics = self.analyzer.get_summary_metrics(result)

        self.metrics_text.config(state=tk.NORMAL)
        self.metrics_text.delete('1.0', tk.END)

        output = []
        output.append("=" * 50)
        output.append(f"回测结果报告 - {result.symbol}")
        output.append(f"{result.start_time} ~ {result.end_time}")
        output.append("=" * 50)
        output.append("")

        for section_name, items in metrics.items():
            output.append(f"【{section_name}】")
            for key, value in items.items():
                output.append(f"  {key}: {value}")
            output.append("")

        output.append("=" * 50)

        self.metrics_text.insert('1.0', '\n'.join(output))
        self.metrics_text.config(state=tk.DISABLED)

        # 2. 显示交易明细
        trade_report = self.analyzer.generate_trade_report(result)

        for record in trade_report:
            # 根据盈亏设置颜色标签
            pnl_str = record['盈亏金额']
            tags = ()

            if pnl_str != '-':
                pnl_val = float(pnl_str.replace('$', '').replace(',', ''))
                if pnl_val > 0:
                    tags = ('profit',)
                elif pnl_val < 0:
                    tags = ('loss',)

            values = (
                record['序号'],
                record['方向'],
                record['入场价'],
                record['出场价'],
                record['盈亏金额'],
                record['盈亏比例'],
                record['原因'],
                record['时间'],
                record['下次突破价']
            )

            self.trades_tree.insert('', tk.END, values=values, tags=tags)

        # 配置标签颜色
        self.trades_tree.tag_configure('profit', foreground='green')
        self.trades_tree.tag_configure('loss', foreground='red')

        # 3. 显示图表
        self._display_charts(result)

        # 启用导出按钮
        self.export_btn.config(state=tk.NORMAL)

    def _display_charts(self, result: BacktestResult):
        """
        在界面中嵌入matplotlib图表

        参数：
            result: 回测结果对象
        """
        try:
            # 清除占位符
            if self.chart_placeholder:
                self.chart_placeholder.destroy()
                self.chart_placeholder = None

            # 清除旧画布
            for widget in self.chart_canvas_container.winfo_children():
                widget.destroy()

            # 创建新的图表画布
            canvas = self.analyzer.embed_in_tkinter(
                self.chart_canvas_container,
                result
            )

            self.logger.success(
                "图表渲染完成",
                module="gui_backtest"
            )

        except Exception as e:
            error_msg = f"图表渲染失败: {str(e)}"
            self.logger.error(error_msg, module="gui_backtest")

            ttk.Label(
                self.chart_canvas_container,
                text=f"图表加载失败\n{error_msg}",
                foreground='red'
            ).pack(expand=True)

    def _on_export_csv(self):
        """导出CSV报告按钮事件处理"""
        self.logger.info(
            "用户点击导出CSV报告",
            module="gui_backtest"
        )
        if not self.current_result:
            messagebox.showwarning("警告", "没有可导出的回测结果！")
            return

        # 打开文件保存对话框
        filepath = filedialog.asksaveasfilename(
            title="导出回测报告",
            defaultextension=".csv",
            filetypes=[("CSV文件", "*.csv"), ("所有文件", "*.*")],
            initialfile=f"backtest_{self.current_result.symbol}_"
                       f"{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        )

        if not filepath:
            return  # 用户取消

        success = self.analyzer.export_csv(self.current_result, filepath)

        if success:
            messagebox.showinfo(
                "导出成功",
                f"回测报告已成功导出到:\n{filepath}\n\n"
                f"共 {len(self.current_result.trades)} 条交易记录"
            )
        else:
            messagebox.showerror(
                "导出失败",
                "导出过程中发生错误，请查看日志获取详细信息。"
            )

    def _on_backtest_finished(self):
        """回测完成后的清理工作"""
        self.start_btn.config(state=tk.NORMAL)
        self.stop_btn.config(state=tk.DISABLED)

        if self.current_result:
            self.progress_label.config(
                text=f"✅ 回测完成! 总收益: "
                     f"${self.current_result.total_pnl:+,.2f} "
                     f"({self.current_result.total_return_pct:+.2f}%)",
                foreground="green"
            )
        else:
            self.progress_label.config(
                text="⚠️ 回测未完成或被中断",
                foreground="orange"
            )

    def _show_error(self, error_msg: str):
        """显示错误信息"""
        self.progress_label.config(
            text=f"❌ 错误: {error_msg}",
            foreground="red"
        )
        messagebox.showerror("回测错误", error_msg)
