"""Where is the picture in focus? (shown when the camera recorded no AF point; never used for ranking)

Plain "focus peaking" (strong gradients) mostly lights up high-contrast outlines - a blurred white bird
against dark water still has a strong edge. This map measures how *blurred* each edge is instead,
independent of its contrast:

  at an edge blurred by sigma, the gradient taken after a Gaussian of scale s peaks at
  A / sqrt(sigma^2 + s^2), so the ratio of the peaks at s1 = 1 and s2 = 2 px is
  R = sqrt(sigma^2 + 4) / sqrt(sigma^2 + 1): 2 for a perfectly sharp edge, falling towards 1 as the
  blur grows; the contrast A cancels out (the idea of Zhuo & Sim 2011, "Defocus map estimation from a
  single image", with two scales instead of one re-blur).

R is taken on edge pixels only (Canny, clearly above the noise), averaged over a neighbourhood
(normalised convolution), and the parts within BAND of the picture's best are highlighted.

Checked on the Yunnan folder (120 photos with the camera's AF point on the bird, 2400 px): the sharpest
3% of the picture lies on the bird 37% of the time by area (old peaking: 9%); after blurring only the
bird (simulated missed focus) it drops to 0% (old: 6%, it keeps marking the outline).
"""
import cv2
import numpy as np

WORK_SIDE = 2400   # long side the map is computed at (1600 px loses most of the difference: 14% vs 37%)
BAND = 0.12        # highlight where the local ratio is within this of the picture's best
MIN_BEST = 1.55    # best local ratio below this: nothing in the picture is sharp, highlight nothing
MAX_SHARE = 0.15   # never highlight more than this share of the textured area


def _grad(g, s):
    b = cv2.GaussianBlur(g, (0, 0), s)
    gx, gy = cv2.Sobel(b, cv2.CV_32F, 1, 0), cv2.Sobel(b, cv2.CV_32F, 0, 1)
    return np.sqrt(gx * gx + gy * gy)


def work_copy(rgb, side=None):
    """rgb downscaled to WORK_SIDE (or side) on the long side (never upscaled)."""
    h, w = rgb.shape[:2]
    s = (side or WORK_SIDE) / max(h, w)
    if s >= 1:
        return np.ascontiguousarray(rgb)
    return cv2.resize(rgb, (round(w * s), round(h * s)), interpolation=cv2.INTER_AREA)


SUBJECT_PAD = 0.6      # the subject's neighbourhood: its box grown by this share of its long side all round
SUBJECT_SIDE = 2400    # ... measured at full resolution, up to this long side
SUBJECT_BAND = 0.20     # ... and highlighted within this of its own best (魔术林: a sharp bird 7% -> 17% lit, blurred 0%)


def overlay_mask(rgb, bbox=None):
    """The highlight for the big view, at work_copy(rgb) size (None when nothing is clearly sharp).

    The whole frame as focus_mask(); with the subject's box (x1, y1, x2, y2 in fractions), its neighbourhood
    is measured once more from the full-resolution picture and against its own best. A small bird is only a
    couple of hundred pixels wide in the 2400 px copy, too few for its feathers to show how sharp they are,
    and a crisp twig or petal elsewhere in the frame then took the whole highlight: on such photos the
    highlight seemed to do nothing."""
    small = work_copy(rgb)
    m = focus_mask(small)
    if not bbox:
        return m
    h, w = rgb.shape[:2]
    pad = SUBJECT_PAD * max((bbox[2] - bbox[0]) * w, (bbox[3] - bbox[1]) * h)
    x0, x1 = max(0, int(bbox[0] * w - pad)), min(w, int(bbox[2] * w + pad))
    y0, y1 = max(0, int(bbox[1] * h - pad)), min(h, int(bbox[3] * h + pad))
    sh, sw = small.shape[:2]
    k = sw / w
    a0, a1, b0, b1 = round(x0 * k), round(x1 * k), round(y0 * k), round(y1 * k)
    if a1 - a0 < 8 or b1 - b0 < 8:
        return m
    if max(x1 - x0, y1 - y0) * k >= SUBJECT_SIDE * 0.9:  # a big subject: the frame copy is already as detailed
        return m
    cm = focus_mask(work_copy(rgb[y0:y1, x0:x1], SUBJECT_SIDE), SUBJECT_BAND)
    out = m.copy() if m is not None else np.zeros((sh, sw), bool)
    out[b0:b1, a0:a1] = (cv2.resize(cm.astype(np.uint8), (a1 - a0, b1 - b0), interpolation=cv2.INTER_NEAREST) > 0
                         if cm is not None else False)
    return out if out.any() else None


def focus_mask(rgb, band=BAND):
    """Boolean mask (size of rgb) of the parts in focus, or None if nothing is clearly sharp.

    rgb should already be about WORK_SIDE on the long side (work_copy)."""
    g = cv2.cvtColor(np.ascontiguousarray(rgb), cv2.COLOR_RGB2GRAY).astype(np.float32) / 255.0
    g1, g2 = _grad(g, 1.0), _grad(g, 2.0)
    ratio = np.clip(g1 / np.maximum(g2, 1e-6), 0, 2.5)
    edges = cv2.Canny((cv2.GaussianBlur(g, (0, 0), 1.0) * 255).astype(np.uint8), 15, 40) > 0
    ok = edges & (g1 > (float(np.median(g1)) + 1e-4) * 4)  # well above the noise
    w = ok.astype(np.float32)
    win = max(rgb.shape[:2]) / 120
    den = cv2.GaussianBlur(w, (0, 0), win)
    local = cv2.GaussianBlur(ratio * w, (0, 0), win) / np.maximum(den, 1e-6)
    valid = den > 0.02
    v = local[valid]
    if v.size < 100:
        return None
    best = float(np.quantile(v, 0.99))
    if best < MIN_BEST:
        return None
    cut = max(best - band, float(np.quantile(v, 1 - MAX_SHARE)))
    m = valid & ok & (local >= cut)
    return cv2.dilate(m.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
