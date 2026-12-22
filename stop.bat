@echo off
chcp 65001 >nul
title 关闭短信反诈检测系统

echo ========================================
echo   短信反诈检测系统 - 关闭中
echo ========================================
echo.

echo [*] 正在关闭 Flask 应用...
taskkill /f /im python.exe >nul 2>&1
if %errorlevel%==0 (echo [√] Flask 已关闭) else (echo [-] Flask 未在运行)

echo.
echo [*] 正在关闭 Redis...
taskkill /f /im redis-server.exe >nul 2>&1
if %errorlevel%==0 (echo [√] Redis 已关闭) else (echo [-] Redis 未在运行)

echo.
echo ========================================
echo   所有服务已关闭！
echo ========================================
echo.
pause
