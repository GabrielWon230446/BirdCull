"""Zooming in the big view and the compare window (gui/viewer.Canvas): the photo always covers the window,
and a frame with no detail (a plain sky) zooms on its middle, not on a noise "sharpest spot" in a corner."""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QtWidgets = pytest.importorskip("PySide6.QtWidgets")
from PySide6.QtCore import QPointF  # noqa: E402
from PySide6.QtGui import QImage  # noqa: E402

from birdcull.analyze import frame_spot  # noqa: E402
from birdcull.gui.viewer import Canvas  # noqa: E402

W, H = 1000, 700


@pytest.fixture(scope="module")
def app():
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def canvas(app, iw=6000, ih=4000, rec=None, w=W, h=H):
    c = Canvas(None)
    c.resize(w, h)
    img = QImage(iw, ih, QImage.Format_RGB888)
    img.fill(0)
    c.set_photo(img, rec or {})
    return c


def covers(c):
    """The drawn photo covers the whole widget (a side smaller than the widget: centred on it)."""
    t = c._target_rect()
    ok = []
    for lo, size, wsize in ((t.x(), t.width(), c.width()), (t.y(), t.height(), c.height())):
        if size >= wsize:
            ok.append(lo <= 1e-6 and lo + size >= wsize - 1e-6)
        else:
            ok.append(abs(lo + size / 2 - wsize / 2) < 1e-6)
    return all(ok)


def test_plain_sky_has_no_spot():
    sky = {"status": "not_bird", "bird_sharp": 0.0, "spot": [0.0217, 0.0364]}
    assert frame_spot(sky) is None
    tree = {"status": "unsure", "bird_sharp": 1441.4, "spot": [0.101, 0.9169]}
    assert frame_spot(tree) == (0.101, 0.9169)
    # a small, soft gull far off in the sky (魔术林 DSC00600): little detail, but its spot is the gull
    gull = {"status": "not_bird", "bird_sharp": 41.4, "spot": [0.5337, 0.4485]}
    assert frame_spot(gull) == (0.5337, 0.4485)


def test_measure_frame_spot(app):
    import numpy as np
    from birdcull.analyze import measure_frame
    sky = np.full((800, 1200, 3), (170, 185, 205), np.uint8)
    r = measure_frame({"spot": [0.01, 0.01]}, sky)
    assert r["bird_sharp"] == 0.0 and "spot" not in r  # an old spot is dropped too
    bird = sky.copy()
    bird[380:392, 700:740] = (60, 60, 60)  # a small dark bird right of the middle
    r = measure_frame({}, bird)
    assert r["bird_sharp"] > 0
    assert abs(r["spot"][0] - 720 / 1200) < 0.03 and abs(r["spot"][1] - 386 / 800) < 0.03


def test_plain_sky_zooms_on_the_middle(app):
    c = canvas(app, rec={"status": "not_bird", "bird_sharp": 0.0, "spot": [0.0217, 0.0364]})
    c.zoom_step(1)
    assert (c.center.x(), c.center.y()) == (0.5, 0.5)
    assert covers(c)


@pytest.mark.parametrize("eye", [(0.013, 0.379), (0.985, 0.2), (0.361, 0.021), (0.99, 0.99), (0.0, 0.0)])
def test_eye_at_the_border_fills_the_window(app, eye):
    c = canvas(app, rec={"eye_ok": True, "head": [eye[0], eye[1], 0.02]})
    for s in (1.0, 0.5, 2.0):
        c.scale = None
        c.set_scale(s)
        assert covers(c), (eye, s)
        # the eye is still on screen
        t = c._target_rect()
        x, y = t.x() + eye[0] * t.width(), t.y() + eye[1] * t.height()
        assert 0 <= x <= c.width() and 0 <= y <= c.height()


def test_eye_in_the_middle_is_centred(app):
    c = canvas(app, rec={"eye_ok": True, "head": [0.45, 0.55, 0.02]})
    c.set_scale(1.0)
    assert abs(c.center.x() - 0.45) < 1e-9 and abs(c.center.y() - 0.55) < 1e-9


def test_pan_stops_at_the_photo_edge(app):
    c = canvas(app, rec={"eye_ok": True, "head": [0.5, 0.5, 0.02]})
    c.set_scale(1.0)
    for _ in range(100):
        c.pan(-1, -1)
    assert covers(c)
    c.pan(1, 0)  # moves straight away, no dead travel from beyond the edge
    assert c._target_rect().x() < 0
    for _ in range(100):
        c.pan_px(-500, -500)
    assert covers(c)


def test_wheel_keeps_the_point_under_the_pointer(app):
    c = canvas(app)
    pos = QPointF(600, 300)
    t = c._target_rect()
    fx, fy = (pos.x() - t.x()) / t.width(), (pos.y() - t.y()) / t.height()
    c.zoom_at(3.0, pos)
    t = c._target_rect()
    assert abs(t.x() + fx * t.width() - pos.x()) < 0.5 and abs(t.y() + fy * t.height() - pos.y()) < 0.5
    # near the corner it cannot keep the point there without black: the photo still covers the window
    c.zoom_to(None, pos)
    c.zoom_at(3.0, QPointF(5, 5))
    assert covers(c)


def test_portrait_narrower_than_the_window_is_centred(app):
    c = canvas(app, iw=2000, ih=3000, rec={"eye_ok": True, "head": [0.05, 0.1, 0.02]})
    c.set_scale(0.3)  # 600 x 900 screen pixels: narrower than the 1000 px window, taller than 700
    t = c._target_rect()
    assert abs(t.x() + t.width() / 2 - W / 2) < 1e-6
    assert covers(c)


def test_narrower_window_after_zooming(app):
    # the big view's information panel opens: the canvas gets narrower, the photo still covers it
    c = canvas(app, rec={"eye_ok": True, "head": [0.98, 0.5, 0.02]})
    c.set_scale(1.0)
    c.resize(W - 360, H)
    assert covers(c)
    c.resize(W, H)
    assert covers(c)
