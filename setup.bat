@echo off
chcp 65001 >nul
title 环境安装 - 短信反诈检测系统
cd /d "%~dp0"

echo ========================================
echo   首次环境安装（创建虚拟环境并安装依赖）
echo ========================================
echo.

where python >nul 2>&1
if errorlevel 1 (
    echo [错误] 未检测到 Python。
    echo 请先安装 Python 3.10 - 3.12，安装时勾选 "Add Python to PATH"。
    echo 下载地址: https://www.python.org/downloads/
    echo.
    pause
    exit /b 1
)

echo [1/3] 创建虚拟环境 .venv ...
python -m venv .venv
if errorlevel 1 (
    echo [错误] 虚拟环境创建失败，请检查 Python 安装是否完整。
    pause
    exit /b 1
)

echo.
echo [2/3] 升级 pip（清华镜像）...
".venv\Scripts\python.exe" -m pip install --upgrade pip -i https://pypi.tuna.tsinghua.edu.cn/simple

echo.
echo [3/3] 安装项目依赖（含 PyTorch，体积较大，请耐心等待）...
".venv\Scripts\python.exe" -m pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
if errorlevel 1 (
    echo.
    echo [错误] 依赖安装失败，请检查网络后重新运行本脚本。
    pause
    exit /b 1
)

echo.
echo ========================================
echo   安装完成！以后双击 start.bat 即可启动
echo ========================================
pause
