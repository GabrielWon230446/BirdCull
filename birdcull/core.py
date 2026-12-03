"""Scan a folder (incrementally), group, and persist results."""
import hashlib
import json
import sys
import time
from pathlib import Path

import numpy as np

from .i18n import tr

from .files import (CACHE_DIR, NONBIRD_NAMES, TRASH_NAMES, _unique, is_trash, move_pairs, rename_files, scan_jpgs,
                    special_dirs,
                    superpicky_plan, tagged_name, undo_last, undo_last_rename)
from .files import new_batch
from .files import restore_superpicky as restore_superpicky_files
from .grouping import DEFAULTS, build_groups

# grouping tolerance is fixed (grouping.DEFAULTS); region = "auto" / "" / eBird code; folders: how 应用更改
# sorts the files (FOLDER_MODES; older folders saved species_folders True / False instead); ratings: 应用更改
# also writes the XMP information for Lightroom: stars, the reject flag, species and conclusion keywords (ratings.py)
USER_PARAMS = ("cull_mode", "keep_ratio", "min_keep", "region", "species_folders", "folders", "folder_lang", "ratings")
NONBIRD_STATUSES = ("not_bird", "other_subject")
# How 应用更改 sorts the files (the user's choice, 2026-12-01; Lightroom users often keep every file in place):
#   none           nothing is moved, the XMP information is all there is (photos already in Lightroom stay found)
#   trash          only photos to delete go to _待删; everything kept stays where it is
#   species        _待删, _非鸟, and kept birds of a known species into a folder named after it (鸟群 for flocks)
#   stars          _待删, _非鸟, and kept birds into 5星_精选 / 3星_保留
#   species_stars  as species, with 5星_精选 / 3星_保留 inside each species folder (birds of unknown species stay)
FOLDER_MODES = ("none", "trash", "species", "stars", "species_stars")
STAR_FOLDERS = {"zh": {5: "5星_精选", 3: "3星_保留"}, "en": {5: "5-star picks", 3: "3-star keepers"}}


def folder_mode(p) -> str:
    """The folder mode of a folder's parameters; older folders only had species_folders (on: species, off: trash)."""
    m = (p or {}).get("folders")
    if m in FOLDER_MODES:
        return m
    return "species" if (p or {}).get("species_folders", True) else "trash"
PICK_TAG = "_精选"
PICK_TAGS = {"zh": "_精选", "en": "_pick"}  # by the folder's naming language (folder_lang)
# 精选 is decided within each group (grouping.mark_picks; until 2026-11-28 a fixed threshold). It also
# needs a decently exposed bird: backlit birds against the sky have crushed blacks (median 44% vs 1%)
# and score as sharp as anything because of their hard edges.


def cache_dir(root: Path, override=None) -> Path:
    if override:
        d = Path(override)
    else:
        d = root / CACHE_DIR
    (d / "thumbs").mkdir(parents=True, exist_ok=True)
    return d


def _pid(rel: str) -> str:
    return hashlib.sha1(rel.encode("utf-8")).hexdigest()[:12]


