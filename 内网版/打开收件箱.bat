@echo off
setlocal
cd /d "%~dp0.."
if not exist "offline-data\inbox" mkdir "offline-data\inbox"
explorer.exe "%CD%\offline-data\inbox"
