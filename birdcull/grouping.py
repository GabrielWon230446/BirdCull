"""Near-duplicate groups, ranking inside each group, and which photos to keep.

All bird photos of the folder are compared with each other, regardless of
when they were taken (scene grouping, below): first whole frames that show the
same picture are joined, then picture groups of the same scene. Photos are
ranked only against the other photos of their group, so a lone or rare shot is
never pushed down by a big burst elsewhere in the folder.

Photos of people and animals ("subject" records) are grouped and ranked the
same way, but only among their own kind (people with people, animals with
animals, never with birds), and on the subject's sharpness alone: they have
no eye measurement, so the eye terms are equal for all of them.

Bird frames showing a flock (several birds whose species differ or are unclear)
are grouped apart from the other birds, by picture and capture time instead of
species (see "flocks" below).
"""
import math

import numpy as np

from .files import is_trash
from .i18n import tr

RANKED = ("bird", "subject")
# frames with no subject to measure, by what kind of group they go in (analyze.measure_frame)
FRAME_KINDS = {"not_bird": "无主体", "other_subject": "无主体", "unsure": "无法确定", "low_conf": "无法确定"}


def is_ranked(r):
    """Takes part in grouping and culling: birds, people and animals, and frames without a subject once
    their sharpness was measured (analyze.measure_frame)."""
    st = r.get("status")
    return st in RANKED or (st in FRAME_KINDS and r.get("bird_sharp") is not None)


def kind(r):
    """'bird', '人', '动物', '无主体' or '无法确定'; photos of different kinds are never in one group."""
    st = r.get("status")
    if st == "bird":
        return "bird"
    if st in FRAME_KINDS:
        return FRAME_KINDS[st]
    return "人" if r.get("subject") == "人" else "动物"


def in_trash(r):
    """Already moved to _待删 (old caches stored True). Photos moved to _非鸟 are kept ones."""
    m = r.get("moved")
    return is_trash(m)


DEFAULTS = {
    # "failures": keep every frame except clear failures (photographers rarely lack storage);
    # "top": keep the top keep_ratio of each group.
    "cull_mode": "failures",
    "keep_ratio": 0.20,    # share kept per group ("top" mode)
    "min_keep": 1,         # at least this many kept per group
    "region": "auto",          # species list: "auto" = photos' GPS, "" = any region, else an eBird code
    "species_folders": True,   # older folders' setting, read by core.folder_mode when "folders" is not saved
    "folders": "species",      # how 应用更改 sorts the files (core.FOLDER_MODES)
    "ratings": True,           # 应用更改 writes the XMP information for Lightroom (精选 5, kept birds 3, reject flag, keywords)
    # score = 70% sharpness + 10% eye visibility + 10% bird size, then the exposure terms below.
    # (Until 2026-11 a further 20% came from a general aesthetics model; on 云南2609 it changed no
    # decision in "failures" mode and 1.4% of them in "top" mode, so it was dropped with the
    # third-party models.) Bird size (user, 2026-11-28): the bird's share of the frame against the
    # group's largest; on 魔术林2610 it changes the first place of 3 of 185 groups and 15 photos'
    # keep / delete in "keep top 20%". "Only clear failures" does not use the score.
    "w_sharp": 0.70, "w_eye": 0.10, "w_size": 0.10,
    # exposure, for groups that hold the same shot at different exposures
    "over_penalty": 0.20,  # bird highlights blown: full penalty at 5% of bird pixels
    "under_penalty": 0.10,  # bird shadows crushed: full penalty at 15% of bird pixels
    "bright_bonus": 0.05,  # otherwise prefer the brighter (less noisy) frame
}

# BirdCull's eye model places the eye far more steadily than it scores it: on
# small or soft birds two near-identical frames can get 0.33 and 0.03 with
# the point on the same eye. Inside a group (same pose), a frame whose eye
# point sits within this distance (fraction of the bird box) of a confirmed
# eye counts as showing the eye too.
EYE_SAME_POS = 0.06
# Inside a group, differences are scored on fixed scales rather than
# stretched min-to-max, so near-identical frames stay near-tied.
BIRD_SHARP_SCALE = 100.0  # whole-bird sharpness points behind the best = 0 (~ a 1 px blur)
EYE_SHARP_SCALE = 100.0   # eye-circle sharpness points behind the best = 0 (~ a 0.8 px blur)

# "Clear failure" (cull_mode "failures"), calibrated by eye on
# 100% crops (云南2609): a missed focus softens the whole bird, so with the eye found BOTH the eye
# circle and the whole bird must trail the group's best by FAIL_GAP; a gap in only one of them was
# usually a different pose or framing (head turned, food in the beak, bird smaller in frame), and
# 100-200 behind was mostly not visible at all. Without a usable eye measurement the whole bird
# must trail by FAIL_GAP_NO_EYE (around 200-230 behind was still a pose change).
FAIL_GAP = 200.0
FAIL_GAP_NO_EYE = 300.0
# Exposure failure: the bird badly blown or crushed while another frame
# of the group is decently exposed (the review page's 过曝/欠曝 levels).
FAIL_OVER, FAIL_UNDER = 0.15, 0.40
OK_OVER, OK_UNDER = 0.05, 0.15


