@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0.."
title 天气地图 - 联网版
if not exist ".venv\Scripts\python.exe" (
  echo 请先按项目 README.md 的联网版部署步骤安装依赖。
  pause
  exit /b 1
)
echo 联网版使用 data 目录。请保持窗口开启。
set "OPEN=--open"
if "%~1"=="--no-open" set "OPEN="
".venv\Scripts\python.exe" frontend\proxy_server.py %OPEN%
set "result=%errorlevel%"
if not "%result%"=="0" pause
exit /b %result%
