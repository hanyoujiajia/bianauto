# 历史数据管理器 - 负责获取、缓存和验证历史K线数据
# 功能：
#   1. 从Binance API获取K线数据
#   2. 缓存历史数据到本地文件
#   3. 提供数据质量检查功能
#   4. 支持按交易对和时间间隔查询数据
# 使用方式：
#   manager = HistoryDataManager()
#   klines = manager.fetch_klines("BTCUSDT", "1h", "2024-01-01", "2024-01-02")
#   manager.save_to_cache("BTCUSDT", "1h", klines)

import os
import json
import time
from datetime import datetime
from typing import List, Optional, Dict, Any
from dataclasses import dataclass
from binance.client import Client as BinanceClient
from binance.exceptions import BinanceAPIException

from .config_manager import ConfigManager
from .logger import TradingLogger


@dataclass
class KlineData:
    """
    K线数据类

    用于表示单个K线数据点
    - timestamp: 时间戳（毫秒）
    - open_price: 开盘价
    - high_price: 最高价
    - low_price: 最低价
    - close_price: 收盘价
    - volume: 成交量
    """
    timestamp: int
    open_price: float
    high_price: float
    low_price: float
    close_price: float
    volume: float


class HistoryDataManager:
    """
    历史数据管理器

    职责：
    - 获取Binance合约的历史K线数据
    - 提供数据缓存功能
    - 执行数据质量检查
    - 遵循项目现有的配置和日志规范
    """

    def __init__(self):
        """初始化历史数据管理器"""
        self.config = ConfigManager()
        self.logger = TradingLogger()
        self._client: Optional[BinanceClient] = None

        # 缓存目录路径
        self.cache_dir = os.path.join("data", "backtest_cache")
        os.makedirs(self.cache_dir, exist_ok=True)

        self.logger.info("历史数据管理器初始化完成", module="history_data_manager")

    def _get_client(self) -> BinanceClient:
        """
        获取或创建Binance客户端实例

        返回值：
            BinanceClient: 币安API客户端实例
        """
        if self._client is None:
            # 公共API无需认证，但使用空字符串保持接口一致性
            self._client = BinanceClient("", "")

        return self._client

    def fetch_klines(self, symbol: str, interval: str,
                     start_str: str, end_str: str) -> List[KlineData]:
        """
        从Binance API获取K线数据

        参数：
            symbol (str): 交易对名称，如 "BTCUSDT"
            interval (str): K线时间间隔，支持: 1m/5m/15m/1h/4h/1d
            start_str (str): 开始时间字符串，格式：YYYY-MM-DD 或 YYYY-MM-DD HH:MM:SS
            end_str (str): 结束时间字符串，格式：YYYY-MM-DD 或 YYYY-MM-DD HH:MM:SS

        返回值：
            List[KlineData]: K线数据列表，按时间升序排列

        使用示例：
            klines = manager.fetch_klines("BTCUSDT", "1h", "2024-01-01", "2024-01-02")
        """
        # 校验时间间隔
        valid_intervals = ["1m", "5m", "15m", "1h", "4h", "1d"]
        if interval not in valid_intervals:
            raise ValueError(
                f"不支持的时间间隔: {interval}，支持: {valid_intervals}"
            )

        self.logger.info(
            f"开始获取 {symbol} {interval} K线数据 "
            f"从 {start_str} 到 {end_str}",
            module="history_data_manager"
        )

        # 先检查本地缓存
        cached_data = self.load_from_cache(symbol, interval)
        if cached_data:
            self.logger.info(
                f"发现本地缓存 | {symbol}_{interval}.json | "
                f"共 {len(cached_data)} 条数据",
                module="history_data_manager"
            )
        else:
            self.logger.info(
                f"无本地缓存，将从API获取数据 | {symbol} {interval}",
                module="history_data_manager"
            )

        try:
            client = self._get_client()

            # 将字符串转换为时间戳（毫秒）
            # 支持两种格式：YYYY-MM-DD 或 YYYY-MM-DD HH:MM:SS
            try:
                start_timestamp = int(
                    datetime.strptime(start_str, "%Y-%m-%d %H:%M:%S").timestamp() * 1000
                )
            except ValueError:
                start_timestamp = int(
                    datetime.strptime(start_str, "%Y-%m-%d").timestamp() * 1000
                )

            try:
                end_timestamp = int(
                    datetime.strptime(end_str, "%Y-%m-%d %H:%M:%S").timestamp() * 1000
                )
            except ValueError:
                end_timestamp = int(
                    datetime.strptime(end_str, "%Y-%m-%d").timestamp() * 1000
                )

            # 处理分页获取K线数据，每页1000条
            klines = []
            current_start = start_timestamp
            page_count = 0

            self.logger.info(
                f"开始分页获取数据 | 起始时间戳: {current_start} | "
                f"结束时间戳: {end_timestamp}",
                module="history_data_manager"
            )

            while current_start < end_timestamp:
                page_count += 1

                # 调用API获取K线数据
                kline_data = client.futures_klines(
                    symbol=symbol,
                    interval=interval,
                    startTime=current_start,
                    endTime=end_timestamp,
                    limit=1000  # 最大返回1000条记录
                )

                self.logger.debug(
                    f"第{page_count}次API请求 | 返回 {len(kline_data)} 条数据 | "
                    f"起始: {datetime.fromtimestamp(current_start/1000)}",
                    module="history_data_manager"
                )

                # 转换为KlineData对象并添加到结果列表
                for kline in kline_data:
                    klines.append(KlineData(
                        timestamp=kline[0],
                        open_price=float(kline[1]),
                        high_price=float(kline[2]),
                        low_price=float(kline[3]),
                        close_price=float(kline[4]),
                        volume=float(kline[5])
                    ))

                # 更新下一页起始时间
                if len(kline_data) < 1000:  # 已经到末尾
                    break

                current_start = kline_data[-1][0] + 1  # 下一条记录的时间戳
                time.sleep(0.1)  # 避免API频率限制

            self.logger.success(
                f"数据获取完成 | 共 {page_count} 次请求 | "
                f"获取 {len(klines)} 条 {symbol} {interval} K线数据",
                module="history_data_manager"
            )

            # 自动保存到缓存（方便下次使用）
            if len(klines) > 0:
                cache_success = self.save_to_cache(symbol, interval, klines)
                if cache_success:
                    self.logger.info(
                        f"已自动保存到本地缓存",
                        module="history_data_manager"
                    )

            return klines

        except BinanceAPIException as e:
            error_msg = f"获取K线数据时发生API错误: {e.message}"
            self.logger.error(error_msg, module="history_data_manager")
            raise RuntimeError(error_msg)
        except Exception as e:
            error_msg = f"获取K线数据时发生未知错误: {str(e)}"
            self.logger.error(error_msg, module="history_data_manager")
            raise RuntimeError(error_msg)

    def save_to_cache(self, symbol: str, interval: str,
                      data: List[KlineData]) -> bool:
        """
        将K线数据保存到本地缓存文件

        参数：
            symbol (str): 交易对名称
            interval (str): 时间间隔
            data (List[KlineData]): K线数据列表

        返回值：
            bool: 保存成功返回True，失败返回False
        """
        try:
            filename = f"{symbol}_{interval}.json"
            filepath = os.path.join(self.cache_dir, filename)

            # 将数据转换为字典格式便于序列化
            data_dict = [{
                'timestamp': k.timestamp,
                'open_price': k.open_price,
                'high_price': k.high_price,
                'low_price': k.low_price,
                'close_price': k.close_price,
                'volume': k.volume
            } for k in data]

            with open(filepath, 'w', encoding='utf-8') as f:
                json.dump(data_dict, f, ensure_ascii=False, indent=2)

            self.logger.info(
                f"成功保存 {len(data)} 条数据到缓存: {filename}",
                module="history_data_manager"
            )
            return True

        except Exception as e:
            error_msg = f"保存缓存失败: {str(e)}"
            self.logger.error(error_msg, module="history_data_manager")
            return False

    def load_from_cache(self, symbol: str,
                        interval: str) -> Optional[List[KlineData]]:
        """
        从本地缓存文件加载K线数据

        参数：
            symbol (str): 交易对名称
            interval (str): 时间间隔

        返回值：
            Optional[List[KlineData]]: 成功返回K线数据列表，失败返回None
        """
        try:
            filename = f"{symbol}_{interval}.json"
            filepath = os.path.join(self.cache_dir, filename)

            if not os.path.exists(filepath):
                self.logger.warning(
                    f"缓存文件不存在: {filename}",
                    module="history_data_manager"
                )
                return None

            with open(filepath, 'r', encoding='utf-8') as f:
                data_dict = json.load(f)

            # 转换为KlineData对象列表
            klines = [KlineData(**item) for item in data_dict]

            self.logger.info(
                f"从缓存成功加载 {len(klines)} 条数据: {filename}",
                module="history_data_manager"
            )
            return klines

        except Exception as e:
            error_msg = f"加载缓存失败: {str(e)}"
            self.logger.error(error_msg, module="history_data_manager")
            return None

    def check_data_quality(self, data: List[KlineData]) -> Dict[str, Any]:
        """
        检查K线数据的质量

        参数：
            data (List[KlineData]): K线数据列表

        返回值：
            Dict[str, Any]: 质量检查报告字典
        """
        if not data:
            return {
                'is_valid': False,
                'error_count': 0,
                'warning_count': 0,
                'messages': ['数据为空']
            }

        # 初始化报告
        report = {
            'is_valid': True,
            'error_count': 0,
            'warning_count': 0,
            'messages': []
        }

        # 检查价格数据异常
        for i, kline in enumerate(data):
            # 检查价格是否为非负数
            if kline.open_price < 0:
                report['is_valid'] = False
                report['error_count'] += 1
                report['messages'].append(
                    f"第{i+1}行: 开盘价为负数: {kline.open_price}"
                )

            if kline.high_price < 0:
                report['is_valid'] = False
                report['error_count'] += 1
                report['messages'].append(
                    f"第{i+1}行: 最高价为负数: {kline.high_price}"
                )

            if kline.low_price < 0:
                report['is_valid'] = False
                report['error_count'] += 1
                report['messages'].append(
                    f"第{i+1}行: 最低价为负数: {kline.low_price}"
                )

            if kline.close_price < 0:
                report['is_valid'] = False
                report['error_count'] += 1
                report['messages'].append(
                    f"第{i+1}行: 收盘价为负数: {kline.close_price}"
                )

            # 检查价格是否合理（最高价 >= 最低价）
            if kline.high_price < kline.low_price:
                report['is_valid'] = False
                report['error_count'] += 1
                report['messages'].append(
                    f"第{i+1}行: 最高价小于最低价 "
                    f"({kline.high_price} < {kline.low_price})"
                )

            # 检查价格是否为零（警告级别）
            if kline.open_price == 0:
                report['warning_count'] += 1
                report['messages'].append(f"第{i+1}行: 开盘价为0")

            if kline.close_price == 0:
                report['warning_count'] += 1
                report['messages'].append(f"第{i+1}行: 收盘价为0")

        # 如果没有错误和警告，报告为有效数据
        if report['error_count'] == 0 and report['warning_count'] == 0:
            report['messages'].append("数据质量良好")

        return report


def get_history_data_manager() -> HistoryDataManager:
    """获取全局唯一的HistoryDataManager实例"""
    return HistoryDataManager()
