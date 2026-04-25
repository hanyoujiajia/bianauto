# 日志系统 - 提供全面的结构化日志记录功能
# 双输出模式：
#   1. 文件输出：保存到 logs/trading_bot.log（支持自动轮转）
#   2. GUI输出：实时显示在界面的日志面板中
#   3. 交易日志：单独保存到 logs/trades.log（仅记录开仓/止盈/止损）
# 支持级别：DEBUG / INFO / WARNING / ERROR / CRITICAL

import logging
import logging.handlers
from datetime import datetime
from typing import Optional, Callable, List, Dict
import os
import threading


class TradingLogger:
    """
    交易系统专用日志管理器 - 单例模式
    
    职责：
    - 提供统一的日志记录接口（info/warning/error/success/debug）
    - 支持双输出：文件持久化 + GUI实时显示
    - 自动日志轮转（按文件大小）
    - 线程安全的多线程环境支持
    
    使用方式：
        logger = TradingLogger()
        logger.info("系统启动", module="main")
        logger.error("连接失败", module="trading_engine")
        
        # 设置GUI回调后，日志会同时显示在界面
        logger.set_gui_callback(gui_log_callback)
    """
    
    _instance = None
    _lock = threading.Lock()
    
    def __new__(cls):
        """
        单例模式实现：线程安全的单例创建
        
        返回值：
            TradingLogger: 唯一的实例对象
        """
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
        return cls._instance
    
    def __init__(self):
        """
        初始化日志管理器
        
        功能说明：
        - 创建logging.Logger实例
        - 配置文件Handler（RotatingFileHandler，支持按大小自动轮转）
        - 配置控制台Handler（可选，用于调试时查看）
        - 设置统一的格式化器
        - 只在首次调用时执行初始化
        """
        if hasattr(self, '_initialized') and self._initialized:
            return
        
        # Logger名称和级别设置
        self.logger = logging.getLogger("BinanceTradingBot")
        self.logger.setLevel(logging.DEBUG)  # 设置为最低级别，由Handler控制实际输出级别
        
        # 防止重复添加Handler（避免多次初始化时重复输出）
        if not self.logger.handlers:
            self._setup_handlers()
        
        # GUI回调函数（初始为None，后续可设置）
        self.gui_callback: Optional[Callable[[str, str], None]] = None

        # 日志历史记录（可选：保留最近N条日志用于GUI显示）
        self.log_history: List[tuple] = []
        self.max_history_size = 1000  # 最多保留1000条历史

        # 交易日志文件（独立于主日志，仅记录开仓/止盈/止损等交易事件）
        self._trade_logger: Optional[logging.Logger] = None
        self._setup_trade_logger()

        # 标记初始化完成
        self._initialized = True

        print("[日志系统] 初始化完成")
    
    def _setup_handlers(self):
        """
        配置日志处理器（Handler）
        
        功能说明：
        - 文件Handler：写入日志文件，支持自动轮转
        - 控制台Handler：输出到标准输出（调试用）
        - 统一设置格式化器
        """
        # 计算项目根目录
        base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        log_dir = os.path.join(base_dir, "logs")
        log_file = os.path.join(log_dir, "trading_bot.log")
        
        # 确保日志目录存在
        os.makedirs(log_dir, exist_ok=True)
        
        # ===== 1. 文件Handler（支持自动轮转）=====
        file_handler = logging.handlers.RotatingFileHandler(
            filename=log_file,
            mode='a',                    # 追加模式
            maxBytes=10*1024*1024,       # 单个文件最大10MB
            backupCount=5,               # 保留5个备份文件
            encoding='utf-8'             # UTF-8编码，支持中文
        )
        file_handler.setLevel(logging.DEBUG)  # 文件记录所有级别
        
        # ===== 2. 控制台Handler（用于开发调试）=====
        console_handler = logging.StreamHandler()
        console_handler.setLevel(logging.INFO)  # 控制台只显示INFO及以上
        
        # ===== 3. 格式化器定义 =====
        # 详细格式（用于文件）：包含时间戳、模块名、级别、消息
        detailed_formatter = logging.Formatter(
            fmt='%(asctime)s [%(name)s] %(levelname)-8s: %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )
        
        # 简洁格式（用于控制台）：只包含时间和消息
        simple_formatter = logging.Formatter(
            fmt='%(asctime)s %(levelname)-8s: %(message)s',
            datefmt='%H:%M:%S'
        )
        
        # 应用格式化器
        file_handler.setFormatter(detailed_formatter)
        console_handler.setFormatter(simple_formatter)
        
        # 添加Handler到Logger
        self.logger.addHandler(file_handler)
        self.logger.addHandler(console_handler)

    def _setup_trade_logger(self):
        """
        配置独立的交易日志文件

        功能说明：
        - 创建专用的交易日志记录器，仅记录重要的交易事件
        - 保存到 logs/trades.log 文件（独立于主日志）
        - 使用特殊的格式化，便于事后分析和统计

        记录内容：
        - 开仓事件（突破价格、入场价、数量、金额）
        - 止损事件（出场价、亏损金额、止损次数）
        - 止盈事件（出场价、盈利金额、收益率）
        - 风控触发事件（连续止损达到上限）

        不记录：
        - 普通的价格监控日志
        - API调用日志
        - 系统调试信息
        """
        base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        log_dir = os.path.join(base_dir, "logs")
        trade_log_file = os.path.join(log_dir, "trades.log")

        # 确保日志目录存在
        os.makedirs(log_dir, exist_ok=True)

        # 创建专用Logger（不使用根logger，避免重复输出到主日志）
        self._trade_logger = logging.getLogger("TradeEvents")
        self._trade_logger.setLevel(logging.INFO)
        self._trade_logger.propagate = False  # 不传播到父logger

        # 清除已有的handler（防止重复初始化时重复添加）
        if self._trade_logger.handlers:
            self._trade_logger.handlers.clear()

        # 文件Handler（支持自动轮转，保留更长时间的历史）
        trade_file_handler = logging.handlers.RotatingFileHandler(
            filename=trade_log_file,
            mode='a',
            maxBytes=50*1024*1024,       # 单个文件最大50MB
            backupCount=10,               # 保留10个备份（共约500MB历史）
            encoding='utf-8'
        )
        trade_file_handler.setLevel(logging.INFO)

        # 专用格式化：结构化格式，便于解析和统计分析
        trade_formatter = logging.Formatter(
            fmt='%(asctime)s | %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )

        trade_file_handler.setFormatter(trade_formatter)
        self._trade_logger.addHandler(trade_file_handler)
    
    def set_gui_callback(self, callback: Callable[[str, str], None]):
        """
        设置GUI回调函数
        
        功能说明：
        当设置了GUI回调后，每次调用info()/warning()等方法记录日志时，
        除了写入文件外，还会自动调用此回调函数，将日志消息发送到GUI界面显示。
        
        参数说明：
            callback (Callable): 回调函数
                函数签名：callback(message: str, level: str)
                - message (str): 格式化后的完整日志消息文本
                - level (str): 日志级别字符串 ("INFO", "WARNING", "ERROR" 等)
        
        使用示例：
            def gui_log_handler(message, level):
                log_text_widget.insert(END, message + "\\n")
            
            logger.set_gui_callback(gui_log_handler)
        """
        self.gui_callback = callback
        print(f"[日志系统] 已设置GUI回调函数")
    
    def clear_gui_callback(self):
        """清除GUI回调函数"""
        self.gui_callback = None
    
    def info(self, message: str, module: str = ""):
        """
        记录INFO级别日志
        
        参数说明：
            message (str): 日志消息内容
            module (str): 模块名称（可选），用于标识日志来源
                         例如："trading_engine", "price_monitor", "gui"
        
        适用场景：
        - 正常操作信息（系统启动/停止、配置加载等）
        - 价格监控数据
        - 用户操作记录
        """
        self._log(logging.INFO, message, module)
    
    def warning(self, message: str, module: str = ""):
        """
        记录WARNING级别日志
        
        适用场景：
        - 价格接近止损/止盈线
        - API请求频率接近限制
        - 可能影响交易的操作
        """
        self._log(logging.WARNING, message, module)
    
    def error(self, message: str, module: str = ""):
        """
        记录ERROR级别日志
        
        适用场景：
        - 交易操作失败（开仓/平仓失败）
        - 网络连接错误
        - 数据解析错误
        - 配置文件错误
        """
        self._log(logging.ERROR, message, module)
    
    def success(self, message: str, module: str = ""):
        """
        记录成功操作日志（使用INFO级别但带特殊标记）

        适用场景：
        - 开仓成功
        - 止盈成功
        - 邮件发送成功
        - 其他重要成功事件
        """
        # 在消息前添加[成功]标记，便于在日志中快速识别成功事件
        formatted_message = f"[成功] {message}"
        self._log(logging.INFO, formatted_message, module)

    def trade(self, event_type: str, symbol: str, details: Dict[str, any]):
        """
        记录交易事件到独立的交易日志文件 (logs/trades.log)

        功能说明：
        将重要的交易事件（开仓/止损/止盈）以结构化格式写入专用的交易日志文件，
        便于事后分析、统计和审计。

        参数说明：
            event_type (str): 事件类型，可选值：
                - "OPEN"      : 开仓事件
                - "STOP_LOSS" : 止损平仓
                - "TAKE_PROFIT": 止盈平仓
                - "RISK_BLOCK" : 风控触发（连续止损达上限）
            symbol (str): 币种名称（如 BTCUSDT）
            details (Dict): 交易详情字典，包含以下字段：

                开仓事件 (event_type="OPEN") 必需字段：
                - entry_price: 入场价格
                - quantity: 交易数量
                - usdt_amount: 金额(USDT)
                - breakthrough_price: 突破基准价
                - stop_loss_price: 止损价
                - take_profit_price: 止盈价
                - margin_mode: 保证金模式 (ISOLATED/CROSSED)
                - leverage: 杠杆倍数

                止损事件 (event_type="STOP_LOSS") 必需字段：
                - exit_price: 出场价格
                - pnl: 盈亏金额(USDT)
                - pnl_percentage: 盈亏百分比
                - consecutive_loss_count: 连续止损次数

                止盈事件 (event_type="TAKE_PROFIT") 必需字段：
                - exit_price: 出场价格
                - pnl: 盈亏金额(USDT)
                - pnl_percentage: 收益率(%)

                风控事件 (event_type="RISK_BLOCK") 必需字段：
                - consecutive_loss_count: 连续止损次数
                - reason: 触发原因

        使用示例：
            logger.trade("OPEN", "BTCUSDT", {
                'entry_price': 60000.0,
                'quantity': 0.005,
                'usdt_amount': 300.0,
                'breakthrough_price': 59900.0,
                'stop_loss_price': 59304.0,
                'take_profit_price': 65890.0,
                'margin_mode': 'ISOLATED',
                'leverage': 10
            })
        """
        if not self._trade_logger:
            # 尝试重新初始化交易日志器
            try:
                self._setup_trade_logger()
            except Exception as e:
                # 如果还是失败，输出到主日志作为后备
                self.logger.warning(
                    f"[交易日志] 无法写入 trades.log (初始化失败): {e}",
                    module="logger"
                )
                # 后备方案：写入主日志文件
                self.logger.info(
                    f"[{event_type}] {symbol} | {details}",
                    module="trade_log"
                )
                return

        # 构造结构化的交易记录
        timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')

        # 根据事件类型格式化输出
        if event_type == "OPEN":
            # 安全获取所有值，防止None导致的格式化错误
            entry_price = details.get('entry_price') or 0
            quantity = details.get('quantity') or 0
            usdt_amount = details.get('usdt_amount') or 0
            breakthrough_price = details.get('breakthrough_price') or 0
            stop_loss_price = details.get('stop_loss_price') or 0
            take_profit_price = details.get('take_profit_price') or 0
            margin_mode = details.get('margin_mode') or 'ISOLATED'
            leverage = details.get('leverage') or 10

            msg = (
                f"[开仓] {symbol} | "
                f"入场价:${entry_price:,.6f} | "
                f"数量:{quantity:.6f} | "
                f"金额:${usdt_amount:,.2f} USDT | "
                f"突破价:${breakthrough_price:,.6f} | "
                f"止损线:${stop_loss_price:,.6f} (-1%) | "
                f"止盈线:${take_profit_price:,.6f} (+10%) | "
                f"模式:{margin_mode} | "
                f"杠杆:{leverage}x"
            )

        elif event_type == "STOP_LOSS":
            stop_loss_line = details.get('stop_loss_line') or 0      # 预设止损线（基于突破价）
            trigger_price = details.get('trigger_price') or 0         # 触发时的市场价
            exit_price = details.get('exit_price') or 0              # 实际成交价
            pnl = details.get('pnl') or 0
            pnl_pct = details.get('pnl_percentage') or 0
            loss_count = details.get('consecutive_loss_count') or 0

            # 计算触发价相对止损线的偏离程度
            trigger_deviation = ((trigger_price / stop_loss_line) - 1) * 100 if stop_loss_line > 0 else 0

            # 计算成交价相对触发价的滑点
            slippage = ((exit_price / trigger_price) - 1) * 100 if trigger_price > 0 else 0

            msg = (
                f"[止损] {symbol} | "
                f"止损线:${stop_loss_line:,.6f} | "
                f"触发价:${trigger_price:,.6f} ({trigger_deviation:+.2f}%) | "
                f"成交价:${exit_price:,.6f} ({slippage:+.2f}%) | "
                f"盈亏:${pnl:+,.2f} ({pnl_pct:+.2f}%) | "
                f"累计:{loss_count}次"
            )

        elif event_type == "TAKE_PROFIT":
            exit_price = details.get('exit_price') or 0
            pnl = details.get('pnl') or 0
            pnl_pct = details.get('pnl_percentage') or 0

            msg = (
                f"[止盈] {symbol} | "
                f"出场价:${exit_price:,.6f} | "
                f"盈利:${pnl:+,.2f} ({pnl_pct:+.2f}%)"
            )

        elif event_type == "RISK_BLOCK":
            loss_count = details.get('consecutive_loss_count') or 0
            reason = details.get('reason') or '风控保护'

            msg = (
                f"[风控] {symbol} | "
                f"连续止损{loss_count}次已达上限 | "
                f"原因:{reason}"
            )

        else:
            msg = f"[{event_type}] {symbol} | {str(details)}"

        # 写入交易日志文件
        self._trade_logger.info(msg)
    
    def debug(self, message: str, module: str = ""):
        """
        记录DEBUG级别日志（仅用于开发调试）
        
        适用场景：
        - 详细的程序流程跟踪
        - 变量值检查
        - API请求/响应详情
        - 性能计时信息
        
        注意：生产环境中通常不显示DEBUG日志
        """
        self._log(logging.DEBUG, message, module)
    
    def critical(self, message: str, module: str = ""):
        """
        记录CRITICAL级别日志（严重错误）
        
        适用场景：
        - 系统无法继续运行的致命错误
        - 资源耗尽
        - 安全相关事件
        """
        self._log(logging.CRITICAL, message, module)
    
    def _log(self, level: int, message: str, module: str = ""):
        """
        内部日志记录方法（统一处理所有级别的日志）
        
        这是核心方法，所有的public方法最终都调用此方法。
        
        处理流程：
        1. 如果提供了module参数，在消息前添加模块名前缀
        2. 调用Python标准logging库的log()方法记录到文件和控制台
        3. 如果设置了gui_callback，调用它发送消息到GUI界面
        4. 将日志添加到历史记录列表（用于GUI刷新显示）
        
        参数说明：
            level (int): Python logging模块的日志级别常量
                        logging.DEBUG / INFO / WARNING / ERROR / CRITICAL
            message (str): 原始日志消息
            module (str): 可选的模块名称标识符
        """
        try:
            # 步骤1：格式化消息（添加模块名前缀）
            if module:
                formatted_msg = f"[{module}] {message}"
            else:
                formatted_msg = message
            
            # 获取级别名称字符串（如 "INFO", "ERROR"）
            level_name = logging.getLevelName(level)
            
            # 步骤2：通过Python logging库记录（写入文件+控制台）
            self.logger.log(level, formatted_msg)
            
            # 步骤3：如果存在GUI回调，调用它更新界面
            if self.gui_callback:
                try:
                    # 构造完整的带时间戳的消息用于GUI显示
                    timestamp = datetime.now().strftime("%H:%M:%S")
                    gui_message = f"[{timestamp}] {level_name}: {formatted_msg}"
                    
                    # 调用GUI回调函数（注意捕获异常防止GUI问题影响日志系统）
                    self.gui_callback(gui_message, level_name)
                except Exception as e:
                    # GUI回调失败不应影响主流程
                    pass
            
            # 步骤4：添加到历史记录（用于GUI面板刷新）
            self._add_to_history(timestamp if 'timestamp' in dir() else datetime.now().strftime("%H:%M:%S"), 
                                level_name, 
                                formatted_msg)
            
        except Exception as e:
            # 日志系统本身出错时的最后保障：直接打印到控制台
            print(f"[日志系统错误] 无法记录日志: {str(e)}")
            print(f"[原始消息] [{logging.getLevelName(level)}] {message}")
    
    def _add_to_history(self, timestamp: str, level: str, message: str):
        """
        将日志添加到历史记录列表
        
        功能说明：
        保存最近的日志用于GUI面板显示（特别是程序启动前的日志）。
        当历史记录超过max_history_size时，移除最旧的记录。
        
        参数说明：
            timestamp (str): 时间戳字符串
            level (str): 日志级别
            message (str): 日志消息
        """
        self.log_history.append((timestamp, level, message))
        
        # 如果超过最大数量，移除最旧的记录
        if len(self.log_history) > self.max_history_size:
            self.log_history.pop(0)
    
    def get_recent_logs(self, count: int = 50) -> List[tuple]:
        """
        获取最近的历史日志记录
        
        功能说明：
        用于GUI初始化时加载之前的日志，让用户能看到启动过程中的信息。
        
        参数说明：
            count (int): 要获取的最近日志条数，默认50条
        
        返回值：
            List[tuple]: 最近count条日志的列表
                        每个元素是 (timestamp, level, message) 元组
                        按时间从旧到新排序
        """
        if len(self.log_history) <= count:
            return self.log_history.copy()
        else:
            return self.log_history[-count:]
    
    def clear_history(self):
        """清空日志历史记录"""
        self.log_history.clear()
    
    def get_log_statistics(self) -> Dict[str, int]:
        """
        获取日志统计信息
        
        返回值：
            Dict[str, int]: 各级别日志的数量统计
                           键：DEBUG/INFO/WARNING/ERROR/CRITICAL
                           值：对应级别的日志条数
        """
        stats = {"DEBUG": 0, "INFO": 0, "WARNING": 0, "ERROR": 0, "CRITICAL": 0}
        for _, level, _ in self.log_history:
            if level in stats:
                stats[level] += 1
        return stats


# 导入Dict类型用于类型提示
from typing import Dict


# 模块级别的便捷函数
def get_logger() -> TradingLogger:
    """获取全局唯一的TradingLogger实例"""
    return TradingLogger()
