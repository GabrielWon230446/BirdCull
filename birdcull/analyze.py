"""Per-photo analysis: find the subject, then measure eye and body sharpness, exposure and species.

One photo is analysed once, from its JPG or from a RAW's embedded JPEG preview.

Status values:
  bird           main bird found, scored, takes part in grouping/culling
  subject        a person/animal is the subject (no bird candidate and YOLO is sure about
                 it, or it is larger than the bird): ranked among people/animal photos by
                 the subject's sharpness only (no eye/head) -> kept ones moved to _非鸟,
                 culled ones to _待删
  not_bird       no bird candidate and the bird classifier finds nothing bird-like in the
                 frame (plants, fungi, landscapes) -> kept ones moved to _非鸟
  other_subject  (older analyses) a separate person/animal is larger than the bird
  unsure         no bird box, but it may be a hidden bird  -> kept ones left in place
  low_conf       best bird confidence < 0.5                -> kept ones left in place
  error          could not decode                          -> left in place, not ranked
not_bird / unsure / low_conf frames get the sharpness of the picture's sharpest part and the whole
frame's exposure (measure_frame; user, 2026-11-30): they are grouped and culled like people and
animals, frames without a subject apart from the unsure ones, culled ones to _待删.
"""
import io
import json
import os
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps

from .files import RAW_EXT, capture_time
from .i18n import tr

BIRD = 14
OTHER_SUBJECTS = {0: "人", 15: "猫", 16: "狗", 17: "马", 18: "羊", 19: "牛",
                  20: "象", 21: "熊", 22: "斑马", 23: "长颈鹿"}
MIN_BIRD_CONF = 0.50   # birds YOLO is less sure about are not ranked
OTHER_CONF = 0.50
SURE_SUBJECT_CONF = 0.70  # no bird at all + a person/animal this sure -> not a bird photo
BIRDLIKE_MIN = 0.30       # BirdTrace top-5 below this on a frame with no bird box -> not a bird photo
PRE_SIZE = 1024
YOLO_IMGSZ = (640, 1024)
# Bump when the person/animal ("subject") analysis changes: only those records are redone,
# bird records stay cached. Older person/animal records (not_bird/other_subject) lack it.
SUBJECT_VERSION = 1
_EYE_DEFAULT = Path(__file__).resolve().parent.parent / "models" / "eye_locator.pth"
# BIRDCULL_EYE_WEIGHTS=<file> tries other eye-model weights (keep the test in a separate --cache)
_EYE_WEIGHTS = Path(os.environ.get("BIRDCULL_EYE_WEIGHTS") or _EYE_DEFAULT)


