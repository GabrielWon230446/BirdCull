"""The XMP information for Lightroom and other catalogues, written by 应用更改 (params "ratings", on by default).

Per photo (the user's choices, 2026-11-24 and 2026-12-01):
- stars, three tiers: 精选 5, every other kept bird photo (次片) 3, everything else - photos to delete,
  people / animals / frames without a bird, photos the model is unsure about - none. Kept birds had 4 until
  2026-12-01; a file BirdCull wrote 4 into gets 3 now, unless its stars were changed since (in Lightroom);
- the reject flag (Lightroom's 排除) for photos to delete: XMP-xmpDM:Pick -1 with Good false, the fields
  Lightroom Classic reads and writes its flags in since 13.2 (February 2024). A flag set in Lightroom is
  never overwritten, and a reject BirdCull set is taken off again when the photo is kept after all;
- keywords (dc:subject, and lr:hierarchicalSubject for Lightroom's keyword tree), in the folder's naming
  language: the species of the photo's group under 鸟种 / Bird species, and BirdCull's conclusion under
  BirdCull: 精选 / 次片 / 废片 (to delete) / 非鸟 / 无法确定, plus 鸟群 for flock frames. Keywords BirdCull did
  not add are never removed; a keyword removed in Lightroom is not added back while it stays the same.
Where:
- RAW files (except DNG): in the sidecar <stem>.xmp next to them, created when missing (holding only these
  fields); an existing one (SuperPicky's, Lightroom's) is updated, darktable-style <name>.NEF.xmp ones too;
- JPG and DNG: inside the file (exiftool rewrites the metadata only, pixels untouched, file date kept).
  A JPG next to a RAW only gets its stars fixed when it already carries a different rating (SuperPicky
  writes its stars into JPGs); its flag and keywords are left to the RAW's sidecar, which Lightroom reads
  for the RAW+JPEG pair.
What BirdCull wrote last is kept in <cache>/ratings.json ({id: {"r": stars, "kw": [keywords], "f": -1 | None,
"fo": the reject is BirdCull's, "own": ["h:<path>" / "s:<leaf>" it added]}}; older folders: {id: stars}).
A photo is written again only when what it should carry changes (a decision changed by hand, a species
fixed), so stars, flags and keywords changed later in Lightroom and saved to the files survive the next
应用更改. Each write is logged in <cache>/ratings/<batch>.json, under the batch name of the moves of the
same 应用更改, and 撤销上次应用 undoes both together.
Lightroom reads all this when the photos are imported; for photos already in a catalogue, Metadata >
Read Metadata from Files (元数据 > 从文件读取元数据) brings it in.
"""
import json
import os
from pathlib import Path

from .core import NONBIRD_STATUSES, OLD_KEEP_STARS, _load_json, _save_json, is_pick, moved_dir, star_rating
from .files import JPG_EXT, RAW_EXT
from .i18n import tr

STATE = "ratings.json"
LOG_DIR = "ratings"
# keyword names by the folder's naming language; the conclusion ones sit under BirdCull in Lightroom's tree
KEYWORDS = {"zh": {"species": "鸟种", "pick": "精选", "keeper": "次片", "reject": "废片", "nonbird": "非鸟",
                   "unsure": "无法确定", "flock": "鸟群"},
            "en": {"species": "Bird species", "pick": "Pick", "keeper": "Keeper", "reject": "Reject",
                   "nonbird": "Non-bird", "unsure": "Unsure", "flock": "Flock"}}
ROOT_KEYWORD = "BirdCull"
# the only fields a sidecar BirdCull created may hold for 撤销 to remove it again
OWN_FIELDS = {"SourceFile", "XMPToolkit", "Rating", "Pick", "Good", "Subject", "HierarchicalSubject"}
READ_TAGS = ["-XMP-xmp:Rating", "-XMP-xmpDM:Pick", "-XMP-xmpDM:Good", "-XMP-dc:Subject", "-XMP-lr:HierarchicalSubject"]


def _tool():
    """The shared ExifTool process (raises FileNotFoundError when ExifTool is not installed)."""
    from . import exiftool
    return exiftool.shared()


def _key(p) -> str:
    return os.path.normcase(os.path.abspath(str(p)))