def _norm(vals):
    v = np.asarray(vals, float)
    lo, hi = v.min(), v.max()
    return np.full_like(v, 0.5) if hi - lo < 1e-9 else (v - lo) / (hi - lo)


def _behind(vals, scale):
    """1 for the group's best, falling linearly to 0 at `scale` behind it."""
    v = np.asarray(vals, float)
    return np.clip(1 - (v.max() - v) / scale, 0, 1)


def _eye_in_box(m):
    """Eye point as a position inside the bird box (0..1 each way), or None."""
    h, b = m.get("head"), m.get("bbox")
    if not h or not b:
        return None
    return ((h[0] - b[0]) / max(b[2] - b[0], 1e-6), (h[1] - b[1]) / max(b[3] - b[1], 1e-6))


def eye_found(members):
    """Per member: is the eye seen (so eye sharpness is trusted)?

    Eye visibility >= the eye model's own threshold (m['eye_min'], 0.5 for
    eye model v2), or the eye point lands where a confirmed eye of the same
    group is. Also stored as m['eye_ok'] for the review page.
    """
    ok = np.array([m.get("eye_vis", 0) >= m.get("eye_min", 1.0) and "eye_sharp" in m
                   for m in members])
    refs = [_eye_in_box(members[i]) for i in np.flatnonzero(ok)]
    refs = [r for r in refs if r]
    if refs:
        for i, m in enumerate(members):
            if ok[i] or "eye_sharp" not in m:
                continue
            p = _eye_in_box(m)
            if p and min(math.dist(p, r) for r in refs) < EYE_SAME_POS:
                ok[i] = True
    for m, o in zip(members, ok):
        m["eye_ok"] = bool(o)
    return ok


def sharpness_term(members):
    """0..1 per member: how close to the group's sharpest frame.

    "Is the eye sharp" leads whenever an eye was found:
      eye found      0.7 x eye sharpness + 0.3 x whole-bird sharpness
                     (eye sharpness = the circle around the eye; compared
                     only among the frames whose eye was found)
      no eye found   whole-bird sharpness, but at most 0.7 when another frame
                     of the group shows the eye: an unseen eye cannot be
                     confirmed sharp
    Groups where no frame shows an eye (closed-eye owls) use whole-bird
    sharpness alone.
    """
    bird = _behind([m.get("bird_sharp", 0.0) for m in members], BIRD_SHARP_SCALE)
    eye_ok = eye_found(members)
    if not eye_ok.any():
        return bird
    eyes = np.array([m.get("eye_sharp", 0.0) for m in members], float)
    eye_term = np.clip(1 - (eyes[eye_ok].max() - eyes) / EYE_SHARP_SCALE, 0, 1)
    return np.where(eye_ok, 0.7 * eye_term + 0.3 * bird, np.minimum(bird, 0.7))


def area(m):
    """The (measured) bird's share of the frame, from its box (0 without one)."""
    b = m.get("bbox")
    return max(0.0, (b[2] - b[0]) * (b[3] - b[1])) if b else 0.0


def size_term(members):
    """0..1 per member: the bird's size against the group's largest, as the square root of the area
    ratio (i.e. by its length): half as long in frame = 0.5."""
    a = np.array([area(m) for m in members])
    return np.sqrt(a / a.max()) if a.max() > 0 else np.zeros(len(members))


def score_terms(members, p):
    """The parts of score_group per member: sharp, eye, size (0..1 each, weighted by w_sharp / w_eye /
    w_size in the score) and expo (the exposure terms, already weighted). Shown on the review page."""
    over = np.array([min(1.0, m.get("over", 0) / 0.05) for m in members])
    under = np.array([min(1.0, m.get("under", 0) / 0.15) for m in members])
    bright = _norm([m.get("bird_luma", 0) for m in members]) if len(members) > 1 else np.zeros(1)
    return {"sharp": sharpness_term(members),
            "eye": np.array([min(1.0, 2 * m.get("eye_vis", 0)) for m in members]),
            "size": size_term(members),
            "expo": -p["over_penalty"] * over - p["under_penalty"] * under + p["bright_bonus"] * bright}


def score_group(members, p, terms=None):
    """Relative score in [-0.3, ~1.0] for each member of one group (terms: score_terms, if at hand)."""
    t = terms or score_terms(members, p)
    return p["w_sharp"] * t["sharp"] + p["w_eye"] * t["eye"] + p.get("w_size", 0) * t["size"] + t["expo"]


def _same_bird(a, b):
    """The measured birds of two frames are most likely the same one: their boxes overlap (IoU >= 0.3)."""
    p, q = a.get("bbox"), b.get("bbox")
    if not p or not q:
        return False
    ix = max(0.0, min(p[2], q[2]) - max(p[0], q[0]))
    iy = max(0.0, min(p[3], q[3]) - max(p[1], q[1]))
    inter = ix * iy
    union = (p[2] - p[0]) * (p[3] - p[1]) + (q[2] - q[0]) * (q[3] - q[1]) - inter
    return inter >= 0.3 * max(union, 1e-9)


