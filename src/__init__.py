# 币安永续合约半自动化量化交易系统 - 核心源代码包
# 
# 模块说明:
#   config_manager.py  - 配置管理（YAML/JSON加载、币种CRUD）
#   logger.py          - 日志系统（双输出：文件+GUI）
#   price_monitor.py   - 价格监控（双线程架构）
#   trading_engine.py  - 交易执行引擎（开仓/平仓）
#   risk_manager.py    - 风险管理（止损止盈/6次风控）
#   notifier.py        - 邮件通知系统（4种模板）
#   position_manager.py- 持仓状态管理（状态机、历史记录）
#   main.py            - 主程序入口
#   utils.py           - 工具函数库
#
# 使用方式:
#   from src import ConfigManager, TradingLogger, TradingEngine
#   或者: python src/main.py

__version__ = "1.0.0"
__author__ = "Binance Trading Bot"
__description__ = "币安永续合约半自动化量化交易系统"

# 定义公开API（方便 from src import * 使用）
__all__ = [
    'ConfigManager',
    'TradingLogger',
    'PriceMonitor',
    'TradingEngine',
    'RiskManager',
    'EmailNotifier',
    'PositionManager'
]
