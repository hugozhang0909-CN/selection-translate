# setup_autostart.ps1 —— 安装/移除开机自启（Windows）
# 用法：
#   powershell -ExecutionPolicy Bypass -File scripts\setup_autostart.ps1          # 安装
#   powershell -ExecutionPolicy Bypass -File scripts\setup_autostart.ps1 -Remove  # 移除

param([switch]$Remove)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$mainPy = Join-Path $root 'main.py'
$startup = Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs\Startup'
$vbs = Join-Path $startup 'selection-translate.vbs'
$py = (Get-Command pythonw -ErrorAction SilentlyContinue).Source
if (-not $py) { $py = (Get-Command python -ErrorAction SilentlyContinue).Source }
if (-not $py) { Write-Error "找不到 Python，请先安装并加入 PATH。" }

if ($Remove) {
  if (Test-Path $vbs) { Remove-Item $vbs -Force; Write-Host "已移除开机自启: $vbs" }
  else { Write-Host "未找到开机自启项。" }
  exit 0
}

$content = @"
Set ws = CreateObject("WScript.Shell")
ws.Run """$py"" ""$mainPy""", 0, False
"@
$vbs | Out-File -FilePath $vbs -InputObject $content -Encoding Unicode -Force
Write-Host "已安装开机自启: $vbs"
Write-Host "Python: $py"
Write-Host "主程序: $mainPy"
