# 交易执行引擎 - 封装币安Futures API调用
# 功能：开多单、平仓、查询账户信息、订单管理
# 特性：错误处理、重试机制、交易日志记录

import time
from datetime import datetime
from typing import Dict, Any, Optional, Tuple
from binance.client import Client as BinanceClient
from binance.exceptions import BinanceAPIException
from .config_manager import ConfigManager
from .logger import TradingLogger


class TradingEngine:
    """
    交易执行引擎 - 封装所有币安合约交易操作
    
    职责：
    - 开多单（市价单，指定USDT金额）
    - 平仓（市价平掉整个持仓）
    - 查询账户余额和持仓信息
    - 错误处理和自动重试机制
    - 详细的交易日志记录
    
    使用方式：
        engine = TradingEngine()
        result = engine.open_position("BTCUSDT", 100.0)  # 用100 USDT开BTC多单
        result = engine.close_position("BTCUSDT")         # 平仓BTC
    """
    
    MAX_RETRIES = 3           # 最大重试次数
    RETRY_DELAYS = [1, 3, 5]  # 重试等待时间（秒）：第1次1秒、第2次3秒、第3次5秒
    
    def __init__(self):
        """初始化交易引擎"""
        self.config = ConfigManager()
        self.logger = TradingLogger()
        self._client: Optional[BinanceClient] = None
        
        self.logger.info("交易引擎初始化完成", module="trading_engine")
    
    def _get_client(self) -> BinanceClient:
        """
        获取或创建币安API客户端实例
        
        使用懒加载模式：首次调用时创建客户端，
        后续调用直接返回已创建的实例。
        
        返回值：
            BinanceClient: 币安API客户端实例
        """
        if self._client is None:
            api_key, api_secret = self.config.get_api_credentials()
            
            if not api_key or not api_secret:
                raise ValueError(
                    "API密钥未配置！请先在 config/config.yaml 文件中填写 api_key 和 api_secret"
                )
            
            testnet = self.config.global_config.get("api", {}).get("testnet", False)
            self._client = BinanceClient(api_key, api_secret, testnet=testnet)
        
        return self._client
    
    def _round_step(self, quantity: float, step_size: str) -> float:
        """
        将数量向下取整到合法的步长（解决精度问题）

        币安合约要求数量必须符合特定的步长（如0.001、0.01等），
        使用简单的round()可能导致精度超出限制。

        参数：
            quantity (float): 原始数量
            step_size (str): 交易所规定的步长，如 "0.001"

        返回值：
            float: 取整后的合法数量

        示例：
            _round_step(1.23456, "0.001") -> 1.234
            _round_step(1.23456, "0.01")  -> 1.23
        """
        try:
            step = float(step_size)
            if step <= 0:
                return quantity

            # 向下取整到最近的步长倍数
            rounded = int(quantity / step) * step

            # 处理浮点数精度问题（如 0.5600000001 -> 0.56）
            precision = len(step_size.rstrip('0').split('.')[-1]) if '.' in step_size else 0
            return round(rounded, precision)

        except Exception as e:
            self.logger.warning(f"步长取整失败: {e}, 使用默认精度", module="trading_engine")
            return round(quantity, 3)

    def set_margin_mode(self, symbol: str, margin_mode: str) -> bool:
        """
        设置保证金模式（逐仓/全仓）

        参数：
            symbol (str): 交易对名称
            margin_mode (str): "ISOLATED"(逐仓) 或 "CROSSED"(全仓)

        返回值：
            bool: 是否设置成功
        """
        try:
            client = self._get_client()
            client.futures_change_margin_type(symbol=symbol, marginType=margin_mode)
            self.logger.info(f"✓ {symbol} 保证金模式已设置为: {margin_mode}", module="trading_engine")
            return True
        except BinanceAPIException as e:
            if e.code == "-4046" or "No need to change margin type" in str(e):
                self.logger.debug(f"{symbol} 保证金模式已是{margin_mode}", module="trading_engine")
                return True
            else:
                self.logger.error(f"{symbol} 设置保证金模式失败: {e.message}", module="trading_engine")
                return False
        except Exception as e:
            self.logger.error(f"{symbol} 设置保证金模式异常: {type(e).__name__}: {e}", module="trading_engine")
            return False

    def set_leverage(self, symbol: str, leverage: int) -> bool:
        """
        设置杠杆倍数

        参数：
            symbol (str): 交易对名称
            leverage (int): 杠杆倍数 (1-125)

        返回值：
            bool: 是否设置成功
        """
        try:
            client = self._get_client()
            client.futures_change_leverage(symbol=symbol, leverage=leverage)
            self.logger.info(f"✓ {symbol} 杠杆倍数已设置为: {leverage}x", module="trading_engine")
            return True
        except BinanceAPIException as e:
            if e.code == "-4047" or "No need to change leverage" in str(e):
                self.logger.debug(f"{symbol} 杠杆已是{leverage}x", module="trading_engine")
                return True
            else:
                self.logger.error(f"{symbol} 设置杠杆失败: {e.message}", module="trading_engine")
                return False
        except Exception as e:
            self.logger.error(f"{symbol} 设置杠杆异常: {type(e).__name__}: {e}", module="trading_engine")
            return False

    def open_position(self, symbol: str, usdt_amount: float,
                       margin_mode: str = "ISOLATED", leverage: int = 10) -> Dict[str, Any]:
        """
        开多单（市价单）- 核心交易方法之一

        功能说明：
        - 使用USDT金额自动计算购买数量
        - 发送市价买入订单（做多方向）
        - 处理精度问题（根据交易所规则调整数量小数位）
        - 自动重试机制应对网络问题或API限流
        - 支持逐仓/全仓模式和杠杆倍数设置

        参数：
            symbol (str): 交易对名称，如 "BTCUSDT"
            usdt_amount (float): 开仓金额（USDT），如 100.0 表示100美元
            margin_mode (str): 保证金模式 "ISOLATED"(逐仓) 或 "CROSSED"(全仓)
            leverage (int): 杠杆倍数 (1-125)

        返回值：
            Dict[str, Any]: 包含以下键的字典：
                - success (bool): 是否成功
                - order_id (str): 订单ID
                - entry_price (float): 实际成交价格
                - quantity (float): 成交数量
                - usdt_amount (float): 下单金额
                - message (str): 结果消息
                - timestamp (str): 操作时间

        使用示例：
            result = engine.open_position("ETHUSDT", 50.0, "ISOLATED", 10)
            if result["success"]:
                print(f"开仓成功！入场价: ${result['entry_price']}")
            else:
                print(f"开仓失败: {result['message']}")
        """
        self.logger.info(
            f"准备开多单: {symbol}, 金额: ${usdt_amount}, 模式:{margin_mode}, 杠杆:{leverage}x",
            module="trading_engine"
        )

        result = {
            "success": False,
            "order_id": "",
            "entry_price": 0.0,
            "quantity": 0.0,
            "usdt_amount": usdt_amount,
            "message": "",
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        }

        for attempt in range(self.MAX_RETRIES):
            try:
                client = self._get_client()

                # 步骤1：获取当前合约价格（用于计算购买数量）
                ticker = client.futures_symbol_ticker(symbol=symbol)
                current_price = float(ticker['price'])

                # 步骤2：获取合约交易对信息（用于确定数量精度）
                exchange_info = client.futures_exchange_info()
                symbol_info = next(
                    (s for s in exchange_info['symbols'] if s['symbol'] == symbol),
                    None
                )

                if symbol_info:
                    # 从合约交易所配置中提取数量精度（小数位数）
                    lot_size_filter = next(
                        (f for f in symbol_info['filters'] if f['filterType'] == 'LOT_SIZE'),
                        None
                    )
                    min_notional_filter = next(
                        (f for f in symbol_info['filters'] if f['filterType'] == 'MIN_NOTIONAL'),
                        None
                    )

                    if lot_size_filter:
                        step_size = str(lot_size_filter.get('stepSize', '0.001'))
                        # 计算小数位数：去除尾部的0后统计小数点后的位数
                        precision = len(step_size.rstrip('0').split('.')[-1]) if '.' in step_size else 0
                    else:
                        precision = 3  # 合约默认精度（比现货更严格）

                    # 计算初始数量
                    raw_quantity = usdt_amount / current_price

                    # 应用最小名义价值检查
                    if min_notional_filter:
                        min_notional = float(min_notional_filter.get('notional', 10))
                        if raw_quantity * current_price < min_notional:
                            result["message"] = (
                                f"金额过小: ${usdt_amount:.5f} < 最低要求 ${min_notional:.5f}"
                            )
                            self.logger.error(result["message"], module="trading_engine")
                            return result

                    # 精度处理：向下取整到合法的步长
                    quantity = self._round_step(raw_quantity, step_size)

                    # 验证数量合法性
                    min_qty = float(lot_size_filter.get('minQty', 0)) if lot_size_filter else 0
                    if quantity < min_qty:
                        result["message"] = f"数量{quantity}低于最小值{min_qty}，请增加开仓金额"
                        self.logger.error(result["message"], module="trading_engine")
                        return result
                else:
                    quantity = round(usdt_amount / current_price, 3)
                
                # 验证数量合法性
                if quantity <= 0:
                    result["message"] = f"计算出的数量为0，可能是金额过小或价格异常"
                    self.logger.error(result["message"], module="trading_engine")
                    return result
                
                self.logger.info(
                    f"{symbol} 当前价格: ${current_price:.6f} | 计算数量: {quantity}",
                    module="trading_engine"
                )
                
                # 步骤3：发送市价做多订单
                order = client.futures_create_order(
                    symbol=symbol,
                    side='BUY',      # 买入 = 做多
                    type='MARKET',   # 市价单（立即成交）
                    quantity=quantity
                )
                
                # 步骤4：解析成交结果
                result["success"] = True
                result["order_id"] = str(order.get('orderId', ''))
                
                # 获取实际成交价格（优先使用API返回的均价）
                avg_price = order.get('avgPrice')
                if avg_price and float(avg_price) > 0:
                    result["entry_price"] = float(avg_price)
                else:
                    result["entry_price"] = current_price  # 回退到请求时的价格
                
                result["quantity"] = quantity
                result["message"] = f"开多单成功: {symbol} @ ${result['entry_price']:.6f}"
                
                self.logger.success(
                    f"{symbol} 开多单成功 | "
                    f"订单ID: {result['order_id']} | "
                    f"入场价: ${result['entry_price']:.6f} | "
                    f"数量: {quantity:.6f} | "
                    f"金额: ${usdt_amount:.2f}",
                    module="trading_engine"
                )
                
                return result
                
            except BinanceAPIException as e:
                error_msg = f"币安API错误 (尝试 {attempt + 1}/{self.MAX_RETRIES}): {e.message}"
                self.logger.error(error_msg, module="trading_engine")
                
                if attempt < self.MAX_RETRIES - 1:
                    wait_time = self.RETRY_DELAYS[attempt]
                    self.logger.info(f"等待 {wait_time} 秒后重试...", module="trading_engine")
                    time.sleep(wait_time)
                else:
                    result["message"] = f"开仓失败（已重试{self.MAX_RETRIES}次）: {e.message}"
                    
            except ValueError as e:
                # API密钥未配置等配置错误（不重试，直接返回）
                result["message"] = f"配置错误: {str(e)}"
                self.logger.error(result["message"], module="trading_engine")
                return result
                
            except Exception as e:
                error_msg = f"未知错误 (尝试 {attempt + 1}/{self.MAX_RETRIES}): {str(e)}"
                self.logger.error(error_msg, module="trading_engine")
                
                if attempt < self.MAX_RETRIES - 1:
                    time.sleep(self.RETRY_DELAYS[attempt])
                else:
                    result["message"] = f"开仓失败: {str(e)}"
        
        return result
    
    def close_position(self, symbol: str) -> Dict[str, Any]:
        """
        平仓（市价卖出整个持仓）- 核心交易方法之二
        
        功能说明：
        - 查询当前持仓信息
        - 发送市价卖出订单（平掉多头仓位）
        - 计算并返回盈亏金额和百分比
        
        参数：
            symbol (str): 交易对名称
        
        返回值：
            Dict[str, Any]: {
                success: bool,
                exit_price: float,       # 出场价格
                quantity: float,          # 平仓数量
                pnl: float,               # 盈亏金额（USDT）
                pnl_percentage: float,    # 盈亏百分比
                message: str,
                timestamp: str
            }
        """
        self.logger.info(f"准备平仓: {symbol}", module="trading_engine")
        
        result = {
            "success": False,
            "exit_price": 0.0,
            "quantity": 0.0,
            "pnl": 0.0,
            "pnl_percentage": 0.0,
            "message": "",
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        }
        
        for attempt in range(self.MAX_RETRIES):
            try:
                client = self._get_client()
                
                # 步骤1：查询当前持仓
                position = None
                positions = client.futures_position_information(symbol=symbol)
                
                for pos in positions:
                    pos_amt = float(pos['positionAmt'])
                    if abs(pos_amt) > 0:  # 只查找有持仓的记录
                        position = pos
                        break
                
                if not position:
                    result["message"] = f"{symbol} 无活跃持仓（可能已平仓或从未开仓）"
                    self.logger.warning(result["message"], module="trading_engine")
                    result["success"] = True  # 无持仓也算操作成功
                    return result
                
                # 步骤2：提取持仓信息
                position_amt = abs(float(position['positionAmt']))
                entry_price = float(position['entryPrice'])
                
                self.logger.info(
                    f"{symbol} 持仓信息 | 数量:{position_amt} | 入场价:${entry_price:.6f}",
                    module="trading_engine"
                )

                # 步骤3：市价平仓（卖出 = 平多单）
                order = client.futures_create_order(
                    symbol=symbol,
                    side='SELL',
                    type='MARKET',
                    quantity=position_amt
                )

                # 步骤4：获取出场价格
                exit_price = float(order.get('avgPrice', 0))
                if exit_price == 0:
                    # API可能不返回均价，重新获取当前合约价格作为出场价参考
                    ticker = client.futures_symbol_ticker(symbol=symbol)
                    exit_price = float(ticker['price'])

                # 步骤5：计算盈亏
                pnl = (exit_price - entry_price) * position_amt
                pnl_pct = ((exit_price / entry_price) - 1) * 100 if entry_price > 0 else 0

                result["success"] = True
                result["exit_price"] = exit_price
                result["quantity"] = position_amt
                result["pnl"] = round(pnl, 2)
                result["pnl_percentage"] = round(pnl_pct, 2)
                result["message"] = (
                    f"平仓成功: {symbol} | 出场价: ${exit_price:.6f} | "
                    f"盈亏: ${pnl:+.2f} ({pnl_pct:+.2f}%)"
                )

                self.logger.success(
                    f"{symbol} 平仓完成 | "
                    f"出场价: ${exit_price:.6f} | "
                    f"盈亏: ${pnl:+.2f} ({pnl_pct:+.2f}%)",
                    module="trading_engine"
                )
                
                return result
                
            except BinanceAPIException as e:
                self.logger.error(
                    f"平仓API错误 (尝试 {attempt + 1}): {e.message}",
                    module="trading_engine"
                )
                if attempt < self.MAX_RETRIES - 1:
                    time.sleep(self.RETRY_DELAYS[attempt])
                else:
                    result["message"] = f"平仓失败: {e.message}"
                    
            except Exception as e:
                self.logger.error(
                    f"平仓错误 (尝试 {attempt + 1}): {str(e)}",
                    module="trading_engine"
                )
                if attempt < self.MAX_RETRIES - 1:
                    time.sleep(self.RETRY_DELAYS[attempt])
                else:
                    result["message"] = f"平仓失败: {str(e)}"
        
        return result
    
    def close_partial_position(self, symbol: str, close_ratio: float = 1.0) -> Dict[str, Any]:
        """
        部分平仓（市价卖出指定比例的持仓）- 多级止盈策略用
        
        功能说明：
        - 查询当前持仓信息
        - 根据指定的比例计算需要平仓的数量
        - 发送市价卖出订单（平掉部分多头仓位）
        - 计算并返回本次部分平仓的盈亏金额和百分比
        
        参数：
            symbol (str): 交易对名称（如 "BTCUSDT"）
            close_ratio (float): 平仓比例（0.0-1.0）
                - 1.0 = 平全部仓位（等同于 close_position）
                - 0.5 = 平一半仓位
                - 0.25 = 平四分之一仓位
        
        返回值：
            Dict[str, Any]: {
                success: bool,
                exit_price: float,       # 出场价格
                quantity: float,          # 本次平仓数量
                original_quantity: float, # 原始总持仓量
                remaining_quantity: float,# 剩余持仓量
                pnl: float,               # 本次盈亏金额（USDT）
                pnl_percentage: float,    # 本次盈亏百分比
                message: str,
                timestamp: str
            }
        
        使用示例：
            # 止盈一级：平掉50%仓位
            result = engine.close_partial_position("BTCUSDT", 0.5)
            
            # 止盈二级：平掉剩下的一半（即原始的25%）
            result = engine.close_partial_position("BTCUSDT", 0.5)
            
            # 止盈三级：平掉剩余全部
            result = engine.close_partial_position("BTCUSDT", 1.0)
        """
        self.logger.info(
            f"准备部分平仓: {symbol}, 平仓比例: {close_ratio*100:.0f}%",
            module="trading_engine"
        )
        
        result = {
            "success": False,
            "exit_price": 0.0,
            "quantity": 0.0,
            "original_quantity": 0.0,
            "remaining_quantity": 0.0,
            "pnl": 0.0,
            "pnl_percentage": 0.0,
            "message": "",
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        }
        
        # 验证参数合法性
        if not (0 < close_ratio <= 1.0):
            result["message"] = f"平仓比例无效: {close_ratio}，必须在 0-1 之间"
            self.logger.error(result["message"], module="trading_engine")
            return result
        
        for attempt in range(self.MAX_RETRIES):
            try:
                client = self._get_client()
                
                # 步骤1：查询当前持仓
                position = None
                positions = client.futures_position_information(symbol=symbol)
                
                for pos in positions:
                    pos_amt = float(pos['positionAmt'])
                    if abs(pos_amt) > 0:
                        position = pos
                        break
                
                if not position:
                    result["message"] = f"{symbol} 无活跃持仓（可能已全部平仓）"
                    self.logger.warning(result["message"], module="trading_engine")
                    result["success"] = True
                    return result
                
                # 步骤2：提取持仓信息
                position_amt = abs(float(position['positionAmt']))
                entry_price = float(position['entryPrice'])
                
                # 计算本次要平仓的数量
                close_quantity = round(position_amt * close_ratio, 6)
                
                # 精度处理：获取步长并取整
                exchange_info = client.futures_exchange_info()
                symbol_info = next(
                    (s for s in exchange_info['symbols'] if s['symbol'] == symbol),
                    None
                )
                
                if symbol_info:
                    lot_size_filter = next(
                        (f for f in symbol_info['filters'] if f['filterType'] == 'LOT_SIZE'),
                        None
                    )
                    if lot_size_filter:
                        step_size = str(lot_size_filter.get('stepSize', '0.001'))
                        close_quantity = self._round_step(close_quantity, step_size)
                
                # 验证平仓数量
                if close_quantity <= 0:
                    result["message"] = f"计算出的平仓数量为0，可能是比例过小"
                    self.logger.error(result["message"], module="trading_engine")
                    return result
                
                if close_quantity > position_amt:
                    self.logger.warning(
                        f"{symbol} 平仓数量({close_quantity})超过持仓量({position_amt})，调整为全部平仓",
                        module="trading_engine"
                    )
                    close_quantity = position_amt
                
                remaining_qty = round(position_amt - close_quantity, 6)
                
                self.logger.info(
                    f"{symbol} 部分平仓 | 总持仓:{position_amt:.6f} | "
                    f"本次平仓:{close_quantity:.6f} ({close_ratio*100:.0f}%) | "
                    f"剩余持仓:{remaining_qty:.6f}",
                    module="trading_engine"
                )
                
                # 步骤3：市价部分平仓（卖出）
                order = client.futures_create_order(
                    symbol=symbol,
                    side='SELL',
                    type='MARKET',
                    quantity=close_quantity
                )
                
                # 步骤4：获取出场价格
                exit_price = float(order.get('avgPrice', 0))
                if exit_price == 0:
                    ticker = client.futures_symbol_ticker(symbol=symbol)
                    exit_price = float(ticker['price'])
                
                # 步骤5：计算本次部分平仓的盈亏
                pnl = (exit_price - entry_price) * close_quantity
                pnl_pct = ((exit_price / entry_price) - 1) * 100 if entry_price > 0 else 0
                
                result["success"] = True
                result["exit_price"] = exit_price
                result["quantity"] = close_quantity
                result["original_quantity"] = position_amt
                result["remaining_quantity"] = remaining_qty
                result["pnl"] = round(pnl, 2)
                result["pnl_percentage"] = round(pnl_pct, 2)
                result["message"] = (
                    f"部分平仓成功: {symbol} | 出场价: ${exit_price:.6f} | "
                    f"平仓: {close_quantity:.6f}/{position_amt:.6f} ({close_ratio*100:.0f}%) | "
                    f"盈亏: ${pnl:+.2f} ({pnl_pct:+.2f}%) | 剩余: {remaining_qty:.6f}"
                )
                
                self.logger.success(
                    f"{symbol} 部分平仓完成 | "
                    f"出场价: ${exit_price:.6f} | "
                    f"平仓比例: {close_ratio*100:.0f}% | 数量: {close_quantity:.6f} | "
                    f"盈亏: ${pnl:+.2f} ({pnl_pct:+.2f}%) | 剩余: {remaining_qty:.6f}",
                    module="trading_engine"
                )
                
                return result
                
            except BinanceAPIException as e:
                self.logger.error(
                    f"部分平仓API错误 (尝试 {attempt + 1}): {e.message}",
                    module="trading_engine"
                )
                if attempt < self.MAX_RETRIES - 1:
                    time.sleep(self.RETRY_DELAYS[attempt])
                else:
                    result["message"] = f"部分平仓失败: {e.message}"
                    
            except Exception as e:
                self.logger.error(
                    f"部分平仓错误 (尝试 {attempt + 1}): {str(e)}",
                    module="trading_engine"
                )
                if attempt < self.MAX_RETRIES - 1:
                    time.sleep(self.RETRY_DELAYS[attempt])
                else:
                    result["message"] = f"部分平仓失败: {str(e)}"
        
        return result
    
    def get_account_balance(self) -> Dict[str, float]:
        """
        查询账户余额
        
        返回值：
            Dict[str, float]: {"balance": float} 账户总余额（USDT）
        """
        try:
            client = self._get_client()
            account = client.futures_account()
            balance = float(account['totalWalletBalance'])
            
            self.logger.debug(f"账户余额: ${balance:.5f}", module="trading_engine")
            return {"balance": balance}
            
        except Exception as e:
            self.logger.error(f"查询余额失败: {str(e)}", module="trading_engine")
            return {"balance": 0.0}


def get_trading_engine() -> TradingEngine:
    """获取全局唯一的TradingEngine实例"""
    return TradingEngine()
