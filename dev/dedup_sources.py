"""Find the same photo in more than one eye-training dataset and write an exclude list.

Each JSONL picks its test split by hashing the file name, so a photo that
appears in two datasets under different names can land in train in one and
test in the other, which would flatter the test score.

1. Candidates: 64-bit difference hash of a tiny grayscale thumbnail, pairs
   from different sources within --bits bits.
2. Confirmed: correlation of 64x64 log-brightness thumbnails >= --corr.
   (On the 2026-11 data the two groups separate cleanly: candidates are
   either < 0.9 or >= 0.98.)
3. Which copy to drop, so the test set used for v1/v2 stays the same:
   - one copy from CUB (added for v3) -> drop the CUB copy;
   - otherwise, splits differ -> drop the train copy;
   - otherwise keep both (same split, harmless).

Writes <jsonl folder>/exclude.txt (one JSONL "image" value per line, which
train.py skips; also lists images that cannot be decoded) and the confirmed
pairs to --out.

  python dev/dedup_sources.py a.jsonl b.jsonl ... --out dups.json
"""
import argparse
import json
from collections import Counter
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image


def dhash(path):
    try:
        with Image.open(path) as im:
            im.draft("L", (64, 64))
            a = np.asarray(im.convert("L").resize((9, 8), Image.BILINEAR), np.int16)
    except Exception:
        return None
    bits = (a[:, 1:] > a[:, :-1]).flatten()
    return int("".join("1" if b else "0" for b in bits), 2)


def thumb(path):
    with Image.open(path) as im:
        im.draft("L", (128, 128))
        a = np.asarray(im.convert("L").resize((64, 64), Image.BILINEAR), np.float32)
    a = np.log1p(a)
    a -= a.mean()
    return a / (np.linalg.norm(a) + 1e-6)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("data", nargs="+")
    ap.add_argument("--out", required=True)
    ap.add_argument("--bits", type=int, default=4)
    ap.add_argument("--corr", type=float, default=0.95)
    args = ap.parse_args()
    folders = {Path(f).resolve().parent for f in args.data}
    if len(folders) != 1:
        raise SystemExit("put all JSONL files in one folder (exclude.txt is written next to them)")
    folder = folders.pop()
    imgs = {}  # absolute path -> (source, split, value of "image" in the JSONL)
    for f in args.data:
        for line in open(f, encoding="utf-8"):
            r = json.loads(line)
            imgs.setdefault(str(folder / r["image"]), (r["source"], r["split"], r["image"]))
    paths = list(imgs)
    with ThreadPoolExecutor(8) as ex:
        hashes = list(ex.map(dhash, paths, chunksize=64))
    # two hashes within 4 bits share at least one of their four 16-bit quarters exactly
    buckets = defaultdict(list)
    for i, h in enumerate(hashes):
        if h is not None:
            for q in range(4):
                buckets[(q, (h >> (16 * q)) & 0xFFFF)].append(i)
    cand = set()
    for idx in buckets.values():
        for a in range(len(idx)):
            for b in range(a + 1, len(idx)):
                i, j = idx[a], idx[b]
                if imgs[paths[i]][0] != imgs[paths[j]][0] and bin(hashes[i] ^ hashes[j]).count("1") <= args.bits:
                    cand.add((min(i, j), max(i, j)))
    confirmed, exclude = [], set()
    for i, j in sorted(cand):
        try:
            c = float((thumb(paths[i]) * thumb(paths[j])).sum())
        except Exception:
            continue
        if c < args.corr:
            continue
        a, b = imgs[paths[i]], imgs[paths[j]]
        if a[0] == "cub" or b[0] == "cub":
            drop = a if a[0] == "cub" else b
        elif a[1] != b[1]:
            drop = a if a[1] == "train" else b
        else:
            drop = None
        if drop:
            exclude.add(drop[2])
        confirmed.append({"a": a[2], "a_src": a[:2], "b": b[2], "b_src": b[:2], "corr": round(c, 4),
                          "dropped": drop[2] if drop else None})
    unreadable = [imgs[p][2] for p, h in zip(paths, hashes) if h is None]
    exclude.update(unreadable)  # broken files in the dataset itself (6 in Ningxia); training would crash on them
    json.dump(confirmed, open(args.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    with open(folder / "exclude.txt", "w", encoding="utf-8", newline="\n") as fo:
        fo.writelines(p + "\n" for p in sorted(exclude))
    print(f"images {len(paths)}, unreadable {sum(h is None for h in hashes)}, "
          f"candidates {len(cand)}, confirmed duplicates {len(confirmed)}, excluded {len(exclude)}")
    for k, v in sorted(Counter((d["a_src"][0], d["b_src"][0], d["a_src"][1] != d["b_src"][1]) for d in confirmed).items()):
        print(f"  {k[0]} ~ {k[1]}{'  (train/test cross)' if k[2] else ''}: {v}")
    for p in unreadable:
        print("  unreadable (excluded):", p)


if __name__ == "__main__":
    main()