def failures(members):
    """{index: reason} for frames that clearly failed, compared with the group's best frames.

    References come from frames not already in _待删, so trashing the best frame never
    turns the frames the user kept into failures. In a flock group a frame is compared only with
    the frames that measured the same bird (_same_bird): the sharpest bird differs from frame to
    frame, and a smooth white egret scores far below a textured heron or spoonbill just as sharp
    (魔术林2610: four sharp egret frames were culled against a heron and spoonbills).
    """
    live = [i for i, m in enumerate(members) if not in_trash(m)]
    if len(live) < 2:
        return {}
    eye = {i: members[i]["eye_sharp"] for i in live
           if members[i].get("eye_ok") and members[i].get("eye_sharp", 0) > 0}
    body = {i: members[i].get("bird_sharp", 0.0) for i in live}
    well = {i for i in live if members[i].get("over", 0) < OK_OVER and members[i].get("under", 0) < OK_UNDER}
    flock = bool(members[0].get("flock"))
    out = {}
    for i in live:
        refs = [j for j in live if j == i or _same_bird(members[i], members[j])] if flock else live
        best_eye = max((eye[j] for j in refs if j in eye), default=None)
        best_body = max(body[j] for j in refs)
        ok_exposed = any(j in well for j in refs)
        m, gb = members[i], best_body - body[i]
        if i in eye and best_eye is not None:
            if best_eye - eye[i] >= FAIL_GAP and gb >= FAIL_GAP:
                out[i] = tr("眼部与鸟身均明显不如组内同一只鸟最清晰的照片") if flock else tr("眼部与鸟身均明显不如组内最清晰的照片")
                continue
        elif gb >= FAIL_GAP_NO_EYE:
            out[i] = (tr("画面明显不如组内最清晰的照片") if m.get("status") in FRAME_KINDS
                      else tr("主体明显不如组内最清晰的照片") if m.get("status") == "subject"
                      else tr("鸟身明显不如组内同一只鸟最清晰的照片") if flock else tr("鸟身明显不如组内最清晰的照片"))
            continue
        if ok_exposed and (m.get("over", 0) >= FAIL_OVER or m.get("under", 0) >= FAIL_UNDER):
            out[i] = tr("曝光失败，且组内有曝光正常的照片")
    return out


# ---------- 精选 (picks) ----------
# Compared within the group (user, 2026-11-28). Until then a fixed threshold (1150 on
# pick_sharpness, set on Nikon Z6III files) passed 58% of the kept birds of a Sony A7M5 shoot
# (魔术林2610) and never a smooth-feathered bird such as Grey-backed Thrush. Absolute numbers cannot
# tell sharp from soft across species (a sharp Crimson Sunbird scored 682, a soft Asian Dowitcher
# 859; 100% crops of every group whose best was under 900), so there is no absolute floor.
PICK_GAP = 60.0    # at most this far behind the group's sharpest pickable frame (清楚 on the review page)
PICK_SHARE = 0.10  # at most this share of the group (at least one), in ranking order: within 60 alone
#                    passed 43% of 魔术林's kept birds, whole bursts of near-identical frames


def pick_sharpness(m):
    """0.7 x eye-circle + 0.3 x whole-bird sharpness (the ranking blend), only with the eye found."""
    if not m.get("eye_ok") or not m.get("eye_sharp") or "bird_sharp" not in m:
        return None
    return 0.7 * m["eye_sharp"] + 0.3 * m["bird_sharp"]


def pickable(m):
    """Can be a 精选: a bird with its eye found, decently exposed, not deleted."""
    return (m.get("status") == "bird" and pick_sharpness(m) is not None and m.get("decision") != "delete"
            and not in_trash(m) and m.get("over", 0) < OK_OVER and m.get("under", 0) < OK_UNDER)


def mark_picks(members):
    """rec['pick'] for each member of one group, once the decisions are final: the best-ranked kept
    frames within PICK_GAP of the group's sharpest pickable frame, at most PICK_SHARE of the group
    (at least one). In a flock group a frame is compared only with frames of the same bird."""
    cands = [m for m in members if pickable(m)]
    k = max(1, math.ceil(len(members) * PICK_SHARE))
    flock = bool(members and members[0].get("flock"))
    chosen = set()
    for m in sorted(cands, key=lambda m: m.get("rank") or 1e9):
        if len(chosen) >= k:
            break
        refs = [x for x in cands if x is m or not flock or _same_bird(m, x)]
        if m.get("decision") == "keep" and max(pick_sharpness(x) for x in refs) - pick_sharpness(m) <= PICK_GAP:
            chosen.add(m["id"])
    for m in members:
        m["pick"] = m["id"] in chosen


SHARP_CLEAR = PICK_GAP  # review page: within this of the group's sharpest = 清楚; a failure = 明显糊; else 稍软