def _abs(p) -> str:
    """Paths go to ExifTool absolute: its process runs in its own folder, so a relative path would
    land there (a test with a relative folder once created sidecars inside ExifTool's folder)."""
    return os.path.abspath(str(p))


def _leaf(k: str) -> str:
    return k.rsplit("|", 1)[-1]


def _clean(name: str) -> str:
    """A keyword part: '|' separates the levels of Lightroom's keyword tree."""
    return str(name).replace("|", "/").strip()


def keywords(r, result):
    """The keywords a photo should carry ('鸟种|白鹭', 'BirdCull|精选' ...), sorted."""
    lang = r.get("dir_lang") or (result.get("params") or {}).get("folder_lang", "zh")
    kw = KEYWORDS.get(lang, KEYWORDS["zh"])
    d, st = r.get("decision"), r.get("status")
    if d == "delete":
        what = "reject"
    elif d == "keep" and st == "bird":
        what = "pick" if is_pick(r) else "keeper"
    elif st in ("subject",) + NONBIRD_STATUSES:
        what = "nonbird"
    else:  # kept frames the model was unsure about, frames not measured
        what = "unsure"
    out = [f"{ROOT_KEYWORD}|{kw[what]}"]
    if st == "bird":
        groups = result.get("groups") or []
        gi = r.get("group")
        g = groups[gi] if isinstance(gi, int) and 0 <= gi < len(groups) else {}
        if g.get("flock"):
            out.append(f"{ROOT_KEYWORD}|{kw['flock']}")
        sid = g.get("species")
        if sid is None and not g.get("flock") and r.get("sp_mark") is not None:
            sid = r["sp_mark"]
        if sid is not None:
            from .species import name
            out.append(f"{kw['species']}|{_clean(name(sid, lang))}")
    return sorted(out)


def wanted(r, result):
    """What a photo should carry: {"r": stars, "kw": keywords, "f": -1 (reject) or None}."""
    return {"r": star_rating(r), "kw": keywords(r, result), "f": -1 if r.get("decision") == "delete" else None}


def _norm(v):
    """A ratings.json entry in the current form (older folders stored the stars alone)."""
    if isinstance(v, dict):
        return {"r": v.get("r"), "kw": list(v.get("kw", [])), "f": v.get("f"), "fo": bool(v.get("fo")),
                "own": list(v.get("own", []))}
    return {"r": v, "kw": [], "f": None, "fo": False, "own": []}


def _same(last, want):
    return last["r"] == want["r"] and sorted(last["kw"]) == want["kw"] and last["f"] == want["f"]


def targets(root: Path, r):
    """[(file, how)] that carry a photo's XMP information. how: 'embed' (inside the JPG / DNG), 'sidecar'
    (an existing XMP), 'create' (a RAW's missing <stem>.xmp), 'jpg' (a JPG next to a RAW: only its stars,
    only fixed when it already carries a different rating)."""
    base = root / moved_dir(r)
    files = [f for f in (base / x for x in [r["path"], *r.get("companions", [])]) if f.exists()]
    has_raw = any(f.suffix.lower() in RAW_EXT for f in files)
    out, seen = [], set()

    def add(f, how):
        if _key(f) not in seen:
            seen.add(_key(f))
            out.append((f, how))
    for f in files:
        ext = f.suffix.lower()
        if ext == ".xmp":
            add(f, "sidecar")
        elif ext in JPG_EXT:
            add(f, "jpg" if has_raw else "embed")
        elif ext == ".dng":
            add(f, "embed")
        elif ext in RAW_EXT:
            side = f.with_suffix(".xmp")
            add(side, "sidecar" if side.exists() else "create")
    return out


def _as_list(v):
    if v is None:
        return []
    return [str(x) for x in v] if isinstance(v, list) else [str(v)]


