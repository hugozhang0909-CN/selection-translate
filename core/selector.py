# -*- coding: utf-8 -*-
"""选区读取：三级阶梯，从零侵入到兜底。

层级：
  1) UIA TextPattern.GetSelection()  —— 不碰键盘/剪贴板，覆盖面最广的原生应用
  2) WM_COPY 发往焦点控件            —— 部分老式编辑框
  3) 合成 Ctrl+C + 剪贴板序列号检测   —— Chromium/Electron 正文兜底（占用剪贴板）

另提供前台进程/类名判断，用于跳过终端、资源管理器、桌面等误触发场景。
"""

from __future__ import annotations

import ctypes
import time

try:
    from . import config  # 作为 core 包导入时
except ImportError:  # 直接运行 core/selector.py 时
    import config  # type: ignore

user32 = ctypes.windll.user32


def foreground_info() -> tuple[str, str]:
    """返回 (进程名, 窗口类名)，均小写。失败返回空串。"""
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return "", ""
    cls_buf = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, cls_buf, 256)
    cls = cls_buf.value.lower()

    pid = ctypes.c_ulong()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    proc = ""
    try:
        import psutil  # type: ignore
        proc = psutil.Process(pid.value).name().lower()
    except Exception:
        # psutil 未装时用 ctypes 兜底读进程名
        try:
            from ctypes import wintypes
            h = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid.value)
            buf = ctypes.create_unicode_buffer(260)
            n = ctypes.c_uint(260)
            ctypes.windll.kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n))
            proc = buf.value.rsplit("\\", 1)[-1].lower()
            ctypes.windll.kernel32.CloseHandle(h)
        except Exception:
            pass
    return proc, cls


def should_skip() -> bool:
    """前台窗口是否属于应跳过的场景。"""
    proc, cls = foreground_info()
    if cls in config.SKIP_CLASSES:
        return True
    for bad in config.SKIP_PROCESSES:
        if bad in proc or bad in cls:
            return True
    return False


def is_image_app() -> bool:
    """前台是否是「图片/文档查看类」应用——划选 OCR 只在这些场景才考虑触发。"""
    proc, cls = foreground_info()
    target = f"{proc} {cls}"
    return any(k in target for k in config.OCR_IMAGE_APP_KEYWORDS)


def _uia_selection() -> str | None:
    """第一级：UI Automation 读取，零侵入。失败返回 None。"""
    try:
        import uiautomation as auto
        control = auto.GetFocusedControl()
        if not control:
            return None
        pattern = control.GetTextPattern()
        if not pattern:
            # 有些应用焦点在子控件，向下找一层 EditControl
            found = control.FindFirst(auto.ControlType.EditControl)
            if found:
                pattern = found.GetTextPattern()
        if not pattern:
            return None
        ranges = pattern.GetSelection()
        if not ranges:
            return None
        text = "".join(r.GetText(-1) for r in ranges)
        return text if text and text.strip() else None
    except Exception:
        return None


def _wm_copy_selection() -> str | None:
    """第二级：向焦点控件发 WM_COPY（不发按键）。失败返回 None。"""
    try:
        import win32clipboard  # type: ignore
        import win32gui  # type: ignore
        import win32con  # type: ignore
        hwnd = win32gui.GetForegroundWindow()
        if not hwnd:
            return None
        win32clipboard.OpenClipboard()
        win32clipboard.EmptyClipboard()
        win32clipboard.CloseClipboard()
        win32gui.SendMessage(hwnd, win32con.WM_COPY, 0, 0)
        time.sleep(0.08)
        win32clipboard.OpenClipboard()
        try:
            data = win32clipboard.GetClipboardData(win32con.CF_UNICODETEXT)
        finally:
            win32clipboard.CloseClipboard()
        return data if data and data.strip() else None
    except Exception:
        return None


def _clipboard_selection() -> str | None:
    """第三级：合成 Ctrl+C，用剪贴板序列号判断结果。占用剪贴板但不还原。"""
    if not config.ENABLE_CLIPBOARD_FALLBACK:
        return None
    try:
        import pyperclip
        from pynput import keyboard
        seq0 = user32.GetClipboardSequenceNumber()
        kb = keyboard.Controller()
        for k in (keyboard.Key.ctrl, keyboard.Key.alt, keyboard.Key.shift, keyboard.Key.cmd):
            try:
                kb.release(k)
            except Exception:
                pass
        with kb.pressed(keyboard.Key.ctrl):
            kb.press("c")
            kb.release("c")
        for _ in range(30):
            if user32.GetClipboardSequenceNumber() != seq0:
                break
            time.sleep(0.01)
        text = pyperclip.paste()
        return text if text and text.strip() else None
    except Exception:
        return None


def read_selection() -> str | None:
    """按三级阶梯读选区，返回首个非空结果，全部失败返回 None。"""
    text = _uia_selection()
    if text:
        return text
    text = _wm_copy_selection()
    if text:
        return text
    return _clipboard_selection()