def mark_sharpness(members):
    """For the review page, each member against the best of its group (frames not in _待删; in a flock
    group the frames of the same bird), by the same rule as failures():
    rec['ref'] = id of the sharpest comparable frame (pick_sharpness, else whole-bird sharpness),
    rec['gap'] = how far behind it on that measure, rec['gap_eye'] / rec['gap_body'] = behind the
    group's best eye circle / whole bird, and rec['sharp_word']: 'blurry' when it is a clear failure on
    sharpness (both gaps >= FAIL_GAP with an eye, the bird >= FAIL_GAP_NO_EYE without), 'clear' within
    SHARP_CLEAR of the sharpest, else 'soft'. Photos already in _待删 get their verdict too."""
    live = [m for m in members if not in_trash(m)] or list(members)
    flock = bool(members and members[0].get("flock"))
    for m in members:
        refs = [x for x in live if x is m or not flock or _same_bird(m, x)] or [m]
        eyes = [x for x in refs if x.get("eye_ok") and x.get("eye_sharp", 0) > 0]
        best_body = max(x.get("bird_sharp", 0.0) for x in refs + [m])
        gb = best_body - m.get("bird_sharp", 0.0)
        if m.get("eye_ok") and m.get("eye_sharp", 0) > 0 and eyes:
            ge = max(max(x["eye_sharp"] for x in eyes), m["eye_sharp"]) - m["eye_sharp"]
            m["gap_eye"] = round(ge, 1)
            blurry = ge >= FAIL_GAP and gb >= FAIL_GAP
        else:
            m.pop("gap_eye", None)
            blurry = gb >= FAIL_GAP_NO_EYE
        cands = [x for x in refs + [m] if pick_sharpness(x) is not None]
        if pick_sharpness(m) is not None:
            best = max(cands, key=pick_sharpness)
            gap = pick_sharpness(best) - pick_sharpness(m)
        else:
            best = max(refs + [m], key=lambda x: x.get("bird_sharp", 0.0))
            gap = gb
        m["ref"] = best["id"]
        m["gap"] = round(max(gap, 0.0), 1)
        m["gap_body"] = round(gb, 1)
        m["sharp_word"] = "blurry" if blurry else "clear" if gap <= SHARP_CLEAR else "soft"


def select(members, scores, p):
    """Indices to keep, and {index: reason} for the culled frames of this group.

    cull_mode "top": keep the top k by score, k = max(min_keep, ceil(n * keep_ratio)), strictly by
    rank (groups are already the same pose). cull_mode "failures": keep every frame except clear
    failures.

    k counts the whole group, including photos already moved to _待删, so
    the survivors of an earlier move are not culled a second time. But a
    moved photo never takes one of the k places: when the ranking changes
    later (new analysis, other weights), a photo already in the trash must
    not push the photo the user kept into the trash as well. The best
    remaining frame is always kept.
    """
    n = len(members)
    order = [int(i) for i in np.argsort(-scores) if not in_trash(members[int(i)])]
    if p.get("cull_mode", "failures") == "top":
        k = min(n, max(p["min_keep"], math.ceil(n * p["keep_ratio"])))
        return set(order[:k]), {i: tr("排名在保留比例之外") for i in order[k:]}
    fail = failures(members)
    if order:
        fail.pop(order[0], None)
    return set(order) - set(fail), fail


# ---------- scene grouping (default since 2026-11-17) ----------
# Two levels, both fixed (no tolerance setting):
#  1 "same picture": whole frames compared (thumbnail, log brightness so exposure does not count,
#    best match over small shifts); average linkage at SAME_PICTURE. Two frames whose species are
#    both sure and different never join. Pose changes of a bird in the same spot stay together
#    (user, 2026-11-17).
#  2 "same scene": picture groups merged when their frames are alike on average (SCENE_SIM), their
#    most alike pair reaches SCENE_BEST (no chaining across camera positions), the bird sits at the
#    same place and size (SCENE_POS), and their species votes do not disagree.
# On 云南2609 (1,287 birds) this split 2.8% of adjacent burst frames (<0.5 s, same species) versus
# 17.6% for the older embedding + complete-linkage grouping, with no group mixing species.
SCENE_VERSION = 1
SAME_PICTURE = 0.85
SCENE_SIM = 0.60
SCENE_BEST = 0.75
SCENE_POS = 0.25
FRAME_W, FRAME_H, FRAME_SHIFT = 60, 40, 4


def frame_descriptor(thumb_path, landscape):
    """Log-brightness thumbnail (60x40, 40x60 for portrait frames) for whole-frame comparison."""
    from PIL import Image
    size = (FRAME_W, FRAME_H) if landscape else (FRAME_H, FRAME_W)
    try:
        with Image.open(thumb_path) as im:
            a = np.asarray(im.convert("L").resize(size, Image.BILINEAR), np.float32)
    except Exception:
        a = np.zeros(size[::-1], np.float32)
    return np.log1p(a)


