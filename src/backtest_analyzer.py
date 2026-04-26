# 回测结果分析器 - 负责计算指标、生成报告和可视化
# 功能：
#   1. 整理和展示回测结果的核心统计指标
#   2. 生成详细的交易明细报告
#   3. 支持导出为CSV文件
#   4. 使用matplotlib绑制图表（权益曲线、价格走势等）
# 使用方式：
#   analyzer = BacktestAnalyzer()
#   analyzer.draw_charts(result)
#   analyzer.export_csv(result, "report.csv")

import os
import csv
from datetime import datetime
from typing import List, Dict, Any, Optional

import matplotlib
matplotlib.use('TkAgg')  # 使用Tkinter后端，与GUI兼容
import matplotlib.pyplot as plt
from matplotlib.backends.backend_tkagg import \
    FigureCanvasTkAgg
import matplotlib.dates as mdates

from .backtest_engine import BacktestResult, TradeRecord
from .logger import TradingLogger


class BacktestAnalyzer:
    """
    回测结果分析器

    职责：
    - 展示核心绩效指标
    - 生成交易明细表格
    - 导出CSV格式报告
    - 绑制可视化图表
    """

    def __init__(self):
        """初始化分析器"""
        self.logger = TradingLogger()

        # 设置中文字体支持
        plt.rcParams['font.sans-serif'] = ['SimHei', 'Microsoft YaHei',
                                            'Arial Unicode MS']
        plt.rcParams['axes.unicode_minus'] = False

        self.logger.info("回测结果分析器初始化完成",
                         module="backtest_analyzer")

    def get_summary_metrics(self, result: BacktestResult) -> Dict[str, Any]:
        """
        获取核心指标摘要

        参数：
            result (BacktestResult): 回测结果对象

        返回值：
            Dict[str, Any]: 指标字典
        """
        self.logger.info(
            f"开始计算回测指标 | {result.symbol}",
            module="backtest_analyzer"
        )
        return {
            '基本信息': {
                '交易对': result.symbol,
                'K线周期': result.interval,
                '回测时间范围':
                    f"{result.start_time} ~ {result.end_time}",
                '总交易次数': result.total_trades
            },
            '收益指标': {
                '初始资金': f"${result.initial_balance:,.2f}",
                '最终资金': f"${result.final_balance:,.2f}",
                '总盈亏金额': f"${result.total_pnl:+,.2f}",
                '总收益率': f"{result.total_return_pct:+.2f}%"
            },
            '风险指标': {
                '最大回撤': f"{result.max_drawdown:.2f}%",
                '最大回撤金额':
                    f"${result.max_drawdown_amount:,.2f}",
                '夏普比率': f"{result.sharpe_ratio:.2f}"
            },
            '交易统计': {
                '盈利交易次数': result.winning_trades,
                '亏损交易次数': result.losing_trades,
                '胜率': f"{result.win_rate:.2f}%",
                '平均盈利': f"${result.avg_win:+,.2f}",
                '平均亏损': f"${result.avg_loss:+,.2f}",
                '盈亏比': f"{result.profit_factor:.2f}"
            },
            '时间统计': {
                '平均持仓时长': f"{result.avg_holding_hours:.1f} 小时",
                '最大连续盈利': f"{result.max_consecutive_wins} 次",
                '最大连续亏损':
                    f"{result.max_consecutive_losses} 次"
            }
        }

    def generate_trade_report(self,
                               result: BacktestResult) -> List[Dict[str, Any]]:
        """
        生成详细交易报告

        参数：
            result (BacktestResult): 回测结果对象

        返回值：
            List[Dict]: 交易记录列表（字典格式，便于显示/导出）
        """
        report = []

        for i, trade in enumerate(result.trades, 1):
            # 翻译原因
            reason_map = {
                'open': '开仓',
                'stop_loss': '止损平仓',
                'take_profit_tier_1': '一级止盈(+10%)',
                'take_profit_tier_2': '二级止盈(+30%)',
                'take_profit_tier_3': '三级止盈(+50%)'
            }
            reason_text = reason_map.get(trade.reason, trade.reason)

            record = {
                '序号': i,
                '交易对': trade.symbol,
                '方向': '买入' if trade.side == 'BUY' else '卖出',
                '入场价': f"${trade.entry_price:.6f}",
                '出场价': f"${trade.exit_price:.6f}" if trade.exit_price > 0 else '-',
                '数量': f"{trade.quantity:.6f}",
                '盈亏金额': f"${trade.pnl:+,.2f}" if trade.pnl != 0 else '-',
                '盈亏比例': f"{trade.pnl_percentage:+.2f}%" if trade.pnl_percentage != 0 else '-',
                '原因': reason_text,
                '时间': trade.timestamp,
                '持仓时长': f"{trade.holding_period_hours:.1f}h" if trade.holding_period_hours > 0 else '-',
                '下次突破价': f"${trade.next_breakthrough_price:.6f}" if (trade.side == "SELL" and trade.next_breakthrough_price > 0) else '-'
            }
            report.append(record)

        return report

    def export_csv(self, result: BacktestResult,
                   filepath: str) -> bool:
        """
        导出回测结果为CSV文件

        参数：
            result (BacktestResult): 回测结果对象
            filepath (str): 输出文件路径

        返回值：
            bool: 是否导出成功
        """
        self.logger.info(
            f"开始导出CSV报告 | 文件: {filepath} | "
            f"交易记录数: {len(result.trades)}",
            module="backtest_analyzer"
        )

        try:
            # 确保目录存在
            os.makedirs(os.path.dirname(filepath), exist_ok=True)

            with open(filepath, 'w', newline='',
                      encoding='utf-8-sig') as csvfile:
                writer = csv.writer(csvfile)

                # 写入标题行
                writer.writerow([
                    '序号', '交易对', '方向', '入场价', '出场价',
                    '数量', '盈亏金额', '盈亏比例', '原因',
                    '时间', '持仓时长(小时)', '下次突破价'
                ])

                # 写入数据行
                for i, trade in enumerate(result.trades, 1):
                    writer.writerow([
                        i,
                        trade.symbol,
                        '买入' if trade.side == 'BUY' else '卖出',
                        f"{trade.entry_price:.6f}",
                        f"{trade.exit_price:.6f}" if trade.exit_price > 0 else '',
                        f"{trade.quantity:.6f}",
                        f"{trade.pnl:+.2f}" if trade.pnl != 0 else '',
                        f"{trade.pnl_percentage:+.2f}" if trade.pnl_percentage != 0 else '',
                        trade.reason,
                        trade.timestamp,
                        f"{trade.holding_period_hours:.2f}" if trade.holding_period_hours > 0 else '',
                        f"{trade.next_breakthrough_price:.6f}" if (trade.side == "SELL" and trade.next_breakthrough_price > 0) else ''
                    ])

            self.logger.success(
                f"成功导出CSV报告: {filepath} "
                f"(共{len(result.trades)}条记录)",
                module="backtest_analyzer"
            )
            return True

        except Exception as e:
            error_msg = f"导出CSV失败: {str(e)}"
            self.logger.error(error_msg, module="backtest_analyzer")
            return False

    def draw_equity_curve(self, result: BacktestResult,
                          ax: plt.Axes = None) -> plt.Figure:
        """
        绘制权益曲线图

        参数：
            result (BacktestResult): 回测结果对象
            ax (plt.Axes, optional): 已有的坐标轴，如果为None则创建新的

        返回值：
            plt.Figure: matplotlib图形对象
        """
        self.logger.debug(
            f"开始绑制权益曲线 | 数据点: {len(result.equity_curve)}",
            module="backtest_analyzer"
        )

        if not result.equity_curve:
            self.logger.warning("无权益曲线数据", module="backtest_analyzer")
            return None

        if ax is None:
            fig, ax = plt.subplots(figsize=(12, 6))
        else:
            fig = ax.figure

        # 提取数据
        times = [datetime.strptime(e['time'], "%Y-%m-%d %H:%M:%S")
                 for e in result.equity_curve]
        balances = [e['balance'] for e in result.equity_curve]

        # 绑制主曲线
        ax.plot(times, balances, 'b-', linewidth=1.5,
                label='账户权益')

        # 标注初始资金线
        ax.axhline(y=result.initial_balance,
                   color='gray', linestyle='--',
                   alpha=0.7, label=f'初始资金 ${result.initial_balance:,.0f}')

        # 标注最大回撤区域
        if result.max_drawdown > 0:
            peak_balance = result.initial_balance * \
                           (1 + result.total_return_pct / 100)
            drawdown_bottom = peak_balance * (1 - result.max_drawdown / 100)
            ax.fill_between(
                times,
                drawdown_bottom,
                peak_balance,
                alpha=0.3, color='red',
                label=f'最大回撤 {result.max_drawdown:.1f}%'
            )

        # 设置标题和标签
        ax.set_title(f'{result.symbol} 权益曲线\n'
                     f'收益: {result.total_return_pct:+.2f}% | '
                     f'最大回撤: {result.max_drawdown:.2f}%',
                     fontsize=14, fontweight='bold')
        ax.set_xlabel('时间', fontsize=12)
        ax.set_ylabel('账户余额 (USDT)', fontsize=12)

        # 格式化x轴日期
        ax.xaxis.set_major_formatter(mdates.DateFormatter('%Y-%m-%d'))
        ax.xaxis.set_major_locator(mdates.AutoDateLocator())
        plt.xticks(rotation=45)

        # 添加网格和图例
        ax.grid(True, alpha=0.3)
        ax.legend(loc='upper left')

        # 调整布局
        fig.tight_layout()

        return fig

    def draw_price_chart(self, result: BacktestResult,
                         ax: plt.Axes = None) -> plt.Figure:
        """
        绘制价格走势图（标注买卖点）

        参数：
            result (BacktestResult): 回测结果对象
            ax (plt.Axes, optional): 已有的坐标轴

        返回值：
            plt.Figure: matplotlib图形对象
        """
        if not result.equity_curve:
            return None

        if ax is None:
            fig, ax = plt.subplots(figsize=(12, 6))
        else:
            fig = ax.figure

        # 提取价格数据
        times = [datetime.strptime(e['time'], "%Y-%m-%d %H:%M:%S")
                 for e in result.equity_curve]
        prices = [e['price'] for e in result.equity_curve]

        # 绑制价格曲线
        ax.plot(times, prices, 'b-', linewidth=1, label='价格')

        # 标注买卖点
        buy_times = []
        buy_prices = []
        sell_times = []
        sell_prices = []

        for trade in result.trades:
            t = datetime.strptime(trade.timestamp,
                                  "%Y-%m-%d %H:%M:%S")

            if trade.side == "BUY":
                buy_times.append(t)
                buy_prices.append(trade.entry_price)
            elif trade.side == "SELL":
                sell_times.append(t)
                sell_prices.append(trade.exit_price)

        # 买入点（绿色上箭头）
        if buy_times:
            ax.scatter(buy_times, buy_prices,
                       color='green', marker='^',
                       s=100, label='买入', zorder=5)

        # 卖出点（红色下箭头）
        if sell_times:
            ax.scatter(sell_times, sell_prices,
                       color='red', marker='v',
                       s=100, label='卖出', zorder=5)

        # 设置标题和标签
        ax.set_title(f'{result.symbol} 价格走势与交易点',
                     fontsize=14, fontweight='bold')
        ax.set_xlabel('时间', fontsize=12)
        ax.set_ylabel('价格 (USDT)', fontsize=12)

        # 格式化x轴
        ax.xaxis.set_major_formatter(mdates.DateFormatter('%Y-%m-%d'))
        ax.xaxis.set_major_locator(mdates.AutoDateLocator())
        plt.xticks(rotation=45)

        ax.grid(True, alpha=0.3)
        ax.legend(loc='upper left')

        fig.tight_layout()

        return fig

    def draw_drawdown_chart(self, result: BacktestResult,
                             ax: plt.Axes = None) -> plt.Figure:
        """
        绘制回撤曲线图

        参数：
            result (BacktestResult): 回测结果对象
            ax (plt.Axes, optional): 已有的坐标轴

        返回值：
            plt.Figure: matplotlib图形对象
        """
        if not result.equity_curve or len(result.equity_curve) < 2:
            return None

        if ax is None:
            fig, ax = plt.subplots(figsize=(12, 4))
        else:
            fig = ax.figure

        # 计算每个时间点的回撤
        times = []
        drawdowns = []

        peak = result.equity_curve[0]['balance']

        for eq in result.equity_curve:
            t = datetime.strptime(eq['time'], "%Y-%m-%d %H:%M:%S")
            balance = eq['balance']

            if balance > peak:
                peak = balance

            dd = (peak - balance) / peak * 100 if peak > 0 else 0

            times.append(t)
            drawdowns.append(dd)

        # 绑制回撤曲线（填充区域）
        ax.fill_between(times, drawdowns, 0,
                        color='red', alpha=0.5,
                        label='回撤')
        ax.plot(times, drawdowns, 'r-', linewidth=1)

        # 标注最大回撤
        max_dd_idx = drawdowns.index(max(drawdowns))
        ax.annotate(
            f'最大回撤: {max(drawdowns):.2f}%',
            xy=(times[max_dd_idx], drawdowns[max_dd_idx]),
            xytext=(10, 20),
            textcoords='offset points',
            arrowprops=dict(arrowstyle='->', color='red'),
            fontsize=10, color='red'
        )

        ax.set_title(f'回撤曲线 (最大: {result.max_drawdown:.2f}%)',
                     fontsize=12, fontweight='bold')
        ax.set_xlabel('时间', fontsize=11)
        ax.set_ylabel('回撤 (%)', fontsize=11)

        ax.xaxis.set_major_formatter(mdates.DateFormatter('%Y-%m-%d'))
        ax.xaxis.set_major_locator(mdates.AutoDateLocator())
        plt.xticks(rotation=45)

        ax.grid(True, alpha=0.3)
        ax.legend()

        fig.tight_layout()

        return fig

    def draw_monthly_returns(self, result: BacktestResult,
                              ax: plt.Axes = None) -> plt.Figure:
        """
        绘制月度收益柱状图

        参数：
            result (BacktestResult): 回测结果对象
            ax (plt.Axes, optional): 已有的坐标轴

        返回值：
            plt.Figure: matplotlib图形对象
        """
        if not result.equity_curve:
            return None

        if ax is None:
            fig, ax = plt.subplots(figsize=(10, 5))
        else:
            fig = ax.figure

        # 按月聚合收益
        monthly_pnl = {}

        prev_balance = result.initial_balance
        prev_month = None

        for eq in result.equity_curve:
            t = datetime.strptime(eq['time'], "%Y-%m-%d %H:%M:%S")
            month_key = t.strftime("%Y-%m")

            if month_key != prev_month:
                if prev_month is not None:
                    # 计算上月收益
                    monthly_pnl[prev_month] = \
                        (eq['balance'] - prev_balance) / prev_balance * 100

                prev_month = month_key
                prev_balance = eq['balance']

        # 最后一个月
        if prev_month and result.equity_curve[-1]['balance'] != prev_balance:
            final_bal = result.equity_curve[-1]['balance']
            monthly_pnl[prev_month] = \
                (final_bal - prev_balance) / prev_balance * 100

        if not monthly_pnl:
            ax.text(0.5, 0.5, '数据不足',
                     ha='center', va='center',
                     transform=ax.transAxes, fontsize=14)
            return fig

        # 准备绑图数据
        months = list(monthly_pnl.keys())
        returns = list(monthly_pnl.values())

        # 根据正负设置颜色
        colors = ['green' if r >= 0 else 'red' for r in returns]

        bars = ax.bar(range(len(months)), returns, color=colors, alpha=0.7)

        # 在柱子上标注数值
        for bar, ret in zip(bars, returns):
            height = bar.get_height()
            ax.annotate(f'{ret:+.1f}%',
                       xy=(bar.get_x() + bar.get_width() / 2, height),
                       xytext=(0, 3 if height >= 0 else -12),
                       textcoords="offset points",
                       ha='center', va='bottom' if height >= 0 else 'top',
                       fontsize=9)

        ax.set_title('月度收益率分布', fontsize=12, fontweight='bold')
        ax.set_xlabel('月份', fontsize=11)
        ax.set_ylabel('收益率 (%)', fontsize=11)
        ax.set_xticks(range(len(months)))
        ax.set_xticklabels(months, rotation=45, ha='right')
        ax.axhline(y=0, color='black', linewidth=0.8)
        ax.grid(True, alpha=0.3, axis='y')

        fig.tight_layout()

        return fig

    def create_dashboard_figure(self,
                                 result: BacktestResult) -> plt.Figure:
        """
        创建综合仪表盘（包含多个子图）

        参数：
            result (BacktestResult): 回测结果对象

        返回值：
            plt.Figure: 包含多个子图的Figure对象
        """
        # 创建2x2的子图布局
        fig, axes = plt.subplots(2, 2, figsize=(16, 10))
        fig.suptitle(
            f'回测报告 - {result.symbol} '
            f'({result.start_time} ~ {result.end_time})\n'
            f'总收益: {result.total_return_pct:+.2f}% | '
            f'胜率: {result.win_rate:.1f}% | '
            f'夏普比率: {result.sharpe_ratio:.2f}',
            fontsize=14, fontweight='bold', y=0.98
        )

        # 子图1：权益曲线
        self.draw_equity_curve(result, axes[0, 0])

        # 子图2：价格走势
        self.draw_price_chart(result, axes[0, 1])

        # 子图3：回撤曲线
        self.draw_drawdown_chart(result, axes[1, 0])

        # 子图4：月度收益
        self.draw_monthly_returns(result, axes[1, 1])

        plt.tight_layout(rect=[0, 0, 1, 0.96])

        return fig

    def embed_in_tkinter(self, parent, result: BacktestResult):
        """
        将图表嵌入到Tkinter界面中

        参数：
            parent: Tkinter父容器
            result (BacktestResult): 回测结果对象

        返回值：
            FigureCanvasTkAgg: matplotlib画布对象
        """
        fig = self.create_dashboard_figure(result)

        canvas = FigureCanvasTkAgg(fig, master=parent)
        canvas.draw()
        canvas.get_tk_widget().pack(fill='both', expand=True)

        return canvas


def get_backtest_analyzer() -> BacktestAnalyzer:
    """获取全局唯一的BacktestAnalyzer实例"""
    return BacktestAnalyzer()
