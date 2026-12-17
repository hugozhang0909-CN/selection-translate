# -*- coding: utf-8 -*-
"""翻译核心：MyMemory 免费接口（无需 API Key），带内存缓存 + 磁盘缓存。

与 rime-translate 的 trans_daemon.py 同源逻辑，这里同步调用（浮窗场景用户主动点击，
阻塞 200~600ms 可接受），并放在工作线程执行以免卡住 GUI。
"""

from __future__ import annotations

import html
import json
import os
import time
import urllib.parse
import urllib.request
from pathlib import Path

MYMEMORY_ENDPOINT = "https://api.mymemory.translated.net/get"
HTTP_TIMEOUT = 12

# 目标语言 -> MyMemory langpair 代码
LANG_PAIR = {
    "en": "en", "es": "es", "ja": "ja", "ko": "ko",
    "fr": "fr", "de": "de", "ru": "ru", "pt": "pt",
    "zh": "zh-CN",  # 目标：中文（外语 -> 中文）
}

# MyMemory 不支持 auto 作为源语言；用字符特征粗判源语言。
# 拉丁语系（西/法/德/葡/英）无法可靠细分，统一用 en——实测 MyMemory
# 对 "en|zh-CN" 里的西/法文仍能正确译中，容错良好。
def detect_source_lang(text: str) -> str:
    if any("\u3040" <= ch <= "\u30ff" for ch in text):   # 日文假名
        return "ja"
    if any("\uac00" <= ch <= "\ud7af" for ch in text):   # 韩文
        return "ko"
    if any("\u0400" <= ch <= "\u04ff" for ch in text):   # 西里尔（俄）
        return "ru"
    if any("\u4e00" <= ch <= "\u9fff" for ch in text):   # 汉字
        return "zh-CN"
    return "en"  # 拉丁字母：西/法/德/葡/英统一，MyMemory 自动纠错

# 磁盘缓存放在 %LOCALAPPDATA%\selection-translate\cache.txt
CACHE_PATH = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "selection-translate" / "cache.txt"
MAX_CACHE = 3000


class Translator:
    def __init__(self) -> None:
        self._mem: dict[tuple[str, str], str] = {}
        self._load_disk()

    def _load_disk(self) -> None:
        try:
            if CACHE_PATH.exists():
                for line in CACHE_PATH.read_text(encoding="utf-8").splitlines():
                    parts = line.split("\t")
                    if len(parts) >= 3:
                        self._mem[(parts[0], parts[1])] = parts[2]
        except Exception:
            pass

    def _flush_disk(self) -> None:
        try:
            CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
            lines = [f"{lang}\t{src}\t{dst}" for (lang, src), dst in list(self._mem.items())[-MAX_CACHE:]]
            tmp = CACHE_PATH.with_suffix(".tmp")
            tmp.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8", newline="")
            os.replace(tmp, CACHE_PATH)
        except Exception:
            pass

    @staticmethod
    def _call_api(text: str, lang: str) -> str:
        target = LANG_PAIR.get(lang, lang)
        # 目标是中文：源语言由文本检测（外语->中文）；否则源固定中文（中文->外语）
        source = detect_source_lang(text) if target == "zh-CN" else "zh-CN"
        params = urllib.parse.urlencode({
            "q": text,
            "langpair": f"{source}|{target}",
            "de": "selection-translate@users.noreply.github.com",
        })
        req = urllib.request.Request(
            f"{MYMEMORY_ENDPOINT}?{params}",
            headers={"User-Agent": "selection-translate/1.0"},
        )
        with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        result = payload.get("responseData", {}).get("translatedText", "")
        if not result or "MYMEMORY WARNING" in result.upper():
            raise RuntimeError(result[:100] or "空结果")
        return html.unescape(result)

    def translate(self, text: str, lang: str) -> str:
        text = text.strip()
        if not text:
            return ""
        key = (lang, text)
        if key in self._mem:
            return self._mem[key]
        result = self._call_api(text, lang)
        self._mem[key] = result
        self._flush_disk()
        return result
