# selection-translate —— 划词翻译悬浮窗

像豆包那样的**跨应用划词翻译**：在任意软件里选中一段文字，松手后鼠标旁弹出一个小浮窗，点「翻译」即刻得到译文。**图片/截图里选不中的文字，用 OCR 自动补全**。专注翻译一件事，无需切换应用、无需复制粘贴。

> 背景：WorkBuddy 是闭源应用，没有开放划词/悬浮窗接口，无法直接给它加这个功能。本工具作为独立桌面程序实现同等能力，跨 Word / 浏览器 / 微信 / IDE / PDF 等所有应用生效。

## 功能

- **划词自动弹出**：鼠标选中文字松手即在旁边出现浮窗（和豆包一致）
- **截图 OCR 补全**：图片/截图/扫描 PDF 里选不中的字——划过去即自动截图识别；或用托盘「截图 OCR 翻译」框选任意区域
- **翻译**：MyMemory 免费接口，无需 API Key；结果可复制；OCR 出字后默认直接翻译
- **长文全文显示**：译文区宽 520px，高度随内容自适应，超长自动出滚动条可全文滚动查看；长文停留时间自动延长到 30 秒，复制保留全文
- **固定语言按钮 + 双向翻译**：浮窗底部固定三个语言按钮「中文 / 英文 / 西语」，**点哪个立即切成对应译文**（无需再点翻译）；当前语言高亮。默认选中「英文」=中文→英文；点「中文」则是**外语→中文**，源语言自动识别（中/日/韩/俄按字符判定，英/西等拉丁语由接口自动纠错）。想增减按钮或换成其他语种，改 `core/config.py` 的 `QUICK_LANGS` 即可；完整候选语种见 `LANGS`。
- **清新界面**：白色毛玻璃面板 + 深石板色清晰文字 + 雾蓝/薄荷绿点缀，柔和阴影；译文对比度高、长文易读（修复了早期白底白字问题）
- **不打扰**：浮窗无边框、置顶、不抢焦点，10 秒无操作自动消失
- **智能跳过**：终端、资源管理器、桌面不弹窗，避免误复制文件
- **托盘常驻**：右下角托盘图标，可退出

## 三级选区读取（决定覆盖率的关键）

| 级别 | 方式 | 覆盖 | 是否碰剪贴板 |
|---|---|---|---|
| 1 | UI Automation `TextPattern.GetSelection()` | Office / 记事本 / VS Code / WPF 等原生应用 | 否 |
| 2 | `WM_COPY` 消息 | 部分老式编辑框 | 临时占用 |
| 3 | 合成 Ctrl+C + 序列号检测 | Chromium 浏览器正文、Electron 应用 | 是（占用不还原） |
| 4 | **截图 + OCR**（RapidOCR） | 图片、截图、扫描 PDF 等选不中的字 | 否（截屏幕） |

第 3 级可在 `core/config.py` 的 `ENABLE_CLIPBOARD_FALLBACK` 关闭——关掉后浏览器正文不弹窗，但绝不碰剪贴板。

### OCR 引擎

用 **RapidOCR**（PP-OCR ONNX 模型）：完全离线、免费、无需 API Key，模型约 14MB 随包安装，中文准确率高。首次加载模型约 1~2 秒（在工作线程执行，不卡界面），后续识别单张截图约 0.2~0.7 秒。

两种 OCR 入口：
1. **自动兜底**：在图片/截图上划选文字，前三级读不到文本时，自动截取划选矩形（四周各扩 `OCR_PADDING` 像素）做 OCR
2. **主动框选**：托盘图标 →「截图 OCR 翻译」→ 全屏遮罩上拖框选区域 → 识别并翻译（Esc 取消）

OCR 相关开关都在 `core/config.py`：`ENABLE_OCR_FALLBACK`、`OCR_PADDING`、`OCR_AUTO_TRANSLATE`。

**避免空白处误触 OCR**（划选自动 OCR 的防护，均可配置）：
- 划选矩形需 ≥ `OCR_MIN_DRAG_W`(30) × `OCR_MIN_DRAG_H`(12) 像素，太小的拖动直接忽略
- `OCR_DRAG_ONLY_IMAGE_APPS=True`（默认）：只有前台是浏览器 / PDF / 微信 / Office 等图片文档类应用（`OCR_IMAGE_APP_KEYWORDS`）时，划选不到文本才尝试 OCR；在记事本、资源管理器、终端等空白处拖动**不会**触发
- `OCR_SILENT_ON_EMPTY=True`（默认）：划选 OCR 识别不到文字时静默关闭，不弹「识别中 / 未识别到」窗打扰
- 需要任意应用都尝试划选 OCR，把 `OCR_DRAG_ONLY_IMAGE_APPS` 设为 `False`；任何时候都可用托盘「截图 OCR 翻译」主动框选，不受这些限制

