"""Camera AF point (from the photo's maker notes, read with ExifTool) and where it landed, and the
photo's shooting information (camera, lens, exposure: rec['info']) read in the same pass.

Supported (tags as documented in ExifTool's tag reference, checked on real files):
  Nikon Z      AFAreaXPosition / AFAreaYPosition: centre of the AF area in an
               AFImageWidth x AFImageHeight image, AFAreaWidth / AFAreaHeight its
               size; FocusResult 0 = out of focus
  Sony         FocusLocation: image width, image height, x, y; FocusFrameSize:
               the AF frame's width and height in image pixels; none for manual
               focus (FocusMode 0, FocusFrameSize 0 0 0: the location is then
               just the frame centre)
  OM System /  AFPointSelected: x1 y1 x2 y2, normalised (a point when x1 = x2,
  Olympus      y1 = y2); AFFocusArea (x y w h) inside AFFrameSize (w h) also gives
               the frame's size
The camera focuses with a frame, not a point (Sony A7 V: 2-10% of the picture's width,
Nikon Z6III about 5%, OM-1 II about 3%): rec['focus'] = {x, y, ok, w, h}, the frame's
centre and size in fractions of the upright picture (w / h missing when not recorded).
All of them are given in the sensor's orientation, so the point is rotated to
the upright picture with the photo's EXIF orientation. Compacts such as the
Nikon P1000 record no AF position, and other makes are not read yet: those
photos simply have no AF point.

The JPG carries the same AF data as the RAW for the bodies tested (Sony A7 V,
OM-1 II, Nikon Z6III); in RAW mode the RAW file itself is read.

focus_where (shown on the page, never used for ranking or the decisions): where the AF frame
touches, the first that applies
  head     the head: a circle round the eye of HEAD_ZONE x the eye circle's radius (about the
           eye-to-bill distance) - only when an eye was found
  bird     the bird's outline
  other    another bird of the frame (several birds: the camera may well have focused on that one)
  box      the bird's box but off the bird (branch, background)
  outside  none of these
A frame the camera did not give a size for counts as MIN_FRAME of the picture's long side.
"""
from pathlib import Path

import cv2
import numpy as np

from .i18n import tr

# 3: BirdCull's own AF point reader; 4: the AF frame's size, focus_where on the frame (all photos are read again once)
FOCUS_VERSION = 4
HEAD_ZONE = 1.7    # the head: this x the eye circle's radius (the eye circle is 0.6 x the eye-to-bill distance)
MIN_FRAME = 0.03   # an AF point without a recorded size counts as a frame this share of the long side wide

