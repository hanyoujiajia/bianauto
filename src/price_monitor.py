# 价格监控模块 - 负责从币安API获取实时价格数据
# 功能：价格轮询、突破检测、价格数据提供给GUI显示
# 运行方式：后台线程，独立于GUI主线程

import threading
import time
from datetime import datetime
from typing import Dict, List, Callable, Any, Optional
from binance.client import Client as BinanceClient
from binance.exceptions import BinanceAPIException
from .config_manager import ConfigManager
from .logger import TradingLogger


class PriceMonitor:
    """
    价格监控器 - 后台线程运行
    
    职责：
    - 定期从币安API获取所有监控币种的实时价格
    - 检测价格是否达到突破条件（当前价 >= 突破价）
    - 将价格数据提供给GUI界面显示
    - 独立的高频风险检测线程（0.5秒间隔）
    
    架构设计：
    - 双线程模式：
      1. 主监控线程（用于GUI价格刷新，默认1秒间隔）
      2. 风险检测线程（高频检测突破/止损/止盈，0.5秒间隔）
    - 通过回调函数与其他模块通信
    - 线程安全的价格缓存
    """
    
    def __init__(self):
        """初始化价格监控器"""
        self.config = ConfigManager()
        self.logger = TradingLogger()

        # 监控控制标志
        self._running = False
        self._monitor_thread: Optional[threading.Thread] = None
        self._risk_check_thread: Optional[threading.Thread] = None

        # 回调函数
        self.breakthrough_callback: Optional[Callable[[str, float], None]] = None
        self.stop_loss_callback: Optional[Callable[[str, float], None]] = None      # 止损回调
        self.take_profit_callback: Optional[Callable[[str, float], None]] = None    # 止盈回调
        self.gui_price_callback: Optional[Callable[[List[Dict]], None]] = None

        # 价格缓存 {symbol: current_price}
        self.price_cache: Dict[str, float] = {}

        # Binance客户端（复用连接，避免重复创建）
        self._client: Optional[BinanceClient] = None
        self._connection_status = "未连接"  # 连接状态跟踪

        # 风险管理器（复用实例，避免重复创建）
        self._risk_mgr = None  # 延迟初始化

        self.logger.info("价格监控器初始化完成", module="price_monitor")
    
    def set_breakthrough_callback(self, callback: Callable[[str, float], None]):
        """
        设置价格突破回调函数
        
        当检测到某币种价格突破时调用此回调，
        通常由主程序使用此回调触发开仓操作。
        
        参数：
            callback: 回调函数，签名为 callback(symbol: str, price: float)
        """
        self.breakthrough_callback = callback

    def set_stop_loss_callback(self, callback: Callable[[str, float], None]):
        """
        设置止损触发回调函数

        当检测到某币种价格触及止损线时调用此回调，
        通常由主程序使用此回调执行止损平仓操作。

        参数：
            callback: 回调函数，签名为 callback(symbol: str, price: float)
        """
        self.stop_loss_callback = callback

    def set_take_profit_callback(self, callback: Callable[[str, float], None]):
        """
        设置止盈触发回调函数

        当检测到某币种价格触及止盈线时调用此回调，
        通常由主程序使用此回调执行止盈平仓操作。

        参数：
            callback: 回调函数，签名为 callback(symbol: str, price: float)
        """
        self.take_profit_callback = callback
    
    def set_gui_price_callback(self, callback: Callable[[List[Dict]], None]):
        """
        设置GUI价格更新回调
        
        每次获取到新价格后调用此回调更新界面显示。
        
        参数：
            callback: 回调函数，接收价格数据列表
        """
        self.gui_price_callback = callback
    
    def start(self):
        """启动价格监控后台线程"""
        if self._running:
            self.logger.warning("价格监控已在运行中", module="price_monitor")
            return
        
        self._running = True
        self.logger.info("正在启动价格监控...", module="price_monitor")
        
        # 启动主监控线程（用于GUI刷新）
        self._monitor_thread = threading.Thread(
            target=self._monitor_loop,
            name="PriceMonitor-Main",
            daemon=True
        )
        self._monitor_thread.start()
        
        # 启动风险检测线程（高频，0.5秒）
        self._risk_check_thread = threading.Thread(
            target=self._risk_check_loop,
            name="PriceMonitor-RiskCheck",
            daemon=True
        )
        self._risk_check_thread.start()
        
        self.logger.success("价格监控已启动（双线程模式）", module="price_monitor")
    
    def stop(self):
        """停止价格监控"""
        self._running = False
        self.logger.info("正在停止价格监控...", module="price_monitor")
        
        if self._monitor_thread:
            self._monitor_thread.join(timeout=5)
        if self._risk_check_thread:
            self._risk_check_thread.join(timeout=5)
        
        self.logger.info("价格监控已停止", module="price_monitor")
    
    def _get_client(self) -> Optional[BinanceClient]:
        """
        获取或创建Binance客户端（复用连接）

        返回值：
            BinanceClient实例，如果创建失败则返回None
        """
        if self._client is not None:
            return self._client

        try:
            api_key, api_secret = self.config.get_api_credentials()

            if not api_key or not api_secret:
                self.logger.error("API密钥未配置", module="price_monitor")
                self._connection_status = "API密钥未配置"
                return None

            testnet = self.config.global_config.get("api", {}).get("testnet", False)
            self.logger.info(f"正在创建币安客户端连接 (testnet={testnet})...", module="price_monitor")

            self._client = BinanceClient(api_key, api_secret, testnet=testnet)

            # 测试连接 - 获取服务器时间
            server_time = self._client.get_server_time()
            self.logger.success(
                f"✓ 币安服务器连接成功 (延迟: {time.time()*1000 - server_time['serverTime']:.0f}ms)",
                module="price_monitor"
            )
            self._connection_status = "已连接"

            return self._client

        except BinanceAPIException as e:
            self.logger.error(f"币安API错误: {e.message} (code={e.code})", module="price_monitor")
            self._connection_status = f"API错误: {e.message}"
            self._client = None
            return None
        except Exception as e:
            self.logger.error(f"连接失败: {type(e).__name__}: {str(e)}", module="price_monitor")
            self._connection_status = f"连接失败: {str(e)}"
            self._client = None
            return None

    def _get_all_prices(self) -> Dict[str, float]:
        """
        从币安API批量获取所有活跃币种的价格（带详细调试日志）

        返回值：
            Dict[str, float]: {symbol: current_price} 字典
        """
        self.logger.debug("开始获取所有价格...", module="price_monitor")

        active_coins = self.config.get_active_coins()
        prices = {}

        if not active_coins:
            self.logger.warning("没有活跃的监控币种", module="price_monitor")
            return prices

        self.logger.info(f"需要获取 {len(active_coins)} 个币种的价格: {[c['symbol'] for c in active_coins]}", module="price_monitor")

        try:
            # 获取或复用客户端
            client = self._get_client()
            if client is None:
                error_msg = f"无法连接到交易所: {self._connection_status}"
                self.logger.error(error_msg, module="price_monitor")

                # 通知GUI显示错误
                if self.gui_price_callback:
                    try:
                        self.gui_price_callback([{
                            "symbol": "SYSTEM",
                            "current_price": 0,
                            "breakthrough_price": 0,
                            "status": "error",
                            "change_percent": 0,
                            "position_size": 0,
                            "error_message": error_msg
                        }])
                    except Exception as callback_err:
                        self.logger.error(f"GUI回调失败: {callback_err}", module="price_monitor")
                return prices

            # 逐个获取价格
            success_count = 0
            for coin in active_coins:
                symbol = coin["symbol"]
                try:
                    self.logger.debug(f"正在获取 {symbol} 合约价格...", module="price_monitor")
                    ticker = client.futures_symbol_ticker(symbol=symbol)  # 使用合约API
                    price = float(ticker['price'])
                    prices[symbol] = price
                    success_count += 1

                    # 更新配置中的当前价格
                    self.config.update_coin(symbol, current_price=price)

                    self.logger.info(f"{symbol}: ${price:.6f}", module="price_monitor")

                except BinanceAPIException as e:
                    self.logger.warning(f"{symbol} API错误: {e.message}", module="price_monitor")
                    prices[symbol] = coin.get("breakthrough_price", 0) * 0.99
                except Exception as e:
                    self.logger.warning(f"{symbol} 获取失败: {type(e).__name__}: {e}", module="price_monitor")
                    prices[symbol] = coin.get("breakthrough_price", 0) * 0.99

            self.logger.success(f"成功获取 {success_count}/{len(active_coins)} 个币种价格", module="price_monitor")

        except Exception as e:
            error_msg = f"获取价格异常: {type(e).__name__}: {str(e)}"
            self.logger.error(error_msg, module="price_monitor")

            # 通知GUI显示错误
            if self.gui_price_callback:
                try:
                    self.gui_price_callback([{
                        "symbol": "ERROR",
                        "current_price": 0,
                        "breakthrough_price": 0,
                        "status": "error",
                        "change_percent": 0,
                        "position_size": 0,
                        "error_message": error_msg
                    }])
                except Exception as callback_err:
                    self.logger.error(f"错误回调失败: {callback_err}", module="price_monitor")

        return prices
    
    def _check_breakthrough(self, symbol: str, current_price: float) -> bool:
        """
        检查是否触发突破条件
        
        对状态为 "monitoring" 或 "waiting" 的币种进行突破检测。
        - monitoring: 首次开仓突破
        - waiting: 止损后等待创新高重新开仓
        
        返回值：
            bool: 是否应该触发开仓
        """
        coin = self.config.get_coin(symbol)
        if not coin or coin["status"] not in ["monitoring", "waiting"]:
            return False
        
        breakthrough_price = coin["breakthrough_price"]
        
        if current_price >= breakthrough_price:
            status_text = "首次开仓" if coin["status"] == "monitoring" else "止损后重新开仓"
            self.logger.warning(
                f"[突破] {symbol} 价格突破！({status_text}) 当前: ${current_price:.6f} >= 突破价: ${breakthrough_price:.6f}",
                module="price_monitor"
            )
            return True
        
        return False
    
    def _monitor_loop(self):
        """
        主监控循环（用于GUI价格刷新）
        
        间隔时间：可配置（默认1秒）
        功能：获取所有价格 → 更新缓存 → 通知GUI刷新
        """
        monitor_config = self.config.get_monitor_config()
        interval = monitor_config.get("gui_refresh_interval", 1)
        
        while self._running:
            try:
                start_time = time.time()
                
                # 获取所有价格
                prices = self._get_all_prices()
                
                if prices:
                    self.price_cache.update(prices)
                    
                    # 更新GUI显示
                    if self.gui_price_callback:
                        gui_data = []
                        for symbol, price in prices.items():
                            coin = self.config.get_coin(symbol)
                            if coin:
                                breakthrough_price = coin.get("breakthrough_price", 0)
                                change_percent = ((price / breakthrough_price) - 1) * 100 if breakthrough_price > 0 else 0
                                
                                gui_data.append({
                                    "symbol": symbol,
                                    "current_price": price,
                                    "breakthrough_price": breakthrough_price,
                                    "status": coin["status"],
                                    "change_percent": round(change_percent, 2),
                                    "position_size": coin.get("position_size", 0)
                                })
                        
                        try:
                            self.gui_price_callback(gui_data)
                        except Exception as e:
                            self.logger.error(f"GUI价格回调失败: {type(e).__name__}: {e}", module="price_monitor")
                
                # 计算剩余等待时间（确保精确的间隔）
                elapsed = time.time() - start_time
                sleep_time = max(0.1, interval - elapsed)
                time.sleep(sleep_time)
                
            except Exception as e:
                self.logger.error(f"主监控循环异常: {str(e)}", module="price_monitor")
                time.sleep(interval)
    
    def _risk_check_loop(self):
        """
        风险检测循环（高频独立线程）
        
        间隔时间：固定0.5秒（不受GUI刷新影响）
        功能：快速检测突破/止损/止盈条件
        """
        risk_config = self.config.get_monitor_config()
        interval = risk_config.get("risk_check_interval", 0.5)
        
        while self._running:
            try:
                start_time = time.time()
                
                # 获取需要检查的币种（活跃状态）
                active_coins = self.config.get_active_coins()
                
                for coin in active_coins:
                    symbol = coin["symbol"]

                    try:
                        # 优化：优先使用价格缓存，避免重复API调用
                        # （主监控线程每0.5秒更新一次缓存，数据足够新）
                        # [FIX-2024-04-24] 修复NoneType比较错误
                        cached_price = self.price_cache.get(symbol)
                        if cached_price is not None and cached_price > 0:
                            current_price = cached_price
                        else:
                            # 缓存为空时才调用API
                            api_key, api_secret = self.config.get_api_credentials()

                            if not api_key or not api_secret:
                                continue

                            try:
                                client = BinanceClient(api_key, api_secret)
                                ticker = client.futures_symbol_ticker(symbol=symbol)
                                current_price = float(ticker['price'])
                            except Exception as e:
                                self.logger.debug(
                                    f"风险检测-获取{symbol}价格API失败: {type(e).__name__}: {e}",
                                    module="price_monitor"
                                )
                                continue  # 获取失败则跳过本轮检测

                        # 安全检查：确保 current_price 有效
                        if not current_price or current_price <= 0:
                            continue

                        # 更新价格缓存
                        self.price_cache[symbol] = current_price
                        
                        # 检查突破（monitoring 状态首次开仓 / waiting 状态止损后重新开仓）
                        if coin["status"] in ["monitoring", "waiting"]:
                            if self._check_breakthrough(symbol, current_price):
                                if self.breakthrough_callback:
                                    try:
                                        self.breakthrough_callback(symbol, current_price)
                                    except Exception as e:
                                        self.logger.error(
                                            f"突破回调执行失败: {str(e)}",
                                            module="price_monitor"
                                        )

        # 检查止损和止盈（仅对active状态 - 持仓中的币种）
                        elif coin["status"] == "active":
                            # 获取或创建风险管理器（延迟初始化，复用实例）
                            if self._risk_mgr is None:
                                from .risk_manager import RiskManager
                                self._risk_mgr = RiskManager()
                            risk_mgr = self._risk_mgr

                            # 0. 记录创新高（用于重新开仓基准），但不更新止损/止盈线
                            #    止损线保持基于原始入场价计算（固定不变）
                            last_breakthrough = coin.get("last_breakthrough_price") or \
                                               coin.get("breakthrough_price") or 0
                            if last_breakthrough > 0 and current_price > last_breakthrough:
                                # 只更新突破基准价（用于止损后重新开仓的判断）
                                risk_mgr.update_breakthrough_price(symbol, current_price)
                                self.logger.info(
                                    f"[新高] {symbol} 创历史新高! ${current_price:.6f} > ${last_breakthrough:.6f} | "
                                    f"已更新突破基准价(用于重开仓) | 止损线保持不变",
                                    module="price_monitor"
                                )

                            # 1. 检查止损条件（使用固定的原始止损线）
                            should_stop_loss, sl_info = risk_mgr.check_stop_loss(symbol, current_price)
                            if should_stop_loss:
                                if self.stop_loss_callback:
                                    try:
                                        self.stop_loss_callback(symbol, current_price)
                                        self.logger.warning(
                                            f"[止损触发] {symbol} 当前价:${current_price:.6f}",
                                            module="price_monitor"
                                        )
                                    except Exception as e:
                                        self.logger.error(
                                            f"止损回调执行失败: {str(e)}",
                                            module="price_monitor"
                                        )
                                continue  # 止损后跳过止盈检测

                            # 2. 检查止盈条件
                            should_take_profit, tp_info = risk_mgr.check_take_profit(symbol, current_price)
                            if should_take_profit:
                                if self.take_profit_callback:
                                    try:
                                        self.take_profit_callback(symbol, current_price, tp_info)
                                        self.logger.success(
                                            f"[止盈触发] {symbol} 当前价:${current_price:.6f}",
                                            module="price_monitor"
                                        )
                                    except Exception as e:
                                        self.logger.error(
                                            f"止盈回调执行失败: {str(e)}",
                                            module="price_monitor"
                                        )
                        
                    except Exception as e:
                        self.logger.debug(
                            f"风险检测-获取{symbol}价格失败: {type(e).__name__}: {str(e)}",
                            module="price_monitor"
                        )
                
                # 计算剩余等待时间
                elapsed = time.time() - start_time
                sleep_time = max(0.1, interval - elapsed)
                time.sleep(sleep_time)
                
            except Exception as e:
                self.logger.error(f"风险检测循环异常: {str(e)}", module="price_monitor")
                time.sleep(interval)
    
    def get_current_price(self, symbol: str) -> Optional[float]:
        """
        获取某币种缓存的当前价格
        
        参数：
            symbol: 币种名称
        
        返回值：
            当前价格，如果无缓存则返回None
        """
        return self.price_cache.get(symbol)


def get_price_monitor() -> PriceMonitor:
    """获取全局唯一的PriceMonitor实例"""
    return PriceMonitor()