def frame_similarity(frames, shift=FRAME_SHIFT):
    """n x n: best normalised correlation of two frames over shifts up to `shift` pixels each way."""
    A = np.stack(frames).astype(np.float32)
    n, H, W = A.shape
    try:
        import torch
        dev = "cuda" if torch.cuda.is_available() else "cpu"
        T = torch.from_numpy(A).to(dev)
        best = torch.full((n, n), -1.0, device=dev)
        lib = torch
    except ImportError:
        T, best, lib = A, np.full((n, n), -1.0, np.float32), None

    def norm(x):
        x = x - x.mean(1, keepdims=True) if lib is None else x - x.mean(1, keepdim=True)
        d = np.linalg.norm(x, axis=1, keepdims=True) if lib is None else x.norm(dim=1, keepdim=True)
        return x / (np.maximum(d, 1e-6) if lib is None else d.clamp_min(1e-6))
    for dy in range(-shift, shift + 1):
        for dx in range(-shift, shift + 1):
            a = T[:, max(dy, 0):H + min(dy, 0), max(dx, 0):W + min(dx, 0)].reshape(n, -1)
            b = T[:, max(-dy, 0):H + min(-dy, 0), max(-dx, 0):W + min(-dx, 0)].reshape(n, -1)
            s = norm(a) @ norm(b).T
            best = np.maximum(best, s) if lib is None else torch.maximum(best, s)
    if lib is not None:
        best = best.cpu().numpy()
    return np.maximum(best, best.T)


def _linkage_labels(D, cut):
    if len(D) == 1:
        return np.zeros(1, int)
    from scipy.cluster.hierarchy import fcluster, linkage
    from scipy.spatial.distance import squareform
    # 1 - similarity dips a hair below 0 for near-identical frames (rounding); SciPy 1.15+ refuses a linkage
    # with negative distances (the Mac build has SciPy 1.16), older versions took them as they were
    D = np.maximum(D, 0)
    np.fill_diagonal(D, 0)
    return fcluster(linkage(squareform(D, checks=False), method="average"), t=cut, criterion="distance") - 1


def frames_of(recs, cache_dir):
    """Whole-frame similarity (frame_similarity) of records' cached thumbnails."""
    return frame_similarity([frame_descriptor(cache_dir / "thumbs" / f"{r['id']}.jpg", r["landscape"]) for r in recs])


def scene_clusters(recs, cache_dir, S=None):
    """Two-level scene grouping of records of one kind and orientation -> [[record, ...], ...].
    S: their frame similarity, when already computed."""
    from .species import PHOTO_SURE, known, vote
    n = len(recs)
    if n == 1:
        return [recs]
    if S is None:
        S = frames_of(recs, cache_dir)
    top = [(r["sp"][0][0], r["sp"][0][1]) if r.get("sp") else (None, 0.0) for r in recs]
    sure = np.array([p >= PHOTO_SURE for _, p in top])
    sid = np.array([s if s is not None else -1 for s, _ in top])
    # a species the user set by hand (rec['sp_mark']) is never grouped with another species, however unsure
    # the model is about that one: otherwise a few corrected frames stayed in their old group and folder
    manual = np.array([r.get("sp_mark") is not None for r in recs])
    differ = (sid[:, None] != sid[None, :]) & (sid[:, None] >= 0) & (sid[None, :] >= 0)
    D1 = 1.0 - S
    D1[differ & ((sure[:, None] & sure[None, :]) | manual[:, None] | manual[None, :])] = 2.0
    lab1 = _linkage_labels(D1, 1.0 - SAME_PICTURE)
    pics = [list(np.flatnonzero(lab1 == k)) for k in range(lab1.max() + 1)]
    m = len(pics)
    if m == 1:
        return [recs]
    # level 2 on the picture groups
    M = np.zeros((n, m), np.float32)
    for k, ix in enumerate(pics):
        M[ix, k] = 1.0
    size = M.sum(0)
    mean = (M.T @ S @ M) / np.outer(size, size)
    colmax = np.stack([S[:, ix].max(1) for ix in pics], 1)          # n x m
    best = np.stack([colmax[ix].max(0) for ix in pics], 0)           # m x m
    box = np.array([r.get("bbox") or [0.0, 0.0, 1.0, 1.0] for r in recs], np.float32)  # frames: the whole picture
    C = np.stack([(box[:, 0] + box[:, 2]) / 2, (box[:, 1] + box[:, 3]) / 2], 1)
    Z = 0.5 * np.log(np.maximum((box[:, 2] - box[:, 0]) * (box[:, 3] - box[:, 1]), 1e-6))
    Cm = np.stack([np.median(C[ix], 0) for ix in pics])
    Zm = np.array([np.median(Z[ix]) for ix in pics])
    geo = np.linalg.norm(Cm[:, None] - Cm[None], axis=2) + 0.5 * np.abs(Zm[:, None] - Zm[None])
    D2 = np.maximum((1.0 - mean) / (1.0 - SCENE_SIM), geo / SCENE_POS)
    D2[best < SCENE_BEST] = 10.0
    vs = np.array([known(vote([recs[i] for i in ix])) or -1 for ix in pics])
    D2[(vs[:, None] >= 0) & (vs[None] >= 0) & (vs[:, None] != vs[None])] = 10.0
    lab2 = _linkage_labels(D2, 1.0)
    out = {}
    for k, ix in enumerate(pics):
        out.setdefault(int(lab2[k]), []).extend(recs[i] for i in ix)
    return [sorted(v, key=lambda r: r["time"]) for v in out.values()]


