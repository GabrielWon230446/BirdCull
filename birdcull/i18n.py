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
_MAC = __import__("sys").platform == "darwin"
# the modifier key of shortcuts as the keyboard labels it (Qt's Ctrl is the Command key on a Mac)
MOD_KEY = "⌘" if _MAC else "Ctrl"
# the Enter key, which a Mac keyboard labels return ("Enter a species ..." is the verb, left alone)
_ENTER_KEY = re.compile(r"\bEnter\b(?! a\b| any\b)")
_CJK = re.compile(r"[一-鿿]")


def set_lang(lang):
    global LANG
    LANG = lang if lang in ("zh", "en") else system_lang()


def system_lang():
    """'zh' when the system's display language is Chinese, else 'en': Windows' display language, macOS's
    first preferred language (System Settings > General > Language & Region), the locale elsewhere."""
    import sys
    if sys.platform == "win32":
        try:
            import ctypes
            return "zh" if (ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF) == 0x04 else "en"
        except Exception:
            pass
    if sys.platform == "darwin":
        # an app started from the Finder or the Dock has no LANG, so the locale module sees nothing there
        first = _mac_languages()[:1]
        if first:
            return "zh" if first[0].lower().startswith("zh") else "en"
    import locale
    loc = (locale.getdefaultlocale()[0] or "").lower()
    return "zh" if loc.startswith("zh") else "en"


def _mac_languages():
    """macOS's preferred languages in order, e.g. ['zh-Hans-CN', 'en-CN'] ([] when they can't be read)."""
    import subprocess
    try:
        out = subprocess.run(["/usr/bin/defaults", "read", "-g", "AppleLanguages"], capture_output=True,
                             text=True, timeout=5).stdout
    except Exception:
        return []
    return re.findall(r'"?([A-Za-z]{2,3}(?:-[A-Za-z0-9]+)*)"?\s*,?\s*$', out, re.M)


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
        s = _ONE.sub(r"1 \1", s)  # "1 photos" -> "1 photo"
    else:
        s = text.format(**kw) if kw else text
    return _ENTER_KEY.sub("Return", s) if _MAC else s
