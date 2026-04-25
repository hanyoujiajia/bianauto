#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
紧急手动止损脚本 - 当自动止损失效时使用
用法: python emergency_stop_loss.py LABUSDT
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from src.config_manager import ConfigManager
from src.trading_engine import TradingEngine


def manual_stop_loss(symbol: str = None):
    """
    手动执行止损平仓
    
    参数:
        symbol: 币种名称 (如 LABUSDT)，如果不指定则列出所有持仓
    """
    config = ConfigManager()
    engine = TradingEngine()
    
    if not symbol:
        # 列出所有持仓中的币种
        coins = config.get_all_coins()
        active_coins = [c for c in coins if c["status"] == "active"]
        
        if not active_coins:
            print("✅ 当前没有持仓")
            return
        
        print("\n📊 当前持仓列表:")
        print("-" * 80)
        for coin in active_coins:
            entry_price = coin.get("entry_price", 0)
            stop_loss = coin.get("stop_loss_price", 0)
            current = coin.get("current_price", 0)
            print(f"币种: {coin['symbol']}")
            print(f"  入场价: ${entry_price:.6f}" if entry_price else "  入场价: 未设置")
            print(f"  止损价: ${stop_loss:.6f}" if stop_loss else "  止损价: 未设置")
            print(f"  当前价: ${current:.6f}" if current else "  当前价: 获取中...")
            print("-" * 80)
        
        symbol = input("\n请输入要止损的币种名称 (如 LABUSDT): ").strip()
        
        if not symbol:
            print("❌ 未输入币种名称")
            return
    
    # 获取币种信息
    coin = config.get_coin(symbol)
    if not coin:
        print(f"❌ 找不到币种: {symbol}")
        return
    
    if coin["status"] != "active":
        print(f"⚠️  {symbol} 当前状态不是'持仓中' ({coin['status']})，无需止损")
        return
    
    # 确认操作
    entry_price = coin.get("entry_price", 0)
    current_price = coin.get("current_price", 0)
    
    print("\n" + "=" * 80)
    print(f"🚨 准备执行手动止损: {symbol}")
    print("=" * 80)
    print(f"入场价格: ${entry_price:.6f}")
    print(f"当前价格: ${current_price:.6f}" if current_price else "当前价格: 获取中...")
    print(f"持仓数量: {coin.get('position_size', 0)} USDT")
    print("=" * 80)
    
    confirm = input("\n⚠️  确认要手动平仓吗？(输入 YES 确认): ").strip().upper()
    
    if confirm != "YES":
        print("❌ 已取消操作")
        return
    
    # 执行平仓
    print(f"\n⏳ 正在执行平仓 {symbol} ...")
    
    result = engine.close_position(symbol)
    
    if result["success"]:
        print(f"\n✅ ✅ ✅  平仓成功！ ✅ ✅ ✅")
        print(f"订单ID: {result.get('order_id', 'N/A')}")
        print(f"成交价格: ${result.get('avg_price', 0):.6f}")
        print(f"成交数量: {result.get('quantity', 0):.6f}")
        
        # 更新状态
        config.update_coin(
            symbol,
            status="monitoring",
            entry_price=None,
            stop_loss_price=None,
            take_profit_price=None
        )
        
        print(f"\n✅ {symbol} 状态已重置为'监控中'")
    else:
        print(f"\n❌ 平仓失败: {result.get('message', '未知错误')}")


if __name__ == "__main__":
    if len(sys.argv) > 1:
        manual_stop_loss(sys.argv[1])
    else:
        manual_stop_loss()