def _load_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def _save_json(path: Path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


FEATURE_KINDS = ("bt",)  # BirdTrace's full output per bird; older caches also held "emb" / "hist", now unused


def load_features(cache: Path):
    f = cache / "features.npz"
    if not f.exists():
        return {}
    z = np.load(f)
    out = {}
    for k in z.files:
        pid, kind = k.split("__")
        if kind in FEATURE_KINDS:
            out.setdefault(pid, {})[kind] = z[k]
    return out


def save_features(cache: Path, feats):
    flat = {f"{pid}__{kind}": v for pid, d in feats.items() for kind, v in d.items()}
    tmp = cache / "features.tmp.npz"
    np.savez(tmp, **flat)
    tmp.replace(cache / "features.npz")


def scan(root: Path, cache: Path, model_dir=None, recursive=True, log=print, source="jpg", progress=None,
         preview=None):
    """Analyse new/changed photos, reuse cached results for the rest.

    source "jpg" analyses the JPGs; "raw" the RAW files' embedded JPEG previews
    (their JPGs, if any, then just travel along as companions).
    progress(done, total), if given, is called as photos are analysed.
    preview(record, rgb), if given, gets each photo right after its analysis (with its camera focus
    point already read), for the live view while analysing.
    """
    from .analyze import ANALYSIS_VERSION, SUBJECT_VERSION
    from .focus import read_focus_points
    # photos the user moved since (a species folder renamed, e.g. 蓝孔雀 -> 狗) are found where they are
    # now first: they keep their record, id and manual decisions instead of turning up as new photos
    _relocate(root, cache)
    old = {r["path"]: r for r in _load_json(cache / "analysis.json", [])}
    # photos BirdCull itself moved (into _待删 / _非鸟, or kept ones into species folders)
    # are already in the analysis under their original path: not new photos
    moved_locs = {f"{moved_dir(r)}/{p}" for p, r in old.items() if r.get("moved")}
    items = [(j, c) for j, c in scan_jpgs(root, recursive, source)
             if j.relative_to(root).as_posix() not in moved_locs]
    log(tr("找到 {n} 张 {kind}", n=len(items), kind="RAW" if source == "raw" else "JPG"))
    feats = load_features(cache)

    def person_or_animal(prev):
        return (prev["status"] in ("subject", "other_subject")
                or (prev["status"] == "not_bird" and prev.get("subject") not in (None, "无鸟画面")))

    def reusable(prev, sig):
        # errors (e.g. out of memory) are retried on the next scan, never cached;
        # person/animal photos analysed before they were ranked (or by an older
        # subject analysis) are redone, bird records are not touched (a bird whose
        # BirdTrace output was not saved only gets that step again, below)
        return (prev and prev.get("sig") == sig and prev["status"] != "error"
                and (not person_or_animal(prev) or prev.get("subject_v") == SUBJECT_VERSION))

    # todo entries: (file to read, companions, sig, path to record, moved-to folder)
    records, todo = [], []
    for jpg, comps in items:
        rel = jpg.relative_to(root).as_posix()
        st = jpg.stat()
        sig = [st.st_size, st.st_mtime_ns, ANALYSIS_VERSION]
        prev = old.get(rel)
        if reusable(prev, sig):
            prev["companions"] = [c.relative_to(root).as_posix() for c in comps]
            records.append(prev)
        else:
            todo.append((jpg, comps, sig, rel, None))
    # Photos already moved to _待删/_非鸟 stay in the analysis, recorded under
    # their original path (undo puts them back there); otherwise a re-scan
    # would re-rank the survivors and cull a further 80% of them. When the
    # analysis version changed they are re-analysed where they now are.
    seen = {r["path"] for r in records} | {t[3] for t in todo}
    for rel, r in old.items():
        if not r.get("moved") or rel in seen:
            continue
        where = root / moved_dir(r) / rel
        if not where.exists():
            continue
        st = where.stat()
        sig = [st.st_size, st.st_mtime_ns, ANALYSIS_VERSION]
        if reusable(r, sig):
            records.append(r)
        else:
            todo.append((where, [], sig, rel, r))
    log(tr("需要分析 {n} 张，其余 {m} 张使用已有结果", n=len(todo), m=len(records)))

    if todo:
        from .analyze import analyze, iter_decoded
        from .models import Models
        models = Models(model_dir)
        backend = getattr(models, "backend", None)
        log(tr("模型目录: {d}  设备: {dev}", d=models.dir, dev=backend or models.device))
        for note in getattr(backend, "notes", []):
            log("  " + note)
        models.on_note = lambda note: log("  " + note)  # a model falling back to the CPU, as it happens
        info = {str(j): (s, rel, prev) for j, _, s, rel, prev in todo}
        t0, done = time.time(), 0
        for jpg, comps, t, rgb, err in iter_decoded([(j, c) for j, c, _, _, _ in todo]):
            sig, rel, moved_prev = info[str(jpg)]
            # a photo analysed before keeps its id: renamed ones (_精选) got theirs from the name they had
            # then, and manual decisions, marks and group edits are filed under it
            pid = (moved_prev or old.get(rel) or {}).get("id") or _pid(rel)
            if err:
                rec, f = {"id": pid, "path": rel, "status": "error", "error": err,
                          "companions": [c.relative_to(root).as_posix() for c in comps],
                          "time": jpg.stat().st_mtime}, None
            else:
                try:
                    rec, f = analyze(models, root, jpg, comps, t, rgb, cache / "thumbs", pid)
                except Exception as e:  # keep going; an unreadable photo is simply kept
                    rec, f = {"id": pid, "path": rel, "status": "error", "error": repr(e),
                              "companions": [c.relative_to(root).as_posix() for c in comps],
                              "time": t}, None
            rec["sig"] = sig
            if moved_prev is not None:  # analysed inside _待删/_非鸟: keep it filed under its original place
                rec["path"] = rel
                rec["moved"] = moved_prev["moved"]
                rec["companions"] = moved_prev.get("companions", [])
            records.append(rec)
            if preview and rgb is not None:
                read_focus_points(root, [rec], model_dir, log=None, close=False)
                preview(rec, rgb)
            feats.pop(pid, None)
            if f:
                feats[pid] = f
            done += 1
            if progress:
                progress(done, len(todo))
            if done % 25 == 0 or done == len(todo):
                rate = done / max(time.time() - t0, 1e-6)
                log(tr("  {done}/{total}  {rate} 张/秒", done=done, total=len(todo), rate=f"{rate:.1f}"))
                # resume point (features less often: with BirdTrace's full output they are ~25 KB a photo;
                # a bird whose features were not saved is simply analysed again)
                _save_json(cache / "analysis.json", records)
                if done % 100 == 0 or done == len(todo):
                    save_features(cache, feats)
    else:
        models = None

    # birds analysed before species identification (or before its full output was kept for the
    # "maybe not a bird" check, or before each of several birds got its own answer for the flock
    # check): only that step (and GPS) is done
    from .species import SPECIES_VERSION, available

    def no_species(r):
        return r.get("species_v") != SPECIES_VERSION or "bt" not in feats.get(r["id"], {})
    need = [r for r in records if r.get("status") == "bird"
            and (no_species(r) or needs_cand_species(r) or needs_crowd(r))
            and (root / moved_dir(r) / r["path"]).exists()]
    if need and available():
        from .analyze import add_cand_species, add_crowd, add_species, iter_decoded, read_gps
        from .models import Models
        models = models or Models(model_dir)
        log(tr("补充分析：{n} 张已分析过的照片，只处理缺少的项目", n=len(need)))
        by_file = {str(root / moved_dir(r) / r["path"]): r for r in need}
        t0 = time.time()
        for done, (jpg, _, _, rgb, err) in enumerate(iter_decoded([(Path(f), []) for f in by_file]), 1):
            r = by_file[str(jpg)]
            if not err:
                if needs_cand_species(r):
                    add_cand_species(models, r, rgb)
                if needs_crowd(r):
                    add_crowd(models, r, rgb)
                if no_species(r):
                    full = add_species(models, r, rgb)
                    if full is not None:
                        feats.setdefault(r["id"], {})["bt"] = full
                if preview:  # camera and exposure for the live view, as for a fresh analysis
                    read_focus_points(root, [r], model_dir, log=None, close=False)
                    preview(r, rgb)
                gps = read_gps(jpg)
                if gps:
                    r["gps"] = gps
            if progress:
                progress(done, len(need))
            if done % 50 == 0 or done == len(need):
                log(tr("  鸟种 {done}/{total}  {rate} 张/秒", done=done, total=len(need),
                       rate=f"{done / max(time.time() - t0, 1e-6):.1f}"))
                _save_json(cache / "analysis.json", records)
                if done % 200 == 0 or done == len(need):
                    save_features(cache, feats)

    # frames without a subject analysed before they were measured (analyze.measure_frame): only that
    from .analyze import needs_frame
    frames = [r for r in records if needs_frame(r) and (root / moved_dir(r) / r["path"]).exists()]
    if frames:
        from .analyze import iter_decoded, measure_frame
        log(tr("补充分析：{n} 张无主体或无法确定的照片，测量画面清晰度", n=len(frames)))
        by_file = {str(root / moved_dir(r) / r["path"]): r for r in frames}
        t0 = time.time()
        for done, (jpg, _, _, rgb, err) in enumerate(iter_decoded([(Path(f), []) for f in by_file]), 1):
            if not err:
                measure_frame(by_file[str(jpg)], rgb)
            if progress:
                progress(done, len(frames))
            if done % 50 == 0 or done == len(frames):
                log(tr("  画面清晰度 {done}/{total}  {rate} 张/秒", done=done, total=len(frames),
                       rate=f"{done / max(time.time() - t0, 1e-6):.1f}"))
                _save_json(cache / "analysis.json", records)

    from .focus import read_focus_points
    read_focus_points(root, records, model_dir, log)

    live = {r["id"] for r in records}
    feats = {k: v for k, v in feats.items() if k in live}
    _save_json(cache / "analysis.json", records)
    save_features(cache, feats)
    return records, feats


def needs_crowd(r):
    """A bird photo analysed before the 2048 px count of birds / animals (analyze.crowd) was kept."""
    from .analyze import CROWD_VERSION
    return r.get("status") == "bird" and r.get("crowd_v") != CROWD_VERSION and bool(r.get("bbox"))


def needs_cand_species(r):
    """A photo of several birds analysed before each of them got its own species answer (rec['cand_bt'])."""
    return r.get("status") == "bird" and bool(r.get("cands")) and "cand_bt" not in r


def regroup(root: Path, cache: Path, params=None):
    """Group + decide from cached analysis; applies saved manual overrides."""
    records = _load_json(cache / "analysis.json", [])
    feats = load_features(cache)
    user = {k: v for k, v in _load_json(cache / "params.json", {}).items() if k in USER_PARAMS}
    user.update({k: v for k, v in (params or {}).items() if v is not None and k in USER_PARAMS})
    _save_json(cache / "params.json", user)
    p = dict(DEFAULTS, **user)
    p["folders"] = folder_mode(user)
    p["folder_lang"] = folder_lang(root, user, records)
    # species within the chosen region (from BirdTrace's stored outputs: no re-analysis)
    from . import species
    region = species.auto_region(records) if p.get("region") == "auto" else (p.get("region") or "")
    p["region_used"] = region
    species.auto_not_birds(records, {i: f["bt"] for i, f in feats.items() if "bt" in f}, region)
    _apply_nonbird_marks(records, _load_json(cache / NONBIRD_MARKS, {}))
    _apply_flock_marks(records, _load_json(cache / FLOCK_MARKS, {}))
    mark_user_dirs(records)
    for r in records:
        sp = species.probs(r.get("bt"), region) if r.get("status") == "bird" else []
        if sp:
            r["sp"] = [[sid, round(pr, 3)] for sid, pr in sp]
        else:
            r.pop("sp", None)
        # each measured bird's own best species (several birds: tells a mixed flock from one species)
        if r.get("status") == "bird" and r.get("cand_bt"):
            r["cand_sp"] = [[s[0][0], round(s[0][1], 3)] if s else None
                            for s in (species.probs(bt, region)[:1] if bt else [] for bt in r["cand_bt"])]
        else:
            r.pop("cand_sp", None)
    species.set_custom_names(apply_species_edits(records, _load_json(cache / SPECIES_EDITS, {})))
    _apply_species_marks(records, _load_json(cache / SPECIES_MARKS, {}))
    groups = build_groups(records, p, cache_dir=cache, edits=_load_json(cache / "group_edits.json", []))
    # "maybe not a bird" (BirdTrace's answer spread over many unrelated species): only shown, the user decides
    species.flag_not_birds(records, groups, {i: f["bt"] for i, f in feats.items() if "bt" in f}, region)
    by_id = {r["id"]: r for r in records}
    assign_keep_dirs(records, groups, p["folders"], p["folder_lang"])
    overrides = _load_json(cache / "overrides.json", {})
    settled = _settled(cache, records)
    picks = _load_json(cache / PICK_MARKS, {})
    for r in records:
        r["dir_lang"] = p["folder_lang"]
        r["fmode"] = p["folders"]  # rec['fmode']: how 应用更改 sorts the files (desired_dir)
        settle(r, settled, overrides)
        r.pop("pick_mark", None)
        if picks.get(r["id"]) in ("pick", "no"):
            r["pick_mark"] = picks[r["id"]]
    from .grouping import mark_picks, mark_sharpness
    for g in groups:  # 精选 compares the kept frames of a group, so after the final decisions
        ms = [by_id[i] for i in g["members"]]
        mark_sharpness(ms)
        if g["kind"] == "bird":
            mark_picks(ms)
    # an applied 精选 stays one (and an applied 次片 stays one) unless changed by hand: its stars, keywords and
    # star folder were written, and a later regroup (another region, a fixed species) must not quietly turn
    # a 5-star photo into a 3-star one
    for i, v in _settled_picks(cache).items():
        r = by_id.get(i)
        if r is not None and r.get("status") == "bird" and r.get("decision") == "keep":
            r["pick"] = bool(v)
    result = {"root": str(root), "params": p, "groups": groups, "records": records}
    _save_json(cache / "results.json", result)
    return result


def assign_keep_dirs(records, groups, mode, lang):
    """rec['keep_dir'] = the species folder of a group with a known species (鸟群 for flocks) when the folder
    mode sorts by species; desired_dir puts 5星_精选 / 3星_保留 below it (species_stars) or uses those alone (stars)."""
    from . import species
    by_id = {r["id"]: r for r in records}
    for g in groups:
        if mode not in ("species", "species_stars"):
            folder = ""
        elif g.get("flock"):
            folder = FLOCK_FOLDER.get(lang, FLOCK_FOLDER["zh"])
        else:
            folder = species.folder_name(g["species"], lang) if g.get("species") is not None else ""
        for i in g["members"]:
            r = by_id.get(i)
            if r is None:
                continue
            if folder and not r.get("user_dir"):
                r["keep_dir"] = folder
            else:
                r.pop("keep_dir", None)


def apply_preview(result, cache: Path, folders=None, ratings=None):
    """What 应用更改 would do with this folder mode and XMP setting (default: the result's own), without
    deciding again: {"photos": photos touched, "files": files moved, "trash" / "nonbird" / "back" / "sorted":
    photos moved into _待删 / into _非鸟 / back to where they were shot / into species or star folders,
    "folders": how many of those, "stay": photos sorted by an earlier 应用更改 that stay where they are although
    this mode would put them elsewhere, "xmp": ratings.preview() (zeros with the XMP information off)}."""
    from .files import is_nonbird
    p = result.get("params", {})
    mode = folders or p.get("folders") or folder_mode(p)
    on = p.get("ratings", True) if ratings is None else ratings
    recs = [dict(r) for r in result["records"]]
    if mode != p.get("folders"):
        assign_keep_dirs(recs, result.get("groups", []), mode, p.get("folder_lang", "zh"))
    for r in recs:
        r["fmode"] = mode
    res = dict(result, records=recs, params=dict(p, folders=mode))
    plan = sync_plan(res, _load_json(cache / "overrides.json", {}))
    c = {"trash": 0, "nonbird": 0, "back": 0, "sorted": 0}
    dirs = set()
    for _, _, want in plan:
        if is_trash(want):
            c["trash"] += 1
        elif is_nonbird(want):
            c["nonbird"] += 1
        elif not want:
            c["back"] += 1
        else:
            c["sorted"] += 1
            dirs.add(want)
    planned = {r["id"] for r, _, _ in plan}
    stay = sum(1 for r in recs if r["id"] not in planned and moved_dir(r)
               and not same_place(moved_dir(r), desired_dir(r)))
    from .ratings import pending, preview
    xmp = preview(res, cache) if on else {"photos": 0, "s5": 0, "s3": 0, "s0": 0, "flag": 0, "kw": 0}
    todo = set(pending(res, cache)) if on else set()
    return dict(c, photos=len(planned | todo), files=sum(1 + len(r.get("companions", [])) for r, _, _ in plan),
                folders=len(dirs), bases=len({d.split("/")[0] for d in dirs}), stay=stay, xmp=xmp, mode=mode,
                ratings=on)


def mark_user_dirs(records):
    """rec['user_dir'] = the sub-folder of the shoot folder a photo was found in, when that is a folder
    the user sorted it into (狗, 精选 ...), not one 应用更改 moved it to (those are rec['moved']).

    Only when the shoot folder itself holds photos too: when every photo is in sub-folders
    (DCIM\\100MSDCF, one folder per day) those sub-folders are the shoot, sorted as usual.
    """
    flat = any(len(Path(r["path"]).parts) == 1 for r in records)
    for r in records:
        parts = Path(r["path"]).parts
        if flat and len(parts) > 1:
            r["user_dir"] = parts[0]
        else:
            r.pop("user_dir", None)


def settle(r, settled, overrides):
    """A record's decision once what was already sorted out is taken into account; rec['auto'] is the
    decision before the user's own changes (overrides).

    What was already sorted out stays so unless changed by hand: decisions applied with 应用更改 are
    settled (a later grouping or setting never re-culls the survivors), a photo in _待删 stays
    "delete", a kept photo in _非鸟 or a species folder stays "keep", and so does a photo in a folder
    of the user's own (mark_user_dirs).
    """
    if r["decision"] != "skip" and r["id"] in settled:
        r["decision"] = settled[r["id"]]
    if r["decision"] != "skip" and is_trash(moved_dir(r)):
        r["decision"] = "delete"
    elif r["decision"] == "delete" and (moved_dir(r) or r.get("user_dir")):
        r["decision"] = "keep"
    r["auto"] = r["decision"]
    r.pop("manual", None)
    if r["id"] in overrides and r["decision"] != "skip":
        r["decision"] = overrides[r["id"]]
        r["manual"] = True  # shown as ·手动, also after 应用更改 moved the photo


# The user's species fixes for this folder, by eBird species code (species ids change when the species
# data is rebuilt; codes do not): {code: {"to": code} | {"name": text}}
SPECIES_EDITS = "species_edits.json"


def apply_species_edits(records, edits):
    """{"to": Y} under X: every photo the model took for X counts as Y (X's share of each photo's species
    probabilities goes to Y; rec['sp_from'] = X when X was its first answer). Returns {id: name} for the
    {"name": ...} ones: the species stays, only its shown and folder name changes. Fixes naming a
    species the data no longer has are skipped."""
    from .species import id_of
    to, names = {}, {}
    for k, v in edits.items():
        a = id_of(k)
        if a is None or not isinstance(v, dict):
            continue
        if "to" in v and id_of(v["to"]) is not None:
            to[a] = id_of(v["to"])
        elif v.get("name"):
            names[a] = v["name"]
    for r in records:
        if r.get("cand_sp"):  # the flock check compares the measured birds' species: they follow the fix too
            r["cand_sp"] = [[to.get(c[0], c[0]), c[1]] if c else None for c in r["cand_sp"]]
        sp = r.get("sp")
        if not sp or not any(s in to for s, _ in sp):
            continue
        merged = {}
        for s, pr in sp:
            merged[to.get(s, s)] = round(merged.get(to.get(s, s), 0) + pr, 3)
        if sp[0][0] in to:
            r["sp_from"] = sp[0][0]
        r["sp"] = sorted(([s, pr] for s, pr in merged.items()), key=lambda x: -x[1])
    return names


def edit_species(cache: Path, sid: int, new):
    """Save a species fix for this folder. `new`: another species id (the model took `sid` for the wrong
    species), a name (same species, the folder's own name for it), or None (back to the model's answer:
    drops the fixes that turned photos into `sid` or renamed it). Returns the saved edits."""
    from .species import code_of
    edits = _load_json(cache / SPECIES_EDITS, {})
    x = code_of(sid)
    if new is None:
        edits = {k: v for k, v in edits.items() if k != x and v.get("to") != x}
    elif isinstance(new, int):
        y = code_of(new)
        for _ in range(len(edits)):  # Y itself was moved on: follow it
            if y not in edits or "to" not in edits[y] or edits[y]["to"] == x:
                break
            y = edits[y]["to"]
        for v in edits.values():  # photos earlier moved onto X follow it
            if v.get("to") == x:
                v["to"] = y
        edits[x] = {"to": y}
        edits = {k: v for k, v in edits.items() if v.get("to") != k}  # X -> X is no fix
    else:
        new = " ".join(str(new).split())
        if new:
            edits[x] = {"name": new}
        else:
            edits.pop(x, None)
    _save_json(cache / SPECIES_EDITS, edits)
    return edits


# {photo id: eBird species code}: the species of single photos set by hand (改鸟种 on the review page: one
# photo, the selected ones or a whole group). Wins over the model and over the folder's species fixes.
SPECIES_MARKS = "species_marks.json"


def _apply_species_marks(records, marks):
    """Photos whose species the user set: rec['sp'] = [[that species, 1.0]] (rec['sp_auto'] keeps the model's
    answer for the review page's suggestions), rec['sp_mark'] = it, rec['sp_from'] = what the model said
    when it differs. The grouping keeps them apart from photos of another species (grouping.scene_clusters),
    so they leave a wrong group, and a hand-set species also takes the photo out of the flock groups (which
    have no species) unless the user put it there (rec['flock_mark'])."""
    from .species import id_of
    ids = {}
    for r in records:
        for k in ("sp_mark", "sp_auto"):
            r.pop(k, None)
        code = marks.get(r["id"])
        if not code or r.get("status") != "bird":
            continue
        if code not in ids:
            ids[code] = id_of(code)
        sid = ids[code]
        if sid is None:  # a species the data no longer has
            continue
        first = r.get("sp_from", r["sp"][0][0] if r.get("sp") else None)
        if r.get("sp"):
            r["sp_auto"] = r["sp"]
        r["sp"] = [[sid, 1.0]]
        r["sp_mark"] = sid
        if first is not None and first != sid:
            r["sp_from"] = first
        else:
            r.pop("sp_from", None)
        if not r.get("flock_mark"):
            r["flock_mark"] = "single"


def mark_species(cache: Path, ids, sid):
    """Set the species of these photos by hand (a species id), or None: back to the model's answer."""
    from .species import code_of
    _mark(cache / SPECIES_MARKS, ids, code_of(sid) if sid is not None else None)


NONBIRD_MARKS = "nonbird_marks.json"  # {id: "nonbird" | "bird"}: the user's answer to "maybe not a bird"
BIRD_ONLY = ("eye_vis", "eye_sharp", "eye_ok", "eye_src", "eye_min", "beak_vis", "head", "sp")


def _apply_nonbird_marks(records, marks):
    """Photos the user said are not birds (a squirrel YOLO took for a bird...) become animal photos:
    grouped and ranked with the other animals on the subject's sharpness (bird_sharp is the same
    measurement), kept ones go to _非鸟. Done on the loaded copy only: analysis.json keeps the bird
    analysis, so "it is a bird after all" undoes it. rec['nb_mark'] tells the review page."""
    for r in records:
        m = marks.get(r["id"])
        if r.get("status") != "bird" or not (m or r.get("nb_auto")):
            continue
        if m:
            r["nb_mark"] = m
        # decided automatically (species.auto_not_birds): like the user's mark, but not "by hand", so photos
        # already sorted stay where they are; the user's "it is a bird" wins
        if m == "nonbird" or (m is None and r.get("nb_auto")):
            r["status"], r["subject"] = "subject", "动物"
            for k in BIRD_ONLY:
                r.pop(k, None)


def mark_nonbird(cache: Path, ids, value):
    """Record the user's answer for photos: 'nonbird', 'bird' (also silences the warning) or None (forget)."""
    _mark(cache / NONBIRD_MARKS, ids, value)


def _mark(path: Path, ids, value):
    marks = _load_json(path, {})
    for i in ids:
        if value:
            marks[i] = value
        else:
            marks.pop(i, None)
    _save_json(path, marks)


# {id: "flock" | "single"}: the user's answer to "is this a flock frame" (grouping.settle_flocks)
FLOCK_MARKS = "flock_marks.json"
FLOCK_FOLDER = {"zh": "鸟群", "en": "Flocks"}  # kept flock frames, when species folders are on


def _apply_flock_marks(records, marks):
    for r in records:
        r.pop("flock_mark", None)
        if r.get("status") == "bird" and marks.get(r["id"]) in ("flock", "single"):
            r["flock_mark"] = marks[r["id"]]


def mark_flock(cache: Path, ids, value):
    """Record the user's answer: 'flock' (group with the flocks), 'single' (group by species) or None (automatic)."""
    _mark(cache / FLOCK_MARKS, ids, value)


# {id: "pick" | "no"}: 精选 set or taken away by hand (F on the review page); wins over grouping.mark_picks
PICK_MARKS = "pick_marks.json"


def mark_pick(cache: Path, ids, value):
    """Record the user's 精选: 'pick', 'no' or None (automatic)."""
    _mark(cache / PICK_MARKS, ids, value)


def folder_lang(root: Path, saved, records=()):
    """Language the folder's _待删 / _非鸟 / species folders are named in.

    Fixed at the first 应用更改 (params.json "folder_lang"); before that, where the analysis says
    photos were moved and the folders that exist decide, else the interface language. So switching
    the interface language never splits a shoot between _待删 and _ToDelete.
    """
    from . import i18n
    from .files import NONBIRD_DIR, NONBIRD_EN, TRASH_DIR, TRASH_EN
    if saved.get("folder_lang") in ("zh", "en"):
        return saved["folder_lang"]
    moved = {moved_dir(r) for r in records if r.get("moved")}
    if moved & {TRASH_DIR, NONBIRD_DIR} or (root / TRASH_DIR).exists() or (root / NONBIRD_DIR).exists():
        return "zh"
    if moved & {TRASH_EN, NONBIRD_EN} or (root / TRASH_EN).exists() or (root / NONBIRD_EN).exists():
        return "en"
    return i18n.LANG


def same_place(a, b):
    """Two folder names for the same place: equal, or both the trash / both the non-bird folder
    (_待删 and _ToDelete are the same thing in folders sorted before a language switch)."""
    from .files import is_nonbird
    return a == b or (is_trash(a) and is_trash(b)) or (bool(a) and bool(b) and is_nonbird(a) and is_nonbird(b))


def _settled(cache: Path, records):
    """{id: keep/delete} applied by 应用更改 batches that were not undone (later batches win).

    Folders sorted before this existed (an applied batch but no record of its decisions) get one
    from the files: photos in _待删 were deleted, every other ranked photo was kept.
    """
    cdir, mdir = cache / "confirmed", cache / "moves"
    moves = sorted(mdir.glob("*.json")) if mdir.exists() else []
    live = _live_batches(cache)
    if not live:
        return {}
    if not cdir.exists() and moves:
        cdir.mkdir()
        _save_json(cdir / f"{moves[-1].stem}.json",
                   {r["id"]: "delete" if is_trash(moved_dir(r)) else "keep" for r in records
                    if r.get("status") in ("bird", "subject")})  # (as it was then: frames were not ranked yet)
    out = {}
    for f in sorted(cdir.glob("*.json")) if cdir.exists() else []:
        if f.stem in live:
            out.update(_load_json(f, {}))
    return out


def _live_batches(cache: Path):
    """Names of the 应用更改 batches not undone: the ones that moved files, and the ones that only wrote the
    XMP information (folder mode "none", or nothing left to move)."""
    from .ratings import LOG_DIR
    out = set()
    for d in ("moves", LOG_DIR):
        if (cache / d).exists():
            out |= {f.stem for f in (cache / d).glob("*.json")}
    return out


PICKS_DIR = "confirmed_picks"  # {id: 精选 or not} of the kept bird photos of each applied batch


def _settled_picks(cache: Path):
    """{id: True / False}: 精选 as applied by the batches not undone (later batches win)."""
    d = cache / PICKS_DIR
    if not d.exists():
        return {}
    live = _live_batches(cache)
    out = {}
    for f in sorted(d.glob("*.json")):
        if f.stem in live:
            out.update(_load_json(f, {}))
    return out


def moved_dir(r):
    """Folder a record was moved to ('' if not moved). Old caches stored True."""
    m = r.get("moved")
    return TRASH_NAMES[0] if m is True else (m or "")


def counts(result):
    """keep/delete: bird photos; subj_keep/subj_delete: people and animals; frame_keep/frame_delete: frames
    without a subject (ranked on the picture's sharpness); nonbird / unsure: frames not ranked (not measured)."""
    from .grouping import FRAME_KINDS
    c = {"keep": 0, "delete": 0, "subj_keep": 0, "subj_delete": 0, "frame_keep": 0, "frame_delete": 0,
         "nonbird": 0, "unsure": 0}
    for r in result["records"]:
        if r["decision"] == "skip":
            c["nonbird" if r.get("status") in NONBIRD_STATUSES else "unsure"] += 1
        elif r.get("status") == "subject":
            c["subj_" + r["decision"]] += 1
        elif r.get("status") in FRAME_KINDS:
            c["frame_" + r["decision"]] += 1
        else:
            c[r["decision"]] += 1
    return c


def overview(result):
    """What the folder holds by its decisions, for the summary shown once 应用更改 is done: kept / to delete /
    精选 / non-bird counts and, per species of the bird groups, how many are kept and to delete
    ([(name, kept, deleted)], most photos first), plus the flock frames and the birds of unknown species."""
    from .species import name
    c = counts(result)
    groups = result["groups"]
    rows = {}
    for r in result["records"]:
        if r.get("status") != "bird" or r["decision"] not in ("keep", "delete"):
            continue
        g = groups[r["group"]] if r.get("group") is not None and r["group"] < len(groups) else {}
        key = "flock" if g.get("flock") else g.get("species")
        k, d = rows.get(key, (0, 0))
        rows[key] = (k + (r["decision"] == "keep"), d + (r["decision"] == "delete"))
    species = sorted(((name(s), k, d) for s, (k, d) in rows.items() if s not in (None, "flock")),
                     key=lambda x: (-(x[1] + x[2]), x[0]))
    # kept people / animals / frames without a bird (whether or not this folder mode moves them to _非鸟)
    nonbird = sum(1 for r in result["records"] if r.get("decision") in ("keep", "skip")
                  and (r.get("status") in NONBIRD_STATUSES or (r.get("status") == "subject" and r["decision"] == "keep")))
    return {"keep": c["keep"] + c["subj_keep"] + c["frame_keep"],
            "delete": c["delete"] + c["subj_delete"] + c["frame_delete"],
            "pick": sum(1 for r in result["records"] if is_pick(r)), "nonbird": nonbird,
            "species": species, "flock": rows.get("flock", (0, 0)), "unknown": rows.get(None, (0, 0))}


def summary(result):
    c = counts(result)
    g = result["groups"]
    nb = sum(1 for x in g if x.get("kind", "bird") == "bird")
    nonbird = special_dirs(result.get("params", {}).get("folder_lang", "zh"))[1]
    s = tr("共 {n} 张：鸟类照片分为 {g} 组，保留 {keep} 张，待删 {delete} 张；",
           n=len(result["records"]), g=nb, keep=c["keep"], delete=c["delete"])
    fg = [x for x in g if x.get("flock")]
    if fg:
        s += tr("其中鸟群画面 {f} 组 {n} 张，按画面与拍摄时间分组，不区分鸟种；",
                f=len(fg), n=sum(len(x["members"]) for x in fg))
    if c["subj_keep"] + c["subj_delete"]:
        s += tr("人物与动物分为 {g} 组，保留 {keep} 张并移入 {nonbird}，待删 {delete} 张；",
                g=sum(1 for x in g if x.get("kind") in ("人", "动物")), keep=c["subj_keep"], nonbird=nonbird,
                delete=c["subj_delete"])
    if c["frame_keep"] + c["frame_delete"]:
        s += tr("无主体与无法确定的画面分为 {g} 组，保留 {keep} 张，待删 {delete} 张；",
                g=sum(1 for x in g if x.get("kind") in ("无主体", "无法确定")), keep=c["frame_keep"],
                delete=c["frame_delete"])
    if c["nonbird"] or c["unsure"]:  # frames not ranked (analysed before they were measured, or unreadable)
        return s + tr("无主体画面 {n} 张，移入 {nonbird}；无法确定 {u} 张，保留在原位置",
                      n=c["nonbird"], nonbird=nonbird, u=c["unsure"])
    return s.rstrip("；; ")


def _move_dest(r):
    """Folder a not-yet-moved photo goes to: 'delete' -> _待删; kept people/animal photos and
    frames without a subject -> _非鸟; else None (stays)."""
    if r.get("moved"):
        return None
    return desired_dir(r) or None


def move_plan(result):
    """[(relative file, destination folder)] for everything not moved yet, each photo with its RAW/XMP."""
    out = []
    for r in result["records"]:
        dest = _move_dest(r)
        if dest:
            out += [(f, dest) for f in [r["path"], *r.get("companions", [])]]
    return out


def refresh_focus(root: Path, cache: Path):
    """Re-read camera AF points read by an older reader (focus_v < FOCUS_VERSION), and read the shooting
    information (camera, lens, exposure) of photos analysed before it was kept, without a full scan
    (about 20 ms a photo, once). Returns how many photos were read."""
    from .focus import FOCUS_VERSION, read_focus_points
    records = _load_json(cache / "analysis.json", [])
    if not any((r.get("status") == "bird" and r.get("focus_v") not in (None, FOCUS_VERSION)) or "info" not in r
               for r in records):
        return 0
    n = read_focus_points(root, records, log=None)
    _save_json(cache / "analysis.json", records)
    return n


def reopen(root: Path, cache: Path, params=None):
    """Open an analysed folder from "recent" without a scan: fix outdated AF points, then regroup
    (with `params`, e.g. the region chosen on the start page)."""
    refresh_focus(root, cache)
    return regroup(root, cache, params)


def has_gps(root: Path, source="jpg", sample=12):
    """Do the folder's photos carry a GPS position? (For 自动 on the start page: without one it means any
    region.) Yes when the analysis found one; otherwise up to `sample` photos spread over the folder are read."""
    from .analyze import read_gps
    if any(r.get("gps") for r in _load_json(root / CACHE_DIR / "analysis.json", [])):
        return True
    files = [p for p, _ in scan_jpgs(root, True, source)]
    step = max(1.0, len(files) / sample)
    return any(read_gps(files[int(k * step)]) for k in range(min(sample, len(files))))


def folder_status(root: Path):
    """Reopening an analysed folder without a scan: {n, source, new, moved}, or None if never analysed.

    new = photos of the analysed kind (JPG or RAW, whichever most records are) not in the analysis yet.
    """
    from .files import RAW_EXT
    recs = _load_json(root / CACHE_DIR / "analysis.json", None)
    if not recs:
        return None
    from .species import SPECIES_VERSION, available
    raw = sum(Path(r["path"]).suffix.lower() in RAW_EXT for r in recs)
    source = "raw" if raw * 2 > len(recs) else "jpg"
    known = {r["path"] for r in recs} | {f"{moved_dir(r)}/{r['path']}" for r in recs if r.get("moved")}
    # photos the user moved into another folder since: scan finds them again (_relocate), not new
    lost = {r["path"] for r in recs if not (root / moved_dir(r) / r["path"]).exists()}

    def is_new(p):
        rel = p.relative_to(root).as_posix()
        return rel not in known and rel.partition("/")[2] not in lost
    new = sum(1 for p, _ in scan_jpgs(root, True, source) if is_new(p))
    birds = [r for r in recs if r.get("status") == "bird"]
    no_species = sum(1 for r in birds if r.get("species_v") is None)
    # identified before BirdTrace's full output was kept: only the "maybe not a bird" check is missing
    no_check = sum(1 for r in birds if r.get("species_v") not in (None, SPECIES_VERSION))
    # several birds, analysed before each got its own species answer: mixed flocks are not recognised
    no_flock = sum(1 for r in birds if needs_cand_species(r) and r.get("species_v") == SPECIES_VERSION)
    # analysed before the 2048 px count of birds / people / animals: big flocks and dogs taken for birds are missed
    no_crowd = sum(1 for r in birds if needs_crowd(r))
    # frames without a subject analysed before they were measured: not grouped or culled
    from .analyze import needs_frame
    no_frame = sum(1 for r in recs if needs_frame(r))
    ok = available()
    return {"n": len(recs), "source": source, "new": new, "moved": sum(bool(r.get("moved")) for r in recs),
            "no_species": no_species if ok else 0, "no_check": no_check if ok else 0, "no_flock": no_flock if ok else 0,
            "no_crowd": no_crowd, "no_frame": no_frame}


def star_folder(r):
    """5星_精选 / 3星_保留 (in the folder's naming language) for a kept bird photo."""
    names = STAR_FOLDERS.get(r.get("dir_lang", "zh"), STAR_FOLDERS["zh"])
    return names[5 if is_pick(r) else 3]


def desired_dir(r):
    """Folder a photo belongs in by its decision and the folder mode (rec['fmode'], FOLDER_MODES; records
    without one: species): _待删, _非鸟, its species folder (kept birds of a group whose species is known:
    rec['keep_dir']), a star folder, a star folder inside the species folder, or ''.
    Mode "none" moves nothing: every photo belongs where it is now.
    A photo in a folder of the user's own (rec['user_dir']) stays there unless it is to be deleted."""
    mode = r.get("fmode", "species")
    if mode == "none":
        return moved_dir(r)
    d = r.get("decision")
    trash, nonbird = special_dirs(r.get("dir_lang", "zh"))  # rec['dir_lang']: the folder's naming language
    if d == "delete":
        return trash
    if r.get("user_dir") or mode == "trash":
        return ""
    if d == "keep" and r.get("status") in ("subject",) + NONBIRD_STATUSES:  # kept frames without a bird too
        return nonbird
    if d == "keep" and r.get("status") == "bird":
        base = r.get("keep_dir", "")
        if mode == "stars":
            return star_folder(r)
        if mode == "species_stars":
            return f"{base}/{star_folder(r)}" if base else ""
        return base
    if d == "skip" and r.get("status") in NONBIRD_STATUSES:
        return nonbird
    return ""


def sync_plan(result, overrides):
    """[(record, from folder, to folder)] for photos that are not where their decision puts them.

    Photos not moved yet go wherever their decision says. Photos already moved to _待删 / _非鸟
    move again only when the user changed their decision by hand after that (overrides, or said
    whether it is a bird: rec['nb_mark'], a flock frame: rec['flock_mark'], set its species:
    rec['sp_mark'], or its 精选: rec['pick_mark']): a later change of settings, the folder mode
    included, never re-sorts what was already sorted out. Folder mode "none" moves nothing at all.
    """
    from .files import is_nonbird
    out = []
    for r in result["records"]:
        cur, want = moved_dir(r), desired_dir(r)
        # "not a bird" moves it out of a species folder; "a bird after all" brings it back out of _非鸟;
        # "a flock" / "not a flock" moves a kept bird between its species folder and 鸟群; F between the star folders
        by_hand = (r["id"] in overrides or r.get("nb_mark") == "nonbird"
                   or (r.get("nb_mark") == "bird" and is_nonbird(cur))
                   or ((r.get("flock_mark") or r.get("sp_mark") is not None or r.get("pick_mark"))
                       and r.get("decision") == "keep" and not is_trash(cur)))
        if same_place(cur, want) or (cur and not by_hand):
            continue
        out.append((r, cur, want))
    return out


def _file_index(root: Path):
    """{path below a sub-folder: that sub-folder} for every file in the shoot folder's sub-folders, the
    first-level folder first (a/b/DSC_1.JPG: 'b/DSC_1.JPG' -> 'a', then 'DSC_1.JPG' -> 'a/b', as the star
    folders inside a species folder are)."""
    import os
    index = {}
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if not d.startswith(".")]
        rel = Path(dirpath).relative_to(root)
        if not rel.parts:
            continue
        for f in filenames:
            for k in range(1, len(rel.parts) + 1):
                index.setdefault((Path(*rel.parts[k:]) / f).as_posix(), Path(*rel.parts[:k]).as_posix())
    return index


