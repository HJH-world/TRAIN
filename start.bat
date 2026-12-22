@echo off
chcp 65001 >nul
title 短信反诈检测系统

echo ========================================
echo   短信反诈检测系统 - 启动中
echo ========================================
echo.

REM 检查Redis是否已运行
redis-cli -p 6379 ping >nul 2>&1
if %errorlevel%==0 (
    echo [√] Redis 已在运行
) else (
    echo [*] 启动 Redis...
    start "Redis" /min "%~dp0redis\redis-server.exe" "%~dp0redis\redis.windows.conf"
    timeout /t 2 /nobreak >nul
    echo [√] Redis 已启动
)

echo.
echo [*] 启动 Flask 应用...
echo [*] 本地访问: http://localhost:5000
echo [*] 按 Ctrl+C 停止服务
echo.

cd /d "%~dp0"
set AUTO_TRAIN=false
"%~dp0.venv\Scripts\python.exe" app.py

pause
