"""AF point reading (birdcull.focus.af_point) on maker-note values taken from real files."""
import numpy as np
import pytest

from birdcull.focus import af_point

# Nikon Z6III DSC_0191 (landscape), Sony A7 V DSC04128, OM-1 II PB050024: values as ExifTool -n prints them
NIKON = {"Make": "NIKON CORPORATION", "Orientation": 1, "AFImageWidth": 6048, "AFImageHeight": 4032,
         "AFAreaXPosition": 2922, "AFAreaYPosition": 2415, "AFCoordinatesAvailable": 1, "FocusResult": 1}
SONY = {"Make": "SONY", "Orientation": 1, "FocusMode": 3, "FocusLocation": "4608 3072 2376 1638",
        "FocusFrameSize": "706 620 257"}
OM = {"Make": "OM Digital Solutions", "Orientation": 1,
      "AFPointSelected": "0.603125 0.6104166667 0.603125 0.6104166667",
      "AFFrameSize": "640 480", "AFFocusArea": "378 284 16 18"}


def test_nikon_centre_of_af_area():
    x, y, ok = af_point(NIKON)
    assert (x, y, ok) == pytest.approx((2922 / 6048, 2415 / 4032, True))


def test_nikon_out_of_focus_and_missing():
    assert af_point(dict(NIKON, FocusResult=0))[2] is False
    assert af_point(dict(NIKON, AFCoordinatesAvailable=0)) is None
    assert af_point(dict(NIKON, AFAreaXPosition=0, AFAreaYPosition=0)) is None  # no coordinates, not a corner


def test_sony_focus_location():
    assert af_point(SONY) == pytest.approx((2376 / 4608, 1638 / 3072, True))


def test_sony_manual_focus_has_no_point():
    # manual focus: the camera leaves FocusLocation at the frame centre
    mf = dict(SONY, FocusMode=0, FocusLocation="4608 3072 2304 1536", FocusFrameSize="0 0 0")
    assert af_point(mf) is None


def test_om_point_and_area_agree():
    a = af_point(OM)
    b = af_point({k: v for k, v in OM.items() if k != "AFPointSelected"})  # AFFocusArea in AFFrameSize
    assert a == pytest.approx((0.603125, 0.6104166667, True))
    assert b == pytest.approx(a, abs=1e-6)


def test_other_makes_are_not_read():
    assert af_point({"Make": "Canon", "Orientation": 1}) is None


@pytest.mark.parametrize("orientation, k", [(3, 2), (6, -1), (8, 1)])
def test_rotation_matches_how_the_picture_is_turned_upright(orientation, k):
    """A marker at the AF point in the sensor-oriented image must land on af_point()'s answer once the
    image is turned upright the way BirdCull does it (PIL: 3 = 180, 6 = 90 cw, 8 = 90 ccw)."""
    h, w = 40, 60
    img = np.zeros((h, w), np.uint8)
    px, py = 45, 10
    img[py, px] = 255
    md = {"Make": "SONY", "Orientation": orientation, "FocusMode": 3, "FocusFrameSize": "10 10 257",
          "FocusLocation": f"{w} {h} {px + 0.5} {py + 0.5}"}
    up = np.rot90(img, k)
    uy, ux = np.argwhere(up == 255)[0]
    x, y, _ = af_point(md)
    assert (x * up.shape[1], y * up.shape[0]) == pytest.approx((ux + 0.5, uy + 0.5))
