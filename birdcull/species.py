"""Bird species: BirdTrace (warden123, CC BY-NC 4.0) on the bird crop, filtered by eBird region lists.

BirdCull's species data (data/species/ in a source checkout, _internal/data/species in the packaged
app, or BIRDCULL_DATA; built by tools/build_species_data.py from BirdTrace's classes.json, the eBird
taxonomy, eBird's regional checklists and Natural Earth borders):
  class_map.json   {"meta": {...}, "class_map": [species id per BirdTrace output; -1 = unmapped]}
  species.sqlite   species(id, ebird_code, scientific, name_en, name_zh)
  regions.sqlite   regions(code, parent, name_en, name_zh): countries and provinces/states;
                   region_species(region, species_id); boundaries (polygons as zlib'd int32
                   lon*100, lat*100 pairs) for GPS; meta(key, value)
The analysis keeps BirdTrace's TOPK best outputs per bird (rec["bt"] = [[output, logit], ...]) and the
region filter is applied afterwards, so choosing another region needs no re-analysis.

Region setting (params["region"]): "auto" = from the photos' GPS (majority; no GPS -> any region),
"" = any region, or a code such as "CN" / "CN-53".
"""
import json
import os
import sqlite3
import zlib
from functools import lru_cache
from pathlib import Path

import numpy as np

TOPK = 64            # BirdTrace outputs kept per bird
# 2: the full output (all 10,480, fp16) is also kept, in features.npz as "<id>__bt", for the
# "maybe not a bird" check; older analyses redo only the BirdTrace step (like adding species)
SPECIES_VERSION = 2
PHOTO_SURE = 0.8     # a photo's top species counts as known from this probability
GROUP_SURE = 0.6     # a group's species (probability-weighted vote share) counts as known from this


DATA_DIR = Path(__file__).resolve().parent.parent / "data" / "species"
CLASS_MAP, SPECIES_DB, REGIONS_DB = "class_map.json", "species.sqlite", "regions.sqlite"


def data_dir():
    """BirdCull's species data folder (BIRDCULL_DATA, else data/species next to the package), or None."""
    for d in ([Path(os.environ["BIRDCULL_DATA"])] if os.environ.get("BIRDCULL_DATA") else []) + [DATA_DIR]:
        if (d / CLASS_MAP).exists() and (d / SPECIES_DB).exists():
            return d
    return None


def available():
    return data_dir() is not None


def _ro(db: Path):
    return sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True)


@lru_cache(maxsize=1)
def class_map():
    d = data_dir()
    if d is None:
        return np.zeros(0, int)
    return np.array(json.loads((d / CLASS_MAP).read_text(encoding="utf-8"))["class_map"], int)


@lru_cache(maxsize=1)
def _names():
    d = data_dir()
    if d is None:
        return {}
    with _ro(d / SPECIES_DB) as c:
        return {int(sid): (zh or en, en, sci) for sid, zh, en, sci in c.execute(
            "select id, name_zh, name_en, scientific from species")}


# The open folder's own names for species ({id: name}, from its species_edits.json; set by core.regroup).
# They replace the eBird name in every language: the user typed one name.
_custom = {}


def set_custom_names(names):
    _custom.clear()
    _custom.update({int(k): v for k, v in names.items()})


@lru_cache(maxsize=1)
def _codes():
    d = data_dir()
    if d is None:
        return {}
    with _ro(d / SPECIES_DB) as c:
        return {int(sid): code for sid, code in c.execute("select id, ebird_code from species")}


def code_of(sid):
    """eBird species code of an id (ids are renumbered when the data is rebuilt; codes stay)."""
    return _codes().get(int(sid))


def id_of(code):
    return {c: i for i, c in _codes().items()}.get(code)


def all_species():
    """[(id, Chinese name, English name)] of every species, for choosing one by name."""
    return [(sid, zh, en) for sid, (zh, en, _) in sorted(_names().items())]


def find_species(text):
    """Species id whose Chinese or English name is `text` (case and surrounding spaces ignored), or None."""
    t = " ".join(text.split()).lower()
    for sid, (zh, en, _) in _names().items():
        if t in (zh.lower(), en.lower()):
            return sid
    return None