TAGS = ["-n", "-Make", "-Orientation",
        "-AFImageWidth", "-AFImageHeight", "-AFAreaXPosition", "-AFAreaYPosition",
        "-AFCoordinatesAvailable", "-FocusResult", "-AFAreaWidth", "-AFAreaHeight",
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
    aw, ah = _nums(md.get("AFAreaWidth"))[:1], _nums(md.get("AFAreaHeight"))[:1]
    size = (aw[0] / w[0], ah[0] / h[0]) if aw and ah and aw[0] > 0 and ah[0] > 0 else (None, None)
    return (x[0] / w[0], y[0] / h[0], md.get("FocusResult") != 0) + size


def _sony(md):
    frame = _nums(md.get("FocusFrameSize"))
    if md.get("FocusMode") == 0 or (frame and not any(frame[:2])):  # manual focus: no AF point
        return None
    for tag in ("FocusLocation", "FocusLocation2"):
        v = _nums(md.get(tag))
        if len(v) == 4 and v[0] > 0 and v[1] > 0 and (v[2] or v[3]):
            ok = len(frame) >= 2 and frame[0] > 0 and frame[1] > 0
            size = (frame[0] / v[0], frame[1] / v[1]) if ok else (None, None)
            return (v[2] / v[0], v[3] / v[1], True) + size
    return None


def _olympus(md):
    v = _nums(md.get("AFPointSelected"))
    frame, area = _nums(md.get("AFFrameSize")), _nums(md.get("AFFocusArea"))
    has_area = len(frame) == 2 and len(area) == 4 and frame[0] > 0 and frame[1] > 0 and any(area)
    size = (area[2] / frame[0] or None, area[3] / frame[1] or None) if has_area else (None, None)
    if len(v) == 4 and any(v) and all(0 <= t <= 1 for t in v):
        if v[2] > v[0] and v[3] > v[1]:  # a box, not a point
            size = (v[2] - v[0], v[3] - v[1])
        return ((v[0] + v[2]) / 2, (v[1] + v[3]) / 2, True) + size
    if has_area:
        return ((area[0] + area[2] / 2) / frame[0], (area[1] + area[3] / 2) / frame[1], True) + size
    return None


def af_point(md):
    """(x, y, camera says in focus, frame width, frame height) of the AF frame in the upright picture
    (0..1 each way; the size None when the camera did not record it), or None.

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
    u, v, ok, fw, fh = p
    o = md.get("Orientation") or 1
    if o == 3:
        u, v = 1 - u, 1 - v
    elif o == 6:
        u, v, fw, fh = 1 - v, u, fh, fw
    elif o == 8:
        u, v, fw, fh = v, 1 - u, fh, fw

    def clip(t):
        return None if t is None else round(min(max(t, 0.0), 1.0), 4)
    return min(max(u, 0.0), 1.0), min(max(v, 0.0), 1.0), bool(ok), clip(fw), clip(fh)


def read_af_point(path):
    """af_point() of one file, reading it with the shared ExifTool process (None if unreadable)."""
    from . import exiftool
    md = exiftool.shared().read(str(path), TAGS)
    return af_point(md) if md else None


def needs_reading(r):
    """A record whose AF point (birds) or shooting information was not read yet, or by an older reader."""
    return (r.get("status") == "bird" and r.get("focus_v") != FOCUS_VERSION) or "info" not in r


def frame_px(rec):
    """The AF frame in pixels of the upright picture: (x1, y1, x2, y2), or None without one."""
    f = rec.get("focus")
    if not f:
        return None
    w, h = rec["w"], rec["h"]
    least = MIN_FRAME * max(w, h) / 2
    hw = max((f.get("w") or 0) * w / 2, least)
    hh = max((f.get("h") or 0) * h / 2, least)
    cx, cy = f["x"] * w, f["y"] * h
    return cx - hw, cy - hh, cx + hw, cy + hh


def _box_hits(a, b):
    return a[0] <= b[2] and b[0] <= a[2] and a[1] <= b[3] and b[1] <= a[3]


def _poly_hits(fr, poly, w, h):
    """Does the frame fr (pixels) touch the outline poly (fractions)? Drawn on a small raster."""
    k = 400 / max(w, h)
    pts = np.array([[x * w * k, y * h * k] for x, y in poly], np.int32)
    m = np.zeros((int(h * k) + 2, int(w * k) + 2), np.uint8)
    cv2.fillPoly(m, [pts], 1)
    x1, y1 = max(int(fr[0] * k), 0), max(int(fr[1] * k), 0)
    x2, y2 = min(int(np.ceil(fr[2] * k)) + 1, m.shape[1]), min(int(np.ceil(fr[3] * k)) + 1, m.shape[0])
    return x2 > x1 and y2 > y1 and bool(m[y1:y2, x1:x2].any())


def _iou(a, b):
    ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union > 0 else 0.0


def where(rec):
    """Where the AF frame landed (see focus_where above), or None without an AF point or a bird."""
    fr = frame_px(rec)
    if fr is None or "bbox" not in rec:
        return None
    w, h = rec["w"], rec["h"]
    hc = rec.get("head")
    if hc and rec.get("eye_vis", 0) >= rec.get("eye_min", 1.0):
        cx, cy, rad = hc[0] * w, hc[1] * h, hc[2] * w * HEAD_ZONE
        nx, ny = min(max(cx, fr[0]), fr[2]), min(max(cy, fr[1]), fr[3])  # the frame's point nearest the eye
        if np.hypot(nx - cx, ny - cy) <= rad:
            return "head"
    poly = rec.get("poly")
    if poly and len(poly) >= 3 and _poly_hits(fr, poly, w, h):
        return "bird"
    x1, y1, x2, y2 = rec["bbox"]
    if _box_hits(fr, (x1 * w, y1 * h, x2 * w, y2 * h)):
        return "box"
    for c in rec.get("cands") or []:  # the other birds the analysis looked at
        b = c[0]
        if _iou(b, rec["bbox"]) < 0.5 and _box_hits(fr, (b[0] * w, b[1] * h, b[2] * w, b[3] * h)):
            return "other"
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
                if p[3] and p[4]:
                    r["focus"].update(w=p[3], h=p[4])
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
