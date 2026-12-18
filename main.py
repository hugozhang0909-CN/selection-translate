# -*- coding: utf-8 -*-
"""划词翻译悬浮窗 —— 选中文字自动弹出操作条，点击翻译上屏/复制。

Windows 桌面常驻工具。核心设计：
  · pynput 全局鼠标监听只做"记坐标 + 入队"，绝不回调里做 I/O 或界面操作。
  · QTimer 轮询队列，所有界面操作回到 Qt 主线程。
  · 浮窗 Qt.Tool | 无边框 | 置顶 | 不抢焦点，出现时不打断用户输入。
  · 翻译 / OCR 都在 QThread 工作线程执行，网络与模型推理不卡 GUI。
  · 选区四级阶梯：UIA -> WM_COPY -> Ctrl+C -> 截图 OCR（图片/截图里的字）。
"""

from __future__ import annotations

import ctypes
import queue
import sys
from ctypes import wintypes
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parent))

from PySide6.QtCore import Qt, QPoint, QRect, QTimer, QThread, Signal, QObject
from PySide6.QtGui import QGuiApplication, QIcon, QPainter, QColor, QPen
from PySide6.QtWidgets import (
    QApplication, QWidget, QHBoxLayout, QVBoxLayout, QLabel,
    QPushButton, QSystemTrayIcon, QMenu, QScrollArea, QSizePolicy,
)

from core import config, selector, ocr
from core.translator import Translator

APP_NAME = "划词翻译"


class TranslateWorker(QObject):
    """在工作线程里调翻译，避免阻塞 GUI。"""

    done = Signal(str, str)  # (原文, 译文)
    failed = Signal(str)

    def __init__(self, translator: Translator, text: str, lang: str) -> None:
        super().__init__()
        self.translator = translator
        self.text = text
        self.lang = lang

    def run(self) -> None:
        try:
            result = self.translator.translate(self.text, self.lang)
            self.done.emit(self.text, result)
        except Exception as exc:
            self.failed.emit(str(exc))


class OcrWorker(QObject):
    """在工作线程里截取屏幕区域并 OCR（首次加载模型约 1~2 秒）。"""

    done = Signal(str)
    failed = Signal(str)

    def __init__(self, bbox: tuple[int, int, int, int]) -> None:
        super().__init__()
        self.bbox = bbox

    def run(self) -> None:
        try:
            self.done.emit(ocr.recognize_region(self.bbox))
        except Exception as exc:
            self.failed.emit(str(exc))


