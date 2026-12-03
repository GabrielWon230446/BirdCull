"""What the review page, the big view and the live view say about a photo: fonts, the plain-language
verdicts on sharpness / exposure / bird size, and the camera and exposure line.

Fonts: Qt picks a font per glyph when the font it was given has no Chinese, so one label could mix a
Hei and a Song face (留·已 bold, 归类 thin). Every font is therefore given its whole family list.
The UI font is OPPO Sans (Chinese and Latin in one design) when it is installed on the computer or its
files are in birdcull/gui/fonts (setup_app_font); otherwise Segoe UI for Latin and digits and Microsoft
YaHei UI for Chinese, the same as Fluent widgets.
"""
import re
import sys
from pathlib import Path

from PySide6.QtGui import QColor, QFont

from ..i18n import tr

FAMILIES = ["Segoe UI Variable Text", "Segoe UI", "Microsoft YaHei UI", "Microsoft YaHei", "PingFang SC"]
PREFERRED = re.compile(r"oppo\s*sans", re.I)
LATIN = re.compile(r"^Geist$")  # Latin letters and figures, in front of OPPO Sans (Chinese falls through to it)
FONT_DIRS = [Path(__file__).with_name("fonts")]  # also inside the packaged app (_internal/birdcull/gui/fonts)
BOLD_FAMILY = None  # set when the preferred font comes as one family per weight (OPPOSans R / M / B ...)
# OPPO's own download page: its terms allow no other download channel, so BirdCull links here
OPPO_SANS_URL = "https://open.oppomobile.com/documentation/page/info?id=13223"
_FONT_READY = False

# one palette for tiles, the detail panel and the big view
KEEP, DELETE, GREY = QColor(63, 185, 110), QColor(239, 95, 92), QColor(140, 140, 140)
GOLD, WARN, CURSOR, EYE = QColor(243, 193, 75), QColor(240, 160, 48), QColor(98, 168, 255), QColor(74, 163, 255)
LEVEL = {"ok": KEEP, "mid": WARN, "bad": DELETE, "neutral": QColor(150, 150, 150)}


def font(px=13, bold=False, weight=None):
    """The UI font at a pixel size (20 title / 14 heading / 13 body / 12 caption)."""
    f = QFont()
    f.setFamilies(([BOLD_FAMILY] if BOLD_FAMILY and (bold or (weight or 0) >= QFont.DemiBold) else []) + FAMILIES)
    f.setPointSizeF(px * 0.75)  # logical px at 96 dpi (fractional sizes allowed, unlike setPixelSize)
    f.setWeight(weight if weight is not None else (QFont.DemiBold if bold else QFont.Normal))
    f.setHintingPreference(QFont.PreferNoHinting)
    return f


def setup_app_font(app):
    """Application default: every widget and every painted text gets the full family list, with OPPO Sans
    first when it is available. Call before the first widget is built (the window's own chrome too)."""
    global _FONT_READY, BOLD_FAMILY
    if not _FONT_READY:
        _FONT_READY = True
        family, bold = preferred_family()  # also registers the fonts in FONT_DIRS
        front = [f for f in (latin_family(), family) if f]
        if front:
            FAMILIES[0:0] = front
            BOLD_FAMILY = bold
            _fluent_follows(front)
    app.setFont(font(13))


def using_preferred():
    """True when the UI is drawn in OPPO Sans."""
    return any(PREFERRED.search(f) for f in FAMILIES[:2])


def latin_family():
    """Geist, when it is installed or in FONT_DIRS (registered by preferred_family), else None."""
    from PySide6.QtGui import QFontDatabase
    return next((f for f in QFontDatabase.families() if LATIN.search(f)), None)