# ---------- flocks (2026-11-27) ----------
# With several birds in the frame BirdTrace names whichever bird was measured, and that changes from frame
# to frame: one burst of a mixed feeding flock ended up in several species groups, often all wrong
# (魔术林2610: Great Egrets feeding with both spoonbills). Flock frames are grouped among themselves, on the
# whole picture and on capture time, never on species, and kept ones go to one 鸟群 folder.
# The birds counted are the candidates the analysis measured (at least half the largest bird's size, and
# about as bird-like as the most bird-like one), each with BirdTrace's own answer for it. A frame shows a
# flock when FLOCK_MIXED of them are fairly sure (FLOCK_SURE) of different species, or when FLOCK_BIRDS
# or more are there and most of them are unclear. Several birds of ONE species are not a flock here:
# the species is right, so they stay in that species' groups (云南2609: three White-browed Laughingthrushes
# on a palm frond, 100% sure in every frame). A frame of a picture (SAME_PICTURE) of which at least
# FLOCK_SHARE of the frames show a flock is one too: in a mixed scene the frames where only one bird
# was measured would otherwise land in that bird's species group.
# 魔术林2610 (2,700 bird frames, mostly mudflat waterbirds; region China): 952 frames with several birds;
# 393 mixed (spoonbills, egrets, herons and avocets feeding together, shorebird and duck flocks in flight)
# and 2 unclear, plus 141 frames of the same pictures: 536 flock frames in 52 groups. 553 frames of 2-5
# birds of one species stay in their species' groups. Bursts of 3+ bird frames split over groups of two or
# more named species: 34 (381 frames) -> 11 (101), the rest single birds of look-alike species.
FLOCK_BIRDS = 3
FLOCK_MIXED = 2
FLOCK_SURE = 0.5      # a candidate's species counts from this probability (within the region)
FLOCK_SHARE = 0.3
# Grouping flock frames: the same picture as for other birds, plus capture time. One burst (frames at most
# FLOCK_BURST apart) is one group even when the picture changes within it (a flock in flight, the camera
# following it); frames further apart than FLOCK_GAP never share a group, however alike: at 60x40 pixels a
# flock is a few dots, and grey water under a band of reeds looks the same wherever the camera points
# (魔术林2610: bursts of one scene came 5-15 s apart; herons flying past and spoonbills far out on the
# mudflat 52 s later were "the same picture").
FLOCK_BURST = 2.0     # seconds
FLOCK_GAP = 30.0      # seconds


def flock_birds(r):
    """The bird-like candidates of a photo: [(candidate index, species id or None)] (one entry for a single bird).

    Bird-like as in analyze.bird_like_pool, except that when no box is bird-like (leaves, a squirrel's tail)
    none counts."""
    from .analyze import MULTI_BIRDLIKE_MARGIN, MULTI_BIRDLIKE_MIN
    cands = r.get("cands")
    if not cands:
        return [(0, None)]
    like = [c[1] for c in cands]
    known = [x for x in like if x is not None]
    floor = max(MULTI_BIRDLIKE_MIN, max(known) - MULTI_BIRDLIKE_MARGIN) if known else None
    sp = r.get("cand_sp") or [None] * len(cands)
    return [(j, sp[j][0] if j < len(sp) and sp[j] and sp[j][1] >= FLOCK_SURE else None)
            for j, x in enumerate(like) if floor is None or (x is not None and x >= floor)]


# A flock whatever the species say (user, 2026-11-28: big one-species flocks were missed). 魔术林2610: dense
# mudflat flocks give 40-78 birds at 2048 px / conf .25 (analyze.crowd n_many), but ripples and reed tufts count
# too (an egret in thick reeds 30 / 14, two spoonbills 14-18 / 4-9). At 25 / 12: 24 of 28 hand-picked flocks,
# 1 of 13 look-alikes (that egret); 20 / 10 took 3 look-alikes, 35 / 15 lost 5 more flocks. 云南2609 (forest):
# no flock frame added. Flocks of distant specks count low (5-17) and join only through settle_flocks.
FLOCK_MANY = 25      # birds at 2048 px, conf >= .25
FLOCK_MANY35 = 12    # ... conf >= .35
FLOCK_CONFIDENT = 4  # or birds YOLO is sure of in its main pass (n_birds): every such frame looked was a flock


def crowded(r):
    """Many birds in the frame (see FLOCK_MANY*)."""
    return (r.get("n_many", 0) >= FLOCK_MANY or r.get("n_many35", 0) >= FLOCK_MANY35
            or r.get("n_birds", 0) >= FLOCK_CONFIDENT)


def flock_hint(r):
    """The photo on its own looks like a flock frame (see FLOCK_*): many birds whatever their species (user,
    2026-11-28: big flocks of one species were missed), or birds of different / unclear species."""
    if r.get("status") != "bird":
        return False
    if crowded(r):
        return True
    if not r.get("cands") or "cand_sp" not in r:
        return False  # one bird, or analysed before each bird got its own species answer
    birds = flock_birds(r)
    sure = [s for _, s in birds if s is not None]
    if len(birds) >= FLOCK_MIXED and len(set(sure)) >= 2:
        return True   # birds of different species
    return len(birds) >= FLOCK_BIRDS and 2 * len(sure) < len(birds)  # most of the birds unclear


