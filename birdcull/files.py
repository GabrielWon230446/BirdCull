"""Folder scanning, RAW/XMP pairing, capture time, and reversible moves."""
import json
import os
import shutil
import time
from datetime import datetime
from pathlib import Path

from .i18n import tr

TRASH_DIR = "_待删"     # names in folders sorted with the Chinese interface
NONBIRD_DIR = "_非鸟"
TRASH_EN = "_ToDelete"  # ... and with the English one (a folder keeps whichever it started with)
NONBIRD_EN = "_NonBird"
TRASH_NAMES = (TRASH_DIR, TRASH_EN)
NONBIRD_NAMES = (NONBIRD_DIR, NONBIRD_EN)


def special_dirs(lang):
    """(trash folder, non-bird folder) names for a folder sorted in this language."""
    return (TRASH_EN, NONBIRD_EN) if lang == "en" else (TRASH_DIR, NONBIRD_DIR)


def is_trash(name):
    return name is True or name in TRASH_NAMES


def is_nonbird(name):
    return name in NONBIRD_NAMES
CACHE_DIR = ".birdcull"
JPG_EXT = {".jpg", ".jpeg"}
RAW_EXT = {".nef", ".nrw", ".arw", ".sr2", ".srf", ".cr2", ".cr3", ".crw", ".orf", ".raf", ".rw2", ".rwl",
           ".dng", ".pef", ".srw", ".3fr", ".iiq", ".x3f", ".erf", ".kdc", ".mrw", ".mef"}
SOURCES = {"jpg": JPG_EXT, "raw": RAW_EXT}


def scan_jpgs(root: Path, recursive=True, source="jpg"):
    """Return [(photo path, [companion paths])] sorted by path.

    source "jpg": the JPGs are analysed; "raw": the RAW files are (through the
    JPEG preview embedded in them), for photographers who shoot RAW only.
    Companions are files in the same folder whose name starts with the photo's
    stem followed by a dot (DSC1.ARW, DSC1.xmp, DSC1.ARW.xmp, DSC1.NEF.dop, and
    in RAW mode DSC1.JPG ...), other photos of the analysed kind excluded.
    They are moved / renamed together with the photo.
    """
    exts = SOURCES[source]
    jpgs, others = [], {}
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames
                             if not d.startswith(".") and d not in TRASH_NAMES + NONBIRD_NAMES)
        if not recursive:
            dirnames[:] = []
        d = Path(dirpath)
        for f in sorted(filenames):
            if f.startswith("."):  # hidden: macOS's ._DSC_1.JPG (AppleDouble on exFAT / FAT cards), .DS_Store
                continue
            if Path(f).suffix.lower() in exts:
                jpgs.append(d / f)
            else:
                others.setdefault(f.split(".")[0].lower(), []).append(d / f)

    stem_count = {}
    for j in jpgs:
        stem_count[j.stem.lower()] = stem_count.get(j.stem.lower(), 0) + 1

    out = []
    for j in jpgs:
        stem = j.stem.lower()
        cands = [c for c in others.get(stem, []) if c.name.lower().startswith(stem + ".")]
        comp = [c for c in cands if c.parent == j.parent]
        # SuperPicky sometimes leaves the RAW in the shoot folder while the JPG
        # sits in a star/species sub-folder: pair across folders, but only
        # when the file name is unambiguous within the scanned tree.
        if not comp and stem_count[stem] == 1:
            comp = cands
        out.append((j, comp))
    return out


def capture_time(pil_img, path: Path) -> float:
    """DateTimeOriginal + SubSecTimeOriginal as epoch seconds; mtime fallback."""
    try:
        exif = pil_img.getexif()
        sub = exif.get_ifd(0x8769)
        dt = sub.get(36867) or exif.get(306)
        if dt:
            t = datetime.strptime(str(dt).strip()[:19], "%Y:%m:%d %H:%M:%S").timestamp()
            ss = str(sub.get(37521) or "").strip()
            if ss.isdigit():
                t += int(ss) / (10 ** len(ss))
            return t
    except Exception:
        pass
    return path.stat().st_mtime


def _unique(dst: Path) -> Path:
    if not dst.exists():
        return dst
    i = 1
    while True:
        cand = dst.with_name(f"{dst.stem}_{i}{dst.suffix}")
        if not cand.exists():
            return cand
        i += 1


def _new_stem(dirs):
    """<time>-NN not used yet (as .json or .undone) in any of the given log folders."""
    stamp = time.strftime("%Y%m%d-%H%M%S")
    i = 0
    while any((d / f"{stamp}-{i:02d}{ext}").exists() for d in dirs for ext in (".json", ".undone")):
        i += 1
    return f"{stamp}-{i:02d}"