class Bubble(QWidget):
    """无边框、置顶、不抢焦点的圆角浮窗。"""

    def __init__(self, translator: Translator, on_lang_changed) -> None:
        super().__init__(
            None,
            Qt.Tool
            | Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
            | Qt.WindowDoesNotAcceptFocus,
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setFocusPolicy(Qt.NoFocus)
        self.translator = translator
        self.on_lang_changed = on_lang_changed
        self.selected_text = ""
        self._workers: list = []
        self._threads: list[QThread] = []
        self._build_ui()
        self.hide_timer = QTimer(self)
        self.hide_timer.setSingleShot(True)
        self.hide_timer.timeout.connect(self.hide)

    # 清新配色：雾蓝白毛玻璃面板 + 深石板色文字 + 薄荷绿主按钮
    _PANEL = (255, 255, 255, 250)
    _SHADOW = (15, 23, 42, 34)
    _BORDER = (203, 213, 225)

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 12, 16, 16)
        root.setSpacing(8)

        # 顶部：原文预览（中灰，底部一条淡分隔线）
        self.hint = QLabel("选中了文字")
        self.hint.setStyleSheet(
            "color:#64748b;font-size:12px;padding:0 2px 6px 2px;"
            "border-bottom:1px solid #e8edf3;"
        )
        root.addWidget(self.hint)

        # 译文区：可滚动，浅底深字（关键：深色文字，避免白底白字），长文可全文查看
        self.result_label = QLabel("点「翻译」查看结果")
        self.result_label.setWordWrap(True)
        self.result_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        # 顶部左对齐：QScrollArea 的 widgetResizable 会把 label 拉伸到滚动区高度，
        # QLabel 默认垂直居中会让短句看起来靠下，这里强制文字贴顶贴左。
        self.result_label.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        self.result_label.setStyleSheet(
            "color:#1e293b;font-size:14px;line-height:150%;"
            "background:transparent;padding:4px 6px 4px 2px;"
        )
        self.result_label.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Minimum)

        self.result_scroll = QScrollArea()
        self.result_scroll.setWidgetResizable(True)
        self.result_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.result_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.result_scroll.setWidget(self.result_label)
        self.result_scroll.setStyleSheet(
            "QScrollArea{background:transparent;border:0;}"
            "QScrollBar:vertical{background:transparent;width:8px;margin:2px 0;}"
            "QScrollBar::handle:vertical{background:#cbd5e1;border-radius:4px;min-height:24px;}"
            "QScrollBar::handle:vertical:hover{background:#94a3b8;}"
            "QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical{height:0;}"
            "QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical{background:transparent;}"
        )
        root.addWidget(self.result_scroll, 1)

        # 固定内容宽度；高度由 _fit_result 按文本自适应、按屏幕封顶
        self.result_scroll.setMinimumWidth(config.BUBBLE_CONTENT_WIDTH)
        self.result_scroll.setMaximumWidth(config.BUBBLE_CONTENT_WIDTH)

        # 底部按钮：三个固定语言按钮（中文/英文/西语，点击即切换并重译）
        # + 复制、关闭
        row = QHBoxLayout()
        row.setSpacing(6)

        base = (
            "QPushButton{border:0;border-radius:8px;padding:7px 11px;"
            "font-size:13px;font-weight:600;}"
        )
        self._lang_active_style = (
            base + "QPushButton{background:#0d9488;color:#ffffff;}"
            "QPushButton:hover{background:#0f766e;}"
        )
        self._lang_idle_style = (
            base + "QPushButton{background:#e0f2fe;color:#0369a1;}"
            "QPushButton:hover{background:#bae6fd;}"
        )

        # 三个语言按钮固定常驻；点击 set_lang 直接切换并立即重译
        self._lang_buttons: dict[str, QPushButton] = {}
        for code, label in config.QUICK_LANGS:
            btn = QPushButton(label)
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(lambda _=False, c=code: self.set_lang(c))
            self._lang_buttons[code] = btn
            row.addWidget(btn)

        row.addStretch(1)

        copy_btn = QPushButton("复制")
        copy_btn.clicked.connect(self.copy_result)
        copy_btn.setStyleSheet(
            base + "QPushButton{background:#f1f5f9;color:#334155;}"
            "QPushButton:hover{background:#e2e8f0;}"
        )
        copy_btn.setCursor(Qt.PointingHandCursor)
        row.addWidget(copy_btn)

        close_btn = QPushButton("✕")
        close_btn.setMaximumWidth(30)
        close_btn.clicked.connect(self.hide)
        close_btn.setStyleSheet(
            base + "QPushButton{background:#f1f5f9;color:#64748b;}"
            "QPushButton:hover{background:#e2e8f0;}"
        )
        close_btn.setCursor(Qt.PointingHandCursor)
        row.addWidget(close_btn)
        root.addLayout(row)
        self._refresh_lang_buttons()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        # 为底部阴影留出空间
        rect = self.rect().adjusted(2, 2, -2, -4)
        # 柔和投影
        painter.setBrush(QColor(*self._SHADOW))
        painter.setPen(Qt.NoPen)
        painter.drawRoundedRect(rect.translated(0, 3), 14, 14)
        # 主面板：近白毛玻璃 + 雾蓝描边
        painter.setBrush(QColor(*self._PANEL))
        painter.setPen(QPen(QColor(*self._BORDER), 1))
        painter.drawRoundedRect(rect, 14, 14)

    def _fit_result(self) -> None:
        """按译文行数自适应高度，最多占屏幕可用高度的固定比例，超出则滚动。"""
        from PySide6.QtGui import QFontMetrics

        fm = QFontMetrics(self.result_label.font())
        text = self.result_label.text() or " "
        # 用固定内容宽度计算换行高度（不依赖 viewport 实时宽度，窗口未显示时也准确）
        text_width = config.BUBBLE_CONTENT_WIDTH - 24
        line_h = fm.lineSpacing()
        doc_h = 0
        for para in text.split("\n"):
            lines = fm.boundingRect(
                0, 0, text_width, 100000,
                Qt.TextWordWrap, para or " ",
            ).height()
            doc_h += max(lines, line_h)
        doc_h += 16  # 上下 padding

        screen = QGuiApplication.screenAt(self.pos()) or QGuiApplication.primaryScreen()
        cap = max(120, int(screen.availableGeometry().height()
                           * config.BUBBLE_MAX_HEIGHT_RATIO))
        h = min(max(doc_h, 40), cap)
        self.result_scroll.setFixedHeight(h)
        self.adjustSize()

    def _hide_delay(self) -> int:
        """长文给更长的阅读时间。"""
        if len(self.result_label.text()) >= config.LONG_TEXT_THRESHOLD:
            return config.LONG_TEXT_HIDE_MS
        return config.AUTO_HIDE_MS

    def _refresh_lang_buttons(self) -> None:
        """高亮当前目标语言对应的快捷按钮。"""
        current = self.on_lang_changed()
        for code, btn in self._lang_buttons.items():
            btn.setStyleSheet(
                self._lang_active_style if code == current else self._lang_idle_style
            )

    def set_lang(self, code: str) -> None:
        """点击语言按钮：切换目标语言，并立即重新翻译当前选中的文字。"""
        self.on_lang_changed(set_lang=code)
        self._refresh_lang_buttons()
        self.hide_timer.start(config.AUTO_HIDE_MS)
        if self.selected_text:
            self.do_translate()

    def show_near_cursor(self, text: str, pos: QPoint, source: str = "选中") -> None:
        self.selected_text = text
        preview = text if len(text) <= 40 else text[:40].replace("\n", " ") + "…"
        self.hint.setText(f"{source}：{preview}")
        self.result_label.setText("点「翻译」查看结果")
        self.result_scroll.verticalScrollBar().setValue(0)
        self._fit_result()
        self._place(pos)
        self.show()
        self.raise_()
        self.hide_timer.start(config.AUTO_HIDE_MS)

    def show_loading(self, pos: QPoint, msg: str = "OCR 识别中…") -> None:
        self.selected_text = ""
        self.hint.setText(msg)
        self.result_label.setText("首次使用需加载识别模型，稍候")
        self.result_scroll.verticalScrollBar().setValue(0)
        self._fit_result()
        self._place(pos)
        self.show()
        self.raise_()
        self.hide_timer.stop()

    def _place(self, pos: QPoint) -> None:
        screen = QGuiApplication.screenAt(pos) or QGuiApplication.primaryScreen()
        geo = screen.availableGeometry()
        x, y = pos.x() + 14, pos.y() + 14
        if x + self.width() > geo.right():
            x = pos.x() - self.width() - 14
        if y + self.height() > geo.bottom():
            y = pos.y() - self.height() - 14
        self.move(max(geo.left(), x), max(geo.top(), y))

    def _place_keep_visible(self) -> None:
        """窗口因译文变长而撑大后，把它拉回屏幕可见范围内。"""
        screen = QGuiApplication.screenAt(self.pos()) or QGuiApplication.primaryScreen()
        geo = screen.availableGeometry()
        p = self.pos()
        x = min(p.x(), geo.right() - self.width())
        y = min(p.y(), geo.bottom() - self.height())
        self.move(max(geo.left(), x), max(geo.top(), y))

    def do_translate(self, auto: bool = False) -> None:
        if not self.selected_text:
            return
        self.result_label.setText("翻译中…")
        self.hide_timer.start(config.AUTO_HIDE_MS)
        lang = self.on_lang_changed()
        worker = TranslateWorker(self.translator, self.selected_text, lang)
        thread = QThread(self)
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.done.connect(self._on_done)
        worker.failed.connect(self._on_failed)
        worker.done.connect(thread.quit)
        worker.failed.connect(thread.quit)
        thread.finished.connect(thread.deleteLater)
        self._workers.append(worker)
        self._threads.append(thread)
        thread.start()

    def _on_done(self, src: str, dst: str) -> None:
        self.result_label.setText(dst)
        self.result_scroll.verticalScrollBar().setValue(0)
        self._fit_result()
        self._place_keep_visible()
        self.hide_timer.start(self._hide_delay())

    def _on_failed(self, msg: str) -> None:
        self.result_label.setText(f"翻译失败：{msg[:60]}")
        self._fit_result()
        self.hide_timer.start(config.AUTO_HIDE_MS)

    def copy_result(self) -> None:
        text = self.result_label.text()
        if text and text not in ("点「翻译」查看结果", "翻译中…"):
            import pyperclip
            pyperclip.copy(text)
            # 只改提示行，保留译文全文，避免长文复制后内容消失
            old_hint = self.hint.text()
            self.hint.setText("✓ 已复制全文到剪贴板")
            QTimer.singleShot(1200, lambda: self.hint.setText(old_hint))

    def enterEvent(self, event) -> None:
        self.hide_timer.stop()

    def leaveEvent(self, event) -> None:
        self.hide_timer.start(config.AUTO_HIDE_MS)


