@echo off
chcp 65001 >nul
cd /d "%~dp0"
title 小豆邀请码 · 挂机监控

where python >nul 2>nul
if errorlevel 1 (
  echo.
  echo 没有找到 Python，请先安装：https://www.python.org/downloads/
  echo 安装时记得勾选 "Add Python to PATH"。
  echo.
  pause
  exit /b 1
)

echo ============================================
echo   小豆邀请码 · 挂机监控
echo ============================================
echo.
echo 这个窗口会一直开着，发现新邀请码就弹系统通知。
echo 想关掉：直接关掉这个窗口，或双击「停止.bat」。
echo.

python "%~dp0watch.py" --watch --notify
pause
