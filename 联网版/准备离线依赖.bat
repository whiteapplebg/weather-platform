@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0.."
echo 仅首次安装内网版需要。这里下载 Python 依赖，天气资料可在内网本机网页开启自动更新。
set "BASE=py -3.14"
if exist ".venv\Scripts\python.exe" set "BASE=.venv\Scripts\python.exe"
%BASE% -m pip --disable-pip-version-check download --only-binary=:all: -r requirements-runtime.txt -d wheelhouse
set "RESULT=%errorlevel%"
if "%RESULT%"=="0" (
  echo 已保存到项目根目录的 wheelhouse 文件夹。分机部署时请复制到内网项目根目录。
) else (
  echo 准备失败，请检查 Python 3.14 64 位及网络，参阅 docs\OFFLINE.md。
)
if not "%~1"=="--quiet" pause
exit /b %RESULT%
