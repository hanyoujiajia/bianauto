# 持仓状态管理模块 - 跟踪所有币种的持仓状态
# 状态类型：监控中(monitoring) → 已开仓(active) → 待观察(waiting) → 已完成(completed) / 风控终止(blocked)
# 功能：状态转换、持久化存储、状态恢复、历史记录管理

from datetime import datetime
from typing import Dict, Any, List, Optional
from .config_manager import ConfigManager
from .logger import TradingLogger


class PositionManager:
    """
    持仓状态管理器 - 单例模式
    
    职责：
    - 管理所有币种的交易状态生命周期
    - 记录完整的交易历史（开仓/止损/止盈）
    - 提供状态查询和统计功能
    - 支持系统重启后的状态恢复
    
    状态机说明：
        monitoring（监控中）
            ↓ (价格突破)
        active（已开仓/持仓中）
            ↓ (触发止损)          ↓ (触发止盈)
        waiting（待观察）      completed（已完成）
            ↓ (创新高重新开仓)     （移除列表）
        active（循环）           （归档历史）
            
            ↓ (连续6次止损)
        blocked（风控终止）
    
    使用方式：
        pm = PositionManager()
        pm.update_status("BTCUSDT", "active", entry_price=60050, quantity=0.00166)
        status = pm.get_position_status("BTCUSDT")
    """
    
    _instance = None
    _initialized = False
    
    def __new__(cls):
        """单例模式"""
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance
    
    def __init__(self):
        """初始化持仓管理器"""
        if self._initialized:
            return
        
        self.config = ConfigManager()
        self.logger = TradingLogger()
        
        # 持仓状态缓存 {symbol: position_info}
        self.positions: Dict[str, Dict] = {}
        
        # 交易历史记录
        self.history: List[Dict] = []
        
        # 加载已有数据
        self._load_positions()
        
        self._initialized = True
        self.logger.info("持仓管理器初始化完成", module="position_manager")
    
    def update_status(self, symbol: str, status: str, **kwargs):
        """
        更新币种的持仓状态
        
        参数：
            symbol (str): 币种名称
            status (str): 新状态（monitoring/active/waiting/completed/blocked）
            **kwargs: 其他可选参数：
                - entry_price: 入场价格
                - exit_price: 出场价格
                - quantity: 持仓数量
                - pnl: 盈亏金额
                - reason: 状态变更原因
        
        合法状态转换：
        - monitoring → active (突破开仓)
        - active → waiting (止损后)
        - active → completed (止盈后)
        - waiting → active (创新高重开仓)
        - waiting → blocked (6次止损后)
        - any → monitoring (手动重置)
        """
        valid_statuses = ['monitoring', 'active', 'waiting', 'completed', 'blocked']
        
        if status not in valid_statuses:
            self.logger.error(f"无效的状态值: {status}", module="position_manager")
            return False
        
        old_status = self.positions.get(symbol, {}).get('status', 'unknown')
        
        position_info = {
            "symbol": symbol,
            "status": status,
            "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            **kwargs
        }
        
        if symbol in self.positions:
            position_info["created_at"] = self.positions[symbol].get("created_at", position_info["updated_at"])
        else:
            position_info["created_at"] = position_info["updated_at"]
        
        self.positions[symbol] = position_info
        
        # 同步更新ConfigManager中的币种状态
        self.config.update_coin(symbol, status=status)
        
        # 记录状态变更日志
        self.logger.info(
            f"{symbol} 状态变更: {old_status} → {status}",
            module="position_manager"
        )
        
        # 如果是终止性状态（completed/blocked），添加到历史记录
        if status in ['completed', 'blocked']:
            self._add_to_history(symbol, old_status, status, kwargs.get('reason', ''))
        
        return True
    
    def get_position_status(self, symbol: str) -> Optional[Dict]:
        """
        获取某币种的当前持仓状态
        
        返回值：
            Dict: 持仓信息字典，包含status、entry_price等
                 如果币种不存在则返回None
        """
        return self.positions.get(symbol)
    
    def get_all_positions(self) -> Dict[str, Dict]:
        """获取所有活跃持仓状态"""
        return self.positions.copy()
    
    def get_active_positions(self) -> List[Dict]:
        """
        获取所有活跃状态的持仓（active和waiting）
        
        返回值：
            List[Dict]: 活跃持仓列表
        """
        active_statuses = ['active', 'waiting']
        return [
            pos for pos in self.positions.values() 
            if pos['status'] in active_statuses
        ]
    
    def get_completed_positions(self) -> List[Dict]:
        """获取已完成的持仓（止盈或风控终止）"""
        completed_statuses = ['completed', 'blocked']
        return [
            pos for pos in self.positions.values() 
            if pos['status'] in completed_statuses
        ]
    
    def get_position_statistics(self) -> Dict[str, Any]:
        """
        获取整体持仓统计信息
        
        返回值：
            Dict: {
                total_coins: 总币种数,
                active_count: 活跃持仓数,
                completed_count: 已完成数,
                blocked_count: 被限制数,
                monitoring_count: 监控中数,
                total_pnl: 总盈亏,
                win_rate: 胜率(百分比)
            }
        """
        stats = {
            "total_coins": len(self.positions),
            "monitoring_count": 0,
            "active_count": 0,
            "waiting_count": 0,
            "completed_count": 0,
            "blocked_count": 0,
            "total_pnl": 0.0,
            "win_count": 0,
            "loss_count": 0
        }
        
        for pos in self.positions.values():
            status = pos['status']
            if status == 'monitoring':
                stats["monitoring_count"] += 1
            elif status == 'active':
                stats["active_count"] += 1
            elif status == 'waiting':
                stats["waiting_count"] += 1
            elif status == 'completed':
                stats["completed_count"] += 1
                stats["win_count"] += 1
                stats["total_pnl"] += pos.get('pnl', 0)
            elif status == 'blocked':
                stats["blocked_count"] += 1
                stats["loss_count"] += 1
                stats["total_pnl"] += pos.get('pnl', 0)
        
        total_trades = stats["win_count"] + stats["loss_count"]
        stats["win_rate"] = (stats["win_count"] / total_trades * 100) if total_trades > 0 else 0
        
        return stats
    
    def record_trade(self, symbol: str, trade_type: str, **trade_data):
        """
        记录一笔交易操作到历史
        
        参数：
            symbol: 币种名称
            trade_type: 交易类型 ("open"/"close_stop_loss"/"close_take_profit")
            **trade_data: 交易详情（价格、数量、盈亏等）
        """
        trade_record = {
            "symbol": symbol,
            "type": trade_type,
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            **trade_data
        }
        
        self.history.append(trade_record)
        self.logger.info(
            f"记录交易: {symbol} | 类型:{trade_type} | 详情:{trade_data}",
            module="position_manager"
        )
    
    def get_coin_history(self, symbol: str) -> List[Dict]:
        """获取某币种的所有交易历史"""
        return [h for h in self.history if h['symbol'] == symbol]
    
    def get_recent_history(self, count: int = 20) -> List[Dict]:
        """获取最近的交易历史记录"""
        if len(self.history) <= count:
            return self.history.copy()
        return self.history[-count:]
    
    def reset_position(self, symbol: str):
        """
        重置某币种的持仓状态（回到监控中）
        
        用于：用户手动干预、错误恢复等场景
        """
        if symbol in self.positions:
            del self.positions[symbol]
            self.config.update_coin(symbol, status="monitoring")
            self.logger.info(f"重置 {symbol} 持仓状态为'监控中'", module="position_manager")
    
    def clear_completed_positions(self):
        """清除所有已完成的持仓记录（释放内存）"""
        symbols_to_remove = []
        for symbol, pos in self.positions.items():
            if pos['status'] in ['completed', 'blocked']:
                symbols_to_remove.append(symbol)
        
        for symbol in symbols_to_remove:
            del self.positions[symbol]
        
        self.logger.info(f"清除 {len(symbols_to_remove)} 个已完成持仓记录", module="position_manager")
    
    def _add_to_history(self, symbol: str, old_status: str, new_status: str, reason: str):
        """将终止性状态变更添加到历史记录"""
        history_entry = {
            "symbol": symbol,
            "event": f"{old_status} → {new_status}",
            "reason": reason or ("止盈完成" if new_status == "completed" else "风控触发"),
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "final_state": self.positions.get(symbol, {})
        }
        
        self.history.append(history_entry)
        self.logger.info(
            f"📚 {symbol} 已归档到历史记录 ({old_status}→{new_status})",
            module="position_manager"
        )
    
    def _load_positions(self):
        """从ConfigManager加载已有的币种状态"""
        coins = self.config.get_all_coins()
        
        for coin in coins:
            symbol = coin["symbol"]
            self.positions[symbol] = {
                "symbol": symbol,
                "status": coin.get("status", "monitoring"),
                "entry_price": coin.get("entry_price", 0),
                "current_price": coin.get("current_price", 0),
                "breakthrough_price": coin.get("breakthrough_price", 0),
                "position_size": coin.get("position_size", 0),
                "consecutive_stop_loss": coin.get("consecutive_stop_loss", 0),
                "created_at": coin.get("created_at", ""),
                "updated_at": coin.get("updated_at", "")
            }
        
        self.logger.info(
            f"从配置加载 {len(self.positions)} 个币种的持仓状态",
            module="position_manager"
        )


def get_position_manager() -> PositionManager:
    """获取全局唯一的PositionManager实例"""
    return PositionManager()
