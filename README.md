# 🚀 币安永续合约量化交易系统

<div align="center">

![Python](https://img.shields.io/badge/Python-3.8%2B-blue)
![Binance](https://img.shields.io/badge/Binance-Futures-yellow)
![License](https://img.shields.io/badge/License-MIT-green)
![Platform](https://img.shields.io/badge/Platform-Windows%20%7C%20Linux-lightgrey)

**半自动化币安合约量化交易系统 | 支持多种止盈策略**

[功能介绍](#-功能特性) • [快速开始](#-快速开始) • [使用说明](#-使用说明) • [部署指南](#-部署指南)

</div>

---

## ✨ 功能特性

### 🎯 核心交易功能
- ✅ **自动突破开仓** - 价格达到设定值自动开多单
- ✅ **智能止损** - 下跌1%自动止损平仓（市价单）
- ✅ **多级止盈策略** - 4种可选止盈方案：
  - 🛡️ **保守型**: +10% 全部止盈
  - 🔥 **激进型**: +10%/+30%/+50% 三级阶梯止盈
  - ⚖️ **平衡型**: +10%/+50% 两级止盈
  - 📈 **长线型**: +50% 全部止盈
- ✅ **部分平仓** - 支持按比例分批止盈（50%/25%/25%）
- ✅ **风控保护** - 连续止损6次自动停止该币种交易

### 📊 监控与通知
- 🔔 **实时价格监控** - 双线程架构（GUI刷新 + 风险检测）
- 📧 **邮件通知** - 开仓/止盈成功发送邮件提醒
- 📝 **独立交易日志** - `logs/trades.log` 记录所有交易事件
- 🎨 **中文GUI界面** - Tkinter 图形化操作界面

### ⚙️ 高级配置
- 💰 **保证金模式** - 支持逐仓(ISOLATED) / 全仓(CROSSED)
- 🎚️ **杠杆倍数** - 自由设置1-125倍杠杆
- 📏 **高精度价格** - 6位小数精度显示
- 🔐 **安全设计** - API密钥本地存储，不上传云端

---

## 📸 界面预览

```
┌─────────────────────────────────────────────┐
│  币安量化交易系统 v1.0                       │
├─────────────────────────────────────────────┤
│ [▶ 启动监控] [⏹ 停止监控] [+ 添加币种]      │
├─────────────────────────────────────────────┤
│  实时监控面板                                │
│  ✓ BTCUSDT: $67,234.567890 (↑ +2.35%)       │
│  ✓ ETHUSDT: $3,456.789012 (↑ +1.82%)        │
├─────────────────────────────────────────────┤
│  币种列表                                   │
│  ┌──────────────────────────────────┐       │
│  │ 交易对    │ 价格 │ 状态 │ 操作   │       │
│  ├──────────────────────────────────┤       │
│  │ BTCUSDT  │ ...  │ 监控中│ 编辑   │       │
│  │ ETHUSDT  │ ...  │ 持仓中│ 删除   │       │
│  └──────────────────────────────────┘       │
└─────────────────────────────────────────────┘
```

---

## 🚀 快速开始

### 环境要求

- Python 3.8 或更高版本
- Windows / Linux 系统
- 币安账户（已开启合约交易）

### 安装步骤

```bash
# 1. 克隆项目
git clone https://github.com/hanyoujiajia/bianauto.git
cd bianauto

# 2. 创建虚拟环境（推荐）
python -m venv venv
venv\Scripts\activate  # Windows
# source venv/bin/activate  # Linux/Mac

# 3. 安装依赖
pip install -r requirements.txt

# 4. 配置API密钥
copy config\config.yaml.example config\config.yaml
# 编辑 config.yaml，填入您的币安API密钥

# 5. 运行程序
python src/main.py
```

### 获取币安API密钥

1. 登录 [币安官网](https://www.binance.com)
2. 进入 **API Management**
3. 点击 **Create API**
4. 勾选 **Enable Futures**（启用合约权限）
5. 复制 **API Key** 和 **Secret Key**
6. 将密钥填入 `config/config.yaml`

> ⚠️ **安全提示**: 
> - 不要将真实API Key提交到Git！
> - 建议 IP白名单限制访问
> - 定期更换密钥

---

## 📖 使用说明

### 基本操作流程

```
1️⃣ 添加交易币种
   ├── 设置交易对名称（如 BTCUSDT）
   ├── 设定突破价格（达到此价自动开仓）
   ├── 输入开仓金额（USDT）
   ├── 选择保证金模式（逐仓/全仓）
   ├── 设置杠杆倍数（1-125x）
   └── 选择止盈策略（1-4）

2️⃣ 启动监控
   └── 点击 "▶ 启动监控" 按钮

3️⃣ 自动运行
   ├── 实时获取价格数据
   ├── 检测是否触发突破 → 自动开仓
   ├── 监控持仓状态
   ├── 触发止损 → 自动平仓
   └── 触发止盈 → 分批/全部平仓

4️⃣ 查看日志
   └── logs/trades.log （所有交易记录）
```

### 止盈策略详解

| 策略 | 名称 | 触发条件 | 平仓方式 | 适用场景 |
|:----:|------|----------|----------|----------|
| **1** | 保守型 | +10% | 全部平仓 ✓ | 稳健保守，快速锁利 |
| **2** | 激进型 | +10%→50%<br>+30%→25%<br>+50%→25% | 三级阶梯 | 追求最大收益 |
| **3** | 平衡型 | +10%→50%<br>+50%→100% | 两级阶梯 | 兼顾风险收益 |
| **4** | 长线型 | +50% | 全部平仓 ✓ | 长期持有 |

**示例：策略2（激进型）运行流程**
```
开仓入场: $50,000
    ↓
涨到 $55,000 (+10%) → 平掉50%仓位，锁定部分利润
    ↓
涨到 $65,000 (+30%) → 再平25%，继续持有
    ↓
涨到 $75,000 (+50%) → 平最后25%，全部完成 ✓
    ↓
发送止盈邮件 + 重置止损计数
```

---

## 📂 项目结构

```
bianauto/
├── src/                      # 源代码目录
│   ├── main.py               # 主程序入口
│   ├── price_monitor.py      # 价格监控模块
│   ├── trading_engine.py     # 交易执行引擎
│   ├── risk_manager.py       # 风险管理器（止损/止盈）
│   ├── config_manager.py     # 配置管理器
│   ├── notifier.py           # 邮件通知模块
│   ├── logger.py             # 日志系统
│   ├── position_manager.py   # 持仓管理
│   ├── utils.py              # 工具函数
│   └── gui/                  # GUI界面
│       └── main_window.py    # 主窗口实现
├── config/                   # 配置文件
│   ├── config.yaml.example   # 配置示例模板
│   └── config.yaml           # 实际配置（不提交到Git）
├── data/                     # 数据文件（运行时生成）
├── logs/                     # 日志文件
│   ├── trading_bot.log       # 主日志
│   └── trades.log            # 交易记录日志
├── requirements.txt          # Python依赖
├── .gitignore                # Git忽略规则
└── README.md                 # 项目说明文档
```

---

## ⚙️ 配置说明

### config.yaml 主要配置项

```yaml
api:
  api_key: "YOUR_API_KEY"      # 币安API Key
  api_secret: "YOUR_SECRET"     # API Secret
  testnet: false                # 是否使用测试网

trading_params:
  default_position_size: 300    # 默认开仓金额(USDT)
  default_stop_loss_pct: 0.01   # 止损比例(1%)
  default_take_profit_strategy: 1  # 止盈策略(1-4)
  max_consecutive_stop_loss: 6  # 最大连续止损次数

email:
  smtp_server: "smtp.qq.com"
  sender_email: "your@qq.com"
  auth_code: "YOUR_AUTH_CODE"
  receiver_email: "receiver@example.com"
```

---

## 🌐 部署到服务器

### 阿里云部署（推荐香港节点）

```bash
# 1. 购买阿里云ECS（香港/新加坡节点）
# 推荐: 2核4G, Ubuntu 20.04, 3Mbps带宽

# 2. SSH连接服务器
ssh root@your_server_ip

# 3. 克隆项目
git clone https://github.com/hanyoujiajia/bianauto.git
cd bianauto

# 4. 安装Python环境
apt update && apt install -y python3 python3-pip nginx supervisor

# 5. 创建虚拟环境并安装依赖
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# 6. 配置文件
cp config/config.yaml.example config/config.yaml
vim config/config.yaml  # 填入真实API密钥

# 7. 使用Supervisor守护进程
sudo cp deploy/supervisor.conf /etc/supervisor/conf.d/trading_bot.conf
sudo supervisorctl reread && sudo supervisorctl update

# 8. 配置Nginx（如需Web界面）
sudo cp deploy/nginx.conf /etc/nginx/sites-available/trading_bot
sudo ln -sf /etc/nginx/sites-available/trading_bot /etc/nginx/sites-enabled/
sudo systemctl restart nginx
```

详细部署文档请参考：[部署指南.md](docs/deployment.md)

---

## 🔒 安全注意事项

### ✅ 必须做
- [ ] 使用强密码的API Key
- [ ] 开启IP白名单限制
- [ ] 定期轮换API密钥
- [ ] 先用测试网验证策略
- [ ] 配置合理的止损比例

### ❌ 绝对不要
- [ ] 将真实API Key提交到GitHub
- [ ] 在公共电脑上运行
- [ ] 使用过大杠杆（新手建议≤20x）
- [ ] 投入超过承受能力的资金

---

## 📊 性能指标

| 指标 | 数值 |
|------|------|
| CPU占用 | 2核足够支持15个币种 |
| 内存占用 | ~200MB（15个币种） |
| API延迟 | 50-100ms（香港服务器） |
| 刷新频率 | 主线程1秒 / 风险检测0.5秒 |
| 最大支持币种 | 30+个 |

---

## 🤝 贡献指南

欢迎提交 Issue 和 Pull Request！

1. Fork 本项目
2. 创建特性分支 (`git checkout -b feature/AmazingFeature`)
3. 提交更改 (`git commit -m 'Add some AmazingFeature'`)
4. 推送到分支 (`git push origin feature/AmazingFeature`)
5. 开启 Pull Request

---

## 📄 许可证

本项目采用 MIT 许可证 - 查看 [LICENSE](LICENSE) 文件了解详情

---

## ⚠️ 免责声明

**本软件仅供学习和研究使用，不构成投资建议。**

- ⚠️ 数字货币交易存在高风险，可能导致资金损失
- ⚠️ 请在充分了解风险的情况下使用本软件
- ⚠️ 作者不对因使用本软件造成的任何损失负责
- ⚠️ 建议先在测试网环境中充分测试

---

## 📞 联系方式

- 👤 **作者**: hanyoujiajia
- 🌐 **GitHub**: [hanyoujiajia/bianauto](https://github.com/hanyoujiajia/bianauto)
- 📧 **邮箱**: (可在代码中查看)

---

<div align="center">

**如果这个项目对您有帮助，请给一个 ⭐ Star 支持一下！**

Made with ❤️ by hanyoujiajia

</div>
