@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo [BAT] launched >> launch.log
set "PY="
where python >nul 2>&1 && set "PY=python"
if not defined PY set "PY=D:\WorkBuddyData\binaries\python\versions\3.13.12\python.exe"
echo [BAT] python=%PY% >> launch.log
"%PY%" "%~dp0launcher.py"
echo [BAT] done exit=%errorlevel% >> launch.log
echo.
echo 启动完成。若托盘无图标，请把本目录 launch.log 发给助手排查。
pause
