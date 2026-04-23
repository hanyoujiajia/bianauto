import sys
import os
import io

if sys.platform == 'win32':
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from binance.client import Client as BinanceClient
from src.config_manager import ConfigManager

print("=" * 70)
print("验证 TRIAUSDT 交易对是否存在")
print("=" * 70)

# 获取API凭证
config = ConfigManager()
api_key, api_secret = config.get_api_credentials()
testnet = config.global_config.get("api", {}).get("testnet", False)

print(f"\n连接模式: {'Testnet' if testnet else '正式环境'}")
print(f"API Key: {api_key[:10]}...{api_key[-4:]}")

try:
    client = BinanceClient(api_key, api_secret, testnet=testnet)
    
    # 测试1: 获取服务器时间
    print("\n[测试1] 连接币安服务器...")
    server_time = client.get_server_time()
    print(f"✓ 服务器时间获取成功")
    
    # 测试2: 查询 TRIAUSDT 是否在合约市场
    print("\n[测试2] 查询 TRIAUSDT 合约信息...")
    exchange_info = client.futures_exchange_info()
    
    tria_found = False
    for symbol_info in exchange_info['symbols']:
        if symbol_info['symbol'] == 'TRIAUSDT':
            tria_found = True
            print(f"✓ 找到 TRIAUSDT！")
            print(f"   状态: {symbol_info.get('status', 'N/A')}")
            print(f"   基础资产: {symbol_info.get('baseAsset', 'N/A')}")
            print(f"   报价资产: {symbol_info.get('quoteAsset', 'N/A')}")
            
            # 显示过滤器信息
            for f in symbol_info['filters']:
                filter_type = f['filterType']
                if filter_type in ['LOT_SIZE', 'PRICE_FILTER', 'MIN_NOTIONAL']:
                    print(f"   过滤器 [{filter_type}]: {f}")
            break
    
    if not tria_found:
        print("✗ 未找到 TRIAUSDT")
        print("\n正在搜索包含 'TRIA' 的交易对...")
        matching_symbols = [s['symbol'] for s in exchange_info['symbols'] if 'TRIA' in s['symbol']]
        if matching_symbols:
            print(f"找到相似交易对: {matching_symbols[:10]}")
        else:
            print("未找到任何包含 'TRIA' 的交易对")
        
        # 列出一些可用的交易对供参考
        print("\n示例可用交易对:")
        usdt_pairs = [s['symbol'] for s in exchange_info['symbols'] 
                      if s['symbol'].endswith('USDT') and s['status'] == 'TRADING']
        print(f"总共有 {len(usdt_pairs)} 个USDT交易对")
        print(f"前20个: {usdt_pairs[:20]}")
    
    # 测试3: 直接尝试获取价格
    print("\n[测试3] 尝试获取 TRIAUSDT 价格...")
    try:
        ticker = client.get_symbol_ticker(symbol='TRIAUSDT')
        print(f"✓ 成功获取价格: ${float(ticker['price']):.5f}")
    except Exception as e:
        print(f"✗ 获取价格失败: {type(e).__name__}: {e}")

except Exception as e:
    print(f"\n❌ 发生错误: {type(e).__name__}: {e}")
    import traceback
    traceback.print_exc()

print("\n" + "=" * 70)