def _relocate(root: Path, cache: Path, result=None):
    """Set every record's 'moved' from where its photo actually is (after moves, undo, restores).

    Looks where it was shot, in _待删 / _非鸟, where the analysis last had it, in its species
    (or star) folder, and finally in any sub-folder.
    """
    recs = _load_json(cache / "analysis.json", [])
    keep_dirs = {}
    for r in (result or {}).get("records", []):
        if r.get("decision") != "keep":
            continue
        d = r.get("keep_dir") or ""
        w = desired_dir(r)
        keep_dirs[r["id"]] = [x for x in (w, d) if x]
    changed, index = False, None
    for r in recs:
        cands = ["", *TRASH_NAMES, *NONBIRD_NAMES]
        for c in (moved_dir(r), *keep_dirs.get(r["id"], [])):
            if c and c not in cands:
                cands.append(c)
        where = next((c for c in cands if (root / c / r["path"]).exists()), None)
        if where is None:
            if index is None:
                index = _file_index(root)
            where = index.get(r["path"])
        if where is None or moved_dir(r) == where:
            continue
        if where:
            r["moved"] = where
        else:
            r.pop("moved", None)
        changed = True
    if changed:
        _save_json(cache / "analysis.json", recs)


def apply_moves(root: Path, cache: Path, params=None):
    """Bring the files in line with the decisions (one undo batch, "应用更改").

    By the folder mode (params "folders", FOLDER_MODES): 'delete' -> _待删, kept people/animal photos
    and frames without a subject -> _非鸟, kept birds into species / star folders, each with its RAW /
    XMP; a photo changed by hand after an earlier move goes back out of _待删 (or into it). Mode
    "none" moves nothing. Moved photos stay in the analysis (flagged with their folder), so a later
    re-scan or regroup still ranks against them instead of culling the survivors again.
    With params "ratings" on (default) the XMP information for Lightroom (stars, reject flag,
    keywords) is written afterwards, where the files now are (ratings.py), in the same undo batch.
    The batch's decisions and 精选 are then settled (until it is undone).
    Returns (files_moved, errors, new_result); new_result["rated"] = files whose XMP information was written.
    """
    result = regroup(root, cache, params)
    batch = new_batch(cache)
    from .grouping import is_ranked
    # A photo that is no longer where the analysis says (another program moved or renamed it,
    # e.g. SuperPicky's organize step) is left alone together with its RAW / sidecars; the
    # 'moved' flags are then read back from where the files really are.
    pairs, lost = [], []
    for r, cur, want in sync_plan(result, _load_json(cache / "overrides.json", {})):
        if not (root / cur / r["path"]).exists():
            lost.append(r["path"])
            continue
        for f in [r["path"], *r.get("companions", [])]:
            src = root / cur / f
            if not src.exists():
                continue
            dst = _unique(root / want / f) if want else root / f
            pairs.append((src.relative_to(root).as_posix(), dst.relative_to(root).as_posix()))
    moves, errs = move_pairs(root, pairs, cache, stem=batch)
    # decided now, settled below once anything was done
    settled = {r["id"]: r["decision"] for r in result["records"]
               if is_ranked(r) and r["decision"] in ("keep", "delete") and r["path"] not in lost}
    picks = {r["id"]: is_pick(r) for r in result["records"]
             if r.get("status") == "bird" and r["decision"] == "keep" and r["path"] not in lost}
    if lost:
        hint = tr("；该文件夹曾被 SuperPicky 整理，重新分析时可先将文件放回原位") if superpicky_plan(root) else ""
        errs.insert(0, tr("{n} 张照片已不在分析时的位置，可能已被其他软件移动或重命名，这些照片及其同名文件均未移动{hint}。例如 {f}",
                          n=len(lost), hint=hint, f=lost[0]))
    _relocate(root, cache, result)
    rated = 0
    if result["params"].get("ratings", True):
        where = {r["id"]: r.get("moved") for r in _load_json(cache / "analysis.json", [])}
        for r in result["records"]:  # decisions from before the moves, places from after
            if where.get(r["id"]):
                r["moved"] = where[r["id"]]
            else:
                r.pop("moved", None)
        from .ratings import write_ratings
        try:
            rated, rerrs = write_ratings(root, cache, result, batch)
        except FileNotFoundError:  # no exiftool
            rerrs = [tr("没找到 exiftool，没有写入 XMP 信息")]
        errs += rerrs
    if moves or batch in _live_batches(cache):  # moved files, or wrote (or settled) XMP information
        saved = _load_json(cache / "params.json", {})  # the folder's naming language is now fixed
        if saved.get("folder_lang") not in ("zh", "en"):
            saved["folder_lang"] = result["params"]["folder_lang"]
            _save_json(cache / "params.json", saved)
        # this batch's decisions and 精选 are now settled (dropped again if the batch is undone)
        (cache / "confirmed").mkdir(exist_ok=True)
        _save_json(cache / "confirmed" / f"{batch}.json", settled)
        (cache / PICKS_DIR).mkdir(exist_ok=True)
        _save_json(cache / PICKS_DIR / f"{batch}.json", picks)
    out = regroup(root, cache)
    out["rated"] = rated
    return len(moves), errs, out