class CaptureOverlay(QWidget):
    """全屏半透明遮罩：拖拽框选一块屏幕区域用于 OCR。"""

    captured = Signal(tuple, QPoint)  # (物理像素 bbox, 逻辑光标坐标)
    cancelled = Signal()

    def __init__(self, geo: QRect) -> None:
        super().__init__(
            None,
            Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool,
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setGeometry(geo)
        self.setCursor(Qt.CrossCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.start: QPoint | None = None
        self.end: QPoint | None = None

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(0, 0, 0, 90))
        if self.start and self.end:
            rect = QRect(self.start, self.end).normalized()
            painter.fillRect(rect, QColor(255, 255, 255, 35))
            painter.setPen(QPen(QColor(120, 180, 255), 2))
            painter.drawRect(rect)

    def mousePressEvent(self, event) -> None:
        self.start = event.position().toPoint()
        self.end = self.start
        self.update()

    def mouseMoveEvent(self, event) -> None:
        if self.start is not None:
            self.end = event.position().toPoint()
            self.update()

    def mouseReleaseEvent(self, event) -> None:
        if self.start is None:
            return
        self.end = event.position().toPoint()
        rect = QRect(self.start, self.end).normalized()
        self.start = self.end = None
        self.hide()
        if rect.width() < 8 or rect.height() < 8:
            self.cancelled.emit()
            return
        dpr = QGuiApplication.primaryScreen().devicePixelRatio()
        bbox = (
            int(rect.x() * dpr), int(rect.y() * dpr),
            int((rect.x() + rect.width()) * dpr),
            int((rect.y() + rect.height()) * dpr),
        )
        self.captured.emit(bbox, event.globalPosition().toPoint())

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key_Escape:
            self.hide()
            self.cancelled.emit()


class App(QObject):
    def __init__(self, qapp: QApplication) -> None:
        super().__init__()
        self.qapp = qapp
        self.current_lang = config.DEFAULT_LANG
        self.translator = Translator()
        self.bubble = Bubble(self.translator, self.lang_state)
        self.evq: queue.Queue = queue.Queue()
        self.press_pos: tuple[int, int] | None = None
        self.overlay: CaptureOverlay | None = None
        self._ocr_threads: list[QThread] = []
        self._mouse_listener = None  # 保存引用，退出时必须 stop() 卸载全局鼠标钩子

        self._setup_tray()
        self._start_mouse_listener()
        # 退出前主动收尾：卸载鼠标钩子 + 停止所有后台线程，避免卡顿
        qapp.aboutToQuit.connect(self.cleanup)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self._poll_events)
        self.timer.start(30)

    def lang_state(self, cycle: bool = False, set_lang: str | None = None) -> str:
        if set_lang is not None:
            if set_lang in dict(config.LANGS):
                self.current_lang = set_lang
        elif cycle:
            codes = [c for c, _ in config.LANGS]
            idx = codes.index(self.current_lang) if self.current_lang in codes else 0
            self.current_lang = codes[(idx + 1) % len(codes)]
        return self.current_lang

    def _setup_tray(self) -> None:
        self.tray = QSystemTrayIcon(self._make_icon(), self)
        self.tray.setToolTip(f"{APP_NAME}（划词 / 截图 OCR 翻译）")
        menu = QMenu()
        menu.addAction("划词翻译已启用").setEnabled(False)
        menu.addSeparator()
        menu.addAction("截图 OCR 翻译", self.start_capture)
        menu.addSeparator()
        about = menu.addAction("说明：划选文字或截图里的字，松手即弹出翻译条")
        about.setEnabled(False)
        menu.addSeparator()
        menu.addAction("退出", self.qapp.quit)
        self.tray.setContextMenu(menu)
        self.tray.show()

    @staticmethod
    def _make_icon() -> QIcon:
        from PySide6.QtGui import QPixmap
        pix = QPixmap(64, 64)
        pix.fill(Qt.transparent)
        p = QPainter(pix)
        p.setRenderHint(QPainter.Antialiasing)
        p.setBrush(QColor(64, 128, 255))
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(6, 6, 52, 52, 12, 12)
        p.setPen(QPen(QColor(255, 255, 255), 4))
        p.drawLine(20, 32, 44, 32)
        p.drawLine(36, 24, 44, 32)
        p.drawLine(36, 40, 44, 32)
        p.end()
        return QIcon(pix)

    def _start_mouse_listener(self) -> None:
        from pynput import mouse

        def on_click(x, y, button, pressed):
            if button != mouse.Button.left:
                return
            if pressed:
                self.press_pos = (x, y)
            elif self.press_pos is not None:
                px, py = self.press_pos
                dx, dy = abs(x - px), abs(y - py)
                self.evq.put(("up", x, y, px, py, dx + dy))
                self.press_pos = None

        listener = mouse.Listener(on_click=on_click)
        listener.daemon = True
        listener.start()
        self._mouse_listener = listener

    def _poll_events(self) -> None:
        try:
            kind, x, y, px, py, dist = self.evq.get_nowait()
        except queue.Empty:
            return
        if kind != "up" or dist < config.DRAG_THRESHOLD:
            return
        QTimer.singleShot(
            config.SELECT_SETTLE_MS,
            lambda: self._try_show(x, y, px, py),
        )

    def _try_show(self, x: int, y: int, px: int, py: int) -> None:
        try:
            if selector.should_skip():
                return
            text = selector.read_selection()
        except Exception:
            text = None
        if text and text.strip():
            self.bubble.show_near_cursor(text.strip(), QPoint(x, y))
            return
        # 第四级：拿不到文本选区 —— 可能是图片/截图里的字。
        # 误判防护：划选矩形够大 + （可选）前台是图片/文档类应用，才尝试 OCR。
        if not (config.ENABLE_OCR_FALLBACK and ocr.available()):
            return
        w, h = abs(x - px), abs(y - py)
        if w < config.OCR_MIN_DRAG_W or h < config.OCR_MIN_DRAG_H:
            return  # 太小的拖动：普通误操作，忽略
        if config.OCR_DRAG_ONLY_IMAGE_APPS:
            try:
                if not selector.is_image_app():
                    return  # 非图片类应用里划不到文本 = 空白区域，不触发 OCR
            except Exception:
                return
        pad = config.OCR_PADDING
        bbox = (min(px, x) - pad, min(py, y) - pad,
                max(px, x) + pad, max(py, y) + pad)
        self._start_ocr(bbox, QPoint(x, y), silent=config.OCR_SILENT_ON_EMPTY)

    def start_capture(self) -> None:
        """托盘「截图 OCR 翻译」：全屏框选区域。"""
        if not ocr.available():
            self.bubble.show_loading(QCursor_pos(), "未安装 OCR 引擎")
            self.bubble.result_label.setText("请先 pip install rapidocr-onnxruntime")
            return
        self.bubble.hide()
        geo = QGuiApplication.primaryScreen().virtualGeometry()
        self.overlay = CaptureOverlay(geo)
        self.overlay.captured.connect(self._on_captured)
        self.overlay.show()
        self.overlay.raise_()
        self.overlay.setFocus()

    def _on_captured(self, bbox: tuple[int, int, int, int], pos: QPoint) -> None:
        QTimer.singleShot(60, lambda: self._start_ocr(bbox, pos))

    def _start_ocr(self, bbox: tuple[int, int, int, int], pos: QPoint,
                   silent: bool = False) -> None:
        # 静默模式（划选自动触发）：先不弹「识别中」窗，识别到文字才显示，
        # 避免每次在空白处拖动都闪出提示。主动框选（托盘）则立即显示。
        if not silent:
            self.bubble.show_loading(pos)
        worker = OcrWorker(bbox)
        thread = QThread(self)
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.done.connect(lambda t: self._on_ocr_done(t, pos, silent))
        worker.failed.connect(lambda m: self._on_ocr_failed(m, silent))
        worker.done.connect(thread.quit)
        worker.failed.connect(thread.quit)
        thread.finished.connect(thread.deleteLater)
        self._ocr_threads.append(thread)
        thread.start()

    def _on_ocr_done(self, text: str, pos: QPoint, silent: bool = False) -> None:
        if not text or not text.strip():
            if silent:
                return  # 划选自动 OCR 识别不到文字：静默，绝不打扰
            self.bubble.show_loading(pos)
            self.bubble.hint.setText("OCR 未识别到文字")
            self.bubble.result_label.setText("请用「截图 OCR 翻译」框选含文字的区域")
            self.bubble.hide_timer.start(config.AUTO_HIDE_MS)
            return
        self.bubble.show_near_cursor(text.strip(), pos, source="OCR")
        if config.OCR_AUTO_TRANSLATE:
            self.bubble.do_translate()

    def _on_ocr_failed(self, msg: str, silent: bool = False) -> None:
        if silent:
            return
        self.bubble.show_loading(QCursor_pos())
        self.bubble.hint.setText("OCR 失败")
        self.bubble.result_label.setText(msg[:80])
        self.bubble.hide_timer.start(config.AUTO_HIDE_MS)

    def cleanup(self) -> None:
        """退出前收尾：卸载全局鼠标钩子、停止定时器与后台线程。

        pynput 在 Windows 上通过 WH_MOUSE_LL 低级钩子监听鼠标。若不显式 stop()，
        钩子会残留到进程真正结束；系统在该钩子超时窗口内会出现全局输入卡顿。
        这里在 aboutToQuit 时主动卸载，是消除"退出卡顿数秒"的关键。
        """
        # 1) 停定时器，避免退出过程中再触发划词轮询
        try:
            self.timer.stop()
        except Exception:
            pass
        try:
            self.bubble.hide_timer.stop()
        except Exception:
            pass

        # 2) 卸载全局鼠标钩子（关键）。stop() 会等待监听线程退出。
        listener = getattr(self, "_mouse_listener", None)
        if listener is not None:
            try:
                listener.stop()  # 通知 pynput 卸载 WH_MOUSE_LL
            except Exception:
                pass
            try:
                # 等待监听线程真正结束，最多 1 秒，避免极端情况卡住退出
                thread = getattr(listener, "_thread", None)
                if thread is not None and thread.is_alive():
                    thread.join(timeout=1.0)
            except Exception:
                pass
            self._mouse_listener = None

        # 3) 停止所有后台 QThread（OCR / 翻译）并等待其结束
        threads = list(getattr(self, "_ocr_threads", [])) + list(
            getattr(self.bubble, "_threads", [])
        )
        for t in threads:
            try:
                if t.isRunning():
                    t.quit()
                    t.wait(1500)
            except Exception:
                pass