def new_batch(cache: Path):
    """Name for one 应用更改: its moves (<cache>/moves) and star ratings (<cache>/ratings) share it,
    so 撤销上次应用 undoes them together."""
    return _new_stem([cache / "moves", cache / "ratings"])


def _write_log(log_dir: Path, entries, stem=None):
    """One undo batch: <log_dir>/<stem or time-NN>.json holding [[before, after], ...]."""
    if not entries:
        return
    log_dir.mkdir(parents=True, exist_ok=True)
    stem = stem or _new_stem([log_dir])
    (log_dir / f"{stem}.json").write_text(json.dumps(entries, ensure_ascii=False, indent=1), encoding="utf-8")


def move_pairs(root: Path, pairs, cache: Path, log="moves", stem=None):
    """Move root/src -> root/dst for [(src, dst)] (paths relative to root); never overwrites.

    All moves of one call form one batch logged in <cache>/<log> ("moves" = what 撤销上次应用 undoes),
    named stem if given. Returns (moves [[src, dst]], errors).
    """
    moves, errors = [], []
    for src_rel, dst_rel in pairs:
        src, dst = root / src_rel, root / dst_rel
        if not src.exists():
            continue
        if dst.exists():
            errors.append(tr("{f}: 已有同名文件，跳过", f=dst_rel))
            continue
        try:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(src), str(dst))
            moves.append([str(src_rel), Path(dst_rel).as_posix()])
        except Exception as e:
            errors.append(f"{src_rel}: {e}")
    _write_log(cache / log, moves, stem)
    return moves, errors


def move_files(root: Path, items, cache: Path):
    """Move files (relative to root) into root/<dest>, keeping sub-folders.

    items: [(relative path, destination folder name)], e.g. (".../a.jpg", "_待删").
    All moves of one call form one undo batch. Returns (moves [[relative path, new relative path]], errors).
    """
    pairs = [(rel, _unique(root / dest / rel).relative_to(root)) for rel, dest in items if (root / rel).exists()]
    return move_pairs(root, pairs, cache)


# SuperPicky's "organize" step moves every photo (with its RAW / XMP) from the shoot folder into
# sub-folders such as 其他鸟类\2星_良好 or 3星_优选, and writes this manifest (file name + folder)
# into the shoot folder. BirdCull's analysis and the user's manual decisions are keyed by the
# photo's place in the folder, so they no longer match after it ran.
SP_MANIFEST = ".superpicky_manifest.json"


def superpicky_plan(root: Path):
    """[(current relative path, original relative path)] for files SuperPicky moved that can go back.

    Only files still sitting in the folder the manifest names, whose original place is free.
    """
    try:
        m = json.loads((root / SP_MANIFEST).read_text(encoding="utf-8"))
        entries = list(m.get("files", []))
    except Exception:
        return []
    out = []
    for e in entries:
        name, folder = str(e.get("filename") or ""), str(e.get("folder") or "")
        sub = Path(folder.replace("\\", "/"))
        # a plain file name and a sub-folder of root, nothing that points elsewhere
        if (not name or not folder or Path(name).name != name or sub.is_absolute() or sub.drive
                or ".." in sub.parts):
            continue
        src = sub / name
        if (root / src).is_file() and not (root / name).exists():
            out.append((src.as_posix(), name))
    return out


# files the system leaves in folders on its own: a folder holding only these counts as empty
SYSTEM_JUNK = {".ds_store", "thumbs.db"}


def rmdir_if_empty(d: Path):
    """Remove folder d when nothing but system junk (Finder's .DS_Store, Explorer's Thumbs.db) is left in
    it; True when it is gone. Finder writes .DS_Store into every folder it shows, so on a Mac a folder
    emptied by an undo would otherwise stay."""
    try:
        items = list(d.iterdir())
    except OSError:
        return False
    if any(i.name.lower() not in SYSTEM_JUNK or not i.is_file() for i in items):
        return False
    try:
        for i in items:
            i.unlink()
        d.rmdir()
        return True
    except OSError:
        return False


def _remove_empty_dirs(root: Path, rels):
    """Remove the given sub-folders of root and their parents if (now) empty, deepest first."""
    dirs = set()
    for rel in rels:
        p = Path(rel)
        while p.parts:
            dirs.add(p)
            p = p.parent
    for d in sorted(dirs, key=lambda p: len(p.parts), reverse=True):
        rmdir_if_empty(root / d)  # skipped when something is still inside


def restore_superpicky(root: Path, cache: Path, pairs=None):
    """Put the files SuperPicky organized back into the shoot folder.

    pairs: superpicky_plan(root), possibly with corrected target names. The star / species
    folders it made are removed once empty. Logged in <cache>/superpicky_restores, NOT with
    BirdCull's own moves: 撤销上次移动 once undid a restore and put 3819 files back into
    SuperPicky's folders when the user only meant to undo a move. Returns (moves, errors).
    """
    pairs = superpicky_plan(root) if pairs is None else pairs
    moves, errors = move_pairs(root, pairs, cache, log="superpicky_restores")
    _remove_empty_dirs(root, {Path(src).parent for src, _ in pairs})
    return moves, errors


