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
echo [1/3] 检查依赖包...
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

rem ---------- 3. 定位 pythonw（无黑框运行） ----------
set "PYW="
where pythonw >nul 2>&1 && set "PYW=pythonw"
if not defined PYW if exist "D:\WorkBuddyData\binaries\python\versions\3.13.12\pythonw.exe" set "PYW=D:\WorkBuddyData\binaries\python\versions\3.13.12\pythonw.exe"
if not defined PYW set "PYW=%PY%"

rem ---------- 4. 防重复启动 ----------
echo [2/3] 检查是否已在运行...
powershell -NoProfile -Command "$ps = Get-CimInstance Win32_Process | Where-Object { ($_.Name -like 'python*.exe') -and ($_.CommandLine -like '*selection-translate*main.py*') }; if ($ps) { exit 1 }" >nul 2>&1
if errorlevel 1 (
  echo       程序已在运行，无需重复启动。
  echo.
  timeout /t 3 >nul
  exit /b 0
)
echo       未检测到旧实例

rem ---------- 5. 启动（无黑框、常驻托盘） ----------
echo [3/3] 正在启动...
start "" "%PYW%" "%~dp0main.py"
echo.
echo 已启动！请看屏幕右下角托盘图标。
echo    · 在任意应用选中文字即可弹出翻译浮窗
echo    · 托盘图标右键可退出
echo.
timeout /t 4 >nul
endlocal
exit /b 0
