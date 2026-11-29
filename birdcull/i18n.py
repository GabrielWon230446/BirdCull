"""Interface language: Chinese (the source text) or English.

    tr("已分析 {done} / {total} 张", done=3, total=9)

returns the text in the current language. The Chinese strings are the keys of EN (birdcull/i18n_en.py);
a key without a translation falls back to the Chinese text and is noted in MISSING (the English UI
test checks that set). LANG is set once at start-up from the settings (follow system / 中文 / English);
switching needs a restart, so every widget is built in one language.
"""
import re

LANG = "zh"
MISSING = set()
_CJK = re.compile(r"[一-鿿]")


def set_lang(lang):
    global LANG
    LANG = lang if lang in ("zh", "en") else system_lang()


def system_lang():
    """'zh' when Windows' display language (or the locale elsewhere) is Chinese, else 'en'."""
    try:
        import ctypes
        return "zh" if (ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF) == 0x04 else "en"
    except Exception:
        import locale
        loc = (locale.getdefaultlocale()[0] or "").lower()
        return "zh" if loc.startswith("zh") else "en"


_ONE = re.compile(r"(?<![\d.,])1 (photo|file|group|folder|species folder|bird photo|kept bird photo|pick)s\b")


def tr(text, **kw):
    if LANG == "en":
        from .i18n_en import EN
        s = EN.get(text)
        if s is None:
            if _CJK.search(text):
                MISSING.add(text)
            s = text
        s = s.format(**kw) if kw else s
        return _ONE.sub(r"1 \1", s)  # "1 photos" -> "1 photo"
    return text.format(**kw) if kw else text
