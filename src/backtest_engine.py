# 回测引擎 - 基于历史K线数据模拟完整交易流程
# 功能：
#   1. 初始化回测环境（虚拟账户、参数配置）
#   2. 按时间顺序遍历K线执行模拟交易
#   3. 模拟开仓/平仓操作（复用RiskManager风控逻辑）
#   4. 支持止损后重新开仓机制
#   5. 记录完整的交易历史和账户状态变化
# 使用方式：
#   engine = BacktestEngine()
#   result = engine.run_backtest(config)

import threading
from datetime import datetime
from typing import Dict, List, Any, Optional, Callable
from dataclasses import dataclass, field

from .history_data_manager import HistoryDataManager, KlineData
from .risk_manager import RiskManager
from .config_manager import ConfigManager
from .logger import TradingLogger


@dataclass
class PositionState:
    """
    持仓状态类

    记录单个币种的持仓信息
    """
    symbol: str                           # 交易对名称
    status: str = "monitoring"            # 状态: monitoring/active/waiting/completed/blocked
    entry_price: float = 0.0              # 入场价格
    quantity: float = 0.0                 # 持仓数量
    position_size: float = 0.0            # 开仓金额(USDT)
    breakthrough_price: float = 0.0       # 突破基准价
    stop_loss_price: float = 0.0          # 止损线
    last_breakthrough_price: float = 0.0  # 历史最高价（用于重开仓判断）
    consecutive_stop_loss: int = 0        # 连续止损次数
    take_profit_strategy: int = 1         # 止盈策略(1-4)
    current_tier: int = 0                # 当前止盈级别（多级策略用）
    open_time: Optional[int] = None       # 开仓时间戳


@dataclass
class TradeRecord:
    """
    交易记录类

    统一记录格式，支持实盘和回测对比
    """
    symbol: str                           # 交易对
    side: str                             # 方向: BUY/SELL
    entry_price: float                    # 入场价
    exit_price: float                     # 出场价
    quantity: float                       # 数量
    pnl: float                            # 盈亏金额(USDT)
    pnl_percentage: float                 # 盈亏百分比
    reason: str                           # 原因: open/stop_loss/take_profit_tier_x/reopen
    timestamp: str                        # 时间戳
    holding_period_hours: float = 0.0     # 持仓时长(小时)
    mode: str = "backtest"                # 来源标记: backtest/live
    next_breakthrough_price: float = 0.0  # 下次突破开仓价格(止损/止盈后显示)


@dataclass
class BacktestResult:
    """
    回测结果数据结构

    包含完整的回测统计信息和交易记录
    """
    # 基本信息
    symbol: str                           # 交易对
    interval: str                         # K线周期
    start_time: str                       # 回测开始时间
    end_time: str                         # 回测结束时间

    # 账户信息
    initial_balance: float = 10000.0      # 初始资金
    final_balance: float = 0.0            # 最终资金
    total_pnl: float = 0.0                # 总盈亏
    total_return_pct: float = 0.0         # 总收益率(%)

    # 交易统计
    total_trades: int = 0                 # 总交易次数
    winning_trades: int = 0               # 盈利交易数
    losing_trades: int = 0                # 亏损交易数
    win_rate: float = 0.0                 # 胜率(%)
    avg_win: float = 0.0                  # 平均盈利
    avg_loss: float = 0.0                 # 平均亏损
    profit_factor: float = 0.0            # 盈亏比

    # 风险指标
    max_drawdown: float = 0.0             # 最大回撤(%)
    max_drawdown_amount: float = 0.0      # 最大回撤金额
    sharpe_ratio: float = 0.0             # 夏普比率

    # 时间统计
    avg_holding_hours: float = 0.0        # 平均持仓时间(小时)
    max_consecutive_wins: int = 0         # 最大连续盈利次数
    max_consecutive_losses: int = 0       # 最大连续亏损次数

    # 详细数据
    trades: List[TradeRecord] = \
        field(default_factory=list)       # 交易记录列表
    equity_curve: List[Dict] = \
        field(default_factory=list)       # 权益曲线 [{time, balance}]


