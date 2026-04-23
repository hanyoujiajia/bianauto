@echo off
chcp 65001 >nul 2>&1
echo ========================================
echo   币安量化交易系统 - GitHub 重新提交工具
echo ========================================
echo.

:: 检查 Git 是否安装
where git >nul 2>&1
if %ERRORLEVEL% NEQ 0 (
    echo [错误] 未检测到 Git！请先安装 Git: https://git-scm.com/downloads
    pause
    exit /b 1
)

echo [✓] Git 已安装
echo.

:: 显示当前状态
echo [信息] 当前 Git 状态:
echo.
git status --short
echo.

:: 添加所有文件到暂存区
echo [步骤1/4] 正在添加所有修改的文件...
git add .
if %ERRORLEVEL% NEQ 0 (
    echo [错误] git add 失败！
    pause
    exit /b 1
)
echo [✓] 文件已添加到暂存区
echo.

:: 创建提交
echo [步骤2/4] 正在创建提交...
git commit -m "🔧 完善多种止盈策略和止损逻辑

新功能:
- 实现4种止盈策略（保守型/激进型/平衡型/长线型）
- 支持部分平仓功能（多级阶梯止盈）
- 止损基准跟随历史最高点更新（重开仓时上移）
- 同一持仓周期内止损线固定不变（基于突破价格）
- 部分止盈后不影响止损线

修复问题:
- 修复止损后无法重新开仓的Bug（waiting状态现在可被检测）
- 修复Dict类型未导入导致的启动崩溃
- 修复添加币种对话框保存按钮显示不全的问题
- 优化启动监控的状态提示（分阶段显示进度）

文档更新:
- 更新spec.md：详细说明止损价格计算规则
- 添加完整的时间轴示例和多轮持仓演示
- 新增README.md项目说明文档
- 新增config.yaml.example配置模板
- 创建push_to_github.bat一键提交脚本

技术改进:
- risk_manager.py: 重写check_take_profit()支持多级策略
- trading_engine.py: 新增close_partial_position()方法
- main.py: 重写on_take_profit()支持分批止盈回调
- price_monitor.py: 支持waiting状态的突破检测
- GUI界面: 添加止盈策略选择下拉框"
if %ERRORLEVEL% NEQ 0 (
    echo [警告] 没有文件需要提交（可能已经提交过）
    echo.
    echo 尝试直接推送...
    goto :push_only
)
echo [✓] 提交创建成功
echo.

:push_only
:: 推送到 GitHub
echo [步骤3/4] 正在推送到 GitHub...
echo.
echo ==================================================
echo   目标仓库: https://github.com/hanyoujiajia/bianauto.git
echo ==================================================
echo.
pause

git push -u origin main

if %ERRORLEVEL% EQU 0 (
    echo.
    echo ========================================
    echo   ✅ 推送成功！
    echo ========================================
    echo.
    echo 访问您的代码库:
    echo https://github.com/hanyoujiajia/bianauto
    echo.
) else (
    echo.
    echo ========================================
    echo   ❌ 推送失败！
    echo ========================================
    echo.
    echo 可能的原因:
    echo 1. 未配置远程仓库地址
    echo 2. 认证失败 - 需要使用 Personal Access Token
    echo 3. 网络连接问题
    echo.
    echo 解决方案:
    echo.
    echo 如果是首次推送，请先添加远程仓库:
    echo   git remote add origin https://github.com/hanyoujiajia/bianauto.git
    echo   git push -u origin main
    echo.
    echo 如果认证失败:
    echo 1. 访问 https://github.com/settings/tokens
    echo 2. 点击 "Generate new token (classic)"
    echo 3. 勾选 "repo" 权限
    echo 4. 复制 Token (以 ghp_ 开头)
    echo 5. 推送时在 Password 处粘贴此 Token
    echo.
)

echo.
echo [步骤4/4] 完成!
pause
