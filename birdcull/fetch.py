"""`python -m birdcull setup`: get the third-party files BirdCull needs from their publishers.

  models/yolo11l-seg.pt                          Ultralytics YOLO11 segmentation (AGPL-3.0)
  models/birdtrace_fastvit_ma36_10k.safetensors  BirdTrace species model (warden123, CC BY-NC 4.0),
  models/birdtrace_classes.json                  its class list (used to build data/species),
  models/birdtrace_THIRD_PARTY_NOTICES.txt       and its upstream licence notices
  exiftool/                                      ExifTool (Phil Harvey), current release: the Windows
                                                 package, or on macOS / Linux the Perl distribution
                                                 (the exiftool script and its lib/)

Every model file is checked against the SHA-256 its publisher lists; ExifTool against the checksums
exiftool.org publishes for the release. --from DIR uses a local copy instead of downloading, but only
when its SHA-256 is the publisher's (so it is the same file byte for byte).

  python -m birdcull setup [--from DIR] [--no-exiftool] [--force]
"""
import argparse
import hashlib
import os
import re
import shutil
import sys
import tarfile
import tempfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MODELS = ROOT / "models"
EXIFTOOL_DIR = ROOT / "exiftool"

_BT = "https://huggingface.co/warden123/BirdTrace-FastViT-MA36-10K/resolve/main/"
# target name -> (download URLs, SHA-256 as listed by the publisher, other names a local copy may have)
FILES = {
    "yolo11l-seg.pt": (
        ["https://huggingface.co/Ultralytics/YOLO11/resolve/main/yolo11l-seg.pt",
         "https://github.com/ultralytics/assets/releases/download/v8.3.0/yolo11l-seg.pt"],
        "cabe90049795dfc9a370b7934d6dec7f6b9e44a20e573b0ff81b7e205512c872", []),
    "birdtrace_fastvit_ma36_10k.safetensors": (
        [_BT + "model.safetensors"],
        "81d698a8457a9c40d67e6d20d18ebe24f9d164b7083717b9f18a08a99f9f0ca6", ["model.safetensors"]),
    "birdtrace_classes.json": (
        [_BT + "classes.json"],
        "db040636f828b4d676d2cd7754ca02a56784f58fa4108309fa039dde46394daa", ["classes.json"]),
    "birdtrace_THIRD_PARTY_NOTICES.txt": (
        [_BT + "THIRD_PARTY_NOTICES.txt"],
        "5515dd6bbe0b5d6561af2d9ac0134e570e35c904677c5ff22cc692fa565af2af", ["THIRD_PARTY_NOTICES.txt"]),
}
EXIFTOOL_SITE = "https://exiftool.org/"


def sha256(path):
    m = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 22), b""):
            m.update(chunk)
    return m.hexdigest()


