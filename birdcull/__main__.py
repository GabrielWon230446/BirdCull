"""BirdCull command line.

  python -m birdcull scan   <文件夹>   分析 + 分组 + 打开确认页面
  python -m birdcull review <文件夹>   只打开确认页面（用已有结果）
  python -m birdcull regroup <文件夹>  改参数后重新分组（不重跑模型）
  python -m birdcull apply  <文件夹>   不开页面，直接应用（按 --folders 整理文件，并写 XMP 信息；--no-ratings 不写）
  python -m birdcull undo   <文件夹>   撤销最近一次应用（移动和 XMP 信息一起）
  python -m birdcull pick   <文件夹>   给锐度达到门槛的保留照片在文件名上加"_精选"（不移动；--dry-run 只列出）
  python -m birdcull unpick <文件夹>   撤销最近一次"精选"改名
  python -m birdcull unsuperpicky <文件夹>  把 SuperPicky 整理进星级/鸟种子文件夹的照片放回原位（--dry-run 只统计；不进 undo 的记录）
  python -m birdcull setup             从发布方下载模型和 ExifTool（--from <文件夹> 用校验一致的本地副本）
"""
import argparse
import sys
from pathlib import Path


def main(argv=None):
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8")
        except Exception:
            pass
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["setup"]:
        from .fetch import main as setup
        sys.exit(setup(argv[1:]))
    ap = argparse.ArgumentParser(prog="birdcull", description="按构图分组、组内留前 N% 的鸟片快速删片工具")
    ap.add_argument("cmd", choices=["scan", "review", "regroup", "apply", "undo", "pick", "unpick", "unsuperpicky"])
    ap.add_argument("folder")
    ap.add_argument("--mode", choices=["failures", "top"], dest="cull_mode",
                    help="failures＝只删废片（默认）；top＝按比例保留（每组保留 --keep 比例）")
    ap.add_argument("--keep", type=float, help="top 方式下每组保留比例，0-1，默认 0.2")
    ap.add_argument("--min-keep", type=int, help="每组至少保留几张，默认 1")
    ap.add_argument("--source", choices=["jpg", "raw"], default="jpg",
                    help="jpg＝只分析 JPG（默认）；raw＝只分析 RAW（用内嵌的 JPEG 预览），适合只拍 RAW 的情况")
    ap.add_argument("--models", help="模型文件夹（默认是 BirdCull 自己的 models 文件夹）")
    ap.add_argument("--cache", help="结果缓存目录（默认 <文件夹>/.birdcull）")
    ap.add_argument("--no-recursive", action="store_true", help="不扫描子文件夹")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--no-browser", action="store_true")
    ap.add_argument("--no-ratings", action="store_true",
                    help="apply：不写 XMP 信息（默认写，给 Lightroom 用：精选 5 星、其余保留的鸟片 3 星、其他不打星；"
                         "待删照片加“排除”旗标；鸟种和结论写成关键字）")
    ap.add_argument("--folders", choices=["none", "trash", "species", "stars", "species-stars"],
                    help="apply：文件夹整理方式。none＝不移动任何文件；trash＝只把待删移入 _待删；species＝按鸟种分文件夹"
                         "（默认）；stars＝按星级分文件夹；species-stars＝鸟种文件夹下再按星级分。设置会记在该文件夹里")
    ap.add_argument("--dry-run", action="store_true", help="pick：只列出会改名的照片，不改；unsuperpicky：只统计，不移动")
    a = ap.parse_args(argv)

    from .core import apply_moves, apply_picks, cache_dir, regroup, scan, summary, undo, undo_picks

    root = Path(a.folder).resolve()
    if not root.is_dir():
        sys.exit(f"文件夹不存在: {root}")
    cache = cache_dir(root, a.cache)
    params = {"cull_mode": a.cull_mode, "keep_ratio": a.keep, "min_keep": a.min_keep,
              "ratings": False if a.no_ratings else None,
              "folders": a.folders.replace("-", "_") if a.folders else None}

    if a.cmd == "scan":
        scan(root, cache, a.models, recursive=not a.no_recursive, source=a.source)
    if a.cmd in ("scan", "regroup"):
        print(summary(regroup(root, cache, params)))
    if a.cmd in ("scan", "review"):
        from .server import serve
        serve(root, cache, a.port, open_browser=not a.no_browser)
    elif a.cmd == "apply":
        n, errs, res = apply_moves(root, cache, params)
        print(f"已移动 {n} 个文件，写入 XMP 信息 {res.get('rated', 0)} 个文件")
        for e in errs:
            print("  错误:", e)
    elif a.cmd == "undo":
        n, errs, _ = undo(root, cache)
        print(f"已还原 {n} 个文件")
        for e in errs:
            print("  ", e)
    elif a.cmd == "pick":
        plan, done, errs, _ = apply_picks(root, cache, dry_run=a.dry_run)
        for r, s, pairs in sorted(plan, key=lambda x: -x[1]):
            print(f"  {pairs[0][0]}  锐度 {s:.0f}  （连同 {len(pairs) - 1} 个同名文件）")
        if a.dry_run:
            print(f"会标为精选 {len(plan)} 张（只是列出，没有改名）")
        else:
            print(f"已标为精选 {len(plan)} 张，改名 {len(done)} 个文件；用 unpick 可整体撤销")
        for e in errs:
            print("  错误:", e)
    elif a.cmd == "unpick":
        n, errs, _ = undo_picks(root, cache)
        print(f"已改回原名 {n} 个文件")
        for e in errs:
            print("  ", e)
    elif a.cmd == "unsuperpicky":
        from .core import restore_superpicky
        from .files import superpicky_plan
        if a.dry_run:
            plan = superpicky_plan(root)
            print(f"SuperPicky 整理进子文件夹、可以放回原位的文件：{len(plan)} 个（只是统计，没有移动）")
            for src, dst in plan[:10]:
                print(f"  {src} -> {dst}")
        else:
            n, errs = restore_superpicky(root, cache)
            print(f"已把 {n} 个文件放回原位（记录在 .birdcull/superpicky_restores，不会被 undo 撤销）")
            for e in errs:
                print("  错误:", e)


if __name__ == "__main__":
    main()
