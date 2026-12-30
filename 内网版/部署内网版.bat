@echo off
setlocal
cd /d "%~dp0.."
call scripts\offline.bat install "%~1"
exit /b %errorlevel%
