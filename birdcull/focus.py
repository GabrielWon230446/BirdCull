"""Camera AF point (from the photo's maker notes, read with ExifTool) and where it landed, and the
photo's shooting information (camera, lens, exposure: rec['info']) read in the same pass.

Supported (tags as documented in ExifTool's tag reference, checked on real files):
  Nikon Z      AFAreaXPosition / AFAreaYPosition: centre of the AF area in an
               AFImageWidth x AFImageHeight image; FocusResult 0 = out of focus
  Sony         FocusLocation: image width, image height, x, y; none for manual
               focus (FocusMode 0, FocusFrameSize 0 0 0: the location is then
               just the frame centre)
  OM System /  AFPointSelected: x1 y1 x2 y2, normalised (a point when x1 = x2,
  Olympus      y1 = y2); else AFFocusArea (x y w h) inside AFFrameSize (w h)
All of them are given in the sensor's orientation, so the point is rotated to
the upright picture with the photo's EXIF orientation. Compacts such as the
Nikon P1000 record no AF position, and other makes are not read yet: those
photos simply have no AF point.

The JPG carries the same AF data as the RAW for the bodies tested (Sony A7 V,
OM-1 II, Nikon Z6III); in RAW mode the RAW file itself is read.

focus_where (shown on the page, not used for ranking):
  head     inside the eye circle - only when an eye was found
  bird     on the bird's outline
  box      inside the bird's box but off the bird (branch, background)
  outside  outside the bird's box
"""
from pathlib import Path

import cv2
import numpy as np

from .i18n import tr

# 3: BirdCull's own AF point reader (all photos are read again once)
FOCUS_VERSION = 3

TAGS = ["-n", "-Make", "-Orientation",
        "-AFImageWidth", "-AFImageHeight", "-AFAreaXPosition", "-AFAreaYPosition",
        "-AFCoordinatesAvailable", "-FocusResult",
        "-FocusLocation", "-FocusLocation2", "-FocusMode", "-FocusFrameSize",
        "-AFPointSelected", "-AFFrameSize", "-AFFocusArea"]


# camera, lens and exposure, shown on the review page and while analysing (not used for ranking)
INFO_TAGS = ["-Model", "-LensModel", "-FocalLength", "-FocalLengthIn35mmFormat", "-FNumber", "-ExposureTime",
             "-ISO", "-ExposureCompensation"]


def photo_info(md):
    """{"model", "lens", "focal", "focal35", "f", "t", "iso", "ev"} from ExifTool -n output (missing
    ones left out); {} for an unreadable file, so it is not read again."""
    out = {}
    for key, tag, kind in (("model", "Model", str), ("lens", "LensModel", str), ("focal", "FocalLength", float),
                           ("focal35", "FocalLengthIn35mmFormat", float), ("f", "FNumber", float),
                           ("t", "ExposureTime", float), ("iso", "ISO", float), ("ev", "ExposureCompensation", float)):
        v = (md or {}).get(tag)
        if v is None:  # a compact has no lens tag: no "None" on screen
            continue
        try:
            v = kind(v).strip() if kind is str else kind(v)
        except (TypeError, ValueError):
            continue
        if v not in ("", None):
            out[key] = v
    return out


def _nums(v):
    """'4608 3072 2376 1638' (or a number) -> [floats]; [] when missing or not numeric."""
    if v is None:
        return []
    try:
        return [float(x) for x in str(v).split()]
    except ValueError:
        return []


def _nikon(md):
    if md.get("AFCoordinatesAvailable") == 0:
        return None
    w, h = _nums(md.get("AFImageWidth"))[:1], _nums(md.get("AFImageHeight"))[:1]
    x, y = _nums(md.get("AFAreaXPosition"))[:1], _nums(md.get("AFAreaYPosition"))[:1]
    if not (w and h and x and y) or w[0] <= 0 or h[0] <= 0 or (x[0] == 0 and y[0] == 0):
        return None
    return x[0] / w[0], y[0] / h[0], md.get("FocusResult") != 0


def _sony(md):
    frame = _nums(md.get("FocusFrameSize"))
    if md.get("FocusMode") == 0 or (frame and not any(frame[:2])):  # manual focus: no AF point
        return None
    for tag in ("FocusLocation", "FocusLocation2"):
        v = _nums(md.get(tag))
        if len(v) == 4 and v[0] > 0 and v[1] > 0 and (v[2] or v[3]):
            return v[2] / v[0], v[3] / v[1], True
    return None