def name(sid, lang=None):
    """Species name in the interface language (or `lang`); the folder's own name when the user gave one."""
    from .i18n import LANG, tr
    lang = lang or LANG
    if sid is not None and int(sid) in _custom:
        return _custom[int(sid)]
    n = _names().get(int(sid)) if sid is not None else None
    if not n:
        return tr("鸟种不确定") if lang == LANG else ("鸟种不确定" if lang == "zh" else "Species uncertain")
    return n[0] if lang == "zh" else n[1]


def folder_name(sid, lang="zh"):
    """Folder for kept photos of a species: its name in the folder's naming language, safe on Windows."""
    n = name(sid, lang)
    for ch in '<>:"/\\|?*':
        n = n.replace(ch, "_")
    return n.strip(" .") or str(sid)


@lru_cache(maxsize=1)
def regions():
    """[(code, parent, name_zh, name_en)]: each country followed by its provinces / states."""
    d = data_dir()
    if d is None or not (d / REGIONS_DB).exists():
        return []
    with _ro(d / REGIONS_DB) as c:
        rows = c.execute("select code, parent, name_zh, name_en from regions").fetchall()
    kids = {}
    for r in rows:
        if r[1]:
            kids.setdefault(r[1], []).append(r)
    out = []
    for r in sorted((r for r in rows if not r[1]), key=lambda r: r[3]):
        out.append(r)
        out += sorted(kids.get(r[0], []), key=lambda r: r[3])
    return out


def region_label(code):
    """'中国 · 云南省' / 'China · Yunnan' in the interface language."""
    from .i18n import LANG, tr
    if code in ("", None):
        return tr("不限地区")
    if code == "auto":
        return tr("自动 · 按照片 GPS")
    pick = (lambda zh, en: en) if LANG == "en" else (lambda zh, en: zh)
    for c, parent, zh, en in regions():
        if c == code:
            if parent:
                p = next(((z, e) for cc, _, z, e in regions() if cc == parent), (parent, parent))
                return f"{pick(*p)} · {pick(zh, en)}"
            return pick(zh, en)
    return code


@lru_cache(maxsize=16)
def region_mask(region):
    """Bool per model output: a mapped species recorded in the region ('' = every mapped species)."""
    cm = class_map()
    ok = cm >= 0
    if not region:
        return ok
    d = data_dir()
    if d is None or not (d / REGIONS_DB).exists():
        return ok
    with _ro(d / REGIONS_DB) as c:
        ids = {int(x) for (x,) in c.execute("select species_id from region_species where region=?", (region,))}
    if not ids:
        return ok
    return ok & np.isin(cm, list(ids))


def top_outputs(logits, k=TOPK):
    """What the analysis stores: the k (TOPK) best outputs as [[output, logit], ...]."""
    logits = np.asarray(logits, np.float32)
    idx = np.argpartition(-logits, k)[:k]
    idx = idx[np.argsort(-logits[idx])]
    return [[int(i), round(float(logits[i]), 3)] for i in idx]


def probs(bt, region):
    """[(species id, probability), ...] best first (at most 3), within the region; [] if unknown."""
    cm = class_map()
    if not bt or not len(cm):  # no species data folder: species stay unknown
        return []
    idx = np.array([i for i, _ in bt], int)
    lg = np.array([l for _, l in bt], np.float64)
    keep = region_mask(region)[idx]
    if not keep.any():
        return []
    idx, lg = idx[keep], lg[keep]
    p = np.exp(lg - lg.max())
    p /= p.sum()
    out = {}
    for i, pi in zip(idx, p):
        sid = int(cm[i])
        out[sid] = out.get(sid, 0.0) + float(pi)
    return sorted(out.items(), key=lambda kv: -kv[1])[:3]


GROUP_CONF = 0.5     # ... and the photos voting for it must average this probability


def vote(members):
    """A group's species from its members' rec['sp'] = [[id, p], ...]: (id, share, mean probability).

    share = that species' probability-weighted share of the votes; known() decides if it counts.
    """
    v, n = {}, {}
    for r in members:
        sp = r.get("sp")
        if sp:
            v[sp[0][0]] = v.get(sp[0][0], 0.0) + sp[0][1]
            n[sp[0][0]] = n.get(sp[0][0], 0) + 1
    if not v:
        return None, 0.0, 0.0
    sid, w = max(v.items(), key=lambda kv: kv[1])
    return sid, w / sum(v.values()), w / n[sid]


def known(v):
    """The species of a vote() if it is reliable enough to act on (group by, name a folder after), else None."""
    sid, share, conf = v
    return sid if sid is not None and share >= GROUP_SURE and conf >= GROUP_CONF else None


