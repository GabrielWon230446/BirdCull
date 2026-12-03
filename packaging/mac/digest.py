"""A compact, comparable digest of an analysed folder, to check that two builds (Windows / macOS, GPU / CPU)
reached the same results on the same photos.

  python packaging/mac/digest.py --scan <photo folder> jpg|raw     analyse it (BIRDCULL_DEVICE picks the device)
  python packaging/mac/digest.py <photo folder> [--region CN] > digest.json
  python packaging/mac/digest.py --compare a.json b.json

Per photo: status, decision, group, species folder, pick, the bird box, eye position and sharpness.
--compare prints the differences: decisions, groups and species must match exactly; numbers within a
tolerance (CPU and GPU kernels round differently).
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))

NUM_TOL = {"bird_sharp": 8.0, "eye_sharp": 8.0, "eye_conf": 0.03, "species_p": 0.03}
PX_TOL = 0.01  # box and eye positions, as frame fractions


def digest(folder, region=None):
    from birdcull.core import cache_dir, regroup
    root = Path(folder)
    cache = cache_dir(root)
    if region is not None:
        p = cache / "params.json"
        params = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
        params["region"] = region
        p.write_text(json.dumps(params), encoding="utf-8")
    res = regroup(root, cache)
    group_of = {rid: gi for gi, g in enumerate(res.get("groups", [])) for rid in g["members"]}
    out = {}
    for r in res["records"]:
        sp = r.get("sp") or []
        out[Path(r["path"]).name] = {
            "status": r.get("status"), "decision": r.get("decision"), "group": group_of.get(r["id"]),
            "keep_dir": r.get("keep_dir"), "pick": bool(r.get("pick")), "eye_ok": r.get("eye_ok"),
            "bbox": [round(v, 4) for v in r["bbox"]] if r.get("bbox") else None,  # frame fractions
            "eye": r["head"][:2] if r.get("head") else None,  # eye circle centre, as frame fractions
            "bird_sharp": r.get("bird_sharp"), "eye_sharp": r.get("eye_sharp"), "eye_conf": r.get("eye_vis"),
            "species": sp[0][0] if sp else None, "species_p": round(sp[0][1], 4) if sp else None,
        }
    return out


def compare(a, b):
    bad = []
    for name in sorted(set(a) | set(b)):
        x, y = a.get(name), b.get(name)
        if x is None or y is None:
            bad.append(f"{name}: only in {'second' if x is None else 'first'}")
            continue
        for k in ("status", "decision", "keep_dir", "pick", "eye_ok", "species"):
            if x.get(k) != y.get(k):
                bad.append(f"{name}: {k} {x.get(k)!r} vs {y.get(k)!r}")
        for k, tol in NUM_TOL.items():
            u, v = x.get(k), y.get(k)
            if (u is None) != (v is None) or (u is not None and abs(u - v) > tol):
                bad.append(f"{name}: {k} {u} vs {v}")
        for k in ("bbox", "eye"):
            u, v = x.get(k), y.get(k)
            if (u is None) != (v is None) or (u and max(abs(p - q) for p, q in zip(u, v)) > PX_TOL):
                bad.append(f"{name}: {k} {u} vs {v}")
    # the same photos together in a group (group numbers themselves may be ordered differently)
    def parts(d):
        g = {}
        for n, r in d.items():
            g.setdefault(r.get("group"), set()).add(n)
        return sorted(sorted(s) for k, s in g.items() if k is not None)
    if parts(a) != parts(b):
        bad.append(f"groups differ: {parts(a)} vs {parts(b)}")
    return bad


def scan(folder, source):
    import time
    from birdcull.core import cache_dir, scan as run
    from birdcull.models import choose_backend
    root = Path(folder)
    t = time.time()
    run(root, cache_dir(root), log=lambda s: print("  " + s, flush=True), source=source)
    b = choose_backend()
    print(f"{root.name}: {b}{''.join('; ' + n for n in b.notes)}, {time.time() - t:.1f} s", flush=True)


def main():
    if sys.argv[1] == "--scan":
        scan(sys.argv[2], sys.argv[3])
        return 0
    if sys.argv[1] == "--compare":
        a, b = (json.loads(Path(p).read_text(encoding="utf-8")) for p in sys.argv[2:4])
        bad = compare(a, b)
        print("\n".join(bad) if bad else f"same results for {len(a)} photos")
        return 1 if bad else 0
    region = sys.argv[sys.argv.index("--region") + 1] if "--region" in sys.argv else None
    print(json.dumps(digest(sys.argv[1], region), ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