def _olympus(md):
    v = _nums(md.get("AFPointSelected"))
    if len(v) == 4 and any(v) and all(0 <= t <= 1 for t in v):
        return (v[0] + v[2]) / 2, (v[1] + v[3]) / 2, True
    frame, area = _nums(md.get("AFFrameSize")), _nums(md.get("AFFocusArea"))
    if len(frame) == 2 and len(area) == 4 and frame[0] > 0 and frame[1] > 0 and any(area):
        return (area[0] + area[2] / 2) / frame[0], (area[1] + area[3] / 2) / frame[1], True
    return None


def af_point(md):
    """(x, y, camera says in focus) of the AF point in the upright picture (0..1 each way), or None.

    md: ExifTool -n output for TAGS. The makers' tags are in the sensor's orientation; EXIF
    orientation 3 / 6 / 8 means the picture is shown rotated 180 / 90 clockwise / 90 counter-clockwise.
    """
    make = str(md.get("Make") or "").upper()
    if "NIKON" in make:
        p = _nikon(md)
    elif "SONY" in make:
        p = _sony(md)
    elif "OLYMPUS" in make or "OM DIGITAL" in make:
        p = _olympus(md)
    else:
        p = None
    if p is None:
        return None
    u, v, ok = p
    o = md.get("Orientation") or 1
    if o == 3:
        u, v = 1 - u, 1 - v
    elif o == 6:
        u, v = 1 - v, u
    elif o == 8:
        u, v = v, 1 - u
    return min(max(u, 0.0), 1.0), min(max(v, 0.0), 1.0), bool(ok)


def read_af_point(path):
    """af_point() of one file, reading it with the shared ExifTool process (None if unreadable)."""
    from . import exiftool
    md = exiftool.shared().read(str(path), TAGS)
    return af_point(md) if md else None


def needs_reading(r):
    """A record whose AF point (birds) or shooting information was not read yet, or by an older reader."""
    return (r.get("status") == "bird" and r.get("focus_v") != FOCUS_VERSION) or "info" not in r


def where(rec):
    f = rec.get("focus")
    if not f or "bbox" not in rec:
        return None
    w, h = rec["w"], rec["h"]
    fx, fy = f["x"] * w, f["y"] * h
    hc = rec.get("head")
    if hc and rec.get("eye_vis", 0) >= rec.get("eye_min", 1.0):
        if np.hypot(fx - hc[0] * w, fy - hc[1] * h) <= hc[2] * w:
            return "head"
    poly = rec.get("poly")
    if poly and len(poly) >= 3:
        pts = np.array([[x * w, y * h] for x, y in poly], np.float32).reshape(-1, 1, 2)
        if cv2.pointPolygonTest(pts, (float(fx), float(fy)), False) >= 0:
            return "bird"
    x1, y1, x2, y2 = rec["bbox"]
    if x1 * w <= fx <= x2 * w and y1 * h <= fy <= y2 * h:
        return "box"
    return "outside"


def read_focus_points(root: Path, records, model_dir=None, log=print, close=True):
    """Fill rec['focus'] / rec['focus_where'] for bird photos not read yet, and rec['info'] (camera,
    lens, exposure: photo_info) for every photo without it, in one ExifTool read per photo.

    close=False keeps the shared ExifTool process running (the scan reads each photo's focus point
    right after analysing it, for the live preview, and closes it once at the end).
    model_dir is not used (kept for the callers' signature).
    """
    from . import exiftool
    todo = [r for r in records if needs_reading(r)]
    if not todo:
        if close:
            exiftool.close()
        return 0
    if not exiftool.available():
        if log:
            log(tr("没找到 exiftool，跳过对焦点读取"))
        return 0
    found = birds = 0
    try:
        et = exiftool.shared()
        for r in todo:
            try:
                m = r.get("moved")  # moved photos are read where they are now
                sub = "_待删" if m is True else (m or "")  # True: very old caches (Chinese names only)
                md = et.read(str(root / sub / r["path"]), TAGS + INFO_TAGS)
            except Exception:
                md = None
            r["info"] = photo_info(md)
            if r.get("status") != "bird" or r.get("focus_v") == FOCUS_VERSION:
                continue
            birds += 1
            p = af_point(md) if md else None
            if p is not None:
                r["focus"] = {"x": round(p[0], 4), "y": round(p[1], 4), "ok": p[2]}
                found += 1
            else:
                r["focus"] = None
            r["focus_where"] = where(r)
            r["focus_v"] = FOCUS_VERSION
    finally:
        if close:
            exiftool.close()
    if log and birds:
        log(tr("对焦点：{found}/{n} 张读到相机对焦位置", found=found, n=birds))
    return len(todo)
