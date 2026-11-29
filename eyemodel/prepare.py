"""Convert eye/beak annotations into one JSONL file.

One line per bird:
  {"image": path relative to the JSONL file's folder (so the whole data folder can be copied to another machine), "bbox": [x1, y1, x2, y2], "eyes": [[x, y], ...],
   "beak": [x, y] or null, "source": "...", "split": "train" | "test"}

Left and right eye are merged into "eyes" (0, 1 or 2 points). The split is
fixed by hashing the image name, so re-running gives the same test set.

  python prepare.py pascal  <Annotations_Part dir> <VOC JPEGImages dir> <out.jsonl>
  python prepare.py ningxia <dir with labels/ and images/> <out.jsonl>
  python prepare.py nabirds <extracted nabirds/ dir> <out.jsonl>
  python prepare.py cub     <extracted CUB_200_2011/ dir> <out.jsonl>
"""
import hashlib
import os
import json
import sys
from pathlib import Path

import numpy as np

TEST_SHARE = 0.15


def split_of(name):
    h = int(hashlib.md5(name.encode("utf-8")).hexdigest()[:8], 16)
    return "test" if (h % 1000) < TEST_SHARE * 1000 else "train"


def _rel(img, out):
    """Image path as written to the JSONL: relative to the JSONL's folder, forward slashes."""
    return os.path.relpath(Path(img).resolve(), Path(out).resolve().parent).replace(os.sep, "/")


def _centroid(mask):
    ys, xs = np.nonzero(mask)
    return [float(xs.mean()), float(ys.mean())] if xs.size else None


def pascal(ann_dir, img_dir, out):
    import scipy.io as sio
    n = 0
    with open(out, "w", encoding="utf-8", newline="\n") as fo:
        for f in sorted(Path(ann_dir).glob("*.mat")):
            a = sio.loadmat(str(f), squeeze_me=True, struct_as_record=False)["anno"]
            objs = a.objects if hasattr(a.objects, "__len__") else [a.objects]
            img = Path(img_dir) / (f.stem + ".jpg")
            if not img.exists():
                continue
            for o in objs:
                if getattr(o, "class") != "bird":
                    continue
                ys, xs = np.nonzero(o.mask)
                if xs.size == 0 or max(np.ptp(xs), np.ptp(ys)) < 40:
                    continue
                parts = o.parts if hasattr(o.parts, "__len__") else (
                    [o.parts] if hasattr(o.parts, "part_name") else [])
                eyes, beak_mask = [], None
                for p in parts:
                    if p.part_name in ("leye", "reye"):
                        c = _centroid(p.mask)
                        if c:
                            eyes.append(c)
                    elif p.part_name == "beak":
                        beak_mask = p.mask
                beak = None
                if beak_mask is not None and beak_mask.any():
                    by, bx = np.nonzero(beak_mask)
                    if eyes:  # beak tip = beak pixel farthest from the eye
                        e = np.array(eyes).mean(0)
                        i = int(np.argmax((bx - e[0]) ** 2 + (by - e[1]) ** 2))
                        beak = [float(bx[i]), float(by[i])]
                    else:
                        beak = [float(bx.mean()), float(by.mean())]
                rec = {"image": _rel(img, out), "bbox": [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())],
                       "eyes": eyes, "beak": beak, "source": "pascal_part", "split": split_of(f.stem)}
                fo.write(json.dumps(rec) + "\n")
                n += 1
    print(f"pascal_part: {n} birds -> {out}")


def ningxia(root, out):
    """Ningxia wild birds 2020-2021 (CUB layout; boxes are x1 y1 x2 y2).

    Parts: 2 = beak ("besk" in parts.txt), 7 = left eye, 11 = right eye.
    A few lines are garbled with repeated ids, so the last 5 fields are used.
    """
    root = Path(root)
    lab = root / "labels"
    images = {}
    for line in (lab / "images.txt").read_text(encoding="utf-8").splitlines():
        i, rel = line.split(" ", 1)
        images[i] = rel.strip()
    boxes = {}
    for line in (lab / "bounding_boxes" / "bounding_boxes.txt").read_text().splitlines():
        t = line.split()
        if len(t) >= 5:
            boxes[t[-5]] = [float(v) for v in t[-4:]]
    parts = {}
    for line in (lab / "parts" / "part_locs.txt").read_text().splitlines():
        t = line.split()
        if len(t) >= 5:
            i, p, x, y, v = t[-5:]
            parts.setdefault(i, {})[int(p)] = (float(x), float(y), int(float(v)))
    n = 0
    with open(out, "w", encoding="utf-8", newline="\n") as fo:
        for i, rel in images.items():
            b = boxes.get(i)
            pr = parts.get(i, {})
            if not b or b[2] <= b[0] or b[3] <= b[1] or max(b[2] - b[0], b[3] - b[1]) < 40:
                continue
            eyes = [[x, y] for p in (7, 11) for (x, y, v) in [pr.get(p, (0, 0, 0))] if v]
            bx, by, bv = pr.get(2, (0, 0, 0))
            rec = {"image": _rel(root / "images" / rel, out), "bbox": b, "eyes": eyes,
                   "beak": [bx, by] if bv else None, "source": "ningxia", "split": split_of(rel)}
            fo.write(json.dumps(rec, ensure_ascii=False) + "\n")
            n += 1
    print(f"ningxia: {n} birds -> {out}")


