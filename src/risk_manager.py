# 风险管理模块 - 止损止盈计算与触发逻辑
# 功能：
#   1. 动态止损止盈价格计算（基于突破价格基准）
#   2. 连续止损计数与风控限制（默认最多6次）
#   3. 止盈后重置止损计数
#   4. 风控触发时停止币种交易
#   5. 支持4种止盈策略（保守型/激进型/平衡型/长线型）

from datetime import datetime
from typing import Dict, Any, Tuple
from .config_manager import ConfigManager
from .logger import TradingLogger


class RiskManager:
    """
    风险管理器 - 核心风控逻辑
    
    职责：
    - 根据当前价格和基准价格计算止损/止盈线
    - 检测是否触发止损或止盈条件（支持4种止盈策略）
    - 管理连续止损次数（达到上限则触发风控）
    - 提供完整的风险状态报告
    
    止盈策略说明：
    - 策略1：上涨10%止盈全部仓位（保守型）
    - 策略2：上涨10%止盈一半，+30%止盈25%，+50%止盈25%（激进型三级阶梯）
    - 策略3：上涨10%止盈一半，+50%止盈剩下全部（平衡型两级阶梯）
    - 策略4：上涨50%止盈全部仓位（长线持有型）
    
    规则说明：
    - 止损线 = 突破基准价 × (1 - 止损比例)  默认1%
    - 连续止损 ≥ 6次 → 触发风控，停止该币种交易
    - 止盈成功 → 重置连续止损计数为0
    """
    
    # 止盈策略配置表
    TAKE_PROFIT_STRATEGIES = {
        1: {
            "name": "保守型",
            "tiers": [
                {"threshold_pct": 10, "close_ratio": 1.0, "name": "一级止盈(+10%)"}
            ]
        },
        2: {
            "name": "激进型",
            "tiers": [
                {"threshold_pct": 10, "close_ratio": 0.5, "name": "一级止盈(+10%)"},
                {"threshold_pct": 30, "close_ratio": 0.5, "name": "二级止盈(+30%)"},
                {"threshold_pct": 50, "close_ratio": 1.0, "name": "三级止盈(+50%)"}
            ]
        },
        3: {
            "name": "平衡型",
            "tiers": [
                {"threshold_pct": 10, "close_ratio": 0.5, "name": "一级止盈(+10%)"},
                {"threshold_pct": 50, "close_ratio": 1.0, "name": "二级止盈(+50%)"}
            ]
        },
        4: {
            "name": "长线型",
            "tiers": [
                {"threshold_pct": 50, "close_ratio": 1.0, "name": "一级止盈(+50%)"}
            ]
        }
    }
    
    def __init__(self):
        """初始化风险管理器"""
        self.config = ConfigManager()
        self.logger = TradingLogger()
        
        # 从配置读取参数
        trading_params = self.config.get_trading_params()
        self.default_stop_loss_pct = trading_params["default_stop_loss_pct"]
        self.default_take_profit_pct = trading_params["default_take_profit_pct"]
        self.max_consecutive_stop_loss = trading_params["max_consecutive_stop_loss"]
        
        self.logger.info(
            f"风控初始化 | 止损:{self.default_stop_loss_pct*100}% | "
            f"止盈:{self.default_take_profit_pct*100}% | 最大止损次数:{self.max_consecutive_stop_loss}",
            module="risk_manager"
        )
    
    def calculate_stop_loss_price(self, breakthrough_price: float, stop_loss_pct: float = None) -> float:
        """
        计算止损价格
        
        参数：
            breakthrough_price (float): 突破基准价格
            stop_loss_pct (float): 止损比例（可选，默认使用全局配置的1%）
        
        返回值：
            float: 止损价格（保留6位小数）
        
        计算公式：止损价 = 基准价 × (1 - 止损比例)
        """
        if stop_loss_pct is None:
            stop_loss_pct = self.default_stop_loss_pct
        
        stop_loss_price = breakthrough_price * (1 - stop_loss_pct)
        return round(stop_loss_price, 6)
    
    def calculate_take_profit_price(self, breakthrough_price: float, take_profit_pct: float = None) -> float:
        """
        计算止盈价格
        
        参数：
            breakthrough_price (float): 突破基准价格
            take_profit_pct (float): 止盈比例（可选，默认使用全局配置的10%）
        
        返回值：
            float: 止盈价格（保留6位小数）
        
        计算公式：止盈价 = 基准价 × (1 + 止盈比例)
        """
        if take_profit_pct is None:
            take_profit_pct = self.default_take_profit_pct
        
        take_profit_price = breakthrough_price * (1 + take_profit_pct)
        return round(take_profit_price, 6)
    
    def check_stop_loss(self, symbol: str, current_price: float) -> Tuple[bool, Dict]:
        """
        检查是否触发止损条件

        止损价格计算规则：
        - 基于当前持仓周期的最高突破价格计算
        - 首次开仓: 使用配置的 breakthrough_price (如$100)
        - 止损后重开仓: 使用上次的历史最高价 (如$105)
        - 止损线 = 当前基准价 × (1 - 止损比例)
        - 同一持仓周期内止损线固定不变

        参数：
            symbol (str): 币种名称（如 "BTCUSDT"）
            current_price (float): 当前市场价格

        返回值：
            Tuple[bool, Dict]:
                - 第一个元素：是否应该触发止损（True/False）
                - 第二个元素：详细信息字典
        """
        coin = self.config.get_coin(symbol)
        if not coin or coin["status"] not in ["active", "waiting"]:
            return False, {}

        # 获取用于计算止损线的基准价格
        # ⚠️ 重要：使用固定的止损基准价（stop_loss_base_price），而不是会随新高更新的 last_breakthrough_price
        # 这样确保同一持仓周期内止损线固定不变，不会因为价格上涨而上移

        # 优先级：stop_loss_base_price (固定) > breakthrough_price (配置) > entry_price (入场)
        base_price = coin.get("stop_loss_base_price") or \
                   coin.get("breakthrough_price") or \
                   coin.get("entry_price") or 0

        if base_price <= 0:
            return False, {"error": "无效的基准价格", "symbol": symbol}

        stop_loss_price = self.calculate_stop_loss_price(base_price)

        # 判断是否达到止损条件
        should_stop_loss = current_price <= stop_loss_price

        # 构建返回信息字典
        info = {
            "symbol": symbol,
            "current_price": current_price,
            "base_price": base_price,
            "stop_loss_price": stop_loss_price,
            "stop_loss_pct": self.default_stop_loss_pct * 100,
            "consecutive_stop_loss": coin.get("consecutive_stop_loss", 0),
            "should_trigger": should_stop_loss
        }
        
        if should_stop_loss:
            self.logger.warning(
                f"[止损] {symbol} 触发止损条件！| 当前:${current_price:.6f} ≤ 止损线:${stop_loss_price:.6f} | "
                f"累计止损: {info['consecutive_stop_loss']+1}/{self.max_consecutive_stop_loss}",
                module="risk_manager"
            )
        else:
            if stop_loss_price > 0:
                distance_pct = ((current_price / stop_loss_price) - 1) * 100
                self.logger.debug(
                    f"{symbol} 未触发止损 | 当前:${current_price:.6f} | 止损线:${stop_loss_price:.6f} | 距离:{distance_pct:+.2f}%",
                    module="risk_manager"
                )
            else:
                self.logger.debug(
                    f"{symbol} 未触发止损 | 当前:${current_price:.6f} | 止损线:无效(基准价=0)",
                    module="risk_manager"
                )
        
        return should_stop_loss, info
    
    def check_take_profit(self, symbol: str, current_price: float) -> Tuple[bool, Dict]:
        """
        检查是否触发止盈条件（支持4种止盈策略）
        
        参数：
            symbol (str): 币种名称
            current_price (float): 当前市场价格
        
        返回值：
            Tuple[bool, Dict]: (是否触发止盈, 详细信息字典)
                info 包含：
                    - triggered_tier: 触发的级别编号（1/2/3）
                    - close_ratio: 应该平仓的比例（0.5=50%, 1.0=100%）
                    - strategy: 当前使用的策略编号
                    - tier_name: 级别名称描述
                    - threshold_pct: 触发阈值百分比
                    - remaining_tiers: 剩余未触发的级别列表
        
        止盈策略说明：
            - 策略1（保守型）：+10% 止盈全部仓位
            - 策略2（激进型）：+10%→50%, +30%→50%, +50%→100%（三级阶梯）
            - 策略3（平衡型）：+10%→50%, +50%→100%（两级阶梯）
            - 策略4（长线型）：+50% 止盈全部仓位
        """
        coin = self.config.get_coin(symbol)
        if not coin or coin["status"] != "active":
            return False, {}
        
        breakthrough_price = coin.get("last_breakthrough_price", coin["breakthrough_price"])

        if not breakthrough_price or breakthrough_price <= 0:
            self.logger.warning(
                f"{symbol} 止盈检查跳过 | 原因:突破价格无效(breakthrough_price={breakthrough_price})",
                module="risk_manager"
            )
            return False, {}
        
        # 获取当前币种的止盈策略（默认使用策略1）
        take_profit_strategy = coin.get("take_profit_strategy", 1)
        if take_profit_strategy not in self.TAKE_PROFIT_STRATEGIES:
            self.logger.warning(
                f"{symbol} 止盈策略无效({take_profit_strategy})，使用默认策略1",
                module="risk_manager"
            )
            take_profit_strategy = 1
        
        # 获取已触发的止盈级别（用于多级策略追踪）
        triggered_tiers = coin.get("triggered_take_profit_tiers", [])
        
        strategy_config = self.TAKE_PROFIT_STRATEGIES[take_profit_strategy]
        
        # 计算当前涨幅百分比
        profit_pct = ((current_price / breakthrough_price) - 1) * 100
        
        # 遍历该策略的所有级别，检查是否触发
        for idx, tier in enumerate(strategy_config["tiers"], 1):
            tier_num = idx
            
            # 如果该级别已经触发过，跳过
            if tier_num in triggered_tiers:
                continue
            
            # 检查是否达到该级别的阈值
            if profit_pct >= tier["threshold_pct"]:
                info = {
                    "symbol": symbol,
                    "current_price": current_price,
                    "breakthrough_price": breakthrough_price,
                    "take_profit_price": round(breakthrough_price * (1 + tier["threshold_pct"] / 100), 6),
                    "profit_pct": profit_pct,
                    "threshold_pct": tier["threshold_pct"],
                    "close_ratio": tier["close_ratio"],
                    "strategy": take_profit_strategy,
                    "strategy_name": strategy_config["name"],
                    "triggered_tier": tier_num,
                    "tier_name": tier["name"],
                    "should_trigger": True,
                    "remaining_tiers": [
                        t["name"] for i, t in enumerate(strategy_config["tiers"], 1)
                        if i > tier_num and i not in triggered_tiers
                    ]
                }
                
                self.logger.success(
                    f"[止盈] {symbol} 触发{tier['name']} | 当前:${current_price:.6f} | "
                    f"收益率:+{profit_pct:.2f}% | 平仓比例:{tier['close_ratio']*100:.0f}% | "
                    f"策略:{strategy_config['name']}(#{take_profit_strategy})",
                    module="risk_manager"
                )
                
                return True, info
        
        # 未触发任何级别
        next_threshold = None
        for tier in strategy_config["tiers"]:
            tier_num_check = strategy_config["tiers"].index(tier) + 1
            if tier_num_check not in triggered_tiers:
                next_threshold = tier["threshold_pct"]
                break
        
        info = {
            "symbol": symbol,
            "current_price": current_price,
            "breakthrough_price": breakthrough_price,
            "profit_pct": profit_pct,
            "strategy": take_profit_strategy,
            "strategy_name": strategy_config["name"],
            "should_trigger": False,
            "next_threshold": next_threshold,
            "distance_to_next": (next_threshold - profit_pct) if next_threshold else 0
        }
        
        if next_threshold:
            self.logger.debug(
                f"{symbol} 未触发止盈 | 收益:+{profit_pct:.2f}% | 下一级:{next_threshold}% | "
                f"距离:{info['distance_to_next']:.2f}%",
                module="risk_manager"
            )
        
        return False, info
    
    def increment_stop_loss_count(self, symbol: str) -> int:
        """
        增加连续止损计数（在执行止损操作后调用）
        
        参数：
            symbol (str): 币种名称
        
        返回值：
            int: 增加后的止损次数
        """
        coin = self.config.get_coin(symbol)
        if not coin:
            return 0
        
        current_count = coin.get("consecutive_stop_loss", 0)
        new_count = current_count + 1
        
        # 更新配置文件中的止损计数
        self.config.update_coin(symbol, consecutive_stop_loss=new_count)
        
        self.logger.warning(
            f"{symbol} 止损计数更新: {current_count} → {new_count}/{self.max_consecutive_stop_loss}",
            module="risk_manager"
        )
        
        return new_count
    
    def reset_stop_loss_count(self, symbol: str):
        """
        重置止损计数（在止盈成功后调用）
        
        功能说明：
        当某币种成功止盈后，说明之前的亏损已经挽回，
        因此将连续止损计数归零，给该币种重新开始的机会。
        """
        coin = self.config.get_coin(symbol)
        if coin and coin.get("consecutive_stop_loss", 0) > 0:
            old_count = coin["consecutive_stop_loss"]
            self.config.update_coin(symbol, consecutive_stop_loss=0)
            self.logger.info(
                f"{symbol} 止损计数重置: {old_count} → 0 (止盈成功)",
                module="risk_manager"
            )
    
    def record_triggered_tier(self, symbol: str, tier_num: int):
        """
        记录已触发的止盈级别（多级策略追踪用）
        
        参数：
            symbol (str): 币种名称
            tier_num (int): 触发的级别编号（1/2/3）
        """
        coin = self.config.get_coin(symbol)
        if not coin:
            return
        
        triggered_tiers = coin.get("triggered_take_profit_tiers", [])
        if tier_num not in triggered_tiers:
            triggered_tiers.append(tier_num)
            self.config.update_coin(symbol, triggered_take_profit_tiers=triggered_tiers)
            self.logger.info(
                f"{symbol} 记录止盈级别: {tier_num} | 已触发级别: {triggered_tiers}",
                module="risk_manager"
            )
    
    def reset_triggered_tiers(self, symbol: str):
        """
        重置已触发的止盈级别（仓位完全平仓后调用）
        
        功能说明：
        当某币种的仓位完全平仓后（无论是止盈还是止损），
        清空已触发的止盈级别记录，为下一轮交易做准备。
        """
        coin = self.config.get_coin(symbol)
        if coin and coin.get("triggered_take_profit_tiers"):
            old_tiers = coin["triggered_take_profit_tiers"]
            self.config.update_coin(symbol, triggered_take_profit_tiers=[])
            self.logger.info(
                f"{symbol} 重置止盈级别记录: {old_tiers} → []",
                module="risk_manager"
            )
    
    def check_risk_limit(self, symbol: str) -> Tuple[bool, str]:
        """
        检查是否达到风控限制（连续止损次数上限）
        
        参数：
            symbol (str): 币种名称
        
        返回值：
            Tuple[bool, str]: 
                - 第一个元素：是否触发风控限制（True=应停止该币种交易）
                - 第二个元素：原因描述字符串
        """
        coin = self.config.get_coin(symbol)
        if not coin:
            return False, ""
        
        consecutive_loss = coin.get("consecutive_stop_loss", 0)
        
        if consecutive_loss >= self.max_consecutive_stop_loss:
            reason = (
                f"[风控] {symbol} 已达最大连续止损次数 ({consecutive_loss}/{self.max_consecutive_stop_loss})，"
                f"触发风控保护机制，自动停止该币种交易"
            )
            self.logger.critical(reason, module="risk_manager")
            return True, reason
        
        return False, ""
    
    def update_breakthrough_price(self, symbol: str, new_breakthrough_price: float):
        """
        更新突破基准价格（创新高后调用）
        
        功能说明：
        当止损后的币种价格创出新高时，更新突破基准价格为新的高点，
        以此作为新的止损/止盈计算基准。
        
        参数：
            symbol (str): 币种名称
            new_breakthrough_price (float): 新的突破基准价格
        """
        self.config.update_coin(
            symbol,
            last_breakthrough_price=round(new_breakthrough_price, 6),
            breakthrough_price=round(new_breakthrough_price, 6)
        )
        self.logger.info(
            f"{symbol} 更新突破基准价: ${new_breakthrough_price:.6f}",
            module="risk_manager"
        )
    
    def get_risk_status(self, symbol: str) -> Dict[str, Any]:
        """
        获取某币种的完整风险状态报告
        
        参数：
            symbol (str): 币种名称
        
        返回值：
            Dict[str, Any]: 包含以下信息的字典：
                - symbol: 币种名称
                - status: 当前状态
                - breakthrough_price: 突破基准价
                - current_price: 当前价格
                - stop_loss_price: 止损线价格
                - take_profit_prices: 各级别止盈线价格列表
                - consecutive_stop_loss: 连续止损次数
                - max_allowed_stop_loss: 最大允许止损次数
                - distance_to_stop_loss: 距离止损线的百分比
                - distance_to_next_tp: 距离下一级止盈线的百分比
                - triggered_tiers: 已触发的止盈级别
                - take_profit_strategy: 当前使用的止盈策略
        """
        coin = self.config.get_coin(symbol)
        if not coin:
            return {}
        
        breakthrough_price = coin.get("last_breakthrough_price", coin["breakthrough_price"])
        current_price = coin.get("current_price", 0)
        
        # 获取止盈策略配置
        take_profit_strategy = coin.get("take_profit_strategy", 1)
        strategy_config = self.TAKE_PROFIT_STRATEGIES.get(take_profit_strategy, self.TAKE_PROFIT_STRATEGIES[1])
        
        # 计算各级别止盈价格
        take_profit_prices = []
        for tier in strategy_config["tiers"]:
            tp_price = round(breakthrough_price * (1 + tier["threshold_pct"] / 100), 6)
            take_profit_prices.append({
                "tier_name": tier["name"],
                "price": tp_price,
                "threshold_pct": tier["threshold_pct"],
                "close_ratio": tier["close_ratio"]
            })
        
        # 获取已触发的级别
        triggered_tiers = coin.get("triggered_take_profit_tiers", [])
        
        # 找到下一个未触发的级别
        next_tp_distance = 0
        for idx, tier in enumerate(strategy_config["tiers"], 1):
            if idx not in triggered_tiers:
                next_tp_threshold = tier["threshold_pct"]
                if current_price > 0:
                    profit_pct = ((current_price / breakthrough_price) - 1) * 100
                    next_tp_distance = next_tp_threshold - profit_pct
                break
        
        status = {
            "symbol": symbol,
            "status": coin["status"],
            "breakthrough_price": breakthrough_price,
            "current_price": current_price,
            "stop_loss_price": self.calculate_stop_loss_price(breakthrough_price),
            "take_profit_prices": take_profit_prices,
            "consecutive_stop_loss": coin.get("consecutive_stop_loss", 0),
            "max_allowed_stop_loss": self.max_consecutive_stop_loss,
            "distance_to_stop_loss": 0,
            "distance_to_next_tp": next_tp_distance,
            "triggered_tiers": triggered_tiers,
            "take_profit_strategy": take_profit_strategy,
            "strategy_name": strategy_config["name"]
        }
        
        if current_price > 0:
            status["distance_to_stop_loss"] = ((current_price / status["stop_loss_price"]) - 1) * 100
        
        return status
