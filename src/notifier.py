# 邮件通知系统 - 在关键交易事件时发送邮件通知
# 触发场景：
#   - 开仓成功（发送：币种、入场价、数量、突破基准价）
#   - 止损触发（发送：止损价格、亏损金额、原因）
#   - 止盈触发（发送：止盈价格、盈利金额、收益率）
#   - 风控触发（发送：连续6次止损警告、完整历史）
# 技术实现：SMTP异步发送 + 失败重试机制

import smtplib
import threading
import time
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.utils import formatdate
from datetime import datetime
from typing import Dict, Any, List, Optional
from .config_manager import ConfigManager
from .logger import TradingLogger


class EmailNotifier:
    """
    邮件通知器 - 异步发送交易事件邮件
    
    职责：
    - 在开仓/止损/止盈/风控触发时发送邮件通知
    - 使用SMTP协议异步发送，不阻塞主交易流程
    - 发送失败时自动重试（最多3次）
    - 支持4种邮件模板
    
    配置要求：
    - config/config.yaml 中 notification.enabled = true
    - 配置SMTP服务器信息（QQ邮箱/Gmail/163等）
    
    使用方式：
        notifier = EmailNotifier()
        notifier.send_open_position_email(coin_data, order_result)
    """
    
    _instance = None
    _initialized = False
    
    def __new__(cls):
        """单例模式"""
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance
    
    def __init__(self):
        """初始化邮件通知器"""
        if self._initialized:
            return
        
        self.config = ConfigManager()
        self.logger = TradingLogger()
        
        # 加载邮件配置
        notif_config = self.config.get_notification_config()
        self.enabled = notif_config.get("enabled", False)
        smtp_config = notif_config.get("smtp", {})
        
        self.smtp_server = smtp_config.get("server", "smtp.qq.com")
        self.smtp_port = smtp_config.get("port", 465)
        self.sender_email = smtp_config.get("sender_email", "")
        self.sender_password = smtp_config.get("sender_password", "")
        self.use_ssl = smtp_config.get("use_ssl", True)
        self.receiver_emails = notif_config.get("receiver_emails", ["781286586@qq.com"])
        
        self.max_retries = notif_config.get("max_retries", 3)
        self.retry_delays = notif_config.get("retry_delays", [5, 10, 30])
        
        if self.enabled and (not self.sender_email or not self.sender_password):
            self.logger.warning("邮件通知已启用但发件人邮箱或密码未配置", module="notifier")
        elif self.enabled:
            self.logger.info(
                f"邮件通知已启用 | 发件人:{self.sender_email} | 收件人:{len(self.receiver_emails)}个",
                module="notifier"
            )
        else:
            self.logger.warning("邮件通知功能已禁用", module="notifier")
        
        self._initialized = True
    
    def send_open_position_email(self, coin_data: Dict[str, Any], order_result: Dict[str, Any]):
        """
        发送开仓成功邮件
        
        参数：
            coin_data: 币种配置信息字典
            order_result: 交易引擎返回的开仓结果字典
        """
        if not self.enabled:
            return
        
        subject = f"[币安量化交易] 开多成功 - {coin_data['symbol']} - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
        
        body = f"""交易事件：开多单成功
时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
币种：{coin_data['symbol']}
入场价格：${order_result.get('entry_price') or 0:,.6f}
开仓数量：{order_result.get('quantity') or 0:.6f}
开仓金额：${order_result.get('usdt_amount') or 0:.2f} USDT
突破基准价：${coin_data.get('last_breakthrough_price') or coin_data.get('breakthrough_price') or 0:,.6f}
止损线：${coin_data.get('stop_loss_price') or 0:,.6f} (-1%)
止盈线：${coin_data.get('take_profit_price') or 0:,.6f} (+10%)
当前状态：持仓监控中
订单ID：{order_result.get('order_id') or 'N/A'}"""
        
        self._send_email_async(subject, body)
    
    def send_stop_loss_email(self, symbol: str, close_result: Dict[str, Any], risk_info: Dict[str, Any]):
        """
        发送止损通知邮件
        
        参数：
            symbol: 币种名称
            close_result: 平仓结果（包含出场价格和盈亏）
            risk_info: 风险管理器提供的信息（基准价、止损次数等）
        """
        if not self.enabled:
            return
        
        subject = f"[币安量化交易] 止损平仓 - {symbol} - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
        
        body = f"""交易事件：止损平仓
时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
币种：{symbol}
止损价格：${close_result.get('exit_price') or 0:,.6f}
亏损金额：${close_result.get('pnl') or 0:+,.2f} USDT
亏损比例：{close_result.get('pnl_percentage') or 0:+.2f}%
突破基准价：${risk_info.get('breakthrough_price') or 0:,.6f}
止损线：${risk_info.get('stop_loss_price') or 0:,.6f}
累计止损次数：{risk_info.get('consecutive_stop_loss', 0)}/{self.config.get_trading_params()['max_consecutive_stop_loss']}
下一步：继续监控，等待创新高后可重新开仓"""
        
        self._send_email_async(subject, body)
    
    def send_take_profit_email(self, symbol: str, close_result: Dict[str, Any], risk_info: Dict[str, Any]):
        """
        发送止盈祝贺邮件
        
        参数：
            symbol: 币种名称
            close_result: 平仓结果
            risk_info: 风险管理信息
        """
        if not self.enabled:
            return
        
        subject = f"[币安量化交易] 止盈完成 - {symbol} - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
        
        body = f"""交易事件：止盈平仓
时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
币种：{symbol}
止盈价格：${close_result.get('exit_price') or 0:,.6f}
盈利金额：${close_result.get('pnl') or 0:+,.2f} USDT
收益率：{close_result.get('pnl_percentage') or 0:+.2f}%
突破基准价：${risk_info.get('breakthrough_price') or 0:,.6f}
止盈线：${risk_info.get('take_profit_price') or 0:,.6f}
该币种已完成交易，将从监控列表移除
恭喜盈利！"""
        
        self._send_email_async(subject, body)
    
    def send_risk_control_email(self, symbol: str, stop_loss_history: List[Dict]):
        """
        发送风控触发警告邮件（连续6次止损后调用）
        
        参数：
            symbol: 币种名称
            stop_loss_history: 历史止损记录列表
        """
        if not self.enabled:
            return
        
        total_loss = sum(h.get('pnl', 0) for h in stop_loss_history)
        
        subject = f"[币安量化交易] 风控触发 - {symbol} - 连续止损{len(stop_loss_history)}次"
        
        history_text = "\n".join([
            f"  第{i+1}次: 止损价 ${h.get('exit_price') or 0:,.6f} | 亏损 ${h.get('pnl') or 0:+,.2f} | {h.get('timestamp', 'N/A')}"
            for i, h in enumerate(stop_loss_history)
        ])
        
        body = f"""风控保护机制触发

币种：{symbol}
触发时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
连续止损次数：{len(stop_loss_history)} 次（已达上限）
总亏损金额：${total_loss:,.2f} USDT

止损历史记录：
{history_text}

已自动停止该币种的所有交易操作
建议：请分析该币种的市场趋势，考虑调整策略或移除该币种
如需恢复交易，可通过界面手动重新添加该币种（止损计数将重置）"""
        
        self._send_email_async(subject, body)
    
    def _send_email_async(self, subject: str, body: str):
        """
        异步发送邮件（在独立线程中执行，不阻塞主流程）
        """
        thread = threading.Thread(
            target=self._do_send_email,
            args=(subject, body),
            name="EmailSender",
            daemon=True
        )
        thread.start()
        self.logger.debug(f"邮件发送任务已提交: {subject[:30]}...", module="notifier")
    
    def _do_send_email(self, subject: str, body: str):
        """
        实际执行邮件发送（带重试机制）
        """
        if not self.sender_email or not self.sender_password:
            self.logger.error("邮件发送失败：发件人邮箱或密码未配置", module="notifier")
            return
        
        for attempt in range(self.max_retries):
            try:
                # 构建邮件对象
                msg = MIMEMultipart('alternative')
                msg['Subject'] = subject
                msg['From'] = self.sender_email
                msg['To'] = ", ".join(self.receiver_emails)
                msg['Date'] = formatdate(localtime=True)
                
                # HTML格式邮件内容（更美观）
                html_body = body.replace('\n', '<br>\n')
                html_part = MIMEText(html_body, 'html', 'utf-8')
                msg.attach(html_part)
                
                # 连接SMTP服务器并发送
                if self.use_ssl:
                    server = smtplib.SMTP_SSL(self.smtp_server, self.smtp_port, timeout=30)
                else:
                    server = smtplib.SMTP(self.smtp_server, self.smtp_port, timeout=30)
                    server.starttls()
                
                server.login(self.sender_email, self.sender_password)
                server.sendmail(self.sender_email, self.receiver_emails, msg.as_string())
                server.quit()
                
                self.logger.success(f"邮件发送成功: {subject[:40]}...", module="notifier")
                return
                
            except Exception as e:
                self.logger.error(
                    f"邮件发送失败 (尝试 {attempt+1}/{self.max_retries}): {str(e)}",
                    module="notifier"
                )
                if attempt < self.max_retries - 1:
                    time.sleep(self.retry_delays[attempt])
        
        self.logger.error(f"[错误] 邮件最终发送失败（已重试{self.max_retries}次）: {subject[:40]}...", module="notifier")


def get_notifier() -> EmailNotifier:
    """获取全局唯一的EmailNotifier实例"""
    return EmailNotifier()