def _eye_meta(weights):
    """Sidecar <weights>.json: {"name": "v3", "eye_found_min": 0.6}. Each model scores eyes on its own scale."""
    try:
        return json.loads(weights.with_suffix(".json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


_EYE_META = _eye_meta(_EYE_WEIGHTS)
EYE_MODEL_NAME = _EYE_META.get("name") or ("v1" if _EYE_WEIGHTS == _EYE_DEFAULT else _EYE_WEIGHTS.stem)
EYE_FOUND_MIN = float(_EYE_META.get("eye_found_min", 0.3))  # eye confidence that counts as "eye found"
# bump to invalidate cached analyses; another eye model changes results too.
# 11: no third-party keypoint, flight or aesthetic models any more
# 12: with several birds, the sharpest one is measured (was: the one YOLO was most sure of)
# 13: ... among the boxes BirdTrace finds bird-like (a sharp flower or leaf YOLO took for a bird lost)
ANALYSIS_VERSION = f"13-eye-{EYE_MODEL_NAME}"
EYE_CONF_MIN = 0.3        # heatmap peak above which the eye model's beak counts as found
EYE_CIRCLE = 0.6          # eye circle radius = 0.6 x eye-to-beak distance (eye model) ...
EYE_CIRCLE_NO_BEAK = 0.06  # ... capped at 6% of the crop's long side (also used without a beak)
THUMB_PX = 480
# Several birds in a frame: the photographer may mean any of them, or the whole scene, so the frame is
# judged by its sharpest bird. Birds whose box long side is under MULTI_MIN_SIDE of the largest bird's
# (far-off birds in the background) are not candidates; at most MULTI_MAX birds are measured.
MULTI_MIN_SIDE = 0.5
MULTI_MAX = 5
# Only boxes BirdTrace finds about as bird-like as the most bird-like one compete: top-5 share (on the
# species crop) at least MULTI_BIRDLIKE_MIN and within MULTI_BIRDLIKE_MARGIN of the best box's. On the
# Yunnan folder real birds scored 0.98-1.00, while leaves, squirrel tails and flowers YOLO boxed as birds
# scored 0.18-0.91 (a sharp pink flower next to a sunbird: 0.91 against 1.00).
MULTI_BIRDLIKE_MIN = BIRDLIKE_MIN
MULTI_BIRDLIKE_MARGIN = 0.05
CAND_TOPK = 24  # BirdTrace outputs kept per candidate bird (rec["cand_bt"]); the measured bird keeps 64


def _decode(item):
    jpg, comps = item
    try:
        if jpg.suffix.lower() in RAW_EXT:
            im, t = load_raw_preview(jpg)
            return jpg, comps, t, np.asarray(im), None
        with Image.open(jpg) as im:
            t = capture_time(im, jpg)
            im = ImageOps.exif_transpose(im).convert("RGB")
            return jpg, comps, t, np.asarray(im), None
    except Exception as e:
        return jpg, comps, None, None, str(e)


def _largest_embedded_jpeg(path: Path) -> bytes:
    """Largest JPEG stream inside a RAW file, found by its markers.

    Fallback for RAW files LibRaw cannot open yet (e.g. Sony A7 V ARW): every
    camera embeds its previews as ordinary JPEG streams.
    """
    data = path.read_bytes()
    best, best_px = None, 0
    for m in re.finditer(b"\xff\xd8\xff", data):
        size = _jpeg_frame_size(data, m.start())
        if size and size[0] * size[1] > best_px:
            best, best_px = m.start(), size[0] * size[1]
    if best is None:
        raise ValueError(tr("RAW 文件里没有找到内嵌 JPEG"))
    return data[best:]


_SOF = {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}


def _jpeg_frame_size(data: bytes, start: int):
    """(width, height) from the frame header of a JPEG stream starting at start, or None.

    Walks the marker segments instead of asking PIL: Ultralytics patches
    Image.open to pip-install a HEIC plugin whenever PIL cannot identify data,
    and most SOI-looking byte runs inside a RAW are not JPEGs.
    """
    i, n = start + 2, len(data)
    while i + 9 <= n:
        if data[i] != 0xFF:
            return None
        mk = data[i + 1]
        if mk == 0xFF:
            i += 1
            continue
        if mk == 0x01 or 0xD0 <= mk <= 0xD8:
            i += 2
            continue
        if mk in _SOF:
            return int.from_bytes(data[i + 7:i + 9], "big"), int.from_bytes(data[i + 5:i + 7], "big")
        if mk in (0xD9, 0xDA):  # end of image / start of scan before any frame header
            return None
        i += 2 + int.from_bytes(data[i + 2:i + 4], "big")
    return None


_EXIF_ROTATE = {3: Image.Transpose.ROTATE_180, 6: Image.Transpose.ROTATE_270, 8: Image.Transpose.ROTATE_90}


def _raw_meta(path: Path):
    """(EXIF orientation, capture time or None) of a RAW file, read with ExifTool."""
    from . import exiftool
    try:
        md = exiftool.shared().read(
            str(path), ["-n", "-Orientation", "-DateTimeOriginal", "-SubSecTimeOriginal"]) or {}
    except Exception:
        md = {}
    t = None
    dt = str(md.get("DateTimeOriginal") or "").strip()
    try:
        t = datetime.strptime(dt[:19], "%Y:%m:%d %H:%M:%S").timestamp()
        ss = str(md.get("SubSecTimeOriginal") or "").strip()
        if ss.isdigit():
            t += int(ss) / (10 ** len(ss))
    except ValueError:
        pass
    return int(md.get("Orientation") or 1), t


def load_raw_preview(path: Path):
    """(upright RGB PIL image of the RAW's embedded JPEG preview, capture time).

    LibRaw (rawpy) first; files it cannot open fall back to the largest embedded
    JPEG. Previews usually carry no orientation of their own, so the RAW's EXIF
    orientation is applied (unless the preview has one itself).
    """
    try:
        import rawpy
        with rawpy.imread(str(path)) as raw:
            th = raw.extract_thumb()
        if th.format == rawpy.ThumbFormat.JPEG:
            im = Image.open(io.BytesIO(th.data))
        else:
            im = Image.fromarray(th.data)
    except Exception:
        im = Image.open(io.BytesIO(_largest_embedded_jpeg(path)))
    orient, t = _raw_meta(path)
    own = im.getexif().get(0x0112, 1) if hasattr(im, "getexif") else 1
    if own and own != 1:
        im = ImageOps.exif_transpose(im)
    elif orient in _EXIF_ROTATE:
        im = im.transpose(_EXIF_ROTATE[orient])
    im = im.convert("RGB")
    return im, (t if t is not None else path.stat().st_mtime)


def load_image(path: Path):
    """Upright RGB PIL image of a photo as BirdCull analyses it (JPG, or a RAW's embedded preview)."""
    if path.suffix.lower() in RAW_EXT:
        return load_raw_preview(path)[0]
    with Image.open(path) as im:
        return ImageOps.exif_transpose(im).convert("RGB")


def iter_decoded(items, workers=2):
    """Decode JPGs on worker threads, a few ahead of the GPU."""
    with ThreadPoolExecutor(workers) as ex:
        window = []
        it = iter(items)
        for _ in range(workers * 2):
            try:
                window.append(ex.submit(_decode, next(it)))
            except StopIteration:
                break
        while window:
            fut = window.pop(0)
            try:
                window.append(ex.submit(_decode, next(it)))
            except StopIteration:
                pass
            yield fut.result()


def _area(b):
    return max(0.0, float(b[2] - b[0])) * max(0.0, float(b[3] - b[1]))


def _same_object(a, b):
    """True when box a and the bird box b are most likely the same animal."""
    ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    iou = inter / max(_area(a) + _area(b) - inter, 1e-6)
    cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
    return iou > 0.3 or (a[0] <= cx <= a[2] and a[1] <= cy <= a[3])


def _shrink(mask, r):
    """The mask minus everything within r px of its edge (= erosion by a disc of radius r).

    A distance transform costs the same at any r; cv2.erode with a disc grows
    with r squared and took seconds on large birds in 33-60 MP frames. The two
    differ on ~0.02-0.05% of pixels (disc rasterisation).
    """
    return ((cv2.distanceTransform(mask, cv2.DIST_L2, cv2.DIST_MASK_PRECISE) > r) * 255).astype(np.uint8)


def _bird_sharpness(crop_rgb, crop_mask):
    """Sharpness of the whole bird, independent of where the eye is.

    Looks at every part of the bird (YOLO mask, outline eroded away so the
    bird/background edge is not counted as detail) and takes the 90th
    percentile of local gradient energy: the in-focus part of the bird decides,
    also when no eye can be seen (a bird facing away, a sleeping owl).
    Gradients are taken on log brightness, so +-1 EV moves the score by
    ~10-25 points while a slight blur (sigma 0.6 px) costs 50-90.
    Scale: 1000 + 500*log10(p90 energy), typically 400-800.
    """
    if crop_mask is None or not cv2.countNonZero(crop_mask):
        return 0.0
    ys, xs = np.nonzero(crop_mask)
    y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    gray = cv2.cvtColor(crop_rgb[y0:y1, x0:x1], cv2.COLOR_RGB2GRAY).astype(np.float32)
    side = max(y1 - y0, x1 - x0)
    er = max(3, side // 60)
    mask = _shrink(crop_mask[y0:y1, x0:x1], er)
    L = np.log(gray + 8.0)
    gx = cv2.Sobel(L, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(L, cv2.CV_32F, 0, 1, ksize=3)
    win = max(5, side // 40) | 1
    local = cv2.boxFilter(gx * gx + gy * gy, -1, (win, win))
    v = local[mask > 0]
    if not v.size:
        return 0.0
    return round(1000 + 500 * float(np.log10(np.percentile(v, 90) + 1e-6)), 1)


def _eye_sharpness(crop_rgb, crop_mask, eye_px, radius):
    """Sharpness of the eye and the feathers right around it (circle from eye_circle_radius).

    The same kind of measure as _bird_sharpness (log brightness, local
    gradient energy, 90th percentile, 1000 + 500*log10) on the bird mask with
    its outline eroded, so leaves or sky against the head's edge are not
    counted as detail. The parameters differ from _bird_sharpness: the window
    and the erosion follow the circle, and the log offset scales with the
    region's own brightness, so dark heads and eyes do not swing with exposure.
    """
    h, w = crop_rgb.shape[:2]
    r = max(8, int(radius))
    ex, ey = eye_px
    x0, x1 = max(0, ex - r), min(w, ex + r + 1)
    y0, y1 = max(0, ey - r), min(h, ey + r + 1)
    if x1 - x0 < 5 or y1 - y0 < 5:
        return 0.0
    region = np.zeros((y1 - y0, x1 - x0), np.uint8)
    cv2.circle(region, (ex - x0, ey - y0), r, 255, -1)
    if crop_mask is not None:
        er = max(2, r // 15)
        bird = cv2.erode(crop_mask[y0:y1, x0:x1],
                         cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * er + 1, 2 * er + 1)))
        region = cv2.bitwise_and(region, bird)
    gray = cv2.cvtColor(crop_rgb[y0:y1, x0:x1], cv2.COLOR_RGB2GRAY).astype(np.float32)
    sel = region > 0
    if sel.sum() < 20:
        return 0.0
    L = np.log(gray + 0.1 * float(gray[sel].mean()) + 1.0)
    gx = cv2.Sobel(L, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(L, cv2.CV_32F, 0, 1, ksize=3)
    win = max(3, r // 4) | 1
    local = cv2.boxFilter(gx * gx + gy * gy, -1, (win, win))
    v = local[region > 0]
    if v.size < 20:
        return 0.0
    return round(1000 + 500 * float(np.log10(np.percentile(v, 90) + 1e-6)), 1)


def eye_circle_radius(crop_shape, eye, beak, beak_conf):
    """Radius of the circle eye sharpness is measured in (eye model).

    0.6 x eye-to-beak-tip distance (the eye plus the feathers around it), but
    never more than 6% of the crop's long side: on herons, egrets and curlews
    the bill is long and the circle would otherwise swallow the whole head.
    Without a beak, 6% of the long side.
    """
    ch, cw = crop_shape[:2]
    cap = EYE_CIRCLE_NO_BEAK * max(cw, ch)
    rad = min(EYE_CIRCLE * float(np.hypot(eye[0] - beak[0], eye[1] - beak[1])), cap) \
        if beak_conf >= EYE_CONF_MIN else cap
    return max(8.0, min(rad, min(cw, ch) / 2))


FRAME_VERSION = 1   # measure_frame; older analyses get it in the scan's supplement step
FRAME_SIDE = 3000   # long side the frame is measured at (a 33-60 MP frame at full size costs seconds)
FRAME_TOP = 99.9    # percentile of local detail: the sharpest spot of the picture decides (a small bird in the sky)
FRAME_STATUSES = ("not_bird", "other_subject", "unsure", "low_conf")
# at or below this a frame has no detail to point at: a plain sky measures exactly 0 (clipped; Breda
# PC030426-28, 魔术林 DSC03499) and its "sharpest spot" is noise, often in a corner, so the 100% crop and the
# big view's zoom stay in the middle. Anything above is real: a small soft gull in the sky (魔术林 DSC00600)
# measures 41 and its spot is on the gull.
SPOT_MIN = 0


def frame_spot(rec):
    """The sharpest spot of a frame without a subject, (x, y) in image fractions, or None when the frame has
    no detail (spots measured before SPOT_MIN existed are still in older analyses)."""
    s = rec.get("spot")
    return (s[0], s[1]) if s and (rec.get("bird_sharp") or 0) > SPOT_MIN else None


def measure_frame(rec, rgb):
    """A frame with no subject to measure (no bird, person or animal found, or a bird too unsure to rank):
    rec['bird_sharp'] = the sharpness of the picture's sharpest part (the same log-brightness gradient
    energy as a bird's, averaged over windows of 1/60 of the long side, top FRAME_TOP percentile: the
    sharpest spot decides, so a small bird in the sky or a sharp flower against a soft background is what is
    measured, as the in-focus part of a bird is for birds), and the whole frame's exposure. Compared only with frames of the
    same kind, so its scale need not match the birds'."""
    h, w = rgb.shape[:2]
    s = FRAME_SIDE / max(h, w)
    small = cv2.resize(rgb, (round(w * s), round(h * s)), interpolation=cv2.INTER_AREA) if s < 1 else rgb
    gray = cv2.cvtColor(np.ascontiguousarray(small), cv2.COLOR_RGB2GRAY).astype(np.float32)
    L = np.log(gray + 8.0)
    gx = cv2.Sobel(L, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(L, cv2.CV_32F, 0, 1, ksize=3)
    side = max(L.shape)
    win = max(5, side // 60) | 1
    local = cv2.boxFilter(gx * gx + gy * gy, -1, (win, win))
    m = max(2, side // 50)  # the frame's edge (vignetting, the border of the box filter) does not count
    v = local[m:-m, m:-m]
    # 0 = no detail at all (a plain sky); below that the numbers only tell noise apart
    rec["bird_sharp"] = round(max(0.0, 1000 + 500 * float(np.log10(np.percentile(v, FRAME_TOP) + 1e-6))), 1) \
        if v.size else 0.0
    rec.pop("spot", None)
    if v.size and rec["bird_sharp"] > SPOT_MIN:  # where that sharpest spot is: the review page's 100% crop
        y, x = np.unravel_index(int(np.argmax(v)), v.shape)  # and the big view's zoom go there
        rec["spot"] = [round((x + m) / L.shape[1], 4), round((y + m) / L.shape[0], 4)]
    rec.update(_exposure_stats(small, None))
    rec["frame_v"] = FRAME_VERSION
    return rec


def needs_frame(r):
    """A frame without a subject measured before measure_frame existed (or by an older version of it)."""
    return r.get("status") in FRAME_STATUSES and r.get("frame_v") != FRAME_VERSION


def _exposure_stats(crop_rgb, crop_mask):
    """Brightness and clipping on the bird (or other subject).

    bird_luma: mean gray of the bird; over/under: share of bird pixels blown
    (any channel >= 250) or crushed (gray <= 15).
    """
    out = {}
    # shares of pixels: a regular sample is enough on big crops (bird filling a 33-60 MP frame)
    step = max(1, int(np.ceil(np.sqrt(crop_rgb.shape[0] * crop_rgb.shape[1] / 4e6))))
    rgb = np.ascontiguousarray(crop_rgb[::step, ::step])
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    bird = crop_mask[::step, ::step] if crop_mask is not None else np.full(gray.shape, 255, np.uint8)
    n = max(cv2.countNonZero(bird), 1)
    sel = bird > 0
    out["bird_luma"] = round(float(gray[sel].mean()) if sel.any() else 0.0, 2)
    out["over"] = round(float((rgb.max(2)[sel] >= 250).sum()) / n, 4)
    out["under"] = round(float((gray[sel] <= 15).sum()) / n, 4)
    return out


def analyze(models, root: Path, jpg: Path, comps, t, rgb, thumb_dir: Path, pid: str):
    """Return (record dict, feature dict or None)."""
    h, w = rgb.shape[:2]
    landscape = w >= h
    rec = {
        "id": pid,
        "path": jpg.relative_to(root).as_posix(),
        "companions": [c.relative_to(root).as_posix() for c in comps],
        "time": t, "w": w, "h": h, "landscape": landscape,
    }
    gps = read_gps(jpg)
    if gps:
        rec["gps"] = gps

    # review thumbnail
    s = THUMB_PX / max(w, h)
    thumb = cv2.resize(rgb, (int(w * s), int(h * s)), interpolation=cv2.INTER_AREA)
    Image.fromarray(thumb).save(thumb_dir / f"{pid}.jpg", quality=82)

    # INTER_AREA down to 1024 px first (letting YOLO shrink a 4600 px frame
    # itself aliases badly and loses birds), detect at 640, and rescan at 1024
    # for small/distant birds when nothing confident was found.
    k = PRE_SIZE / max(w, h)
    pre = cv2.resize(rgb, (round(w * k), round(h * k)), interpolation=cv2.INTER_AREA) if k < 1 else rgb
    k = min(k, 1.0)
    pre = np.ascontiguousarray(pre[:, :, ::-1])
    best = None
    for sz in YOLO_IMGSZ:
        res = models.yolo.predict(pre, imgsz=sz, conf=0.25, verbose=False,
                                  device=models.device.type)[0]
        boxes = res.boxes
        cls = boxes.cls.cpu().numpy().astype(int) if boxes is not None else np.array([], int)
        conf = boxes.conf.cpu().numpy() if boxes is not None else np.array([])
        xyxy = boxes.xyxy.cpu().numpy() / k if boxes is not None else np.zeros((0, 4))
        bc = float(conf[cls == BIRD].max()) if (cls == BIRD).any() else 0.0
        if best is None or bc > best[0]:
            best = (bc, res, cls, conf, xyxy, sz)
        if bc >= MIN_BIRD_CONF:
            break
    _, res, cls, conf, xyxy, rec["yolo_imgsz"] = best

    birds = np.flatnonzero(cls == BIRD)
    rec["n_birds"] = int((conf[birds] >= MIN_BIRD_CONF).sum()) if birds.size else 0
    others = [i for i in np.flatnonzero(np.isin(cls, list(OTHER_SUBJECTS)))]
    if birds.size == 0:
        # Not a single bird candidate. Only call it "not a bird" when the
        # evidence is positive: YOLO is sure about a person/animal (then that
        # subject is analysed and ranked), or the bird classifier finds nothing
        # bird-like in the frame (plants, fungi, landscapes). Hidden birds YOLO
        # cannot see stay "unsure".
        sure = [i for i in others if conf[i] >= SURE_SUBJECT_CONF]
        if sure:
            i = max(sure, key=lambda j: _area(xyxy[j]))
            return _analyze_subject(models, rec, rgb, res, i, xyxy[i], k, OTHER_SUBJECTS[int(cls[i])])
        bt = models.birdtrace_top5(rgb)
        if bt is not None:
            rec["bird_like"] = round(bt, 3)
        if bt is not None and bt < BIRDLIKE_MIN:
            rec["status"], rec["subject"] = "not_bird", "无鸟画面"
        else:
            rec["status"] = "unsure"
        return measure_frame(rec, rgb), None
    b = int(birds[conf[birds].argmax()])
    rec["conf"] = round(float(conf[b]), 3)
    if conf[b] < MIN_BIRD_CONF:
        rec["status"] = "low_conf"
        return measure_frame(rec, rgb), None

    x1, y1, x2, y2 = xyxy[b]
    bird_area = _area(xyxy[b])
    for i in others:
        # A box that overlaps the bird is the same animal misread (owls often
        # come back as "cat"/"bear"/"sheep"), not a separate subject.
        if conf[i] >= OTHER_CONF and _area(xyxy[i]) > bird_area and not _same_object(xyxy[i], xyxy[b]):
            return _analyze_subject(models, rec, rgb, res, i, xyxy[i], k, OTHER_SUBJECTS[int(cls[i])])

    rec["status"] = "bird"
    cand = bird_candidates(birds, conf, xyxy)
    measured = [_measure_bird(models, rgb, res, i, xyxy[i], k) for i in cand]
    logits = [None] * len(cand)
    if len(cand) > 1:  # flowers and leaves YOLO took for birds can be the sharpest thing in the frame
        logits = [models.birdtrace_logits(species_crop(rgb, m["bbox"])) for m in measured]
        like = [top5_share(lg) for lg in logits]
        rec["birds_measured"] = len(cand)
        rec["cands"] = [[m["bbox"], None if l is None else round(l, 3), round(_clearness(m))] for m, l in zip(measured, like)]
        # each candidate's own species answer, for telling a mixed flock from several birds of one species
        rec["cand_bt"] = cand_species(logits)
        pool = bird_like_pool(like)
    else:
        pool = [0]
    best_i = max(pool, key=lambda j: _clearness(measured[j]))
    b = cand[best_i]
    rec.update(measured[best_i])
    rec["conf"] = round(float(conf[b]), 3)
    full = add_species(models, rec, rgb, logits[best_i])
    add_crowd(models, rec, rgb)

    _mark_edge(rec, xyxy[b])
    return rec, ({"bt": full} if full is not None else {})


def bird_candidates(birds, conf, xyxy):
    """Detections worth measuring: confident birds at least MULTI_MIN_SIDE of the largest one's size,
    largest first, at most MULTI_MAX."""
    cand = [int(i) for i in birds if conf[i] >= MIN_BIRD_CONF]
    side = {i: max(xyxy[i][2] - xyxy[i][0], xyxy[i][3] - xyxy[i][1]) for i in cand}
    top = max(side.values())
    return sorted((i for i in cand if side[i] >= MULTI_MIN_SIDE * top), key=lambda i: -side[i])[:MULTI_MAX]


def bird_like_pool(like):
    """Indices of the candidates that compete for the sharpest (see MULTI_BIRDLIKE_*); all when none qualifies."""
    known = [l for l in like if l is not None]
    floor = max(MULTI_BIRDLIKE_MIN, max(known) - MULTI_BIRDLIKE_MARGIN) if known else None
    pool = [j for j, l in enumerate(like) if l is not None and l >= floor] if known else []
    return pool or list(range(len(like)))


def _measure_bird(models, rgb, res, idx, box, k):
    """Box, outline, eye, eye and body sharpness and exposure of one bird (a dict for the record)."""
    h, w = rgb.shape[:2]
    m = {}
    crop, crop_mask, (cx1, cy1, _, _) = _crop_and_mask(m, rgb, res, idx, box, k)
    # eye and bill tip from BirdCull's heatmap eye model; the eye circle is where eye sharpness is measured
    (ex, ey), ec, (bx, by), bc = models.eye_locator.locate(crop)
    rad = eye_circle_radius(crop.shape, (ex, ey), (bx, by), bc)
    m["eye_src"] = "birdcull"
    m["eye_vis"] = round(float(ec), 3)
    m["eye_min"] = EYE_FOUND_MIN
    m["beak_vis"] = round(float(bc), 3)
    # eye circle in frame fractions: centre x/w, centre y/h, radius/w
    m["head"] = [round((cx1 + ex) / w, 4), round((cy1 + ey) / h, 4), round(rad / w, 4)]
    m["eye_sharp"] = _eye_sharpness(crop, crop_mask, (int(round(ex)), int(round(ey))), rad)
    m.update(_exposure_stats(crop, crop_mask))
    m["bird_sharp"] = _bird_sharpness(crop, crop_mask)
    return m


def _clearness(m):
    """How sharp one measured bird is, to pick the sharpest of several: the ranking's own mix
    (70% eye + 30% body) when its eye was found, else its body sharpness."""
    if m["eye_vis"] >= m["eye_min"]:
        return 0.7 * m["eye_sharp"] + 0.3 * m["bird_sharp"]
    return m["bird_sharp"]


def species_crop(rgb, bbox):
    """Square round the bird box, 15% larger (what the species identification was validated on)."""
    h, w = rgb.shape[:2]
    x1, y1, x2, y2 = bbox
    cx, cy = (x1 + x2) / 2 * w, (y1 + y2) / 2 * h
    s = max((x2 - x1) * w, (y2 - y1) * h) * 1.15
    a, b = int(max(cx - s / 2, 0)), int(max(cy - s / 2, 0))
    return np.ascontiguousarray(rgb[b:int(min(cy + s / 2, h)), a:int(min(cx + s / 2, w))])


def top5_share(lg):
    """Sum of BirdTrace's 5 highest probabilities (over all its outputs) for one crop, or None."""
    if lg is None:
        return None
    p = np.exp(lg - lg.max())
    return float(np.sort(p / p.sum())[-5:].sum())


def cand_species(logits):
    """rec['cand_bt']: each measured candidate's CAND_TOPK best BirdTrace outputs (None without BirdTrace)."""
    from .species import top_outputs
    return [None if lg is None else top_outputs(lg, CAND_TOPK) for lg in logits]


# A second look at the whole frame at 2048 px (the main pass sees a 1024 px copy): how many birds there are,
# and whether YOLO also sees a person / animal where the "bird" is. A flock of distant shorebirds gives 2-3
# confident birds at 1024 px and 40-80 birds at 2048 px (魔术林2610), a white dog lying in the grass passed as a
# white peafowl. About 0.1 s a photo on the GPU.
CROWD_SIDE = 2048
CROWD_CONF = 0.25
CROWD_VERSION = 1


def _iou(a, b):
    ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return float(inter / union) if union > 0 else 0.0


def crowd(models, rgb, box):
    """{"n_many" / "n_many35": birds YOLO finds at CROWD_SIDE px with conf >= CROWD_CONF / 0.35, "beast": [name, conf, IoU] of the
    most confident person / animal box overlapping the bird box (box: fractions of the frame) or None}."""
    h, w = rgb.shape[:2]
    k = CROWD_SIDE / max(h, w)
    im = cv2.resize(rgb, (round(w * k), round(h * k)), interpolation=cv2.INTER_AREA) if k < 1 else rgb
    res = models.yolo.predict(np.ascontiguousarray(im[:, :, ::-1]), imgsz=CROWD_SIDE, conf=CROWD_CONF,
                              verbose=False, device=models.device.type)[0]
    out = {"n_many": 0, "n_many35": 0, "beast": None, "crowd_v": CROWD_VERSION}
    if res.boxes is None:
        return out
    cls = res.boxes.cls.cpu().numpy().astype(int)
    conf = res.boxes.conf.cpu().numpy()
    xyxy = res.boxes.xyxy.cpu().numpy()
    ih, iw = im.shape[:2]
    out["n_many"] = int((cls == BIRD).sum())
    out["n_many35"] = int(((cls == BIRD) & (conf >= 0.35)).sum())
    best = None
    for c, f, b in zip(cls, conf, xyxy):
        if int(c) not in OTHER_SUBJECTS:
            continue
        o = _iou([float(b[0]) / iw, float(b[1]) / ih, float(b[2]) / iw, float(b[3]) / ih], box)
        if o > 0 and (best is None or f > best[1]):
            best = [OTHER_SUBJECTS[int(c)], round(float(f), 3), round(o, 3)]
    out["beast"] = best
    return out


def add_crowd(models, rec, rgb):
    """rec['n_many'], rec['beast'], rec['crowd_v'] for a bird photo (see crowd)."""
    rec.update(crowd(models, rgb, rec["bbox"]))


def add_cand_species(models, rec, rgb):
    """BirdTrace on each measured candidate (rec['cands'] boxes) of a photo analysed before cand_bt was kept."""
    rec["cand_bt"] = cand_species([models.birdtrace_logits(species_crop(rgb, c[0])) for c in rec["cands"]])


def add_species(models, rec, rgb, lg=None):
    """BirdTrace's best outputs for the bird (rec['bt']); the region filter is applied when grouping.
    `lg`: its logits when already computed for this crop.

    Returns the full output as fp16 (kept in features.npz for the "maybe not a bird" check), or None."""
    from .species import SPECIES_VERSION, top_outputs
    if lg is None:
        lg = models.birdtrace_logits(species_crop(rgb, rec["bbox"]))
    rec["species_v"] = SPECIES_VERSION
    if lg is None:
        return None
    rec["bt"] = top_outputs(lg)
    return np.asarray(lg, np.float16)


def read_gps(path: Path):
    """[lat, lon] from the photo's EXIF (RAW: via exiftool), or None."""
    try:
        if path.suffix.lower() in RAW_EXT:
            from . import exiftool
            md = exiftool.shared().read(str(path), ["-n", "-GPSLatitude", "-GPSLongitude"]) or {}
            lat, lon = md.get("GPSLatitude"), md.get("GPSLongitude")
            return [round(float(lat), 5), round(float(lon), 5)] if lat is not None and lon is not None else None
        with Image.open(path) as im:
            g = im.getexif().get_ifd(0x8825)
        if not g or 2 not in g or 4 not in g:
            return None

        def deg(v, ref):
            d = float(v[0]) + float(v[1]) / 60 + float(v[2]) / 3600
            return -d if str(ref).upper() in ("S", "W") else d
        lat, lon = deg(g[2], g.get(1, "N")), deg(g[4], g.get(3, "E"))
        return [round(lat, 5), round(lon, 5)] if (lat, lon) != (0.0, 0.0) else None
    except Exception:
        return None


def _crop_and_mask(rec, rgb, res, idx, box, k):
    """Padded crop (+15% on every side) of detection idx and its segmentation mask.

    Also stores the box and a simplified outline (frame fractions) in rec, for
    grouping, the review overlay and the focus check.
    """
    h, w = rgb.shape[:2]
    x1, y1, x2, y2 = box
    rec["bbox"] = [round(float(x1 / w), 4), round(float(y1 / h), 4),
                   round(float(x2 / w), 4), round(float(y2 / h), 4)]
    pad = max(x2 - x1, y2 - y1) * 0.15
    cx1, cy1 = int(max(0, x1 - pad)), int(max(0, y1 - pad))
    cx2, cy2 = int(min(w, x2 + pad)), int(min(h, y2 + pad))
    crop = np.ascontiguousarray(rgb[cy1:cy2, cx1:cx2])
    crop_mask = None
    if res.masks is not None and idx < len(res.masks.xy):
        poly = res.masks.xy[idx] / k
        if len(poly) >= 3:
            crop_mask = np.zeros(crop.shape[:2], np.uint8)
            pts = np.round(poly - [cx1, cy1]).astype(np.int32)
            cv2.fillPoly(crop_mask, [pts], 255)
            simple = cv2.approxPolyDP(poly.astype(np.float32).reshape(-1, 1, 2),
                                      0.003 * cv2.arcLength(poly.astype(np.float32), True), True)
            rec["poly"] = [[round(float(x) / w, 4), round(float(y) / h, 4)] for x, y in simple.reshape(-1, 2)]
    return crop, crop_mask, (cx1, cy1, cx2, cy2)


def _mark_edge(rec, box):
    """rec['edge']: the subject touches the frame edge (possibly cut off), shown on the review page."""
    x1, y1, x2, y2 = box
    m = 0.005
    rec["edge"] = bool(x1 / rec["w"] < m or y1 / rec["h"] < m or x2 / rec["w"] > 1 - m or y2 / rec["h"] > 1 - m)


def _analyze_subject(models, rec, rgb, res, idx, box, k, label):
    """A person/animal photo: ranked like birds but on the subject's sharpness alone.

    No eye detection. The same whole-subject sharpness as birds (bird_sharp) and the same exposure
    measures; grouping compares the thumbnails, like for birds.
    """
    rec["status"], rec["subject"], rec["subject_v"] = "subject", label, SUBJECT_VERSION
    crop, crop_mask, _ = _crop_and_mask(rec, rgb, res, idx, box, k)
    rec.update(_exposure_stats(crop, crop_mask))
    rec["bird_sharp"] = _bird_sharpness(crop, crop_mask)
    _mark_edge(rec, box)
    return rec, {}
