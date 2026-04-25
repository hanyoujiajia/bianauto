# 币安永续合约半自动化量化交易系统 - 主程序入口
# 功能：初始化各模块、启动GUI界面、协调交易流程

import sys
import os
import io

# ===== Windows控制台UTF-8编码修复 =====
# 解决Windows下打印emoji字符报错: UnicodeEncodeError: 'gbk' codec can't encode character
if sys.platform == 'win32':
    # 设置标准输出的编码为UTF-8
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')

# 将项目根目录添加到Python搜索路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def main():
    """
    主函数 - 程序入口点

    执行流程：
    1. 初始化配置管理器（加载config.yaml和币种列表）
    2. 初始化日志系统（双输出模式）
    3. 初始化核心业务模块（价格监控、交易引擎、风险管理、邮件通知）
    4. 创建并显示GUI主窗口
    5. 连接各模块的回调函数
    6. 进入GUI主循环

    返回值：
        无（程序运行直到用户关闭窗口退出）
    """

    print("=" * 65)
    print("  币安永续合约半自动化量化交易系统 v1.0")
    print("  正在启动...")
    print("=" * 65)

    # ===== 步骤1: 初始化基础模块 =====
    from typing import Dict  # 类型注解支持
    from src.config_manager import ConfigManager
    from src.logger import TradingLogger

    config = ConfigManager()
    logger = TradingLogger()

    logger.info("=" * 50, module="main")
    logger.info("  系统启动中...", module="main")
    logger.info("=" * 50, module="main")

    # 检查API密钥是否配置
    api_key, api_secret = config.get_api_credentials()
    if not api_key or not api_secret:
        logger.warning(
            "API密钥未配置！请在 config/config.yaml 中填写 api_key 和 api_secret",
            module="main"
        )
        print("\n警告: API密钥未配置，部分功能将无法使用")
        print("   请编辑 config/config.yaml 文件填写您的币安API密钥\n")

    # ===== 步骤2: 初始化业务模块 =====
    from src.price_monitor import PriceMonitor
    from src.trading_engine import TradingEngine
    from src.risk_manager import RiskManager
    from src.notifier import EmailNotifier

    logger.info("正在初始化业务模块...", module="main")

    price_monitor = PriceMonitor()      # 价格监控器
    trading_engine = TradingEngine()     # 交易执行引擎
    risk_mgr = RiskManager()             # 风险管理器
    notifier = EmailNotifier()           # 邮件通知器

    logger.success("所有业务模块初始化完成", module="main")

    # ===== 步骤3: 创建GUI主窗口 =====
    from src.gui.main_window import MainWindow

    logger.info("正在创建图形界面...", module="main")

    try:
        window = MainWindow()
        logger.success("GUI主窗口创建成功", module="main")
    except Exception as e:
        logger.error(f"GUI创建失败: {str(e)}", module="main")
        print(f"\n错误: 无法创建图形界面 - {str(e)}")
        print("   请确保已安装Tkinter库（Python标准库，通常自带）\n")
        input("按回车键退出...")
        sys.exit(1)

    # ===== 步骤4: 连接模块间回调函数 =====
    def on_breakthrough(symbol: str, current_price: float):
        """
        价格突破回调 - 当检测到突破时调用

        处理逻辑：
        1. 立即锁定状态为"active"防止重复触发
        2. 执行开仓操作
        3. 开仓成功则更新入场价和止损止盈
        4. 开仓失败则回退状态为"monitoring"
        
        适用场景：
        - monitoring 状态：首次开仓突破
        - waiting 状态：止损后创新高重新开仓
        """
        logger.warning(f"[突破回调] {symbol} 突破价格! 当前: ${current_price:.6f}", module="main")

        coin = config.get_coin(symbol)
        if not coin:
            return

        # 关键修复：立即锁定状态为"active"，防止重复触发突破回调
        # （因为开仓需要几秒钟，期间其他线程可能再次检测到突破）
        # 支持两种状态的突破：monitoring（首次）和 waiting（止损后重新开仓）
        if coin["status"] not in ["monitoring", "waiting"]:
            logger.warning(
                f"{symbol} 忽略重复突破信号 | 当前状态: {coin['status']} (非monitoring/waiting)",
                module="main"
            )
            return

        # 立即标记为持仓中（防止并发重复调用）
        config.update_coin(symbol, status="active")
        logger.info(f"[锁定] {symbol} 状态已锁定为'持仓中'，开始执行开仓...", module="main")

        # 执行开仓操作（使用配置的保证金模式和杠杆）
        position_size = coin.get("position_size", 300)
        margin_mode = coin.get("margin_mode", "ISOLATED")
        leverage = coin.get("leverage", 10)

        logger.info(
            f"开仓参数: 金额=${position_size} | 模式={margin_mode} | 杠杆={leverage}x",
            module="main"
        )

        order_result = trading_engine.open_position(symbol, position_size, margin_mode, leverage)

        if order_result["success"]:
            entry_price = order_result["entry_price"]

            # 获取突破基准价（用于计算固定止损线）
            # 优先使用配置的breakthrough_price，否则使用实际入场价
            breakthrough_config = coin.get("breakthrough_price", 0) or entry_price

            # 开仓成功 - 更新完整的持仓信息
            config.update_coin(
                symbol,
                status="active",  # 保持持仓中
                last_breakthrough_price=entry_price,  # 用于重开仓判断（会随新高更新）
                stop_loss_base_price=breakthrough_config,  # 固定的止损基准价（不变!）
                stop_loss_price=risk_mgr.calculate_stop_loss_price(breakthrough_config),
                take_profit_price=risk_mgr.calculate_take_profit_price(breakthrough_config),
                entry_price=entry_price
            )

            # 发送开仓成功邮件
            coin_data = config.get_coin(symbol)
            notifier.send_open_position_email(coin_data, order_result)

            # 安全获取价格（防止None值）
            sl_price = config.get_coin(symbol).get('stop_loss_price') or 0
            tp_price = config.get_coin(symbol).get('take_profit_price') or 0

            # 记录到独立的交易日志文件 (logs/trades.log)
            logger.trade("OPEN", symbol, {
                'entry_price': entry_price,
                'quantity': order_result.get('quantity', 0),
                'usdt_amount': order_result.get('usdt_amount', position_size),
                'breakthrough_price': breakthrough_config,  # ✅ 使用固定的突破基准价
                'stop_loss_price': sl_price,
                'take_profit_price': tp_price,
                'margin_mode': coin_data.get('margin_mode', 'ISOLATED'),
                'leverage': coin_data.get('leverage', 10)
            })

            logger.success(
                f"{symbol} 开仓完成 | 入场价: ${entry_price:.6f} | "
                f"止损: ${sl_price:.6f} | "
                f"止盈: ${tp_price:.6f}",
                module="main"
            )
        else:
            # 开仓失败 - 回退状态
            # 根据之前的状态决定回退目标：monitoring → monitoring, waiting → waiting
            original_status = coin.get("status", "monitoring")
            logger.error(f"{symbol} 开仓失败: {order_result['message']}", module="main")
            config.update_coin(
                symbol,
                status=original_status,  # 回退到原始状态
                entry_price=None,
                stop_loss_price=None,
                take_profit_price=None,
                last_breakthrough_price=None
            )
            status_text = "监控中" if original_status == "monitoring" else "待观察"
            logger.info(
                f"{symbol} 已回退为{status_text}状态，等待下次价格突破",
                module="main"
            )

    def on_stop_loss(symbol: str, current_price: float):
        """
        止损触发回调 - 当检测到价格触及止损线时调用

        处理逻辑：
        1. 执行平仓操作
        2. 增加连续止损计数
        3. 检查是否达到风控限制（6次）
        4. 如果未达到限制：更新状态为waiting（等待创新高后重新开仓）
        5. 如果达到限制：更新状态为blocked（停止该币种交易）
        6. 发送止损邮件通知
        """
        logger.warning(f"[止损回调] {symbol} 触发止损！当前价: ${current_price:.6f}", module="main")

        coin = config.get_coin(symbol)
        if not coin or coin["status"] != "active":
            logger.warning(f"{symbol} 忽略止损信号 | 当前状态非active", module="main")
            return

        # 1. 执行平仓
        close_result = trading_engine.close_position(symbol)

        if close_result["success"]:
            # 2. 增加连续止损计数
            new_count = risk_mgr.increment_stop_loss_count(symbol)

            # 3. 获取风险信息（使用固定的止损基准价）
            breakthrough_price = coin.get("stop_loss_base_price") or \
                               coin.get("breakthrough_price") or \
                               coin.get("entry_price", 0)
            sl_info = {
                "breakthrough_price": breakthrough_price,
                "stop_loss_price": coin.get("stop_loss_price", 0),
                "consecutive_stop_loss": new_count
            }

            # 4. 检查是否达到风控限制
            should_block, reason = risk_mgr.check_risk_limit(symbol)

            if should_block:
                # 达到6次止损 → 停止该币种
                config.update_coin(
                    symbol,
                    status="blocked",
                    entry_price=None,
                    stop_loss_price=None,
                    take_profit_price=None
                )

                # 记录风控触发事件到交易日志
                logger.trade("RISK_BLOCK", symbol, {
                    'consecutive_stop_loss': new_count,
                    'reason': f'连续{new_count}次止损已达上限({risk_mgr.max_consecutive_stop_loss}次)'
                })

                logger.critical(
                    f"[风控] {symbol} 已达最大连续止损次数({new_count}次)，已停止交易",
                    module="main"
                )
            else:
                # 未达到限制 → 等待创新高重新开仓
                config.update_coin(
                    symbol,
                    status="waiting",
                    entry_price=None,
                    stop_loss_price=None,
                    take_profit_price=None
                )
                logger.warning(
                    f"{symbol} 止损完成 | 次数:{new_count}/{risk_mgr.max_consecutive_stop_loss} | "
                    f"状态改为'待观察'，等待创新高后可重新开仓",
                    module="main"
                )

            # 记录止损事件到交易日志文件 (logs/trades.log)
            logger.trade("STOP_LOSS", symbol, {
                'stop_loss_line': sl_info.get('stop_loss_price', 0),  # 预设止损线（基于突破价）
                'trigger_price': current_price,                       # 触发止损时的市场价格
                'exit_price': close_result.get('exit_price'),
                'pnl': close_result.get('pnl'),
                'pnl_percentage': close_result.get('pnl_percentage'),
                'consecutive_loss_count': new_count
            })

            # 发送止损通知邮件
            notifier.send_stop_loss_email(symbol, close_result, sl_info)

            logger.error(
                f"[止损完成] {symbol} 平仓价:${close_result.get('exit_price') or 0:.6f} | "
                f"盈亏:${close_result.get('pnl') or 0:+.2f} | "
                f"累计止损:{new_count}次",
                module="main"
            )
        else:
            logger.error(f"{symbol} 止损平仓失败: {close_result['message']}", module="main")

    def on_take_profit(symbol: str, current_price: float, tp_info: Dict = None):
        """
        止盈触发回调 - 当检测到价格触及止盈线时调用（支持多级分批止盈）
        
        处理逻辑：
        1. 根据止盈策略和触发级别确定平仓比例
        2. 执行部分平仓或全部平仓操作
        3. 记录已触发的止盈级别（用于多级策略追踪）
        4. 如果是最后一级或全部平仓完成：
           - 更新状态为completed
           - 重置连续止损计数为0
           - 发送止盈祝贺邮件通知
        5. 如果还有剩余仓位：
           - 保持active状态继续监控
           - 等待下一级止盈触发
        
        参数：
            symbol (str): 币种名称
            current_price (float): 当前市场价格
            tp_info (Dict): 止盈信息字典（由 risk_manager.check_take_profit 返回）
                - close_ratio: 平仓比例（0.5/1.0等）
                - triggered_tier: 触发的级别编号（1/2/3）
                - tier_name: 级别名称
                - strategy: 策略编号
                - strategy_name: 策略名称
        """
        if not tp_info:
            logger.error(f"{symbol} 止盈回调缺少参数信息", module="main")
            return
        
        close_ratio = tp_info.get("close_ratio", 1.0)
        triggered_tier = tp_info.get("triggered_tier", 1)
        tier_name = tp_info.get("tier_name", "未知级别")
        strategy = tp_info.get("strategy", 1)
        strategy_name = tp_info.get("strategy_name", "保守型")
        
        logger.success(
            f"[止盈回调] {symbol} 触发{tier_name} | 当前价:${current_price:.6f} | "
            f"平仓比例:{close_ratio*100:.0f}% | 策略:{strategy_name}(#{strategy})",
            module="main"
        )
        
        coin = config.get_coin(symbol)
        if not coin or coin["status"] != "active":
            logger.warning(f"{symbol} 忽略止盈信号 | 当前状态非active", module="main")
            return
        
        # 1. 执行部分平仓或全部平仓
        if close_ratio >= 1.0:
            # 全部平仓
            close_result = trading_engine.close_position(symbol)
        else:
            # 部分平仓（多级策略用）
            close_result = trading_engine.close_partial_position(symbol, close_ratio)
        
        if close_result["success"]:
            # 2. 记录已触发的止盈级别
            risk_mgr.record_triggered_tier(symbol, triggered_tier)
            
            # 判断是否完全平仓（最后一级或比例=100%）
            is_full_close = (close_ratio >= 1.0) or (close_result.get("remaining_quantity", 0) <= 0)
            
            if is_full_close:
                # 全部平仓完成
                config.update_coin(
                    symbol,
                    status="completed",
                    entry_price=None,
                    stop_loss_price=None,
                    take_profit_price=None
                )
                
                # 重置止损计数（止盈成功说明亏损已挽回）
                risk_mgr.reset_stop_loss_count(symbol)
                
                # 清空止盈级别记录（完整一轮交易结束）
                risk_mgr.reset_triggered_tiers(symbol)
                
                # 获取风险信息用于邮件
                breakthrough_price = coin.get("last_breakthrough_price", coin.get("breakthrough_price", 0))
                email_tp_info = {
                    "breakthrough_price": breakthrough_price,
                    "take_profit_price": coin.get("take_profit_price", 0),
                    "tier_name": tier_name,
                    "strategy_name": strategy_name
                }
                
                # 发送止盈邮件通知
                notifier.send_take_profit_email(symbol, close_result, email_tp_info)
                
                # 记录止盈事件到交易日志文件 (logs/trades.log)
                logger.trade("TAKE_PROFIT", symbol, {
                    'exit_price': close_result.get('exit_price'),
                    'pnl': close_result.get('pnl'),
                    'pnl_percentage': close_result.get('pnl_percentage'),
                    'tier': tier_name,
                    'strategy': f"{strategy_name}(#{strategy})"
                })
                
                logger.success(
                    f"[止盈完成] {symbol} {tier_name} 全部平仓 | "
                    f"出场价:${close_result.get('exit_price') or 0:.6f} | "
                    f"总盈利:${close_result.get('pnl') or 0:+.2f} "
                    f"({close_result.get('pnl_percentage') or 0:+.2f}%) | "
                    f"该币种已完成交易，从监控列表移除",
                    module="main"
                )
            else:
                # 部分平仓成功，还有剩余仓位
                remaining_qty = close_result.get("remaining_quantity", 0)
                remaining_tiers = tp_info.get("remaining_tiers", [])
                
                logger.success(
                    f"[部分止盈] {symbol} {tier_name} 部分平仓完成 | "
                    f"出场价:${close_result.get('exit_price') or 0:.6f} | "
                    f"本次盈利:${close_result.get('pnl') or 0:+.2f} "
                    f"({close_result.get('pnl_percentage') or 0:+.2f}%) | "
                    f"剩余持仓:{remaining_qty:.6f} | "
                    f"等待下一级止盈: {', '.join(remaining_tiers) if remaining_tiers else '无'}",
                    module="main"
                )
                
                # 记录部分止盈事件到交易日志文件
                logger.trade("TAKE_PROFIT_PARTIAL", symbol, {
                    'exit_price': close_result.get('exit_price'),
                    'pnl': close_result.get('pnl'),
                    'pnl_percentage': close_result.get('pnl_percentage'),
                    'close_ratio': close_ratio,
                    'tier': tier_name,
                    'remaining_quantity': remaining_qty,
                    'next_tiers': remaining_tiers,
                    'strategy': f"{strategy_name}(#{strategy})"
                })
        else:
            logger.error(f"{symbol} 止盈平仓失败: {close_result['message']}", module="main")

    def on_gui_price_update(price_data):
        """GUI价格更新回调 - 使用after()确保在主线程执行（Tkinter线程安全）"""
        def _update_in_main_thread():
            try:
                window.update_monitor_display(price_data)
            except Exception as e:
                logger.error(f"GUI更新失败: {type(e).__name__}: {e}", module="main")
        # 使用root.after()将GUI操作调度到主线程（解决Tkinter线程安全问题）
        window.root.after(0, _update_in_main_thread)

    # 设置价格监控器的回调
    price_monitor.set_breakthrough_callback(on_breakthrough)
    price_monitor.set_stop_loss_callback(on_stop_loss)        # 止损回调
    price_monitor.set_take_profit_callback(on_take_profit)      # 止盈回调
    price_monitor.set_gui_price_callback(on_gui_price_update)

    # 绑定GUI的启动/停止按钮事件（必须重新绑定button的command属性）
    def on_start_with_monitor():
        logger.info("-> [调试] on_start_with_monitor() 被调用", module="main")
        try:
            window._on_start()  # 调用原始的启动方法
            logger.info("-> [调试] original_start() 执行完成", module="main")
        except Exception as e:
            logger.error(f"-> [调试] original_start() 失败: {e}", module="main")

        # 更新GUI状态为"正在初始化..."
        window.root.after(0, lambda: window.monitor_label.config(
            text="正在初始化合约配置...",
            foreground="blue"
        ))
        window.root.update_idletasks()  # 强制刷新GUI

        # 启动前：为所有活跃币种设置保证金模式和杠杆
        active_coins = config.get_active_coins()
        setup_count = 0
        
        if active_coins:
            for coin in active_coins:
                symbol = coin["symbol"]
                margin_mode = coin.get("margin_mode", "ISOLATED")
                leverage = coin.get("leverage", 10)

                try:
                    # 设置保证金模式
                    trading_engine.set_margin_mode(symbol, margin_mode)
                    # 设置杠杆倍数
                    trading_engine.set_leverage(symbol, leverage)

                    logger.success(
                        f"{symbol} 已配置 | 模式:{margin_mode} | 杠杆:{leverage}x",
                        module="main"
                    )
                    setup_count += 1
                except Exception as e:
                    logger.error(
                        f"{symbol} 配置失败: {type(e).__name__}: {e}",
                        module="main"
                    )

            if setup_count > 0:
                logger.success(
                    f"已完成 {setup_count}/{len(active_coins)} 个币种的合约配置",
                    module="main"
                )

        # 更新GUI状态为"正在启动监控..."
        window.root.after(0, lambda: window.monitor_label.config(
            text="正在启动价格监控...",
            foreground="blue"
        ))
        window.root.update_idletasks()

        # 启动价格监控
        try:
            logger.info("-> [调试] 正在调用 price_monitor.start()...", module="main")
            price_monitor.start()
            logger.success("价格监控已启动（双线程模式）", module="main")

            # 启动成功后更新GUI状态
            window.root.after(0, lambda: window.monitor_label.config(
                text="✓ 监控运行中 | 实时获取价格数据...",
                foreground="green"
            ))
            window.root.update_idletasks()

        except Exception as e:
            logger.error(f"-> [调试] price_monitor.start() 失败: {type(e).__name__}: {e}", module="main")
            import traceback
            logger.error(traceback.format_exc(), module="main")

            # 启动失败时更新GUI状态
            window.root.after(0, lambda: window.monitor_label.config(
                text=f"✗ 启动失败: {str(e)}",
                foreground="red"
            ))
            window.root.update_idletasks()

    def on_stop_with_monitor():
        window._on_stop()  # 调用原始的停止方法
        price_monitor.stop()

        # 重置所有币种状态到初始监控状态（清除持仓信息）
        all_coins = config.get_all_coins()
        reset_count = 0
        for coin in all_coins:
            symbol = coin["symbol"]
            if coin["status"] in ["active", "waiting"]:
                config.update_coin(
                    symbol,
                    status="monitoring",
                    entry_price=None,
                    stop_loss_price=None,
                    take_profit_price=None,
                    last_breakthrough_price=None
                )
                reset_count += 1
                logger.info(f"{symbol} 状态已重置为监控中", module="main")

        if reset_count > 0:
            logger.success(
                f"监控已停止 | 已重置 {reset_count} 个币种状态（下次启动将重新开始）",
                module="main"
            )
        else:
            logger.info("价格监控已停止", module="main")

    # 关键修复：重新绑定按钮的command，而不是只替换方法引用
    window.start_btn.config(command=on_start_with_monitor)
    window.stop_btn.config(command=on_stop_with_monitor)

    # ===== 步骤5: 显示欢迎信息 =====
    coins_count = len(config.get_all_coins())
    active_coins = len(config.get_active_coins())

    print(f"\n系统就绪!")
    print(f"   - 已配置币种: {coins_count} 个")
    print(f"   - 活跃监控: {active_coins} 个")
    print(f"   - 日志级别: {config.global_config.get('logging', {}).get('level', 'INFO')}")
    print(f"   - 邮件通知: {'已启用' if config.get_notification_config().get('enabled') else '已禁用'}")
    print("\n提示:")
    print("   1. 点击「添加币种」开始配置您要交易的币种")
    print("   2. 设置突破价格和开仓金额")
    print("   3. 点击「启动监控」开始自动交易")
    print(f"\n{'='*65}\n")

    logger.success(
        f"系统启动完成 | 币种:{coins_count}个 | 活跃:{active_coins}个",
        module="main"
    )

    # ===== 步骤6: 进入GUI主循环 =====
    try:
        window.run()
    except KeyboardInterrupt:
        logger.warning("用户中断程序 (Ctrl+C)", module="main")
    except Exception as e:
        logger.critical(f"程序发生未捕获异常: {str(e)}", module="main")
        import traceback
        logger.error(traceback.format_exc(), module="main")

    # 清理工作
    logger.info("程序正常退出，再见！", module="main")
    print("\n感谢使用币安量化交易系统！")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"\n致命错误: {str(e)}")
        import traceback
        traceback.print_exc()
        input("\n按回车键退出...")
        sys.exit(1)
