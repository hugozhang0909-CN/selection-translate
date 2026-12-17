# -*- coding: utf-8 -*-
"""OCR 模块：截取屏幕区域 -> 识别文字。

主引擎 RapidOCR（PP-OCR ONNX 模型，离线、免费、自带模型、中文准确率高）。
首次加载模型约 1~2 秒，因此懒加载 + 在工作线程调用，避免卡 GUI。

截图式文字（图片/PDF/截图里选不中的字）走这里作为「第四级」补全。
"""

from __future__ import annotations

from PIL import ImageGrab

_engine = None
MIN_SCORE = 0.5


def available() -> bool:
    """OCR 引擎是否可用（依赖是否安装）。"""
    try:
        import rapidocr_onnxruntime  # noqa: F401
        return True
    except Exception:
        return False


def _get_engine():
    global _engine
    if _engine is None:
        from rapidocr_onnxruntime import RapidOCR
        _engine = RapidOCR()
    return _engine


def recognize_image(pil_img) -> str:
    """识别 PIL 图像中的文字，返回合并后的文本。"""
    import numpy as np
    engine = _get_engine()
    # RapidOCR 只接受 ndarray/路径/bytes，PIL.Image 需先转 numpy（RGB）
    arr = np.array(pil_img.convert("RGB"))
    result, _ = engine(arr)
    if not result:
        return ""
    lines = []
    for item in result:
        try:
            _box, text, score = item
            if float(score) >= MIN_SCORE and text and text.strip():
                lines.append(text.strip())
        except Exception:
            continue
    return "\n".join(lines).strip()


def recognize_region(bbox: tuple[int, int, int, int]) -> str:
    """截取屏幕矩形 (left, top, right, bottom) 并 OCR。"""
    img = ImageGrab.grab(bbox=bbox, all_screens=True)
    return recognize_image(img)


def recognize_fullscreen() -> str:
    """截取整个虚拟屏幕并 OCR（供框选遮罩在无法精确定位时兜底）。"""
    img = ImageGrab.grab(all_screens=True)
    return recognize_image(img)
