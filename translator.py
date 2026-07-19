"""
Auto-translator powered by Gemini.
Detects source language and translates to target language.
"""

import os
import re
import requests

GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
_DEFAULT_MODEL = "gemini-2.5-flash"


def _call_gemini(prompt: str) -> str:
    if not GEMINI_API_KEY:
        return ""
    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/{_DEFAULT_MODEL}:generateContent"
        f"?key={GEMINI_API_KEY}"
    )
    body = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.2, "maxOutputTokens": 2048},
    }
    try:
        r = requests.post(url, json=body, timeout=30)
        r.raise_for_status()
        data = r.json()
        candidates = data.get("candidates", [])
        if not candidates:
            return ""
        parts = candidates[0].get("content", {}).get("parts", [])
        return "".join(p.get("text", "") for p in parts).strip()
    except Exception as e:
        print(f"[Translate] Gemini error: {e}")
        return ""


def translate(text: str, target_lang: str = "zh-TW") -> str:
    """Translate text to target language. target_lang: zh-TW, en, ja, ko, etc."""
    lang_names = {
        "zh-TW": "繁體中文", "zh-CN": "簡體中文", "zh": "中文",
        "en": "英文", "ja": "日文", "ko": "韓文",
        "es": "西班牙文", "fr": "法文", "de": "德文",
        "th": "泰文", "vi": "越南文", "id": "印尼文",
    }
    target = lang_names.get(target_lang, target_lang)
    prompt = (
        f"請把以下文字翻譯成{target}，只輸出翻譯結果，不要加任何說明：\n\n{text}"
    )
    return _call_gemini(prompt)


def detect_and_translate(text: str, preferred: str = "zh-TW") -> str:
    """Auto-detect language and translate if not already in preferred."""
    # Simple heuristic: if mostly CJK, likely already Chinese/Japanese/Korean
    cjk = sum(1 for c in text if "\u4e00" <= c <= "\u9fff" or "\u3000" <= c <= "\u30ff")
    if preferred.startswith("zh") and cjk / max(len(text), 1) > 0.3:
        return ""  # Already looks Chinese, skip
    return translate(text, preferred)


def parse_translate_command(text: str) -> tuple[str, str] | None:
    """
    Parse translation commands like:
    - 翻譯 你好 → auto target zh-TW
    - 翻成英文 Hello → target en
    - 日文翻譯 你好 → target ja
    Returns (target_lang, source_text) or None.
    """
    patterns = [
        (r"^(?:翻成|翻譯成|譯成)(\S+)\s+(.+)", "from_suffix"),
        (r"^(\S+)(?:文|語)?翻譯\s+(.+)", "from_prefix"),
        (r"^翻譯\s+(.+)", "auto"),
    ]
    lang_map = {
        "中文": "zh-TW", "繁體中文": "zh-TW", "繁體": "zh-TW",
        "簡體中文": "zh-CN", "簡體": "zh-CN",
        "英文": "en", "英": "en", "英语": "en",
        "日文": "ja", "日": "ja", "日语": "ja",
        "韓文": "ko", "韓": "ko", "韩语": "ko",
        "西班牙文": "es", "法文": "fr", "德文": "de",
        "泰文": "th", "越南文": "vi", "印尼文": "id",
    }
    for pat, mode in patterns:
        m = re.match(pat, text, re.IGNORECASE)
        if m:
            if mode == "auto":
                return ("zh-TW", m.group(1))
            lang_key = m.group(1).strip()
            target = lang_map.get(lang_key, "zh-TW")
            return (target, m.group(2).strip())
    return None


def is_configured() -> bool:
    return bool(GEMINI_API_KEY)
