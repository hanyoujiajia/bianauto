# 工具函数模块 - 提供通用的辅助功能
# 包含：时间格式化、数值计算、字符串处理等工具方法

from datetime import datetime
from typing import Any


def format_timestamp(dt: datetime = None, fmt: str = "%Y-%m-%d %H:%M:%S") -> str:
    """
    格式化时间戳
    
    参数：
        dt: datetime对象，如果为None则使用当前时间
        fmt: 格式化字符串，默认 "YYYY-MM-DD HH:MM:SS"
    
    返回值：
        str: 格式化后的时间字符串
    """
    if dt is None:
        dt = datetime.now()
    return dt.strftime(fmt)


def format_price(price: float, decimals: int = 2) -> str:
    """
    格式化价格显示（添加千分位分隔符和$符号）
    
    参数：
        price: 价格数值
        decimals: 小数位数，默认2位
    
    返回值：
        str: 格式化后的价格字符串，如 "$1,234.56"
    """
    return f"${price:,.{decimals}f}"


def format_percentage(value: float, decimals: int = 2) -> str:
    """
    格式化百分比显示
    
    参数：
        value: 百分比数值（如0.0567表示5.67%）
        decimals: 小数位数
    
    返回值：
        str: 格式化后的百分比字符串，如 "+5.67%" 或 "-3.21%"
    """
    sign = "+" if value >= 0 else ""
    return f"{sign}{value:.{decimals}f}%"


def safe_float(value: Any, default: float = 0.0) -> float:
    """
    安全地将值转换为浮点数（转换失败时返回默认值）
    
    参数：
        value: 要转换的值（可以是字符串、数字等）
        default: 转换失败时的默认值
    
    返回值：
        float: 转换成功返回浮点数，失败返回default
    """
    try:
        if value is None:
            return default
        return float(value)
    except (ValueError, TypeError):
        return default


def validate_symbol(symbol: str) -> bool:
    """
    验证交易对名称格式是否合法
    
    参数：
        symbol: 交易对名称（如 "BTCUSDT"）
    
    返回值：
        bool: 是否是合法的交易对格式
    """
    if not symbol or not isinstance(symbol, str):
        return False
    
    symbol = symbol.strip().upper()
    
    # 基本格式检查：字母+数字组合，长度4-20字符
    if len(symbol) < 4 or len(symbol) > 20:
        return False
    
    # 必须以字母开头
    if not symbol[0].isalpha():
        return False
    
    # 只允许字母和数字
    if not symbol.isalnum():
        return False
    
    return True


def truncate_string(text: str, max_length: int = 50, suffix: str = "...") -> str:
    """
    截断过长的字符串
    
    参数：
        text: 原始字符串
        max_length: 最大长度
        suffix: 截断后追加的后缀
    
    返回值：
        str: 截断后的字符串
    """
    if len(text) <= max_length:
        return text
    return text[:max_length - len(suffix)] + suffix


def calculate_pnl(entry_price: float, exit_price: float, quantity: float) -> dict:
    """
    计算盈亏金额和百分比
    
    参数：
        entry_price: 入场价格
        exit_price: 出场价格
        quantity: 持仓数量
    
    返回值：
        dict: {
            'pnl': 盈亏金额,
            'pnl_percentage': 盈亏百分比,
            'is_profit': 是否盈利
        }
    """
    pnl = (exit_price - entry_price) * quantity
    pnl_pct = ((exit_price / entry_price) - 1) * 100 if entry_price > 0 else 0
    
    return {
        'pnl': round(pnl, 2),
        'pnl_percentage': round(pnl_pct, 2),
        'is_profit': pnl >= 0
    }


class Timer:
    """
    简单的计时器工具类
    
    用于性能计时或操作耗时统计
    
    使用示例：
        timer = Timer()
        timer.start()
        # ... 执行一些操作 ...
        elapsed = timer.stop()
        print(f"耗时: {elapsed:.2f}秒")
    """
    
    def __init__(self):
        self._start_time = None
        self._end_time = None
    
    def start(self):
        """开始计时"""
        import time
        self._start_time = time.time()
        self._end_time = None
    
    def stop(self) -> float:
        """停止计时并返回耗时（秒）"""
        import time
        self._end_time = time.time()
        
        if self._start_time is None:
            return 0.0
        
        return self._end_time - self._start_time
    
    def elapsed(self) -> float:
        """获取当前已耗时间（不停止计时）"""
        import time
        if self._start_time is None:
            return 0.0
        return time.time() - self._start_time