class BacktestEngine:
    """
    回测引擎核心类

    职责：
    - 加载历史K线数据
    - 执行回测循环模拟交易
    - 复用RiskManager的风控逻辑
    - 生成完整的交易记录和统计数据
    - 支持进度回调通知GUI
    """

    def __init__(self):
        """初始化回测引擎"""
        self.config = ConfigManager()
        self.logger = TradingLogger()
        self.data_manager = HistoryDataManager()
        self.risk_mgr = RiskManager()

        # 回测控制标志
        self._running = False
        self._stop_flag = threading.Event()

        # 进度回调函数
        self.progress_callback: Optional[Callable[[int, int, Dict], None]] = None

        self.logger.info("回测引擎初始化完成", module="backtest_engine")

    def set_progress_callback(self,
                              callback: Callable[[int, int, Dict], None]):
        """
        设置进度回调函数

        参数：
            callback: 回调函数签名为 callback(current, total, stats)
                      - current: 当前处理的K线索引
                      - total: 总K线数量
                      - stats: 当前统计字典 {balance, trades_count, ...}
        """
        self.progress_callback = callback

    def run_backtest(self, backtest_config: Dict[str, Any]) -> BacktestResult:
        """
        执行回测主流程

        参数：
            backtest_config (Dict): 回测配置字典，包含：
                - symbol (str): 交易对名称
                - start_date (str): 开始日期 YYYY-MM-DD
                - end_date (str): 结束日期 YYYY-MM-DD
                - interval (str): K线周期 (1m/5m/15m/1h/4h/1d)
                - initial_balance (float): 初始虚拟资金
                - position_size (float): 单次开仓金额
                - breakthrough_price (float): 突破价格
                - commission_rate (float): 手续费率
                - slippage (float): 滑点
                - stop_loss_pct (float): 止损比例
                - take_profit_strategy (int): 止盈策略(1-4)
                - max_consecutive_stop_loss (int): 最大连续止损次数

        返回值：
            BacktestResult: 完整的回测结果对象
        """
        self.logger.info("=" * 60, module="backtest_engine")
        self.logger.info("  回测引擎启动", module="backtest_engine")
        self.logger.info("=" * 60, module="backtest_engine")

        # 解析配置
        symbol = backtest_config['symbol']
        start_date = backtest_config['start_date']
        end_date = backtest_config['end_date']
        interval = backtest_config.get('interval', '1h')
        initial_balance = backtest_config.get('initial_balance', 10000.0)
        position_size = backtest_config.get('position_size', 300.0)
        breakthrough_price = backtest_config.get('breakthrough_price', 0.0)
        commission_rate = backtest_config.get('commission_rate', 0.0004)
        slippage = backtest_config.get('slippage', 0.0)
        take_profit_strategy = backtest_config.get(
            'take_profit_strategy', 1
        )
        max_stop_loss = backtest_config.get(
            'max_consecutive_stop_loss', 6
        )

        # 详细记录回测配置参数
        strategy_names = {
            1: "保守型(+10%全平)",
            2: "激进型(10/30/50%阶梯)",
            3: "平衡型(10/50%两级)",
            4: "长线型(+50%全平)"
        }

        self.logger.info(f"【回测配置】", module="backtest_engine")
        self.logger.info(f"  交易对: {symbol}", module="backtest_engine")
        self.logger.info(f"  时间范围: {start_date} ~ {end_date}", module="backtest_engine")
        self.logger.info(f"  K线周期: {interval}", module="backtest_engine")
        self.logger.info(f"  初始资金: ${initial_balance:,.2f} USDT", module="backtest_engine")
        self.logger.info(f"  单次开仓: ${position_size:,.2f} USDT", module="backtest_engine")
        self.logger.info(f"  突破价格: ${breakthrough_price:,.6f}" if breakthrough_price > 0 else f"  突破价格: 未设置", module="backtest_engine")
        self.logger.info(f"  手续费率: {commission_rate*100:.3f}% ({commission_rate})", module="backtest_engine")
        self.logger.info(f"  滑点: {slippage*100:.2f}%", module="backtest_engine")
        self.logger.info(
            f"  ⭐ 止盈策略: {strategy_names.get(take_profit_strategy, '未知(#{take_profit_strategy})')} "
            f"(ID={take_profit_strategy})",
            module="backtest_engine"
        )
        
        # ⚠️ 重要：显示止损和止盈的具体阈值
        if breakthrough_price > 0:
            stop_loss_price = breakthrough_price * (1 - 0.01)  # 默认1%止损
            self.logger.warning(
                f"\n{'='*60}",
                module="backtest_engine"
            )
            self.logger.warning(
                f"📊 关键价格阈值确认",
                module="backtest_engine"
            )
            self.logger.warning(
                f"{'='*60}",
                module="backtest_engine"
            )
            self.logger.warning(
                f"  ⭐ 突破价(开仓触发): ≥ ${breakthrough_price:.6f}",
                module="backtest_engine"
            )
            self.logger.warning(
                f"  🛡️ 止损线(固定不变): ≤ ${stop_loss_price:.6f} (跌1%)",
                module="backtest_engine"
            )
            
            if take_profit_strategy == 1:
                tp1 = breakthrough_price * 1.10
                self.logger.warning(
                    f"  🎯 止盈线(策略1):   ≥ ${tp1:.6f} (涨+10%全平)",
                    module="backtest_engine"
                )
            elif take_profit_strategy == 2:
                tp1 = breakthrough_price * 1.10
                tp2 = breakthrough_price * 1.30
                tp3 = breakthrough_price * 1.50
                self.logger.warning(
                    f"  🎯 一级止盈(策略2): ≥ ${tp1:.6f} (涨+10%平一半)",
                    module="backtest_engine"
                )
                self.logger.warning(
                    f"  🎯 二级止盈(策略2): ≥ ${tp2:.6f} (涨+30%平25%)",
                    module="backtest_engine"
                )
                self.logger.warning(
                    f"  🎯 三级止盈(策略2): ≥ ${tp3:.6f} (涨+50%全平)",
                    module="backtest_engine"
                )
            elif take_profit_strategy == 3:
                tp1 = breakthrough_price * 1.10
                tp2 = breakthrough_price * 1.50
                self.logger.warning(
                    f"  🎯 一级止盈(策略3): ≥ ${tp1:.6f} (涨+10%平一半)",
                    module="backtest_engine"
                )
                self.logger.warning(
                    f"  🎯 二级止盈(策略3): ≥ ${tp2:.6f} (涨+50%全平)",
                    module="backtest_engine"
                )
            elif take_profit_strategy == 4:
                tp1 = breakthrough_price * 1.50
                self.logger.warning(
                    f"  🎯 止盈线(策略4):   ≥ ${tp1:.6f} (涨+50%全平)",
                    module="backtest_engine"
                )
                
            self.logger.warning(
                f"{'='*60}\n",
                module="backtest_engine"
            )

        # 初始化回测环境
        self._running = True
        self._stop_flag.clear()

        self.logger.info("正在加载历史K线数据...", module="backtest_engine")

        klines = self.data_manager.fetch_klines(
            symbol, interval, start_date, end_date
        )

        if not klines:
            raise ValueError(f"未获取到 {symbol} 的K线数据")

        self.logger.success(
            f"K线数据加载完成 | 共 {len(klines)} 条 {interval} K线",
            module="backtest_engine"
        )

        # 数据质量检查
        quality_report = self.data_manager.check_data_quality(klines)
        if not quality_report['is_valid']:
            self.logger.warning(
                f"数据质量问题: {quality_report['messages']}",
                module="backtest_engine"
            )
        else:
            self.logger.info("数据质量检查通过", module="backtest_engine")

        # 初始化账户和状态
        current_balance = initial_balance
        position = PositionState(
            symbol=symbol,
            breakthrough_price=breakthrough_price,
            position_size=position_size,
            take_profit_strategy=take_profit_strategy
        )

        self.logger.info(
            f"回测环境初始化完成 | 账户余额: ${current_balance:,.2f}",
            module="backtest_engine"
        )

        # ⚠️ 关键检查：突破价格必须大于0才能触发交易
        if breakthrough_price <= 0:
            self.logger.error(
                f"❌ 致命错误: 突破价格(breakthrough_price) = {breakthrough_price}，"
                f"必须大于0才能触发开仓！",
                module="backtest_engine"
            )
            self.logger.error(
                "请在GUI中填写有效的突破价格（如当前价格的99%）",
                module="backtest_engine"
            )
            # 不再抛出异常，而是返回空结果并警告
            result = self._build_result(
                symbol=symbol,
                interval=interval,
                start_time=start_date,
                end_time=end_date,
                initial_balance=initial_balance,
                final_balance=current_balance,
                trades=[],
                equity_curve=[{
                    'time': start_date,
                    'balance': initial_balance,
                    'price': 0
                }],
                max_drawdown=0.0,
                max_drawdown_amount=0.0
            )
            return result

        # 结果收集器
        trades = []
        equity_curve = []
        peak_balance = initial_balance
        max_drawdown = 0.0
        max_drawdown_amount = 0.0

        # 遍历每根K线执行模拟
        total_klines = len(klines)

        self.logger.info(
            f"开始回测循环 | 共 {total_klines} 根K线 | "
            f"时间范围: {klines[0].timestamp} ~ {klines[-1].timestamp}",
            module="backtest_engine"
        )

        for idx, kline in enumerate(klines):
            # 检查是否停止
            if self._stop_flag.is_set():
                self.logger.info(
                    "回测被用户中断",
                    module="backtest_engine"
                )
                break

            current_time = datetime.fromtimestamp(
                kline.timestamp / 1000
            )
            current_price = kline.close_price  # 使用收盘价作为当前价

            # 记录权益曲线
            equity_curve.append({
                'time': current_time.strftime("%Y-%m-%d %H:%M:%S"),
                'balance': round(current_balance, 2),
                'price': current_price
            })

            # 更新最大回撤
            if current_balance > peak_balance:
                peak_balance = current_balance

            drawdown = (peak_balance - current_balance) / peak_balance * 100
            if drawdown > max_drawdown:
                max_drawdown = drawdown
                max_drawdown_amount = peak_balance - current_balance

            # 根据状态执行不同逻辑
            if position.status == "monitoring" or \
               position.status == "waiting":
                # 检查突破条件
                # 🔍 诊断日志：记录每次价格比较
                can_open = current_price >= position.breakthrough_price and \
                           breakthrough_price > 0

                if idx < 5 or (idx % 500 == 0):  # 前5根和每500根输出一次
                    self.logger.debug(
                        f"[K线{idx}] 价格=${current_price:.6f} | "
                        f"突破价=${position.breakthrough_price:.6f} | "
                        f"可开仓={can_open} | "
                        f"状态={position.status}",
                        module="backtest_engine"
                    )

                if can_open:
                    # 💡 关键修复：与实盘系统一致，先立即锁定状态再开仓！
                    # 防止同一根K线内重复触发开仓（虽然概率很低，但保持一致性）
                    position.status = "active"  # 先锁定！

                    self.logger.info(
                        f"[锁定] {symbol} 状态已锁定为'active'，开始执行模拟开仓...",
                        module="backtest_engine"
                    )

                    # 执行开仓
                    position, current_balance, trade = \
                        self._simulate_open(
                            position, current_price,
                            current_time, commission_rate,
                            slippage, current_balance
                        )
                    if trade:
                        trades.append(trade)
                    
                    # 如果开仓失败（返回None），需要解锁状态
                    if not trade:
                        self.logger.warning(
                            f"[解锁] {symbol} 开仓失败，恢复状态为'monitoring'",
                            module="backtest_engine"
                        )
                        position.status = "monitoring"

            elif position.status == "active":
                # 检查创新高并记录
                if current_price > position.last_breakthrough_price:
                    position.last_breakthrough_price = current_price

                # 💡 关键修复：不再依赖RiskManager.check_stop_loss（它依赖ConfigManager状态）
                # 改为直接使用position中保存的止损线进行判断
                should_sl = False

                # 🔍 诊断日志：每50根K线输出一次止损/止盈状态（活跃时）
                if idx % 50 == 0:
                    if position.entry_price > 0:
                        profit_pct = (current_price - position.entry_price) / position.entry_price * 100
                        self.logger.debug(
                            f"[K线{idx}] 状态=active | 价格=${current_price:.6f} | "
                            f"入场=${position.entry_price:.6f} | 盈亏:{profit_pct:+.2f}% | "
                            f"止损线=${position.stop_loss_price:.6f} | "
                            f"最高价=${position.last_breakthrough_price:.6f}",
                            module="backtest_engine"
                        )

                if position.stop_loss_price > 0 and current_price <= position.stop_loss_price:
                    should_sl = True
                    self.logger.warning(
                        f"[止损] {symbol} 触发止损条件！| "
                        f"当前:${current_price:.6f} ≤ 止损线:${position.stop_loss_price:.6f} | "
                        f"入场价:${position.entry_price:.6f}",
                        module="backtest_engine"
                    )

                if should_sl:
                    position, current_balance, trade = \
                        self._simulate_close(
                            position,
                            current_price,  # 使用K线收盘价（与实盘一致：都是实际市场价）
                            current_time, "stop_loss",
                            commission_rate, slippage,
                            current_balance
                        )
                    if trade:
                        trades.append(trade)

                    # 检查是否达到风控限制
                    position.consecutive_stop_loss += 1
                    if position.consecutive_stop_loss >= max_stop_loss:
                        position.status = "blocked"
                        self.logger.warning(
                            f"{'='*60}",
                            module="backtest_engine"
                        )
                        self.logger.warning(
                            f"⛔ {symbol} 达到最大止损次数上限({max_stop_loss}次)，停止交易！",
                            module="backtest_engine"
                        )
                        self.logger.warning(
                            f"{'='*60}",
                            module="backtest_engine"
                        )
                    else:
                        # 💡 关键修复：止损后更新突破价为历史最高价！
                        # 这样下次开仓需要价格再次达到之前的高点
                        old_breakthrough = position.breakthrough_price
                        new_breakthrough = position.last_breakthrough_price  # 历史最高价！

                        # 更新突破价和止损线
                        position.breakthrough_price = new_breakthrough
                        position.stop_loss_price = self.risk_mgr.calculate_stop_loss_price(
                            new_breakthrough
                        )

                        position.status = "monitoring"

                        # 📢 明确显示止损后的重开仓信息
                        self.logger.warning(
                            f"\n{'█'*60}",
                            module="backtest_engine"
                        )
                        self.logger.warning(
                            f"📊 [{symbol}] 第{position.consecutive_stop_loss}次止损完成！",
                            module="backtest_engine"
                        )
                        self.logger.warning(
                            f"{'─'*60}",
                            module="backtest_engine"
                        )
                        self.logger.warning(
                            f"  📍 原始突破价: ${old_breakthrough:.6f}",
                            module="backtest_engine"
                        )
                        self.logger.warning(
                            f"  📈 持仓最高价: ${position.last_breakthrough_price:.6f}",
                            module="backtest_engine"
                        )
                        self.logger.warning(
                            f"{'─'*60}",
                            module="backtest_engine"
                        )
                        self.logger.warning(
                            f"  ⭐ 下次突破价: ${new_breakthrough:.6f} (已更新为持仓最高价!)",
                            module="backtest_engine"
                        )
                        self.logger.warning(
                            f"  🛡️ 新的止损线: ${position.stop_loss_price:.6f}",
                            module="backtest_engine"
                        )
                        self.logger.warning(
                            f"  📍 当前价格:   ${current_price:.6f}",
                            module="backtest_engine"
                        )
                        self.logger.warning(
                            f"{'─'*60}",
                            module="backtest_engine"
                        )
                        self.logger.warning(
                            f"  ✅ 下一次开仓条件: 价格 ≥ ${new_breakthrough:.6f}",
                            module="backtest_engine"
                        )
                        self.logger.warning(
                            f"  📈 需要上涨:    +{((new_breakthrough/current_price)-1)*100:+.2f}% 才能重新开仓",
                            module="backtest_engine"
                        )
                        self.logger.warning(
                            f"  🔁 连续止损:  {position.consecutive_stop_loss}/{max_stop_loss} 次",
                            module="backtest_engine"
                        )
                        self.logger.warning(
                            f"{'█'*60}\n",
                            module="backtest_engine"
                        )

                else:
                    # 💡 关键修复：不再依赖RiskManager.check_take_profit（它依赖ConfigManager状态）
                    # 改为直接使用position中的入场价和策略配置计算止盈
                    should_tp = False
                    tp_info = {'is_final': False}

                    if position.entry_price > 0:
                        # ⚠️ 重要：使用突破价(breakthrough_price)作为基准，与实盘系统完全一致！
                        # 实盘系统公式: profit_pct = ((current_price / breakthrough_price) - 1) * 100
                        # 而不是: profit_pct = (current_price - entry_price) / entry_price * 100
                        profit_pct = ((current_price / position.breakthrough_price) - 1) * 100

                        # 根据不同的止盈策略判断是否触发
                        if position.take_profit_strategy == 1:
                            # 策略1：保守型 - 从突破价上涨10%全平
                            if profit_pct >= 10:
                                should_tp = True
                                tp_info = {'is_final': True, 'tier': 1}

                        elif position.take_profit_strategy == 2:
                            # 策略2：激进型 - 阶梯止盈 (从突破价 +10%/+30%/+50%)
                            tiers = [10, 30, 50]
                            if position.current_tier < len(tiers) and profit_pct >= tiers[position.current_tier]:
                                should_tp = True
                                tp_info = {'is_final': position.current_tier >= len(tiers) - 1,
                                          'tier': position.current_tier + 1}

                        elif position.take_profit_strategy == 3:
                            # 策略3：平衡型 - 两级止盈 (从突破价 +10%/+50%)
                            tiers = [10, 50]
                            if position.current_tier < len(tiers) and profit_pct >= tiers[position.current_tier]:
                                should_tp = True
                                tp_info = {'is_final': position.current_tier >= len(tiers) - 1,
                                          'tier': position.current_tier + 1}

                        elif position.take_profit_strategy == 4:
                            # 策略4：长线型 - 从突破价上涨50%全平
                            if profit_pct >= 50:
                                should_tp = True
                                tp_info = {'is_final': True, 'tier': 1}

                        if should_tp:
                            self.logger.success(
                                f"[止盈] {symbol} 触发止盈条件！| "
                                f"当前:${current_price:.6f} | "
                                f"⭐突破基准:${position.breakthrough_price:.6f} | "
                                f"入场:${position.entry_price:.6f} | "
                                f"盈利(相对突破价):{profit_pct:+.2f}% | "
                                f"级别:{tp_info.get('tier', '?')}",
                                module="backtest_engine"
                            )
                            position, current_balance, trade = \
                                self._simulate_close(
                                    position, current_price,
                                    current_time,
                                    f"take_profit_tier_{position.current_tier + 1}",
                                    commission_rate, slippage,
                                    current_balance
                                )
                            if trade:
                                trades.append(trade)

                            # 检查是否全部止盈完成
                            if tp_info.get('is_final', False):
                                position.status = "completed"
                                position.consecutive_stop_loss = 0
                            else:
                                position.current_tier += 1

            # 进度回调（每10根K线更新一次）
            if self.progress_callback and idx % 10 == 0:
                try:
                    self.progress_callback(
                        idx + 1,
                        total_klines,
                        {
                            'balance': current_balance,
                            'trades_count': len(trades),
                            'current_time': current_time.strftime(
                                "%Y-%m-%d %H:%M"
                            ),
                            'status': position.status
                        }
                    )
                except Exception as e:
                    self.logger.debug(
                        f"进度回调失败: {e}",
                        module="backtest_engine"
                    )

            # 每100根K线输出一次详细日志
            if idx > 0 and idx % 100 == 0:
                progress_pct = (idx / total_klines) * 100
                self.logger.info(
                    f"回测进度: {idx}/{total_klines} "
                    f"({progress_pct:.1f}%) | "
                    f"当前时间: {current_time.strftime('%Y-%m-%d %H:%M')} | "
                    f"账户余额: ${current_balance:,.2f} | "
                    f"交易次数: {len(trades)} | "
                    f"状态: {position.status}",
                    module="backtest_engine"
                )

        # 构建最终结果
        result = self._build_result(
            symbol=symbol,
            interval=interval,
            start_time=start_date,
            end_time=end_date,
            initial_balance=initial_balance,
            final_balance=current_balance,
            trades=trades,
            equity_curve=equity_curve,
            max_drawdown=max_drawdown,
            max_drawdown_amount=max_drawdown_amount
        )

        self.logger.success(
            f"回测完成 | {symbol} | 总收益: ${result.total_pnl:+.2f} "
            f"({result.total_return_pct:+.2f}%) | 交易次数: {result.total_trades}",
            module="backtest_engine"
        )

        # 输出详细的回测统计摘要
        self.logger.info("=" * 60, module="backtest_engine")
        self.logger.info("  回测结果详细报告", module="backtest_engine")
        self.logger.info("=" * 60, module="backtest_engine")
        self.logger.info(f"【账户表现】", module="backtest_engine")
        self.logger.info(f"  初始资金: ${result.initial_balance:,.2f}", module="backtest_engine")
        self.logger.info(f"  最终资金: ${result.final_balance:,.2f}", module="backtest_engine")
        self.logger.info(f"  总盈亏: ${result.total_pnl:+,.2f} ({result.total_return_pct:+.2f}%)", module="backtest_engine")

        if result.total_trades > 0:
            self.logger.info(f"【交易统计】", module="backtest_engine")
            self.logger.info(f"  总交易次数: {result.total_trades}", module="backtest_engine")
            self.logger.info(f"  盈利次数: {result.winning_trades} | 亏损次数: {result.losing_trades}", module="backtest_engine")
            self.logger.info(f"  胜率: {result.win_rate:.2f}%", module="backtest_engine")
            self.logger.info(f"  平均盈利: ${result.avg_win:+,.2f}", module="backtest_engine")
            self.logger.info(f"  平均亏损: ${result.avg_loss:+,.2f}", module="backtest_engine")
            self.logger.info(f"  盈亏比: {result.profit_factor:.2f}", module="backtest_engine")

        self.logger.info(f"【风险指标】", module="backtest_engine")
        self.logger.info(f"  最大回撤: {result.max_drawdown:.2f}% (${result.max_drawdown_amount:,.2f})", module="backtest_engine")
        self.logger.info(f"  夏普比率: {result.sharpe_ratio:.2f}", module="backtest_engine")
        self.logger.info(f"  平均持仓时长: {result.avg_holding_hours:.1f} 小时", module="backtest_engine")
        self.logger.info(f"  最大连续盈利: {result.max_consecutive_wins} 次", module="backtest_engine")
        self.logger.info(f"  最大连续亏损: {result.max_consecutive_losses} 次", module="backtest_engine")
        self.logger.info("=" * 60, module="backtest_engine")

        self._running = False
        return result

    def _simulate_open(self, position: PositionState,
                        price: float, time: datetime,
                        commission_rate: float, slippage: float,
                        balance: float) -> tuple:
        """
        模拟开仓操作

        参数：
            position: 当前持仓状态
            price: 当前价格
            time: 当前时间
            commission_rate: 手续费率
            slippage: 滑点
            balance: 当前账户余额

        返回值：
            tuple: (更新后的position, 更新后的balance, 交易记录或None)
        """
        # 应用滑点
        actual_price = price * (1 + slippage)

        # 计算购买数量
        quantity = position.position_size / actual_price

        # 计算手续费
        commission = position.position_size * commission_rate

        # 检查余额是否充足
        total_cost = position.position_size + commission

        # 💡 允许透支交易：开仓金额可以大于初始资金（支持杠杆）
        if total_cost > balance:
            self.logger.info(
                f"{position.symbol} 透支开仓 "
                f"(需要${total_cost:.2f}, 余额${balance:.2f}, "
                f"透支${total_cost - balance:.2f})",
                module="backtest_engine"
            )
            # 不再阻止，允许余额变负数

        # 扣除金额（可能变为负数）
        balance -= total_cost

        # 更新持仓状态
        position.status = "active"
        position.entry_price = actual_price
        position.quantity = quantity
        position.open_time = int(time.timestamp() * 1000)
        position.last_breakthrough_price = price

        # 💡 止损线基于突破价计算（用户确认：这是正确的逻辑）
        # 止损价 = 突破价 × (1 - 止损比例)
        # 例如: $0.4675 × 99% = $0.462825 (基于突破价的1%)
        position.stop_loss_price = self.risk_mgr.calculate_stop_loss_price(
            position.breakthrough_price  # 使用突破价，不是入场价
        )

        self.logger.info(
            f"[回测-开仓] {position.symbol} @ ${actual_price:.6f} | "
            f"数量:{quantity:.6f} | "
            f"⭐ 固定突破价:${position.breakthrough_price:.6f} | "
            f"🛡️ 固定止损线:${position.stop_loss_price:.6f} | "
            f"(止损距:{(position.stop_loss_price/position.breakthrough_price-1)*100:+.2f}%)",
            module="backtest_engine"
        )

        # 创建交易记录
        trade = TradeRecord(
            symbol=position.symbol,
            side="BUY",
            entry_price=actual_price,
            exit_price=0.0,
            quantity=quantity,
            pnl=0.0,
            pnl_percentage=0.0,
            reason="open",
            timestamp=time.strftime("%Y-%m-%d %H:%M:%S"),
            mode="backtest"
        )

        self.logger.info(
            f"[回测-开仓] {position.symbol} @ ${actual_price:.6f} | "
            f"数量:{quantity:.6f} | "
            f"🛡️ 止损线:${position.stop_loss_price:.6f} (入场价×99%) | "
            f"⭐ 突破基准:${position.breakthrough_price:.6f}",
            module="backtest_engine"
        )

        return position, balance, trade

    def _simulate_close(self, position: PositionState,
                        price: float, time: datetime,
                        reason: str, commission_rate: float,
                        slippage: float, balance: float) -> tuple:
        """
        模拟平仓操作

        参数：
            position: 当前持仓状态
            price: 当前价格
            time: 当前时间
            reason: 平仓原因
            commission_rate: 手续费率
            slippage: 滑点
            balance: 当前账户余额

        返回值：
            tuple: (更新后的position, 更新后的balance, 交易记录)
        """
        # 应用滑点（卖出时滑点不利）
        actual_price = price * (1 - slippage)

        # 计算卖出金额
        sell_amount = position.quantity * actual_price

        # 计算手续费
        commission = sell_amount * commission_rate

        # 净收入
        net_income = sell_amount - commission

        # 计算盈亏
        cost_basis = position.quantity * position.entry_price
        pnl = net_income - cost_basis
        pnl_pct = (pnl / cost_basis) * 100 if cost_basis > 0 else 0

        # 更新余额
        balance += net_income

        # 计算持仓时长
        holding_hours = 0.0
        if position.open_time:
            holding_secs = (int(time.timestamp() * 1000) -
                            position.open_time) / 1000
            holding_hours = holding_secs / 3600

        # 创建交易记录
        trade = TradeRecord(
            symbol=position.symbol,
            side="SELL",
            entry_price=position.entry_price,
            exit_price=actual_price,
            quantity=position.quantity,
            pnl=round(pnl, 2),
            pnl_percentage=round(pnl_pct, 2),
            reason=reason,
            timestamp=time.strftime("%Y-%m-%d %H:%M:%S"),
            holding_period_hours=round(holding_hours, 2),
            mode="backtest",
            next_breakthrough_price=round(position.breakthrough_price, 6)  # 下次突破开仓价格
        )

        # 重置持仓状态（保留symbol和breakthrough_price用于重新开仓）
        position.status = "monitoring"
        position.entry_price = 0.0
        position.quantity = 0.0
        position.stop_loss_price = 0.0
        position.current_tier = 0
        position.open_time = None

        action_text = {
            'stop_loss': '止损',
            'take_profit_tier_1': '一级止盈',
            'take_profit_tier_2': '二级止盈',
            'take_profit_tier_3': '三级止盈'
        }.get(reason, reason)

        self.logger.info(
            f"[回测-{action_text}] {trade.symbol} @ ${actual_price:.6f} | "
            f"盈亏: ${pnl:+.2f} ({pnl_pct:+.2f}%) | "
            f"持仓: {holding_hours:.1f}小时",
            module="backtest_engine"
        )

        return position, balance, trade

    def _build_result(self, symbol: str, interval: str,
                      start_time: str, end_time: str,
                      initial_balance: float, final_balance: float,
                      trades: List[TradeRecord],
                      equity_curve: List[Dict],
                      max_drawdown: float,
                      max_drawdown_amount: float) -> BacktestResult:
        """
        构建最终的回测结果对象

        整合所有交易记录，计算关键指标
        """
        # 基本统计
        total_pnl = final_balance - initial_balance
        total_return_pct = (total_pnl / initial_balance) * 100 \
            if initial_balance > 0 else 0

        # 交易统计
        closed_trades = [t for t in trades if t.side == "SELL"]
        total_trades = len(closed_trades)

        winning_trades = [t for t in closed_trades if t.pnl > 0]
        losing_trades = [t for t in closed_trades if t.pnl <= 0]

        win_rate = (len(winning_trades) / total_trades * 100) \
            if total_trades > 0 else 0

        avg_win = sum(t.pnl for t in winning_trades) / \
            len(winning_trades) if winning_trades else 0
        avg_loss = sum(t.pnl for t in losing_trades) / \
            len(losing_trades) if losing_trades else 0

        profit_factor = abs(avg_win / avg_loss) \
            if avg_loss != 0 else float('inf')

        # 平均持仓时间
        avg_holding = sum(t.holding_period_hours
                          for t in closed_trades) / total_trades \
            if total_trades > 0 else 0

        # 连续盈亏统计
        max_consecutive_wins = self._calc_max_consecutive(
            [t.pnl > 0 for t in closed_trades], True
        )
        max_consecutive_losses = self._calc_max_consecutive(
            [t.pnl <= 0 for t in closed_trades], True
        )

        # 夏普比率（简化计算：年化收益/年化波动率）
        sharpe_ratio = self._calculate_sharpe_ratio(equity_curve)

        return BacktestResult(
            symbol=symbol,
            interval=interval,
            start_time=start_time,
            end_time=end_time,
            initial_balance=initial_balance,
            final_balance=round(final_balance, 2),
            total_pnl=round(total_pnl, 2),
            total_return_pct=round(total_return_pct, 2),
            total_trades=total_trades,
            winning_trades=len(winning_trades),
            losing_trades=len(losing_trades),
            win_rate=round(win_rate, 2),
            avg_win=round(avg_win, 2),
            avg_loss=round(avg_loss, 2),
            profit_factor=round(profit_factor, 2),
            max_drawdown=round(max_drawdown, 2),
            max_drawdown_amount=round(max_drawdown_amount, 2),
            sharpe_ratio=round(sharpe_ratio, 2),
            avg_holding_hours=round(avg_holding, 2),
            max_consecutive_wins=max_consecutive_wins,
            max_consecutive_losses=max_consecutive_losses,
            trades=trades,
            equity_curve=equity_curve
        )

    def _calc_max_consecutive(self, conditions: List[bool],
                              target: bool) -> int:
        """
        计算最大连续满足条件的次数

        参数：
            conditions: 条件列表
            target: 目标条件值(True/False)

        返回值：
            int: 最大连续次数
        """
        max_count = 0
        current_count = 0

        for cond in conditions:
            if cond == target:
                current_count += 1
                max_count = max(max_count, current_count)
            else:
                current_count = 0

        return max_count

    def _calculate_sharpe_ratio(self,
                                 equity_curve: List[Dict]) -> float:
        """
        计算夏普比率（简化版）

        使用日收益率计算年化夏普比率
        假设无风险利率为0

        参数：
            equity_curve: 权益曲线数据

        返回值：
            float: 夏普比率
        """
        if len(equity_curve) < 2:
            return 0.0

        # 计算每日收益率
        daily_returns = []
        for i in range(1, len(equity_curve)):
            prev_bal = equity_curve[i - 1]['balance']
            curr_bal = equity_curve[i]['balance']

            if prev_bal > 0:
                ret = (curr_bal - prev_bal) / prev_bal
                daily_returns.append(ret)

        if not daily_returns or len(daily_returns) < 2:
            return 0.0

        # 计算平均收益和标准差
        avg_return = sum(daily_returns) / len(daily_returns)

        variance = sum((r - avg_return) ** 2
                       for r in daily_returns) / len(daily_returns)
        std_dev = variance ** 0.5

        if std_dev == 0:
            return 0.0

        # 年化（假设252个交易日）
        annual_return = avg_return * 252
        annual_std = std_dev * (252 ** 0.5)

        return annual_return / annual_std if annual_std > 0 else 0.0

    def stop(self):
        """停止正在运行的回测"""
        self._stop_flag.set()
        self._running = False
        self.logger.info("回测已停止", module="backtest_engine")

    def is_running(self) -> bool:
        """
        检查回测是否正在运行

        返回值：
            bool: 是否运行中
        """
        return self._running


def get_backtest_engine() -> BacktestEngine:
    """获取全局唯一的BacktestEngine实例"""
    return BacktestEngine()