def _int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def read_xmp(tool, paths):
    """{_key(path): {"Rating", "Pick", "Good", "Subject": [...], "HierarchicalSubject": [...]}} for existing files."""
    out = {}
    for i in range(0, len(paths), 200):
        chunk = [_abs(p) for p in paths[i:i + 200]]
        if not chunk:
            continue
        raw = tool.run(["-j", "-n", *READ_TAGS, *chunk])
        try:
            data = json.loads(raw.decode("utf-8", "replace") or "[]")
        except json.JSONDecodeError:
            data = []
        for d in data:
            v = d.get("Rating")
            out[_key(d.get("SourceFile", ""))] = {
                "Rating": int(v) if isinstance(v, (int, float)) else None, "Pick": _int(d.get("Pick")),
                "Good": d.get("Good"), "Subject": _as_list(d.get("Subject")),
                "HierarchicalSubject": _as_list(d.get("HierarchicalSubject"))}
    return out


def read_ratings(tool, paths):
    """{_key(path): rating or None} for existing files."""
    return {k: v["Rating"] for k, v in read_xmp(tool, paths).items()}


def _run(tool, path: Path, args, create=False) -> bool:
    """Apply tag assignments to a file; create=True makes a new XMP file holding only them."""
    if create:
        out = tool.run([*args, "-o", _abs(path)])
    else:
        out = tool.run(["-overwrite_original", "-P", *args, _abs(path)])
    return b"weren't" not in out and any(w in out for w in (b"1 image files updated", b"1 image files created",
                                                             b"1 image files unchanged"))


def _write(tool, path: Path, value, create=False) -> bool:
    """Set (None: remove) XMP-xmp:Rating."""
    return _run(tool, path, [f"-XMP-xmp:Rating={'' if value is None else value}"], create)


def _only_ours(tool, path: Path) -> bool:
    """An XMP file that still holds nothing but what BirdCull writes (nothing else wrote into it since)."""
    raw = tool.run(["-j", "-XMP:all", _abs(path)])
    try:
        d = json.loads(raw.decode("utf-8", "replace") or "[]")[0]
    except (json.JSONDecodeError, IndexError):
        return False
    return not set(d) - OWN_FIELDS


def _refresh_sig(rec, path: Path):
    """The analysed file itself got new metadata: keep its cached analysis (pixels are unchanged)."""
    sig = rec.get("sig")
    if sig:
        st = path.stat()
        rec["sig"] = [st.st_size, st.st_mtime_ns, *sig[2:]]


def pending(result, cache: Path):
    """{id: wanted()} of photos whose XMP information is not written yet (or should change since BirdCull
    wrote it). Photos in a folder of the user's own (core.mark_user_dirs) are left alone while they are there."""
    state = _load_json(cache / STATE, {})
    out = {}
    for r in result["records"]:
        if r.get("user_dir") and not r.get("moved"):
            continue
        want = wanted(r, result)
        if r["id"] not in state or not _same(_norm(state[r["id"]]), want):
            out[r["id"]] = want
    return out


def preview(result, cache: Path):
    """What the next 应用更改 writes, by kind: {"photos", "s5", "s3", "s0" (photos whose stars become 5 / 3 / none),
    "flag" (rejects to set), "kw" (photos whose keywords change)}."""
    state = _load_json(cache / STATE, {})
    todo = pending(result, cache)
    c = {"photos": len(todo), "s5": 0, "s3": 0, "s0": 0, "flag": 0, "kw": 0}
    for i, want in todo.items():
        last = _norm(state.get(i))
        if last["r"] != want["r"] or i not in state:
            c[{5: "s5", 0: "s0"}.get(want["r"], "s3")] += 1
        if want["f"] == -1 and last["f"] != -1:
            c["flag"] += 1
        if sorted(last["kw"]) != want["kw"]:
            c["kw"] += 1
    return c