def QCursor_pos() -> QPoint:
    from PySide6.QtGui import QCursor
    return QCursor.pos()


# 命名 Mutex：操作系统级单实例保证，进程退出（正常/崩溃）自动释放，
# 不会像 PID 文件那样残留"假存活"。句柄必须存在模块全局，防止被 GC 释放。
_SINGLE_INSTANCE_MUTEX = None


def acquire_single_instance() -> bool:
    """返回 True=本进程是唯一实例可继续；False=已有实例在运行。"""
    global _SINGLE_INSTANCE_MUTEX
    kernel32 = ctypes.windll.kernel32
    kernel32.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
    kernel32.CreateMutexW.restype = wintypes.HANDLE
    kernel32.GetLastError.restype = wintypes.DWORD
    name = "Local\\SelectionTranslate_SingleInstance"
    handle = kernel32.CreateMutexW(None, False, name)
    ERROR_ALREADY_EXISTS = 183
    if kernel32.GetLastError() == ERROR_ALREADY_EXISTS:
        kernel32.CloseHandle(handle)
        return False
    _SINGLE_INSTANCE_MUTEX = handle  # 保持引用，进程生命期内不释放
    return True


def main() -> None:
    if not acquire_single_instance():
        # 已有实例在托盘运行，本进程静默退出即可
        return
    qapp = QApplication(sys.argv)
    qapp.setQuitOnLastWindowClosed(False)
    app = App(qapp)
    try:
        code = qapp.exec()
    finally:
        # 兜底：即使 aboutToQuit 因异常情况未触发，也要卸载鼠标钩子/停线程，
        # 否则残留的 WH_MOUSE_LL 会让系统输入卡顿数秒。cleanup 幂等，可重复调用。
        app.cleanup()
    sys.exit(code)


if __name__ == "__main__":
    main()
