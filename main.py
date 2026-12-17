# -*- coding: utf-8 -*-
"""划词翻译悬浮窗 —— 选中文字自动弹出操作条，点击翻译上屏/复制。

Windows 桌面常驻工具。核心设计：
  · pynput 全局鼠标监听只做"记坐标 + 入队"，绝不回调里做 I/O 或界面操作。
  · QTimer 轮询队列，所有界面操作回到 Qt 主线程。
  · 浮窗 Qt.Tool | 无边框 | 置顶 | 不抢焦点，出现时不打断用户输入。
  · 翻译在 QThread 工作线程执行，网络阻塞不卡 GUI。
"""

from __future__ import annotations

import queue
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from PySide6.QtCore import Qt, QPoint, QTimer, QThread, Signal, QObject
from PySide6.QtGui import QCursor, QGuiApplication, QFont, QIcon, QPainter, QColor, QPen
from PySide6.QtWidgets import (
    QApplication, QWidget, QHBoxLayout, QVBoxLayout, QLabel,
    QPushButton, QSystemTrayIcon, QMenu,
)

from core import config, selector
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
        self.result_label: QLabel
        self.lang_btn: QPushButton
        self._thread: QThread | None = None
        self._workers: list[TranslateWorker] = []
        self._build_ui()
        self.hide_timer = QTimer(self)
        self.hide_timer.setSingleShot(True)
        self.hide_timer.timeout.connect(self.hide)

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 10, 14, 10)
        root.setSpacing(6)

        self.hint = QLabel("选中了文字")
        self.hint.setStyleSheet("color: #d8d8d8; font-size: 12px;")
        root.addWidget(self.hint)

        self.result_label = QLabel("点「翻译」查看结果")
        self.result_label.setWordWrap(True)
        self.result_label.setMaximumWidth(360)
        self.result_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.result_label.setStyleSheet("color: #ffffff; font-size: 14px;")
        root.addWidget(self.result_label)

        row = QHBoxLayout()
        row.setSpacing(6)
        self.lang_btn = QPushButton("语言: 英")
        self.lang_btn.clicked.connect(self.cycle_lang)
        translate_btn = QPushButton("翻译")
        translate_btn.clicked.connect(self.do_translate)
        copy_btn = QPushButton("复制")
        copy_btn.clicked.connect(self.copy_result)
        close_btn = QPushButton("✕")
        close_btn.setMaximumWidth(28)
        close_btn.clicked.connect(self.hide)
        for b in (self.lang_btn, translate_btn, copy_btn, close_btn):
            b.setCursor(Qt.PointingHandCursor)
            b.setStyleSheet(
                "QPushButton{background:#3a3a3d;color:#fff;border:0;border-radius:6px;"
                "padding:5px 10px;font-size:12px;}"
                "QPushButton:hover{background:#505054;}"
            )
            row.addWidget(b)
        root.addLayout(row)
        self.refresh_lang_label()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setBrush(QColor(38, 38, 42, 240))
        painter.setPen(QPen(QColor(90, 90, 96), 1))
        painter.drawRoundedRect(self.rect().adjusted(1, 1, -1, -1), 12, 12)

    def refresh_lang_label(self) -> None:
        label = dict(config.LANGS)[self.on_lang_changed()]
        self.lang_btn.setText(f"语言: {label}")

    def cycle_lang(self) -> None:
        self.on_lang_changed(cycle=True)
        self.refresh_lang_label()
        self.hide_timer.start(config.AUTO_HIDE_MS)

    def show_near_cursor(self, text: str, pos: QPoint) -> None:
        self.selected_text = text
        preview = text if len(text) <= 40 else text[:40] + "…"
        self.hint.setText(f"选中：{preview}")
        self.result_label.setText("点「翻译」查看结果")
        self.adjustSize()
        screen = QGuiApplication.screenAt(pos) or QGuiApplication.primaryScreen()
        geo = screen.availableGeometry()
        x, y = pos.x() + 14, pos.y() + 14
        if x + self.width() > geo.right():
            x = pos.x() - self.width() - 14
        if y + self.height() > geo.bottom():
            y = pos.y() - self.height() - 14
        self.move(max(geo.left(), x), max(geo.top(), y))
        self.show()
        self.raise_()
        self.hide_timer.start(config.AUTO_HIDE_MS)

    def do_translate(self) -> None:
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
        self._thread = thread
        self._workers.append(worker)
        thread.start()

    def _on_done(self, src: str, dst: str) -> None:
        self.result_label.setText(dst)
        self.hide_timer.start(config.AUTO_HIDE_MS)

    def _on_failed(self, msg: str) -> None:
        self.result_label.setText(f"翻译失败：{msg[:60]}")
        self.hide_timer.start(config.AUTO_HIDE_MS)

    def copy_result(self) -> None:
        text = self.result_label.text()
        if text and text not in ("点「翻译」查看结果", "翻译中…"):
            import pyperclip
            pyperclip.copy(text)
            self.result_label.setText("已复制到剪贴板")

    def enterEvent(self, event) -> None:
        self.hide_timer.stop()

    def leaveEvent(self, event) -> None:
        self.hide_timer.start(config.AUTO_HIDE_MS)


class App(QObject):
    def __init__(self, qapp: QApplication) -> None:
        super().__init__()
        self.qapp = qapp
        self.current_lang = config.DEFAULT_LANG
        self.translator = Translator()
        self.bubble = Bubble(self.translator, self.lang_state)
        self.evq: queue.Queue = queue.Queue()
        self.press_pos: tuple[int, int] | None = None

        self._setup_tray()
        self._start_mouse_listener()

        self.timer = QTimer(self)
        self.timer.timeout.connect(self._poll_events)
        self.timer.start(30)

    def lang_state(self, cycle: bool = False) -> str:
        if cycle:
            codes = [c for c, _ in config.LANGS]
            idx = codes.index(self.current_lang) if self.current_lang in codes else 0
            self.current_lang = codes[(idx + 1) % len(codes)]
        return self.current_lang

    def _setup_tray(self) -> None:
        self.tray = QSystemTrayIcon(self._make_icon(), self)
        self.tray.setToolTip(f"{APP_NAME}（划词自动翻译）")
        menu = QMenu()
        menu.addAction("划词翻译已启用").setEnabled(False)
        menu.addSeparator()
        about = menu.addAction("说明：选中文字松手即弹出翻译条；点「语言」切换目标语种")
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
                dx = abs(x - self.press_pos[0])
                dy = abs(y - self.press_pos[1])
                self.evq.put(("up", x, y, dx + dy))
                self.press_pos = None

        listener = mouse.Listener(on_click=on_click)
        listener.daemon = True
        listener.start()

    def _poll_events(self) -> None:
        try:
            kind, x, y, dist = self.evq.get_nowait()
        except queue.Empty:
            return
        if kind != "up" or dist < config.DRAG_THRESHOLD:
            return
        # 跳过终端/资源管理器/桌面（同步小延迟让选区稳定）
        QTimer.singleShot(config.SELECT_SETTLE_MS, lambda: self._try_show(x, y))

    def _try_show(self, x: int, y: int) -> None:
        try:
            if selector.should_skip():
                return
            text = selector.read_selection()
        except Exception:
            return
        if not text or not text.strip():
            return
        self.bubble.show_near_cursor(text.strip(), QPoint(x, y))


def main() -> None:
    qapp = QApplication(sys.argv)
    qapp.setQuitOnLastWindowClosed(False)
    app = App(qapp)
    sys.exit(qapp.exec())


if __name__ == "__main__":
    main()