def restore_superpicky(root: Path, cache: Path):
    """Undo SuperPicky's organize step (files back into the shoot folder; one undo batch).

    Analysis records flagged as moved whose photo is back in place lose the flag (an older
    BirdCull flagged photos as moved when 移动 ran while SuperPicky had them elsewhere).
    SuperPicky writes ratings / captions into the JPGs it rates (EXIF only, pixels untouched),
    which changes their size and date: a restored JPG with the analysed dimensions keeps its
    cached analysis instead of being re-analysed (half an hour for a big shoot).
    SuperPicky also lower-cases extensions as it moves (DSC_1.JPG -> 其他鸟类\\0星_放弃\\DSC_1.jpg);
    files go back under the name they were analysed with, since record ids and the user's
    decisions are keyed by the exact (case-sensitive) path. Returns (files_moved, errors).
    """
    recs = _load_json(cache / "analysis.json", [])
    known = {}
    for r in recs:
        for f in [r["path"], *r.get("companions", [])]:
            known.setdefault(f.lower(), f)
    pairs = [(src, known.get(dst.lower(), dst)) for src, dst in superpicky_plan(root)]
    moves, errs = restore_superpicky_files(root, cache, pairs)
    back = {dst for _, dst in moves}
    for r in recs:
        p = root / r["path"]
        if not p.exists():
            continue
        sig = r.get("sig")
        if r["path"] in back and sig and Path(r["path"]).suffix.lower() in (".jpg", ".jpeg"):
            st = p.stat()
            if [st.st_size, st.st_mtime_ns] != sig[:2] and _same_size(p, r):
                r["sig"] = [st.st_size, st.st_mtime_ns, *sig[2:]]
    if recs:
        _save_json(cache / "analysis.json", recs)
    _relocate(root, cache)
    return len(moves), errs


