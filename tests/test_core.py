#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""核心模块自测：翻译链路 + 选区模块导入 + 配置完整性。不需要真实 GUI。"""

import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def test_translator():
    from core.translator import Translator
    t = Translator()
    cases = [("你好世界", "en"), ("早上好", "es"), ("谢谢你", "ja")]
    ok = 0
    for text, lang in cases:
        try:
            result = t.translate(text, lang)
            print(f"  [{lang}] {text} -> {result}")
            if result and result != text:
                ok += 1
        except Exception as exc:
            print(f"  [{lang}] {text} 失败: {exc}")
    return ok, len(cases)


def test_modules_import():
    from core import config, selector  # noqa: F401
    from core.config import LANGS, DEFAULT_LANG
    assert any(code == DEFAULT_LANG for code, _ in LANGS)
    print(f"  配置语言数: {len(LANGS)}, 默认: {DEFAULT_LANG}")
    print(f"  selector 导入 OK, foreground_info: {selector.foreground_info()}")
    return True


def test_gui_offscreen():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    from main import Bubble, App  # noqa: F401
    app = QApplication.instance() or QApplication(sys.argv)
    print("  PySide6 offscreen 导入与 QApplication 创建 OK")
    return True


if __name__ == "__main__":
    import os
    print("== 模块导入 ==")
    test_modules_import()
    print("== GUI(offscreen) ==")
    test_gui_offscreen()
    print("== 翻译链路（需联网）==")
    ok, total = test_translator()
    print(f"翻译: {ok}/{total} 通过")
    sys.exit(0 if ok == total else 1)
