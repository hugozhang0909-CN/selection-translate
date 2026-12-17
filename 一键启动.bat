@echo off
chcp 65001 >nul
setlocal
title 划词翻译 - 一键启动
cd /d "%~dp0"

echo ============================================
echo   划词翻译悬浮窗  ·  一键启动
echo ============================================
echo.

rem ---------- 1. 定位 Python（控制台版，用于预检） ----------
set "PY="
where python >nul 2>&1 && set "PY=python"
if not defined PY if exist "D:\WorkBuddyData\binaries\python\versions\3.13.12\python.exe" set "PY=D:\WorkBuddyData\binaries\python\versions\3.13.12\python.exe"
if not defined PY (
  echo [错误] 未找到 Python。请先安装 Python 3.10+ 并勾选"Add to PATH"。
  echo.
  pause
  exit /b 1
)

rem ---------- 2. 依赖预检（缺则自动安装） ----------
echo [1/2] 检查依赖包...
"%PY%" -c "import PySide6,pynput,pyperclip,uiautomation,requests,rapidocr_onnxruntime" >nul 2>&1
if errorlevel 1 (
  echo       依赖不完整，正在自动安装（首次可能需几分钟）...
  "%PY%" -m pip install -r requirements.txt
  if errorlevel 1 (
    echo [错误] 依赖安装失败。请手动执行： pip install -r requirements.txt
    echo.
    pause
    exit /b 1
  )
)
echo       依赖 OK

rem ---------- 3. 通过启动器无黑框拉起主程序 ----------
echo [2/2] 正在启动（后台常驻，无黑框）...
"%PY%" "%~dp0launcher.py"
if errorlevel 1 (
  echo [错误] 启动器执行失败，请查看日志。
  echo.
  pause
  exit /b 1
)

echo.
echo 完成！请看屏幕右下角托盘图标：
echo    · 在任意应用选中文字即可弹出翻译浮窗
echo    · 托盘图标右键退出
echo    · 若没出现图标，请打开本目录 launch.log 查看原因
echo.
timeout /t 4 >nul
endlocal
exit /b 0