def _same_size(path: Path, r) -> bool:
    """Image dimensions from the JPG header equal the analysed ones (either orientation)."""
    try:
        from PIL import Image
        with Image.open(path) as im:
            return sorted(im.size) == sorted((r.get("w"), r.get("h")))
    except Exception:
        return False


def pick_sharpness(r):
    """0.7 x eye-circle + 0.3 x whole-bird sharpness, with the eye found (eye_ok, set by regroup); else None."""
    from .grouping import pick_sharpness as ps
    return ps(r)


def is_pick(r) -> bool:
    """精选: a kept bird photo the user marked as one (F on the review page), or that grouping.mark_picks
    chose within its group and the user did not unmark."""
    if r.get("status") != "bird" or r.get("decision") != "keep":
        return False
    if r.get("pick_mark") in ("pick", "no"):
        return r["pick_mark"] == "pick"
    return bool(r.get("pick"))


def star_rating(r) -> int:
    """Stars written for Lightroom (three tiers, the user's choice): 精选 5, other kept bird photos (次片) 3,
    everything else (to delete, not a bird, unsure) 0. Kept birds had 4 until 2026-12-01: 4 and 5 stars
    looked too much alike in Lightroom's grid."""
    if is_pick(r):
        return 5
    return KEEP_STARS if r.get("status") == "bird" and r.get("decision") == "keep" else 0


