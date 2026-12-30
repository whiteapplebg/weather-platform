@echo off
setlocal
cd /d "%~dp0.."
call scripts\offline.bat start "%~1"
exit /b %errorlevel%