def nabirds(root, out):
    """NABirds (Cornell Lab, 48,562 photos, one bird each).

    Boxes are x y w h. Parts: 0 = bill, 3 = left eye, 4 = right eye (x y visible).
    BirdGaze's NABirds labels are identical to these, so BirdGaze adds nothing here.
    """
    root = Path(root)
    path = dict(line.split() for line in open(root / "images.txt", encoding="utf-8"))
    boxes = {}
    for line in open(root / "bounding_boxes.txt", encoding="utf-8"):
        i, x, y, w, h = line.split()
        boxes[i] = [float(x), float(y), float(x) + float(w), float(y) + float(h)]
    parts = {}
    for line in open(root / "parts" / "part_locs.txt", encoding="utf-8"):
        i, p, x, y, v = line.split()
        parts.setdefault(i, {})[int(p)] = (float(x), float(y), int(v))
    n = 0
    with open(out, "w", encoding="utf-8", newline="\n") as fo:
        for i, rel in path.items():
            b = boxes.get(i)
            if not b or max(b[2] - b[0], b[3] - b[1]) < 40:
                continue
            pr = parts.get(i, {})
            eyes = [[x, y] for p in (3, 4) for (x, y, v) in [pr.get(p, (0, 0, 0))] if v]
            bx, by, bv = pr.get(0, (0, 0, 0))
            rec = {"image": _rel(root / "images" / rel, out), "bbox": b, "eyes": eyes,
                   "beak": [bx, by] if bv else None, "source": "nabirds", "split": split_of(rel)}
            fo.write(json.dumps(rec) + "\n")
            n += 1
    print(f"nabirds: {n} birds -> {out}")


def cub(root, out):
    """CUB-200-2011 (Caltech, 11,788 photos, one bird each).

    Same file layout as NABirds; boxes are x y w h.
    Parts: 2 = beak, 7 = left eye, 11 = right eye (x y visible).
    """
    root = Path(root)
    path = dict(line.split() for line in open(root / "images.txt", encoding="utf-8"))
    boxes = {}
    for line in open(root / "bounding_boxes.txt", encoding="utf-8"):
        i, x, y, w, h = line.split()
        boxes[i] = [float(x), float(y), float(x) + float(w), float(y) + float(h)]
    parts = {}
    for line in open(root / "parts" / "part_locs.txt", encoding="utf-8"):
        i, p, x, y, v = line.split()
        parts.setdefault(i, {})[int(p)] = (float(x), float(y), int(float(v)))
    n = 0
    with open(out, "w", encoding="utf-8", newline="\n") as fo:
        for i, rel in path.items():
            b = boxes.get(i)
            if not b or max(b[2] - b[0], b[3] - b[1]) < 40:
                continue
            pr = parts.get(i, {})
            eyes = [[x, y] for p in (7, 11) for (x, y, v) in [pr.get(p, (0, 0, 0))] if v]
            bx, by, bv = pr.get(2, (0, 0, 0))
            rec = {"image": _rel(root / "images" / rel, out), "bbox": b, "eyes": eyes,
                   "beak": [bx, by] if bv else None, "source": "cub", "split": split_of(rel)}
            fo.write(json.dumps(rec) + "\n")
            n += 1
    print(f"cub: {n} birds -> {out}")


if __name__ == "__main__":
    kind = sys.argv[1]
    if kind == "pascal":
        pascal(sys.argv[2], sys.argv[3], sys.argv[4])
    elif kind == "ningxia":
        ningxia(sys.argv[2], sys.argv[3])
    elif kind == "nabirds":
        nabirds(sys.argv[2], sys.argv[3])
    elif kind == "cub":
        cub(sys.argv[2], sys.argv[3])
    else:
        sys.exit(f"unknown source {kind}")