KEEP_STARS = 3
OLD_KEEP_STARS = 4  # what BirdCull wrote into kept birds before 2026-12-01 (ratings.py moves those files to 3)


def pick_plan(result, tag=PICK_TAG):
    """[(record, sharpness, [(old file, new file)])] for the 精选 photos (is_pick).

    Photos headed for _待删 are never picks, nor are under/over-exposed ones or ones already carrying the tag.
    The tag goes right after the JPG's stem in the JPG and every companion
    (DSC_1.JPG / DSC_1.NEF / DSC_1.NEF.dop -> DSC_1_精选.JPG / ...). Files are renamed where they
    are: kept birds already sorted into their species folder by 应用更改 are renamed there
    (paths are relative to the shoot folder); a photo sitting in _待删 / _非鸟 (kept by hand, not
    moved back yet) is left alone.
    """
    from .files import is_nonbird
    out = []
    for r in result["records"]:
        cur = moved_dir(r)
        if is_trash(cur) or is_nonbird(cur) or not is_pick(r):
            continue
        s = pick_sharpness(r)
        stem = Path(r["path"]).stem
        if any(stem.endswith(t) for t in {tag, *PICK_TAGS.values()}):
            continue
        pairs = []
        for f in [r["path"], *r.get("companions", [])]:
            old = Path(cur) / f
            pairs.append((old.as_posix(), (old.parent / tagged_name(old.name, stem, tag)).as_posix()))
        out.append((r, s, pairs))
    return out


