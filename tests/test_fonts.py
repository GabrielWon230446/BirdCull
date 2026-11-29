"""The preferred UI font (OPPO Sans) reaches our painted text and every qfluentwidgets widget.

OPPO Sans may not be installed where the tests run, so a font every Windows has stands in for it. The font
set-up changes the library for the whole process, so it runs in a child process of its own (on the normal
platform: Qt's offscreen platform sees no fonts at all on Windows; no window is shown).
"""
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent

CHILD = r'''
import os, re, sys
os.environ.pop("QT_QPA_PLATFORM", None)  # the offscreen platform has no fonts on Windows; nothing is shown
sys.path.insert(0, sys.argv[1])
from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import QApplication
app = QApplication([])
stand_in = next((f for f in ("KaiTi", "SimSun", "Arial") if f in QFontDatabase.families()), None)
if stand_in is None:
    print("SKIP"); sys.exit(0)
from birdcull.gui import info
info.PREFERRED = re.compile("^" + re.escape(stand_in) + "$")
latin = next((f for f in ("Arial", "Tahoma", "Verdana") if f in QFontDatabase.families() and f != stand_in), None)
info.LATIN = re.compile("^" + re.escape(latin) + "$") if latin else re.compile("^no such font$")
front = [f for f in (latin, stand_in) if f]
info.setup_app_font(app)
from qfluentwidgets import BodyLabel, FluentStyleSheet, RoundMenu
from qfluentwidgets.common.font import getFont
from qfluentwidgets.common.style_sheet import getStyleSheet
menu = RoundMenu()  # kept: a temporary menu is deleted before its view is read
checks = {
    "Latin font first, then the Chinese one": info.FAMILIES[:len(front)] == front,
    "painted text": info.font(13).families()[:len(front)] == front,
    "bold painted text": info.font(13, bold=True).families()[:len(front)] == front,
    "application font": app.font().families()[:len(front)] == front,
    "library getFont": getFont(14).families()[:len(front)] == front,
    "label font": BodyLabel("x").font().families()[:len(front)] == front,
    "stylesheets": ", ".join(f'"{f}"' for f in front) + ", " in getStyleSheet(FluentStyleSheet.BUTTON),
    "menus": ", ".join(f'"{f}"' for f in front) + ", " in menu.view.styleSheet(),
    "fallbacks kept": "Microsoft YaHei UI" in info.FAMILIES,
}
for k, v in checks.items():
    print(("OK " if v else "FAIL ") + k)
'''


def test_preferred_font_reaches_every_widget():
    out = subprocess.run([sys.executable, "-c", CHILD, str(ROOT)], capture_output=True, text=True,
                         encoding="utf-8", errors="replace", timeout=120)
    lines = [ln for ln in out.stdout.splitlines() if ln.startswith(("OK", "FAIL", "SKIP"))]
    if lines == ["SKIP"]:
        pytest.skip("no stand-in font on this system")
    assert lines and all(ln.startswith("OK") for ln in lines), out.stdout + out.stderr


def test_no_preferred_font_leaves_defaults():
    """Without OPPO Sans nothing changes: the family list starts with Segoe UI as before."""
    child = CHILD.replace('info.PREFERRED = re.compile("^" + re.escape(stand_in) + "$")',
                          'info.PREFERRED = re.compile("^no such font$")')
    child = child.replace('info.LATIN = re.compile("^" + re.escape(latin) + "$") if latin else re.compile("^no such font$")',
                          'info.LATIN = re.compile("^no such font$")')
    child = child.split("checks = {")[0] + 'print("OK" if info.FAMILIES[0] == "Segoe UI Variable Text" and ' \
        'info.BOLD_FAMILY is None else "FAIL defaults changed")\n'
    out = subprocess.run([sys.executable, "-c", child, str(ROOT)], capture_output=True, text=True,
                         encoding="utf-8", errors="replace", timeout=120)
    lines = [ln for ln in out.stdout.splitlines() if ln.startswith(("OK", "FAIL", "SKIP"))]
    if lines == ["SKIP"]:
        pytest.skip("no stand-in font on this system")
    assert lines == ["OK"], out.stdout + out.stderr