def settle_flocks(recs, S):
    """Bool per record: a flock frame. A frame is one when it shows a flock itself (flock_hint), or when at
    least FLOCK_SHARE of the frames showing the same picture (SAME_PICTURE) at about the same time
    (FLOCK_GAP; itself included) do; the user's answer (rec['flock_mark']) always wins.
    (Not over the whole day: an empty mudflat looks the same in the evening as during the morning's flock.)"""
    hint = np.array([flock_hint(r) for r in recs], float)
    t = np.array([r["time"] for r in recs], float)
    near = ((S >= SAME_PICTURE) & (np.abs(t[:, None] - t[None]) <= FLOCK_GAP)) | np.eye(len(recs), dtype=bool)
    out = (hint > 0) | ((near @ hint) >= FLOCK_SHARE * near.sum(1))
    for i, r in enumerate(recs):
        if r.get("flock_mark") in ("flock", "single"):
            out[i] = r["flock_mark"] == "flock"
    return out


def _join_bursts(lab, t):
    """Labels with every run of frames at most FLOCK_BURST apart (in time order) merged into one."""
    parent = list(range(int(lab.max()) + 1))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    order = np.argsort(t, kind="stable")
    for a, b in zip(order[:-1], order[1:]):
        if t[b] - t[a] <= FLOCK_BURST:
            parent[find(int(lab[a]))] = find(int(lab[b]))
    roots = [find(int(x)) for x in lab]
    ids = {r: k for k, r in enumerate(dict.fromkeys(roots))}
    return np.array([ids[r] for r in roots])


def flock_clusters(recs, S):
    """Groups of flock frames of one orientation: the same picture (the first scene level, without species:
    the measured bird changes from frame to frame) and never more than FLOCK_GAP apart, or one burst
    (FLOCK_BURST). No second "same scene" level: without the bird's position and species to go by it joined
    different scenes whose thumbnails are all grey water and reeds (魔术林2610: herons flying past and
    spoonbills far out on the mudflat two minutes later), and the sharper birds of one scene then culled
    the frames of the other."""
    n = len(recs)
    if n == 1:
        return [recs]
    t = np.array([r["time"] for r in recs], float)
    D1 = 1.0 - S
    D1[np.abs(t[:, None] - t[None]) > FLOCK_GAP] = 2.0
    lab = _join_bursts(_linkage_labels(D1, 1.0 - SAME_PICTURE), t)
    out = {}
    for i, k in enumerate(lab):
        out.setdefault(int(k), []).append(recs[i])
    return [sorted(v, key=lambda r: r["time"]) for v in out.values()]


FRAME_GAP = 10.0  # seconds: frames without a subject are compared only within this (frame_clusters)


def frame_clusters(recs, S):
    """Groups of frames without a subject (one kind and orientation, in time order): the same picture
    (SAME_PICTURE) taken no more than FRAME_GAP apart, nothing else. With nothing but the whole picture to go
    by, wider rules compared different things: grey sky over a mudflat looks alike in every thumbnail and a
    dense flock has far more detail than two distant gulls (魔术林2610: people on the mudflat culled against
    a shorebird flock an hour later), one burst can pan from a distant gull to a heron close by, and an empty
    sky with a distant gull looks like the same sky with a heron 26 s later."""
    if len(recs) == 1:
        return [recs]
    t = np.array([r["time"] for r in recs], float)
    D = 1.0 - S
    D[np.abs(t[:, None] - t[None]) > FRAME_GAP] = 2.0
    lab = _linkage_labels(D, 1.0 - SAME_PICTURE)
    out = {}
    for i, k in enumerate(lab):
        out.setdefault(int(k), []).append(recs[i])
    return list(out.values())


def group_kind(r):
    """kind(), with flock frames apart from the other birds: photos of different group kinds never share a group."""
    return "flock" if r.get("flock") else kind(r)


def _scene_key(ranked):
    import hashlib
    import json
    sig = [(r["id"], r.get("sig"), kind(r), r["landscape"], r["sp"][0][0] if r.get("sp") else None,
            round(r["sp"][0][1], 2) if r.get("sp") else None, flock_hint(r), r.get("flock_mark"))
           + (("sp_mark",) if r.get("sp_mark") is not None else ())  # only when set: other folders keep their cache
           for r in sorted(ranked, key=lambda r: r["id"])]
    return hashlib.sha1(json.dumps([SCENE_VERSION, FLOCK_VERSION, sig]).encode()).hexdigest()


FLOCK_VERSION = 2  # bump when the flock rules change: cached scene groups are then redone