def _plan_file(cur, how, want, last, own):
    """(exiftool assignments, what changed for the undo log, own entries added, own entries dropped, reject
    now BirdCull's: True / False / None unchanged) for one file."""
    args, log, add_own, drop_own, fo = [], {}, set(), set(), None
    old = cur.get("Rating")
    w = want["r"]
    skip = old == w or (old is None and w == 0) or (how == "jpg" and old is None)
    # kept birds had 4 stars until 2026-12-01: move BirdCull's 4 to 3, but not stars changed since in Lightroom
    if not skip and last["r"] == OLD_KEEP_STARS and w == 3 and old is not None and old != OLD_KEEP_STARS:
        skip = True
    if not skip:
        args.append(f"-XMP-xmp:Rating={w}")
        log["rating"] = old
    if how == "jpg":
        return args, log, add_own, drop_own, fo
    pick = cur.get("Pick")
    if want["f"] == -1 and pick in (None, 0):
        args += ["-XMP-xmpDM:Pick=-1", "-XMP-xmpDM:Good=False"]
        log["pick"] = [pick, cur.get("Good")]
        fo = True
    elif want["f"] is None and last["fo"] and pick == -1:  # BirdCull's reject, and the photo is kept now
        args += ["-XMP-xmpDM:Pick=", "-XMP-xmpDM:Good="]
        log["pick"] = [pick, cur.get("Good")]
        fo = False
    hier, subj = set(cur.get("HierarchicalSubject", [])), set(cur.get("Subject", []))
    wk, lk = set(want["kw"]), set(last["kw"])
    remove = sorted(k for k in lk - wk if f"h:{k}" in own and k in hier)
    add = sorted(k for k in wk - lk if k not in hier)
    keep_leaves = {_leaf(k) for k in (hier - set(remove)) | set(add)}
    h_del, s_del, h_add, s_add = [], [], [], []
    for k in remove:
        args.append(f"-XMP-lr:HierarchicalSubject-={k}")
        h_del.append(k)
        drop_own.add(f"h:{k}")
        leaf = _leaf(k)
        if f"s:{leaf}" in own and leaf in subj and leaf not in keep_leaves and leaf not in s_del:
            args.append(f"-XMP-dc:Subject-={leaf}")
            s_del.append(leaf)
            drop_own.add(f"s:{leaf}")
    for k in add:
        args += [f"-XMP-lr:HierarchicalSubject-={k}", f"-XMP-lr:HierarchicalSubject+={k}"]
        h_add.append(k)
        add_own.add(f"h:{k}")
        leaf = _leaf(k)
        if leaf not in subj and leaf not in s_add:
            args += [f"-XMP-dc:Subject-={leaf}", f"-XMP-dc:Subject+={leaf}"]
            s_add.append(leaf)
            add_own.add(f"s:{leaf}")
    if h_del or s_del or h_add or s_add:
        log["kw"] = {"h_add": h_add, "s_add": s_add, "h_del": h_del, "s_del": s_del}
    return args, log, add_own, drop_own, fo


def write_ratings(root: Path, cache: Path, result, batch: str):
    """Write the XMP information of every photo whose stars, flag or keywords should change since BirdCull last
    wrote them (one undo batch, named batch). result: a regroup result whose records' 'moved' match where the
    files are now. Returns (files written, errors)."""
    todo = pending(result, cache)
    recs = [r for r in result["records"] if r["id"] in todo and (root / moved_dir(r) / r["path"]).exists()]
    if not recs:
        return 0, []
    tool = _tool()
    plan = [(r, todo[r["id"]], targets(root, r)) for r in recs]
    cur = read_xmp(tool, [f for _, _, ts in plan for f, how in ts if how != "create"])
    state = _load_json(cache / STATE, {})
    analysis = _load_json(cache / "analysis.json", [])
    by_id = {x["id"]: x for x in analysis}
    log, prev, errs, changed = [], {}, [], False
    for r, want, ts in plan:
        base = root / moved_dir(r)
        photo, stem = base / r["path"], Path(r["path"]).stem
        last = _norm(state.get(r["id"]))
        own, fo = set(last["own"]), last["fo"]
        ok = True
        for f, how in ts:
            have = {} if how == "create" else cur.get(_key(f), {})
            args, what, add_own, drop_own, f_own = _plan_file(have, how, want, last, set(last["own"]))
            if not args:
                continue
            rel = f.relative_to(root).as_posix()
            if not _run(tool, f, args, create=how == "create"):
                errs.append(tr("{f}: XMP 信息没写进去", f=rel))
                ok = False
                continue
            own = (own | add_own) - drop_own
            if f_own is not None:
                fo = f_own
            log.append({"file": rel, "id": r["id"], "suffix": f.name[len(stem):], "created": how == "create",
                        "set": what})
            rec = by_id.get(r["id"])
            if rec is None:
                continue
            if how == "create":  # travels with the photo from now on (moves, 精选 renames)
                try:
                    comp = f.relative_to(base).as_posix()
                except ValueError:
                    comp = None
                if comp and comp not in rec.setdefault("companions", []):
                    rec["companions"].append(comp)
                    changed = True
            elif _key(f) == _key(photo):
                _refresh_sig(rec, f)
                changed = True
        if ok:  # a failed write is tried again by the next 应用更改
            prev[r["id"]] = state.get(r["id"])
            state[r["id"]] = {"r": want["r"], "kw": want["kw"], "f": want["f"], "fo": fo, "own": sorted(own)}
    if changed:
        _save_json(cache / "analysis.json", analysis)
    if prev:
        _save_json(cache / STATE, state)
        (cache / LOG_DIR).mkdir(exist_ok=True)
        _save_json(cache / LOG_DIR / f"{batch}.json", {"files": log, "state": prev})
    return len(log), errs