## 安装

需要 Windows + Python 3.10+。

```powershell
pip install -r requirements.txt
```

> OCR 依赖 `rapidocr-onnxruntime` 已列在 requirements 里；模型随包自带，**无需联网下载**。如果只想用纯文本划词、不装 OCR（省 ~50MB），可跳过该包——程序会自动检测，无 OCR 时图片场景不弹窗，其余功能不受影响。

直接运行：

```powershell
python main.py
```

**一键启动**：双击项目根目录的 **`启动.vbs`**（推荐）或 `一键启动.bat` 即可。它会自动定位 Python、检查并按需安装依赖，然后通过 `launcher.py` 以无黑框方式常驻托盘，并自动防重复启动。用完在托盘图标右键退出即可；下次再双击就能重新启动。

> 为什么推荐 `启动.vbs`：它是纯 ASCII + Windows 原生脚本，双击即用、无黑框，不受中文编码/换行符问题影响。`一键启动.bat` 已修复为 CRLF 换行，两者等价。

> 单实例：程序用 Windows 命名 Mutex 防止重复启动——已有实例时新进程会自动退出，不会开多个托盘图标。退出托盘后随时可再次双击启动，不会因残留状态卡住。

> 排障：若双击后托盘没有出现图标，打开项目根目录的 `launch.log` 查看具体原因——日志会记录「[VBS]/[BAT] triggered」确认脚本已执行、「启动成功 / 已有实例 / 秒退 / 依赖缺失」等结果。`launcher.py` 也可单独运行：`python launcher.py`。

开机自启（后台无窗口，走已验证可靠的 `launcher.py` 链路）：

```powershell
python scripts\autostart.py install
```

查看状态：`python scripts\autostart.py status`；取消自启：`python scripts\autostart.py remove`。

> 自启项是一个放在系统「启动」文件夹里的 VBS，登录后自动调用本项目的 `launcher.py`（无黑框 + 写 `launch.log` + Mutex 防重复），与手动双击 `启动.vbs` 完全同一条链路。旧的 `setup_autostart.ps1` 保留但已不推荐（它走 pythonw 直连 main.py，故障无日志）。

## 使用

1. 运行后托盘出现图标，程序常驻后台
2. 在任意应用里用鼠标选中一段文字（拖选 >5px，单击不触发）
3. 松手后鼠标旁弹出浮窗，显示选中内容预览
4. 点底部「中文 / 英文 / 西语」按钮 → 立即显示对应语种译文（当前语种高亮）；点「复制」复制译文
5. 点 ✕ / 按 Esc / 点击别处 / 移开鼠标超时 自动关闭

## 配置

都在 `core/config.py`：

- `LANGS`：目标语言列表（含 `zh` 中文，用于外语→中文；源语言由 `translator.py` 的 `detect_source_lang()` 自动识别）
- `DRAG_THRESHOLD`：划选判定像素（默认 5）
- `AUTO_HIDE_MS`：自动隐藏毫秒（默认 10000）
- `SKIP_PROCESSES` / `SKIP_CLASSES`：跳过的应用
- `ENABLE_CLIPBOARD_FALLBACK`：是否允许合成 Ctrl+C 兜底
- `BUBBLE_CONTENT_WIDTH` / `BUBBLE_MAX_HEIGHT_RATIO`：译文区宽度 / 最大高度占屏比（长文滚动阈值）
- `LONG_TEXT_THRESHOLD` / `LONG_TEXT_HIDE_MS`：长文判定字符数 / 长文停留时间

## 自测

```powershell
python tests\test_core.py
```

验证模块导入、PySide6 浮窗可创建（offscreen 模式）及翻译链路（需联网）。

## 换翻译引擎

翻译集中在 `core/translator.py` 的 `Translator._call_api()`，替换成 DeepL / 大模型等即可，界面与划词逻辑无需改动。

## 已知限制

- 管理员权限运行的应用（任务管理器、部分游戏）：需以同等权限运行本工具才能读到选区（UIPI 限制）
- 截图式文字：已由 OCR 补全（划选自动截图 / 托盘框选）；但图片里极小字号（<9px）或严重模糊、倾斜的内容识别率会下降
- 第三级兜底会占用剪贴板（但不破坏——选区会留在剪贴板里，Ctrl+V 可得）

## 许可

MIT
