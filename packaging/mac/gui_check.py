"""Open every page of the desktop app on an analysed folder and save screenshots (a build machine check:
the app starts, every page builds and paints, nothing raises).

  python packaging/mac/gui_check.py <analysed photo folder> <output folder> [zh|en]

Pages: start, settings (with the detected device), about, review (the folder), the big view of the first
photo, and two photos compared. Each is saved twice: the widget painted by Qt (<page>.png) and what the
window server shows (<page>_screen.png; blank where the system does not allow capturing). Uses its own
settings name, so the real BirdCull settings are not touched. Exits 1 when something raised or English
text is missing a translation.
"""
import sys
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))
import birdcull.gui  # noqa: E402,F401  (before PySide6)

folder, out = Path(sys.argv[1]), Path(sys.argv[2])
lang = sys.argv[3] if len(sys.argv) > 3 else "zh"
out.mkdir(parents=True, exist_ok=True)

from birdcull import i18n  # noqa: E402

i18n.LANG = lang
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication(sys.argv)
from birdcull.core import cache_dir, regroup  # noqa: E402
from birdcull.gui import app as A  # noqa: E402

A.SETTINGS_NAME = "BirdCullCheck"
errors = []
sys.excepthook = lambda t, v, tb: errors.append("".join(traceback.format_exception(t, v, tb)))


def wait(sec, until=None):
    end = time.time() + sec
    while time.time() < end:
        app.processEvents()
        if until and until():
            return True
        time.sleep(0.02)
    return False


def shot(widget, name):
    widget.raise_()
    widget.activateWindow()
    wait(0.5)
    # painted by Qt on the theme's background (grab() leaves the window background out)
    from PySide6.QtGui import QColor, QPixmap
    from qfluentwidgets import isDarkTheme
    dpr = widget.devicePixelRatioF()
    pm = QPixmap(widget.size() * dpr)
    pm.setDevicePixelRatio(dpr)
    pm.fill(QColor(32, 32, 32) if isDarkTheme() else QColor(243, 243, 243))
    widget.render(pm)
    pm.save(str(out / f"{lang}_{name}.png"))
    app.primaryScreen().grabWindow(widget.winId()).save(str(out / f"{lang}_{name}_screen.png"))
    print("saved", name, flush=True)


w = A.MainWindow()
w.resize(1320, 860)
w.show()
wait(1.5)
shot(w, "start")

w.switchTo(w.settings_page)
probing = i18n.tr("正在检测…")
wait(120, until=lambda: w.settings_page.device.text() != probing)
print("device:", w.settings_page.device.text(), flush=True)
shot(w, "settings")

w.switchTo(w.about)
wait(0.8)
shot(w, "about")

res = regroup(folder, cache_dir(folder))
w.review.load(folder, res)
w.switchTo(w.review)
w.review.only.setChecked(False)  # every group, not only those with photos to delete
wait(3)
shot(w, "review")

page = w.review
items = [(r, g) for g, (_, ms) in enumerate(page.display) for r in ms]
print("photos shown:", len(items), flush=True)
if items:
    from birdcull.gui.review import info_text
    from birdcull.gui.viewer import Viewer
    v = Viewer(page, folder, items, 0, info_text, page.display_title, page.display_short)
    v.resize(1280, 820)
    v.show()
    wait(3)
    shot(v, "viewer")
    v.close()
if len(items) >= 2:
    from birdcull.gui.compare import CompareDialog
    c = CompareDialog(page, folder, items, 0, 1, page.display_title, page.display_short)
    c.resize(1280, 820)
    c.show()
    wait(3)
    shot(c, "compare")
    c.close()

w.close()
wait(0.5)
if lang == "en" and i18n.MISSING:
    errors.append("untranslated: " + "; ".join(sorted(i18n.MISSING)))
for e in errors:
    print(e, flush=True)
print("GUI CHECK OK" if not errors else f"GUI CHECK FAILED ({len(errors)})", flush=True)
A._close_exiftool()
sys.exit(1 if errors else 0)
