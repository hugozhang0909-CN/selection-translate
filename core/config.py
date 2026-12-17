# -*- coding: utf-8 -*-
"""全局配置：目标语言、触发参数、窗口参数。"""

# 目标语言循环（MyMemory langpair 目标代码 + 中文标记）
LANGS = [
    ("en", "英"), ("es", "西"), ("ja", "日"), ("ko", "韩"),
    ("fr", "法"), ("de", "德"), ("ru", "俄"), ("pt", "葡"),
]
DEFAULT_LANG = "en"

# 划词判定：按下与松开位移超过该像素才算"划选"，单击忽略
DRAG_THRESHOLD = 5

# 松手后等待选区稳定再读取（毫秒）
SELECT_SETTLE_MS = 60

# 浮窗无操作自动隐藏（毫秒）
AUTO_HIDE_MS = 10000

# 跳过划词的应用（进程名小写，含匹配）：终端/资源管理器/桌面，避免误复制文件
SKIP_PROCESSES = {
    "explorer.exe", "cmd.exe", "powershell.exe", "pwsh.exe",
    "windows Terminal.exe", "conhost.exe", "wt.exe",
    "taskmgr.exe", "progman", "workerw",
}

# 目标窗口类名黑名单（GetClassName）：桌面/任务栏/资源管理器不介入
SKIP_CLASSES = {"progman", "workerw", "cabinetwclass", "shell_tabwnd_class"}

# 是否启用第三级"合成 Ctrl+C"兜底（会占用剪贴板）。
# 关掉后浏览器正文等无 UIA 的场景不弹浮窗，但绝不碰剪贴板。
ENABLE_CLIPBOARD_FALLBACK = True