def _download(url, dest, log):
    """url -> dest (a temporary name first, renamed when complete)."""
    tmp = dest.with_name(dest.name + ".part")
    req = urllib.request.Request(url, headers={"User-Agent": "BirdCull-setup"})
    with urllib.request.urlopen(req, timeout=60) as r, open(tmp, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        done, shown = 0, -1
        while True:
            chunk = r.read(1 << 20)
            if not chunk:
                break
            f.write(chunk)
            done += len(chunk)
            pct = done * 100 // total if total else -1
            if pct >= 0 and pct // 10 != shown // 10:
                log(f"  {dest.name}: {pct}%")
                shown = pct
    tmp.replace(dest)


def get_file(name, src_dir, force, log):
    urls, want, aliases = FILES[name]
    dest = MODELS / name
    if dest.exists() and not force and sha256(dest) == want:
        log(f"{name}: already here, checksum OK")
        return True
    MODELS.mkdir(parents=True, exist_ok=True)
    if src_dir:
        for cand in [name, *aliases]:
            p = Path(src_dir) / cand
            if p.is_file() and sha256(p) == want:
                shutil.copy2(p, dest)
                log(f"{name}: copied from {p} (same SHA-256 as the publisher's)")
                return True
    for url in urls:
        try:
            log(f"{name}: downloading {url}")
            _download(url, dest, log)
        except Exception as e:
            log(f"  failed: {e}")
            continue
        got = sha256(dest)
        if got == want:
            log(f"{name}: checksum OK")
            return True
        log(f"  checksum mismatch ({got}), file removed")
        dest.unlink()
    return False


def get_exiftool(force, log):
    """The current release from exiftool.org, checked against its published SHA-256: the Windows package
    on Windows, the Perl distribution elsewhere (macOS has Perl built in)."""
    exe = EXIFTOOL_DIR / ("exiftool.exe" if os.name == "nt" else "exiftool")
    if exe.exists() and not force:
        log("exiftool: already here")
        return True
    with urllib.request.urlopen(urllib.request.Request(EXIFTOOL_SITE + "ver.txt",
                                                       headers={"User-Agent": "BirdCull-setup"}), timeout=30) as r:
        ver = r.read().decode("ascii", "replace").strip()
    name = f"exiftool-{ver}_64.zip" if os.name == "nt" else f"Image-ExifTool-{ver}.tar.gz"
    with urllib.request.urlopen(urllib.request.Request(EXIFTOOL_SITE + "checksums.txt",
                                                       headers={"User-Agent": "BirdCull-setup"}), timeout=30) as r:
        sums = r.read().decode("utf-8", "replace")
    want = next((m.group(0).lower() for line in sums.splitlines() if name in line and "256" in line
                 for m in [re.search(r"\b[0-9a-fA-F]{64}\b", line)] if m), None)
    if not want:
        log(f"exiftool: no SHA-256 for {name} in {EXIFTOOL_SITE}checksums.txt, not installed")
        return False
    # exiftool.org links the Windows packages on SourceForge; use the link its download page gives
    with urllib.request.urlopen(urllib.request.Request(EXIFTOOL_SITE, headers={"User-Agent": "BirdCull-setup"}),
                                timeout=30) as r:
        page = r.read().decode("utf-8", "replace")
    links = re.findall(r'href="(https://[^"]*/' + re.escape(name) + r'(?:/download)?)"', page)
    with tempfile.TemporaryDirectory() as td:
        z = Path(td) / name
        for url in links + [EXIFTOOL_SITE + name]:
            log(f"exiftool {ver}: downloading {url}")
            try:
                _download(url, z, log)
            except Exception as e:
                log(f"  failed: {e}")
                continue
            if sha256(z) == want:
                break
            log("  checksum mismatch, trying the next link")
        if not z.exists() or sha256(z) != want:
            log("exiftool: checksum mismatch, not installed")
            return False
        if os.name != "nt":
            return _install_perl_exiftool(z, ver, log)
        with zipfile.ZipFile(z) as zf:
            members = zf.namelist()
            exe = next((m for m in members if m.endswith("exiftool(-k).exe")), None)
            if exe is None:
                log("exiftool: unexpected archive layout, not installed")
                return False
            base = exe[: -len("exiftool(-k).exe")]
            if EXIFTOOL_DIR.exists():
                shutil.rmtree(EXIFTOOL_DIR)
            EXIFTOOL_DIR.mkdir(parents=True)
            for m in members:
                if not m.startswith(base) or m.endswith("/"):
                    continue
                rel = m[len(base):]
                if rel == "exiftool(-k).exe":
                    rel = "exiftool.exe"  # without "(-k)" it does not wait for a key press
                if ".." in Path(rel).parts:
                    continue
                out = EXIFTOOL_DIR / rel
                out.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(m) as src, open(out, "wb") as dst:
                    shutil.copyfileobj(src, dst)
    log(f"exiftool {ver}: installed in {EXIFTOOL_DIR}")
    return True


def _install_perl_exiftool(tgz, ver, log):
    """Image-ExifTool-<ver>.tar.gz -> exiftool/exiftool (the script, made executable), exiftool/lib/ and the
    README (its licence: the same terms as Perl itself). Regular files only, nothing outside its folder."""
    base = f"Image-ExifTool-{ver}/"
    with tarfile.open(tgz, "r:gz") as tf:
        members = [m for m in tf.getmembers() if m.isfile() and m.name.startswith(base)]
        names = {m.name[len(base):] for m in members}
        if "exiftool" not in names or not any(n.startswith("lib/") for n in names):
            log("exiftool: unexpected archive layout, not installed")
            return False
        if EXIFTOOL_DIR.exists():
            shutil.rmtree(EXIFTOOL_DIR)
        EXIFTOOL_DIR.mkdir(parents=True)
        for m in members:
            rel = m.name[len(base):]
            if not (rel in ("exiftool", "README") or rel.startswith("lib/")):
                continue
            if ".." in Path(rel).parts or Path(rel).is_absolute():
                continue
            out = EXIFTOOL_DIR / rel
            out.parent.mkdir(parents=True, exist_ok=True)
            with tf.extractfile(m) as src, open(out, "wb") as dst:
                shutil.copyfileobj(src, dst)
    (EXIFTOOL_DIR / "exiftool").chmod(0o755)
    log(f"exiftool {ver}: installed in {EXIFTOOL_DIR}")
    return True


def main(argv=None):
    ap = argparse.ArgumentParser(prog="birdcull setup", description=__doc__.splitlines()[0])
    ap.add_argument("--from", dest="src", help="use files from this folder when their SHA-256 is the publisher's")
    ap.add_argument("--no-exiftool", action="store_true")
    ap.add_argument("--force", action="store_true", help="get the files again even if they are already here")
    a = ap.parse_args(argv)
    ok = all([get_file(n, a.src, a.force, print) for n in FILES])
    if not a.no_exiftool:
        ok = get_exiftool(a.force, print) and ok
    print("setup complete" if ok else "setup incomplete, see the messages above")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
