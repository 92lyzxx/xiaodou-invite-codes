@echo off
chcp 65001 >nul
cd /d "%~dp0"
title 小豆邀请码 · 停止

where python >nul 2>nul
if errorlevel 1 (
  echo.
  echo 没有找到 Python，请先安装：https://www.python.org/downloads/
  echo 安装时记得勾选 "Add Python to PATH"。
  echo.
  pause
  exit /b 1
)

python "%~dp0stop.py"
echo.
pause