def apply_group_edits(clusters, edits):
    """The user's manual changes, replayed in order on fresh clusters (they survive regrouping).

    edits: [["own", id]] = that photo on its own; [["join", id_a, id_b]] = their groups merged.
    """
    where = {}
    groups = [list(c) for c in clusters]
    for gi, c in enumerate(groups):
        for r in c:
            where[r["id"]] = gi
    for e in edits or []:
        if e[0] == "own" and e[1] in where:
            gi = where[e[1]]
            r = next(x for x in groups[gi] if x["id"] == e[1])
            if len(groups[gi]) > 1:
                groups[gi].remove(r)
                groups.append([r])
                where[r["id"]] = len(groups) - 1
        elif e[0] == "join" and e[1] in where and e[2] in where:
            a, b = where[e[1]], where[e[2]]
            if a != b and group_kind(groups[a][0]) == group_kind(groups[b][0]):
                for r in groups[b]:
                    where[r["id"]] = a
                groups[a] += groups[b]
                groups[b] = []
    return [sorted(g, key=lambda r: r["time"]) for g in groups if g]


def build_groups(records, params=None, cache_dir=None, edits=None):
    """Assign rec['group'], rec['rank'], rec['score'], rec['decision'] in place.

    Every bird photo can be grouped with any other, whenever it was taken (scene grouping, which
    compares the cached thumbnails in <cache_dir>/thumbs; the groups are cached in
    <cache_dir>/scenes.json until the photos or species change).
    Returns the list of groups: {id, start, end, members:[ids]}.
    """
    import json
    p = dict(DEFAULTS, **(params or {}))
    ranked = sorted((r for r in records if is_ranked(r)), key=lambda r: r["time"])
    rid = {r["id"] for r in ranked}
    for r in records:
        r.pop("scene", None)
        if r["id"] not in rid:
            r["decision"] = "skip"
            r.pop("group", None)

    clusters = []
    key = _scene_key(ranked)
    cached = None
    try:
        c = json.loads((cache_dir / "scenes.json").read_text(encoding="utf-8"))
        if c.get("key") == key:
            cached = c["groups"], set(c.get("flocks", []))
    except Exception:
        pass
    by_id = {r["id"]: r for r in ranked}
    if cached is not None:
        clusters = [[by_id[i] for i in g if i in by_id] for g in cached[0]]
        flocks = cached[1]
    else:
        # birds, people and animals are never grouped together; nor are landscape
        # and portrait frames (never the same shot): cluster each part separately.
        # Bird frames showing a flock are grouped apart from the other birds (flock_clusters).
        flocks = set()
        for orient in (True, False):
            birds = [r for r in ranked if kind(r) == "bird" and r["landscape"] == orient]
            if not birds:
                continue
            S = frames_of(birds, cache_dir)
            fl = settle_flocks(birds, S)
            flocks |= {birds[i]["id"] for i in np.flatnonzero(fl)}
            for sel, fn in ((np.flatnonzero(~fl), lambda rs, s: scene_clusters(rs, cache_dir, s)),
                            (np.flatnonzero(fl), flock_clusters)):
                if sel.size:
                    clusters.extend(fn([birds[i] for i in sel], S[np.ix_(sel, sel)]))
        for kd in ("人", "动物", "无主体", "无法确定"):
            for orient in (True, False):
                subset = [r for r in ranked if kind(r) == kd and r["landscape"] == orient]
                if not subset:
                    continue
                if kd in ("无主体", "无法确定"):
                    subset.sort(key=lambda r: r["time"])
                    clusters.extend(frame_clusters(subset, frames_of(subset, cache_dir)))
                else:
                    clusters.extend(scene_clusters(subset, cache_dir))
        try:
            (cache_dir / "scenes.json").write_text(json.dumps(
                {"key": key, "groups": [[r["id"] for r in c] for c in clusters], "flocks": sorted(flocks)}),
                encoding="utf-8")
        except OSError:
            pass
    for r in records:
        if r["id"] in flocks and r["id"] in rid:
            r["flock"] = True
        else:
            r.pop("flock", None)
    clusters = apply_group_edits([c for c in clusters if c], edits)

    groups = []
    for members in sorted(clusters, key=lambda m: m[0]["time"]):
        gid = len(groups)
        terms = score_terms(members, p)
        scores = score_group(members, p, terms)
        keep, why = select(members, scores, p)
        ranks = np.argsort(np.argsort(-scores))
        for i, m in enumerate(members):
            m["group"] = gid
            m["score"] = round(float(scores[i]), 3)
            m["terms"] = {k: round(float(v[i]), 3) for k, v in terms.items()}
            m["rank"] = int(ranks[i]) + 1
            m["decision"] = "keep" if i in keep else "delete"
            if i in why and i not in keep:
                m["why"] = why[i]
            else:
                m.pop("why", None)
        g = {"id": gid, "kind": kind(members[0]), "start": members[0]["time"], "end": members[-1]["time"],
             "members": [m["id"] for m in members]}
        if g["kind"] == "bird":
            from .species import known, vote
            v = vote(members)
            g["species"] = known(v)
            g["species_vote"] = [v[0], round(v[1], 3), round(v[2], 3)]
            if members[0].get("flock"):  # several birds: whatever species was named, the group has none
                g["flock"], g["species"] = True, None
        groups.append(g)
    return groups