# ---------- "maybe not a bird" ----------
# A squirrel, a fly or a leaf that YOLO took for a bird makes BirdTrace guess at random: its
# probability spreads over many unrelated birds, while a real bird puts it on one species or a few
# look-alikes. Measured as the summed probability of the 5 likeliest species, softmax over the region's
# species only, with BirdTrace's FULL output (the top 64 alone look concentrated). The parent region
# (province -> country, country -> anywhere) must be spread too: a bird missing from a province list
# is spread over that list, not over the country's. Calibrated on 云南2609 (158 of 1,287 "birds" were
# not: 128 caught, 1 false alarm) and the Ningxia dataset (12,239 expert-labelled birds: 0.12% false
# alarms). Only shown on the review page for the user to confirm; never moves or re-decides anything.
NB_TOP = 5            # species summed
NB_SPREAD = 0.95      # local AND parent sum below this -> maybe not a bird
NB_RELAXED = 0.99     # ... in a group where >= NB_GROUP_SHARE of the photos are already flagged
NB_GROUP_SHARE = 0.3  # (云南: 141 caught, still 1 false alarm; Ningxia worst case 0.84%)
NB_ANY_TOP, NB_ANY_SPREAD = 10, 0.9  # no region chosen: top 10 over every species (云南 78 caught, 0 false)


def parent_region(code):
    """Province / state -> its country; country -> '' (anywhere)."""
    return next((parent or "" for c, parent, _, _ in regions() if c == code), "")


@lru_cache(maxsize=16)
def _species_index(region):
    """(outputs on the region's list, their species index 0..n-1, n): to merge outputs per species."""
    idx = np.flatnonzero(region_mask(region))
    _, inv = np.unique(class_map()[idx], return_inverse=True)
    return idx, inv, int(inv.max()) + 1 if len(inv) else 0


def top_share(logits, region, k):
    """Summed probability of the k likeliest species, softmax over the region's species only."""
    idx, inv, n = _species_index(region)
    if not n:
        return 1.0
    v = np.asarray(logits, np.float64)[idx]
    p = np.exp(v - v.max())
    p /= p.sum()
    agg = np.bincount(inv, weights=p, minlength=n)
    return float(np.sort(agg)[-k:].sum())


def spread(logits, region):
    """The numbers the check uses: [local top 5, parent region top 5], or [top 10 anywhere] with no region."""
    if region:
        return [top_share(logits, region, NB_TOP), top_share(logits, parent_region(region), NB_TOP)]
    return [top_share(logits, "", NB_ANY_TOP)]


def maybe_not_bird(nums, relaxed=False):
    """Is BirdTrace's answer spread out enough to ask the user whether this is a bird?"""
    if len(nums) == 1:
        return nums[0] < NB_ANY_SPREAD
    t = NB_RELAXED if relaxed else NB_SPREAD
    return nums[0] < t and nums[1] < t


# Not a bird, decided without asking (user, 2026-11-28: crabs and a dog ended up as birds). Only on the photo's
# own evidence, before grouping; the user's N mark either way wins (core._apply_nonbird_marks).
NB_AUTO = 0.90       # BirdTrace: local AND parent top 5 below this (云南: 87 of 158 non-birds, 0 of 1,129 birds)
NB_AUTO_ANY = 0.80   # ... no region chosen: top 10 anywhere below this
NB_AUTO_SIDE = 0.13   # the subject's box at least this share of the frame's long side: distant birds spread too
#                       (魔术林2610: specks out of huge flocks and egrets far out on the mud up to 11.3%, its 49 crab
#                       photos 15-37%); 云南2609 keeps 71 of its 87 catches, the other 16 stay "maybe not a bird"
NB_BEAST_CONF = 0.75  # YOLO sees a person / animal over the "bird" this surely, and more surely than the bird ...
NB_BEAST_IOU = 0.5    # ... covering it this much. 云南: squirrels read as "bear" at .81 / .87; a Red Junglefowl
#                       read as "cow" at .67 (bird .54) and owls read as cats stay below


def _side(rec):
    """The subject box's long side as a share of the frame's long side."""
    b = rec.get("bbox")
    if not b:
        return 0.0
    w, h = rec.get("w") or 1, rec.get("h") or 1
    return max((b[2] - b[0]) * w, (b[3] - b[1]) * h) / max(w, h)