def _resolve(root: Path, by_id, e):
    """Where a logged file is now: where it was written, else next to its photo (moved or renamed since)."""
    p = root / e["file"]
    if p.exists():
        return p
    r = by_id.get(e["id"])
    if r is None:
        return None
    p = root / moved_dir(r) / Path(r["path"]).parent / (Path(r["path"]).stem + e["suffix"])
    return p if p.exists() else None


def _undo_args(e):
    """exiftool assignments putting back what one logged write changed (entries from before 2026-12-01 only
    hold the old stars, as e['old']; a sidecar BirdCull created had nothing before)."""
    s = e.get("set")
    if s is None:
        v = None if e.get("created") else e.get("old")
        return [f"-XMP-xmp:Rating={'' if v is None else v}"]
    args = []
    if "rating" in s:
        args.append(f"-XMP-xmp:Rating={'' if s['rating'] is None else s['rating']}")
    if "pick" in s:
        p, g = s["pick"]
        args += [f"-XMP-xmpDM:Pick={'' if p is None else p}", f"-XMP-xmpDM:Good={'' if g is None else g}"]
    k = s.get("kw") or {}
    args += [f"-XMP-lr:HierarchicalSubject-={x}" for x in k.get("h_add", [])]
    args += [f"-XMP-dc:Subject-={x}" for x in k.get("s_add", [])]
    for x in k.get("h_del", []):
        args += [f"-XMP-lr:HierarchicalSubject-={x}", f"-XMP-lr:HierarchicalSubject+={x}"]
    for x in k.get("s_del", []):
        args += [f"-XMP-dc:Subject-={x}", f"-XMP-dc:Subject+={x}"]
    return args


def undo_ratings(root: Path, cache: Path, batch: str):
    """Put back what a batch wrote (sidecars it created are removed while they hold nothing else).
    Returns (files restored, errors)."""
    f = cache / LOG_DIR / f"{batch}.json"
    data = _load_json(f, None)
    if data is None:
        return 0, []
    analysis = _load_json(cache / "analysis.json", [])
    by_id = {x["id"]: x for x in analysis}
    tool = _tool() if data.get("files") else None
    n, errs = 0, []
    for e in reversed(data.get("files", [])):
        p = _resolve(root, by_id, e)
        if p is None:
            errs.append(tr("{f}: 找不到，XMP 信息没有改回", f=e["file"]))
            continue
        r = by_id.get(e["id"])
        if e.get("created") and _only_ours(tool, p):
            os.remove(p)
            ok = True
            if r is not None:
                r["companions"] = [c for c in r.get("companions", [])
                                   if _key(root / moved_dir(r) / c) != _key(p)]
        else:
            ok = _run(tool, p, _undo_args(e))
            if ok and r is not None and _key(p) == _key(root / moved_dir(r) / r["path"]):
                _refresh_sig(r, p)
        if ok:
            n += 1
        else:
            errs.append(tr("{f}: XMP 信息没有改回", f=e["file"]))
    _save_json(cache / "analysis.json", analysis)
    state = _load_json(cache / STATE, {})
    for i, v in data.get("state", {}).items():
        if v is None:
            state.pop(i, None)
        else:
            state[i] = v
    _save_json(cache / STATE, state)
    f.rename(f.with_suffix(".undone"))
    return n, errs
