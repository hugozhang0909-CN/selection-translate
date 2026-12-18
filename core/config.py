# -*- coding: utf-8 -*-
"""全局配置：目标语言、触发参数、窗口参数。"""

# 目标语言循环（MyMemory langpair 目标代码 + 中文标记）
LANGS = [
    ("en", "英"), ("zh", "中"), ("es", "西"), ("ja", "日"),
    ("ko", "韩"), ("fr", "法"), ("de", "德"), ("ru", "俄"), ("pt", "葡"),
]
DEFAULT_LANG = "en"

# 浮窗上固定的语言快捷按钮：点击即设为目标语言并立即重译当前文字
QUICK_LANGS = [
    ("zh", "中文"), ("en", "英文"), ("es", "西语"),
]

# 划词判定：按下与松开位移超过该像素才算"划选"，单击忽略
DRAG_THRESHOLD = 5

# 松手后等待选区稳定再读取（毫秒）
SELECT_SETTLE_MS = 60

# 浮窗无操作自动隐藏（毫秒）
AUTO_HIDE_MS = 10000

# 浮窗尺寸与长文显示
BUBBLE_CONTENT_WIDTH = 520      # 译文区宽度（px），比原来 360 更宽
BUBBLE_MAX_HEIGHT_RATIO = 0.60  # 译文区最大高度占屏幕可用高度比例，超出则滚动
LONG_TEXT_THRESHOLD = 120       # 译文超过此字符数视为长文
LONG_TEXT_HIDE_MS = 30000       # 长文自动隐藏时间延长到 30 秒（鼠标移入则暂停）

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

# ---- OCR 补全（第四级）：图片/截图里选不中的文字 ----
# 划选后三级都拿不到文本时，自动截图该矩形做 OCR
ENABLE_OCR_FALLBACK = True
# 截图矩形四周扩张像素，避免切掉文字边缘
OCR_PADDING = 6
# OCR 出文字后是否立即翻译（False 则只显示识别结果，由用户点「翻译」）
OCR_AUTO_TRANSLATE = True

# ---- 划选自动 OCR 的误判防护 ----
# 划选矩形至少多大才尝试 OCR（小于此尺寸视为普通拖动/误操作）
OCR_MIN_DRAG_W = 30
OCR_MIN_DRAG_H = 12
# 划选自动 OCR 前，是否要求前台是"图片/文档查看类"应用。
# True=更保守、误判少（推荐）；这些应用里划选不到文本才做 OCR。
# False=任意应用划选不到文本都尝试 OCR（误判多，不推荐）。
OCR_DRAG_ONLY_IMAGE_APPS = True
# 划选自动 OCR 识别不到文字时静默关闭（不弹「识别中」「未识别到」窗）
OCR_SILENT_ON_EMPTY = True
# 允许自动划选 OCR 的进程/类名关键词（命中任一才触发；配合上面的开关）
OCR_IMAGE_APP_KEYWORDS = {
    "chrome", "msedge", "firefox",          # 浏览器里看图/PDF
    "acrobat", "acrord32", "sumatrapdf",    # PDF 阅读器
    "foxit", "pdf", "edge",
    "photos", "photoviewer", "paint", "mspaint",
    "imageviewer", "windows.photos", "feishu", "weixin", "wechat",
    "qq", "dingtalk", "wps", "word", "excel", "powerpoint",
    "onerender", "draw", "photosapp",
}