def auto_not_bird(rec, nums):
    """Why this photo is not a bird, or None: rec a bird photo, nums its spread() numbers (or None)."""
    beast = rec.get("beast")
    if beast and beast[1] >= NB_BEAST_CONF and beast[2] >= NB_BEAST_IOU and beast[1] > rec.get("conf", 1.0):
        return "beast"
    from .grouping import crowded
    if not nums or _side(rec) < NB_AUTO_SIDE or crowded(rec):  # one bird picked out of a crowd spreads too
        return None
    if len(nums) == 1:
        return "spread" if nums[0] < NB_AUTO_ANY else None
    return "spread" if nums[0] < NB_AUTO and nums[1] < NB_AUTO else None


def auto_not_birds(records, full, region):
    """rec['nb_auto'] = 'spread' | 'beast' on bird photos that are not birds on their own evidence (see above)."""
    for r in records:
        r.pop("nb_auto", None)
        if r.get("status") != "bird":
            continue
        nums = spread(full[r["id"]], region) if r["id"] in full else None
        why = auto_not_bird(r, nums)
        if why:
            r["nb_auto"] = why


def flag_not_birds(records, groups, full, region):
    """Set rec['nb_spread'] (the numbers) and rec['maybe_nonbird'] on the bird photos.

    full: {id: BirdTrace's full output}. Birds without it (older analysis) get neither. In a group where
    at least NB_GROUP_SHARE of the photos are flagged, the others are flagged at the relaxed threshold.
    Photos the user confirmed as birds (rec['nb_mark'] == 'bird') keep the numbers but are not flagged.
    """
    for r in records:
        r.pop("nb_spread", None)
        r.pop("maybe_nonbird", None)
        if r.get("status") == "bird" and r["id"] in full:
            r["nb_spread"] = [round(x, 4) for x in spread(full[r["id"]], region)]
            r["maybe_nonbird"] = maybe_not_bird(r["nb_spread"])
    by_id = {r["id"]: r for r in records}
    for g in groups:
        if g.get("kind") != "bird":
            continue
        ms = [by_id[i] for i in g["members"] if "nb_spread" in by_id[i]]
        if ms and sum(m["maybe_nonbird"] for m in ms) >= NB_GROUP_SHARE * len(g["members"]) and len(ms[0]["nb_spread"]) == 2:
            for m in ms:
                m["maybe_nonbird"] = m["maybe_nonbird"] or maybe_not_bird(m["nb_spread"], relaxed=True)
    for r in records:
        if not r.get("maybe_nonbird") or r.get("nb_mark") == "bird":
            r.pop("maybe_nonbird", None)


# ---------- GPS -> region ----------
@lru_cache(maxsize=1)
def _rings():
    d = data_dir()
    if d is None or not (d / REGIONS_DB).exists():
        return []
    with _ro(d / REGIONS_DB) as c:
        return c.execute("select region, level, min_lat, max_lat, min_lon, max_lon, is_hole, coords "
                         "from boundaries").fetchall()


def _inside(lon, lat, pts):
    x, y = pts[:, 0], pts[:, 1]
    x2, y2 = np.roll(x, -1), np.roll(y, -1)
    cross = (y > lat) != (y2 > lat)
    with np.errstate(divide="ignore", invalid="ignore"):
        xi = x + (lat - y) * (x2 - x) / (y2 - y)
    return bool(np.count_nonzero(cross & (lon < xi)) % 2)


@lru_cache(maxsize=4096)
def region_at(lat, lon):
    """Province / state code for a GPS position (country code where provinces are not listed), or ''."""
    outer, holes = set(), set()
    for region, level, a, b, c, d, hole, blob in _rings():
        if not (a <= lat <= b and c <= lon <= d):
            continue
        pts = np.frombuffer(zlib.decompress(blob), "<i4").reshape(-1, 2) / 100.0
        if _inside(lon, lat, pts):
            (holes if hole else outer).add((region, level))
    found = [k for k in outer if k not in holes]
    if not found:
        return ""
    return max(found, key=lambda k: k[1])[0]


def auto_region(records):
    """Most common region of the photos' GPS positions ('' when none has GPS)."""
    count = {}
    for r in records:
        g = r.get("gps")
        if g:
            code = region_at(round(g[0], 2), round(g[1], 2))
            if code:
                count[code] = count.get(code, 0) + 1
    return max(count, key=count.get) if count else ""
