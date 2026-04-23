@echo off
chcp 65001 >nul 2>&1
echo ========================================
echo   币安量化交易系统 - GitHub 提交工具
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

:: 步骤1: 初始化仓库（如果尚未初始化）
if not exist ".git" (
    echo [步骤1/5] 正在初始化 Git 仓库...
    git init
    if %ERRORLEVEL% NEQ 0 (
        echo [错误] Git 初始化失败！
        pause
        exit /b 1
    )
    echo [✓] Git 仓库初始化完成
) else (
    echo [✓] Git 仓库已存在，跳过初始化
)
echo.

:: 步骤2: 配置远程仓库
echo [步骤2/5] 正在配置远程仓库...
git remote remove origin >nul 2>&1
git remote add origin https://github.com/hanyoujiajia/bianauto.git
echo [✓] 远程仓库已配置: https://github.com/hanyoujiajia/bianauto.git
echo.

:: 步骤3: 添加文件到暂存区
echo [步骤3/5] 正在添加文件到暂存区...
git add .
if %ERRORLEVEL% NEQ 0 (
    echo [错误] git add 失败！
    pause
    exit /b 1
)
echo [✓] 文件已添加到暂存区
echo.

:: 步骤4: 创建提交
echo [步骤4/5] 正在创建提交...
git commit -m "🎉 初始化币安量化交易系统 v1.0

功能特性:
- 币安永续合约半自动化交易（支持做多）
- 实时价格监控（双线程架构：GUI刷新+风险检测）
- 自动突破开仓、止损止盈检测
- 支持4种止盈策略（保守型/激进型/平衡型/长线型）
- 部分平仓功能（多级阶梯止盈）
- 邮件通知系统（SMTP异步发送）
- 独立交易日志文件（logs/trades.log）
- Tkinter GUI界面（纯中文）
- 保证金模式/杠杆倍数配置
- 价格精度6位小数

技术栈:
- Python 3.8+
- python-binance (Futures API)
- Tkinter GUI框架
- 多线程架构（线程安全回调）

作者: hanyoujiajia
日期: 2026-04-23"
if %ERRORLEVEL% NEQ 0 (
    echo [警告] 没有文件需要提交（可能已经提交过）
) else (
    echo [✓] 提交创建成功
)
echo.

:: 步骤5: 推送到 GitHub
echo [步骤5/5] 正在推送到 GitHub...
echo.
echo ==================================================
echo   即将推送到: https://github.com/hanyoujiajia/bianauto.git
echo ==================================================
echo.
echo 如果提示输入认证信息：
echo   用户名: 您的GitHub用户名
echo   密码: Personal Access Token (不是GitHub密码)
echo         获取地址: https://github.com/settings/tokens
echo.
pause

git branch -M main
git push -u origin main

if %ERRORLEVEL% EQU 0 (
    echo.
    echo ========================================
    echo   🎉 推送成功！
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
    echo 1. 认证失败 - 需要使用 Personal Access Token
    echo 2. 网络问题 - 请检查网络连接
    echo 3. 权限不足 - 确认您有该仓库的写入权限
    echo.
    echo 解决方案:
    echo 1. 访问 https://github.com/settings/tokens
    echo 2. 点击 "Generate new token (classic)"
    echo 3. 勾选 "repo" 权限
    echo 4. 复制 Token（以 ghp_ 开头）
    echo 5. 重新运行此脚本，输入Token作为密码
    echo.
)

pause
