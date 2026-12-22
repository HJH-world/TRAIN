@echo off
chcp 65001 >nul
title 短信反诈检测系统
cd /d "%~dp0"

echo ========================================
echo   短信反诈检测系统 - 启动中
echo ========================================
echo.

if not exist ".venv\Scripts\python.exe" (
    echo [错误] 未找到运行环境 .venv
    echo 请先双击运行 setup.bat 完成依赖安装（仅首次需要，需联网）。
    echo.
    pause
    exit /b 1
)

set "REDIS_CLI=%~dp0redis\redis-cli.exe"
set "REDIS_SERVER=%~dp0redis\redis-server.exe"

if exist "%REDIS_SERVER%" (
    "%REDIS_CLI%" -p 6379 ping >nul 2>&1
    if errorlevel 1 (
        echo [*] 启动 Redis...
        start "Redis" /min "%REDIS_SERVER%" "%~dp0redis\redis.windows.conf"
        timeout /t 2 /nobreak >nul
        echo [√] Redis 已启动
    ) else (
        echo [√] Redis 已在运行
    )
) else (
    echo [提示] 未包含 redis 目录，将以无缓存模式运行（不影响检测功能）。
)

if exist "%~dp0faiss_index\faiss_index.bin" (
    echo [*] 启动 RAG 相似案例检索服务，端口 5001 ...
    start "RAG检索服务" /min "%~dp0.venv\Scripts\python.exe" rag_server.py
) else (
    echo [提示] 未找到 faiss_index，跳过 RAG 服务（不影响检测；可运行 python build_rag_kb.py 构建）。
)

echo.
echo [*] 启动 Flask 应用...
echo [*] 本地访问: http://localhost:5000
echo [*] 按 Ctrl+C 停止服务
echo.

set AUTO_TRAIN=false
".venv\Scripts\python.exe" app.py

pause
