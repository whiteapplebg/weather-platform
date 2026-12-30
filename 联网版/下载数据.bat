@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0.."
echo 此操作更新联网版的预报和卫星。需要交给内网时，请使用「制作内网数据包」。
if not exist ".venv\Scripts\python.exe" (
  echo 请先按项目 README.md 的联网版部署步骤安装依赖。
  pause
  exit /b 1
)
".venv\Scripts\python.exe" main.py --web-update
set "result=%errorlevel%"
pause
exit /b %result%