def _renamed(cache: Path, mapping: dict):
    """Follow renames in the cached analysis; ids stay, so features, thumbnails and overrides still match.

    mapping: {old: new} relative to the shoot folder, as renamed (a photo in a species folder has
    that folder in front; a rename never changes the folder)."""
    recs = _load_json(cache / "analysis.json", [])
    for r in recs:
        d = moved_dir(r)

        def new(f):
            m = mapping.get((Path(d) / f).as_posix())
            return (Path(f).parent / Path(m).name).as_posix() if m else f
        r["path"] = new(r["path"])
        r["companions"] = [new(c) for c in r.get("companions", [])]
    _save_json(cache / "analysis.json", recs)


def _locator(root: Path, cache: Path, keep):
    """locate(before, after) for undoing a logged move or rename whose file the other kind of step
    has changed since (files.undo_last / undo_last_rename): 精选 renames a photo inside its species
    folder, 应用更改 moves a renamed photo, and either may be undone first.

    A logged path is a record's file (photo or companion) under a first-level folder or none, by
    the name it had then. It is looked up among the files of the analysis as they are now (current
    name, or the same name with / without a pick tag); keep says what must still match:
    "folder" (undo a move: only the name changed since; it goes back to the logged folder under its
    current name) or "name" (undo a rename: only the folder changed; it gets its old name where it
    is now). Returns (now, goes to), () if no record has the file any more, or None.
    """
    exact, loose = {}, {}
    tags = list(PICK_TAGS.values())
    for r in _load_json(cache / "analysis.json", []):
        d, files = moved_dir(r), [r["path"], *r.get("companions", [])]
        stem = Path(r["path"]).stem
        base = next((stem[:-len(t)] for t in tags if stem.endswith(t)), stem)
        for f in files:
            exact.setdefault(f, (d, f))
            p = Path(f)
            if p.name.startswith(stem):
                for v in [base, *(base + t for t in tags)]:
                    loose.setdefault((p.parent / (v + p.name[len(stem):])).as_posix(), (d, f))

    def locate(before, after):
        parts = Path(after).parts
        names = [after] + (["/".join(parts[1:])] if len(parts) > 1 else [])
        hits = [t[n] for t in (exact, loose) for n in names if n in t]
        if not hits:
            return ()
        for d, f in hits:
            now = Path(d) / f
            if not (root / now).exists():
                continue
            if keep == "folder" and now.parent == Path(after).parent:
                return now.as_posix(), (Path(before).parent / now.name).as_posix()
            if keep == "name" and now.name == Path(after).name:
                return now.as_posix(), (now.parent / Path(before).name).as_posix()
        return None
    return locate


