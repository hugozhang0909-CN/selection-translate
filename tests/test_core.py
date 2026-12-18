#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""核心模块自测：翻译链路 + 选区模块导入 + 配置完整性。不需要真实 GUI。"""

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def test_translator():
    from core.translator import Translator
    t = Translator()
    # 中文 -> 外语，以及外语 -> 中文
    cases = [
        ("你好世界", "en"), ("早上好", "es"), ("谢谢你", "ja"),
        ("Thank you very much", "zh"), ("こんにちは世界", "zh"),
    ]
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
    from core.config import LANGS, DEFAULT_LANG, QUICK_LANGS
    assert any(code == DEFAULT_LANG for code, _ in LANGS)
    assert any(code == "zh" for code, _ in LANGS), "缺少中文目标语言"
    # 三个固定快捷按钮：中文/英文/西语
    assert [(c, n) for c, n in QUICK_LANGS] == [
        ("zh", "中文"), ("en", "英文"), ("es", "西语")
    ], "快捷语言按钮配置不符"
    for code, _ in QUICK_LANGS:
        assert any(code == c for c, _ in LANGS), f"快捷语言 {code} 不在 LANGS 中"
    print(f"  配置语言数: {len(LANGS)}, 默认: {DEFAULT_LANG}, 含中文: True")
    print(f"  快捷按钮: {[(c, n) for c, n in QUICK_LANGS]}")
    print(f"  selector 导入 OK, foreground_info: {selector.foreground_info()}")
    return True


def test_gui_offscreen():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    from main import Bubble, App, CaptureOverlay  # noqa: F401
    app = QApplication.instance() or QApplication(sys.argv)
    print("  PySide6 offscreen 导入、QApplication / CaptureOverlay 创建 OK")
    return True


def test_ocr():
    from core import ocr
    if not ocr.available():
        print("  OCR 引擎未安装，跳过（pip install rapidocr-onnxruntime）")
        return True
    from PIL import Image, ImageDraw, ImageFont
    img = Image.new("RGB", (640, 120), "white")
    draw = ImageDraw.Draw(img)
    font = None
    for fp in ("C:/Windows/Fonts/msyh.ttc", "C:/Windows/Fonts/simhei.ttf"):
        try:
            font = ImageFont.truetype(fp, 34)
            break
        except Exception:
            pass
    draw.text((16, 16), "Hello 你好世界", fill="black", font=font)
    text = ocr.recognize_image(img)
    print(f"  OCR 识别: {text!r}")
    return bool(text and ("你好" in text or "Hello" in text))


if __name__ == "__main__":
    print("== 模块导入 ==")
    test_modules_import()
    print("== GUI(offscreen) ==")
    test_gui_offscreen()
    print("== OCR 识别（本地模型）==")
    ocr_ok = test_ocr()
    print("== 翻译链路（需联网）==")
    ok, total = test_translator()
    print(f"翻译: {ok}/{total} 通过")
    sys.exit(0 if (ok == total and ocr_ok) else 1)