def preferred_family():
    """(family, separate bold family or None) of OPPO Sans, or (None, None) when it is not available.

    Font files in FONT_DIRS are registered for this process only (nothing is installed). One family with
    several weights (OPPO Sans 4.0) is preferred over one family per weight (older OPPOSans R / M / B)."""
    from PySide6.QtGui import QFontDatabase
    for d in FONT_DIRS:
        if d.is_dir():
            for f in sorted(d.iterdir()):
                if f.suffix.lower() in (".ttf", ".otf", ".ttc"):
                    QFontDatabase.addApplicationFont(str(f))
    fams = [f for f in QFontDatabase.families() if PREFERRED.search(f)]
    if not fams:
        return None, None
    best = max(fams, key=lambda f: (len(QFontDatabase.styles(f)), -len(f)))
    if len(QFontDatabase.styles(best)) > 1:
        return best, None
    by_weight = {f.rsplit(" ", 1)[-1].upper(): f for f in fams}
    regular = by_weight.get("R") or by_weight.get("REGULAR") or best
    return regular, by_weight.get("M") or by_weight.get("MEDIUM") or by_weight.get("B") or by_weight.get("BOLD")


def _fluent_follows(families):
    """qfluentwidgets names its fonts itself, in getFont() and in the stylesheets compiled into it
    ('Segoe UI', 'Microsoft YaHei', 'PingFang SC'), so the application font alone does not reach it.
    Every stylesheet passes through style_sheet.applyThemeColor: `families` go in front of Segoe UI there.
    getFont is imported by name all over the library, so the function's own code is swapped instead."""
    from qfluentwidgets.common import font as qfont
    from qfluentwidgets.common import style_sheet
    from qfluentwidgets.components.widgets import menu
    quoted = re.compile(r"""(['"])Segoe UI\1""")

    names = ", ".join(f'"{f}"' for f in families)

    def first(qss):
        return quoted.sub(lambda m: f"{names}, {m.group(0)}", qss)

    theme_colour = style_sheet.applyThemeColor
    style_sheet.applyThemeColor = lambda qss: first(theme_colour(qss))
    qfont.BIRDCULL_FAMILIES = FAMILIES  # the list itself: read when a font is made
    qfont.getFont.__code__ = _get_font.__code__
    menu_init = menu.MenuActionListWidget.__init__

    def init(self, *a, **k):  # menus set their font in a stylesheet of their own
        menu_init(self, *a, **k)
        self.setStyleSheet(first(self.styleSheet()))
    menu.MenuActionListWidget.__init__ = init


def _get_font(fontSize=14, weight=QFont.Normal):
    """Body of qfluentwidgets' getFont after _fluent_follows (runs with that module's globals)."""
    font = QFont()
    font.setFamilies(BIRDCULL_FAMILIES)  # noqa: F821 (a global of qfluentwidgets.common.font)
    font.setPixelSize(fontSize)
    font.setWeight(weight)
    return font


# ---------- camera & exposure ----------
def shutter(t):
    if not t:
        return ""
    return f"1/{round(1 / t)}s" if t < 0.5 else f"{t:g}s"


def ev(v):
    return "±0 EV" if not v else f"{v:+.1f} EV".replace(".0 ", " ")


def focal(info):
    f, f35 = info.get("focal"), info.get("focal35")
    if not f:
        return ""
    s = f"{f:.0f}mm"
    if f35 and abs(f35 - f) > 1:
        s += " · " + tr("等效 {f}mm", f=f"{f35:.0f}")
    return s


def exposure_short(info):
    """'1/500s · f/6.3 · ISO 5000' (what a tile has room for)."""
    parts = [shutter(info.get("t")), f"f/{info['f']:g}" if info.get("f") else "",
             f"ISO {info['iso']:.0f}" if info.get("iso") else ""]
    return " · ".join(p for p in parts if p)


def exposure_parts(info):
    """Each shooting value on its own (detail panel / big view chips)."""
    parts = [focal(info), f"f/{info['f']:g}" if info.get("f") else "", shutter(info.get("t")),
             f"ISO {info['iso']:.0f}" if info.get("iso") else "", ev(info.get("ev")) if "ev" in info else ""]
    return [p for p in parts if p]