def tagged_name(name: str, stem: str, tag: str) -> str:
    """'DSC_1.NEF.dop' with stem 'DSC_1' -> 'DSC_1_精选.NEF.dop' (tag inserted right after the stem)."""
    return name[:len(stem)] + tag + name[len(stem):]


def rename_files(root: Path, pairs, cache: Path):
    """Rename files in place: pairs = [(old relative path, new relative path)].

    One call = one undo batch, logged in <cache>/renames. Existing targets are
    never overwritten. Returns (done [(old, new)], errors).
    """
    done, errors = [], []
    for old, new in pairs:
        src, dst = root / old, root / new
        if not src.exists():
            continue
        if dst.exists():
            errors.append(tr("{f}: 已有同名文件 {name}，跳过", f=old, name=Path(new).name))
            continue
        try:
            os.rename(src, dst)
            done.append([old, new])
        except Exception as e:
            errors.append(f"{old}: {e}")
    _write_log(cache / "renames", done)
    return done, errors


def _located(root: Path, src_rel, dst_rel, locate):
    """(src, dst) for undoing one logged step: as logged, or where locate(before, after) says the
    file is now and should go (it was moved or renamed by something else since). None = the file
    is no longer tracked (e.g. a sidecar an undone star rating removed): skip it quietly."""
    src, dst = root / src_rel, root / dst_rel
    if src.exists() or locate is None:
        return src, dst
    alt = locate(dst_rel, src_rel)
    if alt == ():
        return None
    return (root / alt[0], root / alt[1]) if alt else (src, dst)


def undo_last_rename(root: Path, cache: Path, locate=None):
    """Reverse the most recent rename batch. Returns (restored [(new, old)] as renamed now, errors).

    locate(old, new) -> (where the file is now, where it goes), () if it is no longer tracked, or
    None: for files moved to another folder since (e.g. into a species folder by 应用更改)."""
    log_dir = cache / "renames"
    logs = sorted(log_dir.glob("*.json")) if log_dir.exists() else []
    if not logs:
        return [], [tr("没有可撤销的改名记录")]
    last = logs[-1]
    restored, errors = [], []
    for old, new in json.loads(last.read_text(encoding="utf-8")):
        found = _located(root, new, old, locate)
        if found is None:
            continue
        src, dst = found
        new, old = src.relative_to(root).as_posix(), dst.relative_to(root).as_posix()
        if not src.exists():
            errors.append(tr("{f}: 找不到，跳过", f=new))
            continue
        if dst.exists():
            errors.append(tr("{f}: 原名已被占用，跳过", f=old))
            continue
        try:
            os.rename(src, dst)
            restored.append([new, old])
        except Exception as e:
            errors.append(f"{new}: {e}")
    last.rename(last.with_suffix(".undone"))
    return restored, errors


def undo_last(root: Path, cache: Path, locate=None):
    """Undo the most recent move batch. Returns (restored_count, errors).

    locate(orig, moved) -> (where the file is now, where it goes), () or None, as for
    undo_last_rename: for files renamed since (精选)."""
    log_dir = cache / "moves"
    logs = sorted(log_dir.glob("*.json")) if log_dir.exists() else []
    if not logs:
        return 0, [tr("没有可撤销的移动记录")]
    last = logs[-1]
    moves = json.loads(last.read_text(encoding="utf-8"))
    restored, errors = 0, []
    for orig, moved in moves:
        found = _located(root, moved, orig, locate)
        if found is None:
            continue
        src, dst = found
        if not src.exists():
            errors.append(tr("{f}: 找不到，跳过", f=moved))
            continue
        orig = dst.relative_to(root).as_posix()
        try:
            if dst.exists():
                errors.append(tr("{f}: 原位置已有同名文件，跳过", f=orig))
                continue
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(src), str(dst))
            restored += 1
        except Exception as e:
            errors.append(f"{orig}: {e}")
    last.rename(last.with_suffix(".undone"))
    for name in TRASH_NAMES + NONBIRD_NAMES:  # drop folders the undo left empty
        top = root / name
        for d in sorted(top.rglob("*"), reverse=True) if top.exists() else []:
            if d.is_dir():
                rmdir_if_empty(d)
        if top.exists():
            rmdir_if_empty(top)
    # and species folders (or any folder) the batch had created and the undo emptied again
    _remove_empty_dirs(root, {Path(moved).parent for _, moved in moves})
    return restored, errors
