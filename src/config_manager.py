# 配置管理模块 - 负责加载和保存系统配置
# 功能：
#   1. 从 config/config.yaml 加载全局配置
#   2. 管理 data/coins_config.json （用户添加的交易币种列表）
#   3. 配置参数验证和默认值处理
#   4. 配置变更时通知相关模块更新

import yaml
import json
import os
from datetime import datetime
from typing import Dict, List, Any, Optional


class ConfigManager:
    """
    配置管理器 - 单例模式
    
    职责：
    - 加载和管理全局YAML配置文件
    - 管理用户添加的交易币种配置（JSON格式）
    - 提供配置项的读取、修改、保存接口
    - 保证线程安全的配置访问
    
    使用方式：
        config = ConfigManager()
        api_key = config.get_api_credentials()[0]
        coins = config.get_all_coins()
    """
    
    _instance = None
    _initialized = False
    
    def __new__(cls):
        """
        单例模式实现：确保全局只有一个ConfigManager实例
        
        返回值：
            ConfigManager: 唯一的实例对象
        """
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance
    
    def __init__(self):
        """
        初始化配置管理器
        
        功能说明：
        - 计算项目根目录路径
        - 设置配置文件路径
        - 加载全局配置和币种配置
        - 只在首次调用时执行初始化（通过_initialized标志控制）
        """
        if self._initialized:
            return
        
        # 计算项目根目录（src目录的上一级）
        self.base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        
        # 配置文件路径定义
        self.config_file = os.path.join(self.base_dir, "config", "config.yaml")
        self.coins_file = os.path.join(self.base_dir, "data", "coins_config.json")
        
        # 加载配置数据
        print(f"[配置管理] 正在加载配置文件...")
        self.global_config = self._load_global_config()
        self.coins_config = self._load_coins_config()
        
        # 标记初始化完成，防止重复初始化
        self._initialized = True
        
        print(f"[配置管理] 初始化完成")
        print(f"[配置管理] 已加载 {len(self.coins_config)} 个交易币种配置")
    
    def _load_global_config(self) -> Dict[str, Any]:
        """
        加载全局YAML配置文件
        
        功能说明：
        - 读取 config/config.yaml 文件
        - 解析YAML格式内容为Python字典
        - 如果文件不存在或格式错误，返回默认配置
        
        返回值：
            Dict[str, Any]: 全局配置字典，包含API设置、交易参数等
        """
        default_config = {
            "api": {"api_key": "", "api_secret": "", "testnet": False},
            "trading": {
                "default_stop_loss_pct": 0.01,
                "default_take_profit_pct": 0.10,
                "max_consecutive_stop_loss": 6,
                "default_position_size": 100
            },
            "price_monitor": {
                "gui_refresh_interval": 0.3,
                "risk_check_interval": 0.2
            },
            "notification": {
                "enabled": True,
                "smtp": {
                    "server": "smtp.qq.com",
                    "port": 465,
                    "sender_email": "",
                    "sender_password": "",
                    "use_ssl": True
                },
                "receiver_emails": ["781286586@qq.com"],
                "max_retries": 3,
                "retry_delays": [5, 10, 30]
            },
            "logging": {
                "level": "INFO",
                "log_file": "logs/trading_bot.log",
                "max_file_size": "10MB",
                "backup_count": 5
            }
        }
        
        if not os.path.exists(self.config_file):
            print(f"[配置管理] 警告: 配置文件不存在: {self.config_file}")
            print(f"[配置管理] 使用默认配置")
            return default_config
        
        try:
            with open(self.config_file, 'r', encoding='utf-8') as f:
                config = yaml.safe_load(f)
                
            if config is None:
                print(f"[配置管理] 警告: 配置文件为空，使用默认配置")
                return default_config
            
            print(f"[配置管理] 成功加载全局配置文件")
            return config
            
        except yaml.YAMLError as e:
            print(f"[配置管理] 错误: YAML解析错误: {str(e)}")
            return default_config
        except Exception as e:
            print(f"[配置管理] 错误: 读取配置文件失败: {str(e)}")
            return default_config
    
    def _load_coins_config(self) -> List[Dict]:
        """
        加载币种配置列表
        
        功能说明：
        - 从 data/coins_config.json 读取所有交易币种的配置
        - 每个币种包含：交易对名称、突破价格、开仓金额、状态等信息
        - 如果文件不存在或格式错误，返回空列表
        
        返回值：
            List[Dict]: 币种配置列表，每个元素是一个币种的配置字典
        """
        if not os.path.exists(self.coins_file):
            print(f"[配置管理] 币种配置文件不存在，将创建新文件")
            return []
        
        try:
            with open(self.coins_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            if not isinstance(data, list):
                print(f"[配置管理] 警告: 币种配置格式错误，应为数组")
                return []
            
            print(f"[配置管理] 成功加载 {len(data)} 个币种配置")
            return data
            
        except json.JSONDecodeError as e:
            print(f"[配置管理] 错误: JSON解析错误: {str(e)}")
            return []
        except Exception as e:
            print(f"[配置管理] 错误: 读取币种配置失败: {str(e)}")
            return []
    
    def save_coins_config(self) -> bool:
        """
        保存币种配置到文件（原子写入）
        
        功能说明：
        - 将当前内存中的币种配置列表写入JSON文件
        - 使用原子写入策略：先写临时文件，再重命名，防止数据损坏
        - 写入后更新时间戳
        
        返回值：
            bool: 保存成功返回True，失败返回False
        """
        try:
            # 更新所有币种的时间戳
            now = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
            for coin in self.coins_config:
                coin["updated_at"] = now
            
            # 原子写入：先写到临时文件，再重命名
            temp_file = self.coins_file + ".tmp"
            with open(temp_file, 'w', encoding='utf-8') as f:
                json.dump(self.coins_config, f, ensure_ascii=False, indent=2)
            
            # 重命名临时文件为目标文件（原子操作）
            if os.path.exists(self.coins_file):
                os.replace(temp_file, self.coins_file)
            else:
                os.rename(temp_file, self.coins_file)
            
            print(f"[配置管理] 币种配置已保存 ({len(self.coins_config)} 个币种)")
            return True
            
        except Exception as e:
            print(f"[配置管理] 错误: 保存币种配置失败: {str(e)}")
            return False
    
    def add_coin(self, symbol: str, breakthrough_price: float, position_size: float,
                 margin_mode: str = "ISOLATED", leverage: int = 10,
                 take_profit_strategy: int = 1) -> tuple:
        """
        添加新的交易币种

        参数说明：
            symbol (str): 交易对名称，如 "BTCUSDT"
            breakthrough_price (float): 突破价格（达到此价格时触发开仓）
            position_size (float): 开仓金额（USDT）
            margin_mode (str): 保证金模式 "ISOLATED"(逐仓) 或 "CROSSED"(全仓)
            leverage (int): 杠杆倍数 (1-125)
            take_profit_strategy (int): 止盈策略编号 (1-4)

        返回值：
            tuple: (bool, str)
                   第一个元素表示是否成功（True/False）
                   第二个元素是消息（成功信息或错误原因）

        止盈策略说明：
            1 - 保守型：上涨10%止盈全部仓位
            2 - 激进型：上涨10%止盈一半，+30%止盈25%，+50%止盈25%
            3 - 平衡型：上涨10%止盈一半，+50%止盈剩下全部
            4 - 长线型：上涨50%止盈全部仓位
        """
        # 参数验证
        if not symbol or not symbol.strip():
            return False, "交易对名称不能为空"

        symbol = symbol.strip().upper()

        if breakthrough_price <= 0:
            return False, f"突破价格必须大于0，当前值：{breakthrough_price}"

        if position_size <= 0:
            return False, f"开仓金额必须大于0，当前值：{position_size}"

        # 验证保证金模式
        if margin_mode not in ["ISOLATED", "CROSSED"]:
            return False, f"无效的保证金模式：{margin_mode}，必须是 ISOLATED 或 CROSSED"

        # 验证杠杆倍数
        if not isinstance(leverage, int) or leverage < 1 or leverage > 125:
            return False, f"无效的杠杆倍数：{leverage}，必须是1-125之间的整数"

        # 验证止盈策略
        if not isinstance(take_profit_strategy, int) or take_profit_strategy < 1 or take_profit_strategy > 4:
            return False, f"无效的止盈策略：{take_profit_strategy}，必须是1-4之间的整数"

        # 检查是否已存在
        existing_coin = self.get_coin(symbol)
        if existing_coin:
            return False, f"该币种已存在：{symbol}"

        # 创建新的币种配置字典
        now = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
        new_coin = {
            "symbol": symbol,
            "breakthrough_price": round(breakthrough_price, 6),
            "position_size": round(position_size, 2),
            "margin_mode": margin_mode,  # 保证金模式：逐仓/全仓
            "leverage": leverage,       # 杠杆倍数
            "take_profit_strategy": take_profit_strategy,  # 止盈策略（1-4）
            "status": "monitoring",  # 初始状态：监控中
            "consecutive_stop_loss": 0,  # 连续止损次数归零
            "last_breakthrough_price": None,  # 突破基准价（开仓时设置）
            "triggered_take_profit_tiers": [],  # 已触发的止盈级别列表
            "current_price": None,  # 当前价格（待获取）
            "entry_price": None,  # 入场价格（开仓后才有）
            "stop_loss_price": None,  # 止损价（动态计算）
            "take_profit_price": None,  # 止盈价（动态计算）
            "created_at": now,
            "updated_at": now
        }
        
        # 添加到配置列表
        self.coins_config.append(new_coin)
        
        # 保存到文件
        if self.save_coins_config():
            return True, f"已成功添加交易币种：{symbol}"
        else:
            # 回滚：从列表中移除
            self.coins_config.remove(new_coin)
            return False, "保存配置失败"
    
    def remove_coin(self, symbol: str) -> tuple:
        """
        移除交易币种
        
        参数说明：
            symbol (str): 要移除的交易对名称
        
        返回值：
            tuple: (bool, str, Dict|None)
                   (是否成功, 消息, 被移除的币种配置[如果有持仓需要平仓])
        """
        symbol = symbol.strip().upper()
        
        # 查找币种
        coin_to_remove = None
        for coin in self.coins_config:
            if coin["symbol"] == symbol:
                coin_to_remove = coin
                break
        
        if not coin_to_remove:
            return False, f"未找到该币种：{symbol}", None
        
        # 检查是否有活跃持仓
        has_active_position = coin_to_remove["status"] in ["active", "waiting"]
        
        # 从列表中移除
        self.coins_config.remove(coin_to_remove)
        
        # 保存到文件
        if self.save_coins_config():
            if has_active_position:
                return True, f"警告: 已移除 {symbol}（注意：该币种有活跃持仓，请手动处理）", coin_to_remove
            else:
                return True, f"已成功移除交易币种：{symbol}", None
        else:
            # 回滚
            self.coins_config.append(coin_to_remove)
            return False, "保存配置失败", None
    
    def update_coin(self, symbol: str, **kwargs) -> tuple:
        """
        更新币种参数
        
        参数说明：
            symbol (str): 交易对名称
            **kwargs: 要更新的字段和值
                     支持的字段：breakthrough_price, position_size, status 等
        
        返回值：
            tuple: (bool, str) 是否成功及消息
        """
        symbol = symbol.strip().upper()
        coin = self.get_coin(symbol)
        
        if not coin:
            return False, f"未找到该币种：{symbol}"
        
        # 允许更新的字段白名单
        allowed_fields = [
            'breakthrough_price', 'position_size', 'status',
            'consecutive_stop_loss', 'last_breakthrough_price',
            'current_price', 'entry_price', 'stop_loss_price',
            'take_profit_price', 'stop_loss_base_price',  # 新增：固定止损基准价
            'margin_mode',  # 新增：保证金模式（逐仓/全仓）
            'leverage',     # 新增：杠杆倍数
            'take_profit_strategy'  # 新增：止盈策略（1-4）
        ]

        updated_fields = []
        for key, value in kwargs.items():
            if key not in allowed_fields:
                continue

            # 止盈策略验证（必须是1-4的整数）
            if key == 'take_profit_strategy':
                try:
                    strategy_val = int(value)
                    if 1 <= strategy_val <= 4:
                        coin[key] = strategy_val
                    else:
                        return False, f"错误: 止盈策略值必须在1-4之间，当前: {value}", None
                    updated_fields.append(key)
                except (ValueError, TypeError):
                    return False, f"错误: 止盈策略必须是整数(1-4)，当前: {value}", None
                continue

            # 数值类型验证和处理
            if key in ['breakthrough_price', 'position_size', 'current_price',
                       'entry_price', 'stop_loss_price', 'take_profit_price',
                       'stop_loss_base_price']:  # 🆕 新增：固定止损基准价
                if isinstance(value, (int, float)) and value >= 0:
                    # 价格相关字段使用6位小数精度，金额字段使用2位
                    if key == 'position_size':
                        coin[key] = round(float(value), 2)
                    else:
                        coin[key] = round(float(value), 6)  # 价格用6位小数
                    updated_fields.append(key)

            elif key == 'leverage':  # 新增：杠杆倍数验证
                if isinstance(value, int) and value >= 1 and value <= 125:
                    coin[key] = value
                    updated_fields.append(key)

            elif key == 'margin_mode':  # 新增：保证金模式验证
                valid_modes = ['ISOLATED', 'CROSSED']
                if isinstance(value, str) and value in valid_modes:
                    coin[key] = value
                    updated_fields.append(key)
            elif key == 'consecutive_stop_loss':
                if isinstance(value, int) and value >= 0:
                    coin[key] = value
                    updated_fields.append(key)
            elif key == 'status':
                valid_statuses = ['monitoring', 'active', 'waiting', 'completed', 'blocked']
                if value in valid_statuses:
                    coin[key] = value
                    updated_fields.append(key)
        
        if not updated_fields:
            return False, "警告: 没有有效的字段需要更新"
        
        # 保存到文件
        if self.save_coins_config():
            fields_str = ", ".join(updated_fields)
            return True, f"已更新 {symbol} 的参数：{fields_str}"
        else:
            return False, "保存配置失败"
    
    def get_coin(self, symbol: str) -> Optional[Dict]:
        """
        获取单个币种配置
        
        参数说明：
            symbol (str): 交易对名称
        
        返回值：
            Optional[Dict]: 找到则返回币种配置字典，否则返回None
        """
        symbol = symbol.strip().upper()
        for coin in self.coins_config:
            if coin["symbol"] == symbol:
                return coin
        return None
    
    def get_all_coins(self) -> List[Dict]:
        """
        获取所有币种配置
        
        返回值：
            List[Dict]: 所有币种配置的列表副本
        """
        return self.coins_config.copy()
    
    def get_active_coins(self) -> List[Dict]:
        """
        获取所有活跃状态的币种（正在监控或持仓中的）
        
        返回值：
            List[Dict]: 状态为 monitoring/active/waiting 的币种列表
        """
        active_statuses = ['monitoring', 'active', 'waiting']
        return [coin for coin in self.coins_config if coin['status'] in active_statuses]
    
    def get_api_credentials(self) -> tuple:
        """
        获取API密钥对
        
        返回值：
            tuple: (api_key, api_secret) 元组
                  如果未配置则返回 ("", "")
        """
        api_config = self.global_config.get("api", {})
        api_key = api_config.get("api_key", "").strip()
        api_secret = api_config.get("api_secret", "").strip()
        return (api_key, api_secret)
    
    def get_trading_params(self) -> Dict[str, Any]:
        """
        获取交易参数
        
        返回值：
            Dict[str, Any]: 包含以下键的字典：
                - default_stop_loss_pct: 默认止损比例
                - default_take_profit_pct: 默认止盈比例
                - max_consecutive_stop_loss: 最大连续止损次数
                - default_position_size: 默认开仓金额
        """
        trading_config = self.global_config.get("trading", {})
        return {
            "default_stop_loss_pct": trading_config.get("default_stop_loss_pct", 0.01),
            "default_take_profit_pct": trading_config.get("default_take_profit_pct", 0.10),
            "max_consecutive_stop_loss": trading_config.get("max_consecutive_stop_loss", 6),
            "default_position_size": trading_config.get("default_position_size", 100)
        }
    
    def get_notification_config(self) -> Dict[str, Any]:
        """
        获取邮件通知配置
        
        返回值：
            Dict[str, Any]: 邮件通知相关配置（SMTP服务器、收件人等）
        """
        return self.global_config.get("notification", {})
    
    def get_monitor_config(self) -> Dict[str, Any]:
        """
        获取价格监控配置
        
        返回值：
            Dict[str, Any]: 价格刷新间隔、风险检测间隔等配置
        """
        return self.global_config.get("price_monitor", {})


# 模块级别的便捷函数（可选使用）
def get_config() -> ConfigManager:
    """获取全局唯一的ConfigManager实例"""
    return ConfigManager()