def camera_line(info):
    return " · ".join(x for x in (info.get("model"), info.get("lens")) if x)


# ---------- verdicts ----------
def sharp_verdict(r):
    """(text, level) against the sharpest comparable frame of the group (grouping.mark_sharpness)."""
    w = r.get("sharp_word")
    if w is None:
        return "", "neutral"
    if r.get("gap", 0) <= 0.5 and w == "clear":
        return tr("本组最清晰"), "ok"
    return {"clear": (tr("清晰"), "ok"), "soft": (tr("略软"), "mid"), "blurry": (tr("明显模糊"), "bad")}[w]


def expo_verdict(r):
    """(text, level) from the share of blown / crushed pixels on the bird (or subject)."""
    over, under = r.get("over", 0), r.get("under", 0)
    if over >= 0.15:
        return tr("严重过曝"), "bad"
    if under >= 0.40:
        return tr("严重欠曝"), "bad"
    if over >= 0.05:
        return tr("局部过曝"), "mid"
    if under >= 0.15:
        return tr("暗部偏多"), "mid"
    return tr("曝光正常"), "ok"


def bird_area(r):
    b = r.get("bbox")
    return max(0.0, (b[2] - b[0]) * (b[3] - b[1])) if b else 0.0


def size_word(a):
    return tr("很小") if a < 0.005 else tr("较小") if a < 0.03 else tr("适中") if a < 0.10 else tr("较大")


def size_text(r):
    """'鸟 2.4%' / '主体 2.4%', or '' for a frame without a subject box (measured as a whole picture)."""
    if not r.get("bbox"):
        return ""
    a = bird_area(r)
    return tr("鸟 {p}%", p=f"{a * 100:.1f}") if r.get("status") == "bird" else tr("主体 {p}%", p=f"{a * 100:.1f}")


def focus_text(r):
    w = r.get("focus_where")
    if not r.get("focus"):
        return tr("相机未记录")
    return {"head": tr("位于头部"), "bird": tr("位于鸟身"), "other": tr("位于另一只鸟"), "box": tr("位于鸟附近"),
            "outside": tr("不在鸟上")}.get(w, tr("已记录"))


def focus_level(r):
    """Chip colour of the AF frame's place: green on the bird, grey otherwise (never red: the camera may
    focus with a large zone, and the AF point never counts in the ranking)."""
    if not r.get("focus"):
        return "neutral"
    return "ok" if r.get("focus_where") in ("head", "bird") else "neutral"


def focus_sentence(r):
    """The focus point as a sentence of its own (where no 对焦点 label stands in front of it)."""
    if not r.get("focus"):
        return tr("相机未记录对焦点")
    return tr("对焦点{w}", w=focus_text(r))


def why_text(r, ref=None):
    """Plain-language reason a photo is to be deleted, with the numbers behind it."""
    from ..grouping import FAIL_GAP, FAIL_GAP_NO_EYE
    if r.get("decision") != "delete":
        return ""
    if r.get("manual"):
        return tr("已手动标为删除。")
    why = r.get("why") or ""
    if r.get("gap_eye") is not None and r.get("sharp_word") == "blurry":
        return tr("头部清晰度比本组最佳低 {e}，鸟身低 {b}。两项差距均超过 {g} 即判为废片，约相当于多出 2 像素的模糊。",
                  e=f"{r['gap_eye']:.0f}", b=f"{r['gap_body']:.0f}", g=f"{FAIL_GAP:.0f}")
    if r.get("sharp_word") == "blurry":
        return tr("未识别到眼睛；鸟身清晰度比本组最佳低 {b}。差距超过 {g} 即判为废片，约相当于多出 3 像素的模糊。",
                  b=f"{r['gap_body']:.0f}", g=f"{FAIL_GAP_NO_EYE:.0f}")
    if why:
        return why + tr("。")
    return tr("按比例保留：排名未进入本组的保留范围。")
