@echo off
setlocal
chcp 65001 >nul
title 天气地图 - 内网版
set "PY=.venv-offline\Scripts\python.exe"
set "LOG=logs\offline-setup.log"
set "PYTHONUTF8=1"
set "PYLAUNCHER_ALLOW_INSTALL="
set "PYLAUNCHER_ALWAYS_INSTALL="

:retry
echo.
echo 天气地图 · 内网版
if not exist "logs" mkdir "logs"
if not exist "logs" goto readonly
if "%~1"=="start" if exist "%PY%" if exist ".venv-offline\.ready" goto serve
if not exist "wheelhouse\*.whl" goto missing
if exist "%PY%" goto install

:find_python
set "BASE=.venv\Scripts\python.exe"
if exist "%BASE%" (
    "%BASE%" -c "import sys; sys.exit(sys.version_info[:2] != (3,14) or sys.maxsize < 2**32)" >nul 2>&1
    if not errorlevel 1 goto found
)
set "BASE=py -3.14"
%BASE% -c "import sys; sys.exit(sys.maxsize < 2**32)" >nul 2>&1
if errorlevel 1 (
    echo 未找到 Python 3.14 64 位。请先安装 Python、启动器和 pip，再重新打开本脚本。
    echo 安装说明见 docs\OFFLINE.md 第 1 节。
    goto failed
)

:found
echo [1/3] 正在创建内网版独立环境，请稍候…
%BASE% -m venv .venv-offline >"%LOG%" 2>&1
if errorlevel 1 goto setup_error

:install
echo [2/3] 正在从本地 wheelhouse 安装依赖，无需联网…
"%PY%" -m pip --isolated --disable-pip-version-check install --no-index --only-binary=:all: --find-links=wheelhouse -r requirements-runtime.txt >"%LOG%" 2>&1
if errorlevel 1 goto setup_error
"%PY%" -m pip --disable-pip-version-check check >>"%LOG%" 2>&1
if errorlevel 1 goto setup_error
echo [3/3] 正在检查本地数据，首次使用会放入历史样例…
"%PY%" -m scripts.transfer --offline seed >>"%LOG%" 2>&1
if errorlevel 1 goto setup_error
echo ready>".venv-offline\.ready"
echo 内网版已部署完成。
if "%~2"=="--install-only" exit /b 0

:serve
echo 正在启动地图。请保持此窗口开启，若浏览器未打开，请访问下方网址。
set "OPEN=--open"
if "%~2"=="--no-open" set "OPEN="
"%PY%" frontend\proxy_server.py --offline %OPEN%
if not errorlevel 1 exit /b 0
echo 启动失败。请检查上方错误及 offline-data\service.log，或双击「部署内网版」修复环境。
goto failed

:missing
echo 缺少 wheelhouse 文件夹或其中的 Python 安装包。尚未完成安装。
echo 请先在有网络的电脑上双击「准备离线依赖」。内网发布包中请打开「内网版」文件夹，源码中请打开「联网版」文件夹。
echo 在内网电脑上，请将整个 wheelhouse 文件夹放在项目根目录，与 scripts 文件夹同级。
echo 详细步骤见 docs\OFFLINE.md 第 1 节。
goto failed

:readonly
echo 无法创建日志目录。请把压缩包完整解压到可写入的文件夹。
goto failed

:setup_error
type "%LOG%"
echo 操作失败，详细记录保存在 %LOG%。
echo 请检查 Python 版本及 wheelhouse 文件是否齐全，参见 docs\OFFLINE.md。

:failed
if "%~2"=="--install-only" exit /b 1
if "%~2"=="--quiet" exit /b 1
if "%~2"=="--no-open" exit /b 1
choice /c RX /n /m "处理好后按 R 重试，按 X 关闭窗口。"
if "%errorlevel%"=="1" goto retry
exit /b 1
