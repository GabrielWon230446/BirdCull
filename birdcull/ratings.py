"""Star ratings for Lightroom and other catalogues, written by 应用更改.

Three tiers only (the user's choice, 2026-11-24): 精选 5 stars, every other kept bird photo 4 stars,
everything else - photos to delete, people / animals / frames without a bird, photos the model is
unsure about - no stars. Written as XMP-xmp:Rating, the tag Lightroom reads on import:
- RAW files (except DNG): in the sidecar <stem>.xmp next to them, created holding nothing but the
  rating when missing; an existing one (SuperPicky's, Lightroom's) is updated, darktable-style
  <name>.NEF.xmp ones too;
- JPG and DNG: inside the file (exiftool rewrites the metadata only, pixels untouched, file date kept).
  A JPG next to a RAW only when it already carries a different rating (SuperPicky writes its stars
  into JPGs): RAW+JPG shooters don't get every JPG rewritten, and no stale stars are left behind.
What BirdCull wrote last is kept in <cache>/ratings.json. A photo is written again only when its tier
changes (a decision changed by hand), so stars changed later in Lightroom and saved to the files
survive the next 应用更改. Each write is logged in <cache>/ratings/<batch>.json, under the batch name
of the moves of the same 应用更改, and 撤销上次应用 undoes both together.
"""
import json
import os
from pathlib import Path

from .core import _load_json, _save_json, moved_dir, star_rating
from .files import JPG_EXT, RAW_EXT
from .i18n import tr

STATE = "ratings.json"
LOG_DIR = "ratings"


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


def targets(root: Path, r):
    """[(file, how)] that carry a photo's stars. how: 'embed' (inside the JPG / DNG), 'sidecar'
    (an existing XMP), 'create' (a RAW's missing <stem>.xmp), 'jpg' (a JPG next to a RAW: only
    fixed when it already carries a different rating)."""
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


def read_ratings(tool, paths):
    """{_key(path): rating or None} for existing files."""
    out = {}
    for i in range(0, len(paths), 200):
        chunk = [_abs(p) for p in paths[i:i + 200]]
        if not chunk:
            continue
        raw = tool.run(["-j", "-n", "-XMP-xmp:Rating", *chunk])
        try:
            data = json.loads(raw.decode("utf-8", "replace") or "[]")
        except json.JSONDecodeError:
            data = []
        for d in data:
            v = d.get("Rating")
            out[_key(d.get("SourceFile", ""))] = int(v) if isinstance(v, (int, float)) else None
    return out


def _write(tool, path: Path, value, create=False) -> bool:
    """Set (None: remove) XMP-xmp:Rating; create=True makes a new XMP file holding only the rating."""
    if create:
        args = [f"-XMP-xmp:Rating={value}", "-o", _abs(path)]
    else:
        args = ["-overwrite_original", "-P", f"-XMP-xmp:Rating={'' if value is None else value}", _abs(path)]
    out = tool.run(args)
    return b"weren't" not in out and any(w in out for w in (b"1 image files updated", b"1 image files created",
                                                             b"1 image files unchanged"))


def _only_rating(tool, path: Path) -> bool:
    """An XMP file that still holds nothing but a rating (nothing else wrote into it since)."""
    raw = tool.run(["-j", "-XMP:all", _abs(path)])
    try:
        d = json.loads(raw.decode("utf-8", "replace") or "[]")[0]
    except (json.JSONDecodeError, IndexError):
        return False
    return not set(d) - {"SourceFile", "XMPToolkit", "Rating"}


def _refresh_sig(rec, path: Path):
    """The analysed file itself got new metadata: keep its cached analysis (pixels are unchanged)."""
    sig = rec.get("sig")
    if sig:
        st = path.stat()
        rec["sig"] = [st.st_size, st.st_mtime_ns, *sig[2:]]


def pending(result, cache: Path):
    """{id: stars} of photos whose stars are not written yet (or changed since BirdCull wrote them).
    Photos in a folder of the user's own (core.mark_user_dirs) are left alone while they are there."""
    state = _load_json(cache / STATE, {})
    out = {}
    for r in result["records"]:
        if r.get("user_dir") and not r.get("moved"):
            continue
        n = star_rating(r)
        if state.get(r["id"]) != n:
            out[r["id"]] = n
    return out


def write_ratings(root: Path, cache: Path, result, batch: str):
    """Write the stars of every photo whose tier changed since BirdCull last wrote it (one undo batch,
    named batch). result: a regroup result whose records' 'moved' match where the files are now.
    Returns (files written, errors)."""
    todo = pending(result, cache)
    recs = [r for r in result["records"] if r["id"] in todo and (root / moved_dir(r) / r["path"]).exists()]
    if not recs:
        return 0, []
    tool = _tool()
    plan = [(r, todo[r["id"]], targets(root, r)) for r in recs]
    cur = read_ratings(tool, [f for _, _, ts in plan for f, how in ts if how != "create"])
    state = _load_json(cache / STATE, {})
    analysis = _load_json(cache / "analysis.json", [])
    by_id = {x["id"]: x for x in analysis}
    log, prev, errs, changed = [], {}, [], False
    for r, want, ts in plan:
        base = root / moved_dir(r)
        photo, stem = base / r["path"], Path(r["path"]).stem
        ok = True
        for f, how in ts:
            old = None if how == "create" else cur.get(_key(f))
            if old == want or (old is None and want == 0) or (how == "jpg" and old is None):
                continue
            rel = f.relative_to(root).as_posix()
            if not _write(tool, f, want, create=how == "create"):
                errs.append(tr("{f}: 星级没写进去", f=rel))
                ok = False
                continue
            log.append({"file": rel, "id": r["id"], "suffix": f.name[len(stem):], "old": old,
                        "created": how == "create"})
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
            state[r["id"]] = want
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


def undo_ratings(root: Path, cache: Path, batch: str):
    """Put back the stars a batch replaced (sidecars it created are removed while they hold nothing
    else). Returns (files restored, errors)."""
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
            errs.append(tr("{f}: 找不到，星级没有改回", f=e["file"]))
            continue
        r = by_id.get(e["id"])
        if e.get("created") and _only_rating(tool, p):
            os.remove(p)
            ok = True
            if r is not None:
                r["companions"] = [c for c in r.get("companions", [])
                                   if _key(root / moved_dir(r) / c) != _key(p)]
        else:
            ok = _write(tool, p, None if e.get("created") else e.get("old"))
            if ok and r is not None and _key(p) == _key(root / moved_dir(r) / r["path"]):
                _refresh_sig(r, p)
        if ok:
            n += 1
        else:
            errs.append(tr("{f}: 星级没有改回", f=e["file"]))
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