def apply_picks(root: Path, cache: Path, tag=PICK_TAG, dry_run=False):
    """Tag 精选 photos in their file names (one undo batch). Returns (plan, renamed, errors, result)."""
    if not dry_run:
        _relocate(root, cache)  # rename where the files really are
    result = regroup(root, cache)
    plan = pick_plan(result, tag)
    if dry_run:
        return plan, [], [], result
    done, errs = rename_files(root, [pq for _, _, pairs in plan for pq in pairs], cache)
    _renamed(cache, dict(done))
    return plan, done, errs, regroup(root, cache)


def undo_picks(root: Path, cache: Path):
    """Undo the most recent 精选 rename batch, where the files are now (moved into or out of a
    species folder since). Returns (files_restored, errors, new_result)."""
    import os
    _relocate(root, cache)
    restored, errs = undo_last_rename(root, cache, _locator(root, cache, "name"))
    mapping = dict(restored)
    # files that joined a pick after it was renamed (the star-rating .xmp a later 应用更改 made for
    # DSC_1_精选.ARW) get their old name back with it, or Lightroom would lose the RAW's sidecar
    for r in _load_json(cache / "analysis.json", []):
        d = Path(moved_dir(r))
        new = mapping.get((d / r["path"]).as_posix())
        if not new:
            continue
        stem, back = Path(r["path"]).stem, Path(new).stem
        for c in r.get("companions", []):
            src = d / c
            if src.as_posix() in mapping or not src.name.startswith(stem):
                continue
            dst = src.parent / (back + src.name[len(stem):])
            if (root / src).exists() and not (root / dst).exists():
                try:
                    os.rename(root / src, root / dst)
                    mapping[src.as_posix()] = dst.as_posix()
                    restored.append([src.as_posix(), dst.as_posix()])
                except OSError as e:
                    errs.append(f"{src.as_posix()}: {e}")
    _renamed(cache, mapping)
    return len(restored), errs, regroup(root, cache)


def undo(root: Path, cache: Path):
    """Undo the most recent 应用更改: its star ratings, then its moves (either may be missing).
    Returns (files_restored, errors, new_result)."""
    from .ratings import LOG_DIR, undo_ratings

    def last(d):
        return max((p.stem for p in (cache / d).glob("*.json")), default="") if (cache / d).exists() else ""
    mv, rt = last("moves"), last(LOG_DIR)
    restored, errs = 0, []
    if rt and rt >= mv:
        try:
            restored, errs = undo_ratings(root, cache, rt)
        except FileNotFoundError:
            return 0, [tr("没找到 exiftool，星级没有改回")], regroup(root, cache)
    if mv and mv >= rt or not rt:
        n, e = undo_last(root, cache, _locator(root, cache, "folder"))  # 精选 may have renamed files since
        restored, errs = restored + n, errs + e
        _relocate(root, cache)
    return restored, errs, regroup(root, cache)
