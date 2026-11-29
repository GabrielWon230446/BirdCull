"""Train / evaluate the eye locator.

  python train.py train --data a.jsonl b.jsonl --out eye_locator.pth          (backbone from ImageNet)
  python train.py train --data a.jsonl b.jsonl --resume <earlier eye model .pth> --lr 3e-4 --epochs 12 --out v2.pth
  (interrupted? run the same command again with --continue: it reloads <out>.state, written after every epoch)
  python train.py eval  --data a.jsonl b.jsonl --weights eye_locator.pth

Optional, for watching a run (both off by default, so old commands behave exactly as before):
  --val-share 0.05   hold out 5% of the *train* split as a validation set (picked by hashing the
                     image name, so it is the same every run) and measure it after every epoch.
                     The test split is never looked at during training.
  --wandb <project>  log loss, learning rates, speed, gradient size and the validation metrics to
                     Weights & Biases (run `wandb login` once first, or set WANDB_MODE=offline).
                     --continue resumes the same wandb run.

Error is measured as the distance from the predicted eye to the nearest
annotated eye, divided by the bird box's long side (so 0.02 on a bird
1000 px long = 20 px). Only test-split birds with at least one visible eye
count for location error; birds without a visible eye test the "no eye"
confidence.
"""
import argparse
import hashlib
import json
import math
import os
import random
import sys
import time
from pathlib import Path

import cv2
import numpy as np
import torch
from PIL import Image
from torch.utils.data import DataLoader, Dataset

sys.path.insert(0, str(Path(__file__).parent.parent / "birdcull"))  # eyenet.py lives in the BirdCull package
from eyenet import HM, INPUT, STRIDE, EyeNet, crop_box, gaussian, peak, to_input  # noqa: E402

SIGMA = 2.0


def load_records(paths, split):
    recs = []
    for p in paths:
        base = Path(p).resolve().parent
        ex = base / "exclude.txt"  # photos that also appear in another dataset (dev/dedup_sources.py)
        skip = set(ex.read_text(encoding="utf-8").splitlines()) if ex.exists() else set()
        for line in open(p, encoding="utf-8"):
            r = json.loads(line)
            if r["split"] == split and r["image"] not in skip:
                r["image"] = str(base / r["image"])  # relative to the JSONL's folder (absolute paths pass through)
                recs.append(r)
    return recs


def split_val(recs, share):
    """Split train records into (train, validation) by hashing the image name: same split every run."""
    if share <= 0:
        return recs, []
    def is_val(r):
        h = int(hashlib.md5(("val:" + Path(r["image"]).name).encode("utf-8")).hexdigest()[:8], 16)
        return (h % 10000) < share * 10000
    val = [r for r in recs if is_val(r)]
    keep = {id(r) for r in val}
    return [r for r in recs if id(r) not in keep], val


def read_rgb(path):
    data = np.fromfile(path, np.uint8)
    img = cv2.imdecode(data, cv2.IMREAD_COLOR)
    if img is None:
        # 3 images in the Ningxia set are GIFs named .jpg; some OpenCV builds (Windows conda 4.11) cannot
        # decode GIF while the Linux wheels can, so fall back to Pillow to read the same pixels everywhere
        try:
            with Image.open(path) as im:
                return np.asarray(im.convert("RGB"))
        except Exception:
            return None
    return cv2.cvtColor(img, cv2.COLOR_BGR2RGB)


class Birds(Dataset):
    def __init__(self, recs, train, occlude=0.0):
        self.recs, self.train, self.occlude = recs, train, occlude

    def __len__(self):
        return len(self.recs)

    def __getitem__(self, i):
        r = self.recs[i]
        img = read_rgb(r["image"])
        h, w = img.shape[:2]
        x1, y1, x2, y2 = r["bbox"]
        if self.train:  # jitter the box like an imperfect detector would
            bw, bh = x2 - x1, y2 - y1
            s = random.uniform(0.9, 1.15)
            cx = (x1 + x2) / 2 + random.uniform(-0.06, 0.06) * bw
            cy = (y1 + y2) / 2 + random.uniform(-0.06, 0.06) * bh
            x1, x2 = cx - bw * s / 2, cx + bw * s / 2
            y1, y2 = cy - bh * s / 2, cy + bh * s / 2
        cx1, cy1, cx2, cy2 = crop_box((x1, y1, x2, y2), w, h)
        cw, ch = max(cx2 - cx1, 2), max(cy2 - cy1, 2)
        # crop -> INPUT square (same stretch as inference), optional rotation/flip
        M = np.array([[INPUT / cw, 0, -cx1 * INPUT / cw], [0, INPUT / ch, -cy1 * INPUT / ch]], np.float32)
        flip = False
        if self.train:
            ang = random.uniform(-25, 25) if random.random() < 0.6 else 0.0
            R = cv2.getRotationMatrix2D((INPUT / 2, INPUT / 2), ang, 1.0)
            M = (np.vstack([R, [0, 0, 1]]) @ np.vstack([M, [0, 0, 1]]))[:2].astype(np.float32)
            flip = random.random() < 0.5
            if flip:
                F = np.array([[-1, 0, INPUT], [0, 1, 0], [0, 0, 1]], np.float32)
                M = (F @ np.vstack([M, [0, 0, 1]]))[:2].astype(np.float32)
        x = cv2.warpAffine(img, M, (INPUT, INPUT), flags=cv2.INTER_AREA if not self.train else cv2.INTER_LINEAR,
                           borderMode=cv2.BORDER_REFLECT_101)
        def tf(p):
            u = M @ np.array([p[0] + 0.5, p[1] + 0.5, 1.0], np.float32)
            return u[0] / STRIDE - 0.5, u[1] / STRIDE - 0.5

        eyes, beak = list(r["eyes"]), r["beak"]
        if self.train and eyes and random.random() < self.occlude:
            eyes, beak = self.hide_eyes(x, eyes, beak, tf)
        if self.train:
            x = self.photometric(x)

        hm = np.zeros((2, HM, HM), np.float32)
        weight = np.array([1.0, 1.0 if beak else 0.0], np.float32)
        for e in eyes:
            ex, ey = tf(e)
            if -2 <= ex <= HM + 1 and -2 <= ey <= HM + 1:
                gaussian(hm[0], ex, ey, SIGMA)
        if beak:
            bx, by = tf(beak)
            gaussian(hm[1], bx, by, SIGMA)
        inp = ((x.astype(np.float32) / 255 - np.array([0.485, 0.456, 0.406], np.float32))
               / np.array([0.229, 0.224, 0.225], np.float32)).transpose(2, 0, 1)
        return torch.from_numpy(inp), torch.from_numpy(hm), torch.from_numpy(weight)

    @staticmethod
    def hide_eyes(x, eyes, beak, tf):
        """Cover some or all visible eyes with a leaf-like blob, in place; covered eyes stop being targets.

        The real data has few birds with no visible eye (backs, heads behind leaves), so the
        model rarely learns to say "no eye". The blob is either a patch of the same crop taken
        from elsewhere (leaves, sky, plumage) or a mottled green/brown fill, with a soft edge.
        """
        pts = [(e, np.array(tf(e)) * STRIDE + STRIDE / 2) for e in eyes]  # eye in input px
        hide = [p for p in pts if random.random() < 0.7] or [random.choice(pts)]
        if beak:
            d = float(np.hypot(*(np.array(tf(beak)) * STRIDE + STRIDE / 2 - hide[0][1])))
            base = float(np.clip(d * random.uniform(0.45, 0.8), 14, INPUT * 0.14))
        else:
            base = INPUT * random.uniform(0.04, 0.08)
        src = x.copy()
        for _, (u, v) in hide:
            mask = np.zeros(x.shape[:2], np.float32)
            cv2.ellipse(mask, (int(u), int(v)), (int(base), int(base * 0.8)), 0, 0, 360, 1.0, -1)  # core on the eye
            for _ in range(random.randint(1, 3)):  # irregular outline: a few overlapping lobes
                cx, cy = u + random.uniform(-0.6, 0.6) * base, v + random.uniform(-0.6, 0.6) * base
                cv2.ellipse(mask, (int(cx), int(cy)), (int(base * random.uniform(0.6, 1.3)), int(base * random.uniform(0.4, 0.9))),
                            random.uniform(0, 180), 0, 360, 1.0, -1)
            mask = cv2.GaussianBlur(mask, (0, 0), max(1.0, base * 0.08))
            mask = np.clip(mask * 1.6, 0, 1)[..., None]  # solid core: the eye itself is fully covered
            # texture from elsewhere in the same crop (leaves, sky, plumage), so the cover looks natural
            dx, dy = (random.choice([-1, 1]) * random.uniform(2.5, 5) * base for _ in range(2))
            Msh = np.float32([[1, 0, dx], [0, 1, dy]])
            fill = cv2.warpAffine(src, Msh, (INPUT, INPUT), borderMode=cv2.BORDER_REFLECT_101)
            if random.random() < 0.5:
                fill = cv2.flip(fill, 1)
            x[:] = np.clip(x * (1 - mask) + fill.astype(np.float32) * mask, 0, 255).astype(np.uint8)
        hidden = {id(e) for e, _ in hide}
        keep = [e for e, _ in pts if id(e) not in hidden]
        if beak:  # drop the beak target if a blob landed on it
            bu, bv = np.array(tf(beak)) * STRIDE + STRIDE / 2
            if any(np.hypot(bu - u, bv - v) < base * 2.0 for _, (u, v) in hide):
                beak = None
        return keep, beak

    @staticmethod
    def photometric(x):
        x = x.astype(np.float32)
        if random.random() < 0.8:  # exposure / contrast / saturation
            x = x * random.uniform(0.6, 1.4) + random.uniform(-20, 20)
            gray = x.mean(2, keepdims=True)
            x = gray + (x - gray) * random.uniform(0.6, 1.4)
        if random.random() < 0.3:  # gamma
            x = 255 * np.power(np.clip(x, 0, 255) / 255, random.uniform(0.7, 1.4))
        x = np.clip(x, 0, 255).astype(np.uint8)
        if random.random() < 0.3:  # defocus / motion softness
            x = cv2.GaussianBlur(x, (0, 0), random.uniform(0.5, 2.0))
        if random.random() < 0.25:  # a twig across the bird
            c = tuple(int(v) for v in np.random.randint(0, 255, 3))
            p1 = tuple(int(v) for v in np.random.randint(0, INPUT, 2))
            p2 = tuple(int(v) for v in np.random.randint(0, INPUT, 2))
            cv2.line(x, p1, p2, c, random.randint(3, 14))
        if random.random() < 0.2:  # sensor noise
            x = np.clip(x + np.random.normal(0, random.uniform(3, 10), x.shape), 0, 255).astype(np.uint8)
        return x


class ValBirds(Birds):
    """Validation birds: the same un-augmented crop as inference, plus what is needed to measure the
    error in image pixels like `evaluate` does: [cx1, cy1, cw, ch, long side, n_eyes, e1x, e1y, e2x, e2y,
    has_beak, bx, by]."""

    def __init__(self, recs):
        super().__init__(recs, train=False)

    def __getitem__(self, i):
        x, hm, wt = super().__getitem__(i)
        r = self.recs[i]
        with Image.open(r["image"]) as im:  # header only: the pixels were already read above
            w, h = im.size
            if im.getexif().get(274, 1) in (5, 6, 7, 8):  # cv2.imdecode (read_rgb) applies EXIF rotation
                w, h = h, w
        cx1, cy1, cx2, cy2 = crop_box(r["bbox"], w, h)
        L = max(r["bbox"][2] - r["bbox"][0], r["bbox"][3] - r["bbox"][1])
        e = (list(r["eyes"]) + [[0, 0], [0, 0]])[:2]
        b = r["beak"] or [0, 0]
        meta = [cx1, cy1, max(cx2 - cx1, 2), max(cy2 - cy1, 2), L, len(r["eyes"][:2]),
                e[0][0], e[0][1], e[1][0], e[1][1], 1.0 if r["beak"] else 0.0, b[0], b[1]]
        return x, hm, wt, torch.tensor(meta, dtype=torch.float64)


def _auc(pos, neg):
    """Chance that a random visible eye gets a higher confidence than a random no-eye bird."""
    if len(pos) == 0 or len(neg) == 0:
        return float("nan")
    allv = np.concatenate([pos, neg])
    ranks = np.argsort(np.argsort(allv)) + 1.0
    return float((ranks[:len(pos)].sum() - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg)))


@torch.inference_mode()
def validate(net, dl, dev, n_show=8):
    """Metrics on the validation birds (no augmentation) and a few pictures of predictions."""
    net.eval()
    losses, errs, beak_errs, conf_vis, conf_none, srcs, shows = [], [], [], [], [], [], []
    recs, k = dl.dataset.recs, 0
    for x, hm, wt, meta in dl:
        with torch.autocast("cuda", dtype=torch.float16):
            out = net(x.to(dev, non_blocking=True)).float()
        hm, wt = hm.to(dev), wt.to(dev)
        losses.append(float(((((out - hm) ** 2).mean((2, 3)) * wt).sum() / wt.sum() * 1000)))
        out_np, meta = out.cpu().numpy(), meta.numpy()
        for j in range(len(meta)):
            cx1, cy1, cw, ch, L, n_eyes, e1x, e1y, e2x, e2y, has_b, bx, by = meta[j]
            ex, ey, ec = peak(out_np[j, 0])
            px, py = cx1 + (ex + 0.5) * cw / HM, cy1 + (ey + 0.5) * ch / HM
            if n_eyes == 0:
                conf_none.append(ec)
            else:
                conf_vis.append(ec)
                gts = [(e1x, e1y), (e2x, e2y)][:int(n_eyes)]
                errs.append(min(math.hypot(px - gx, py - gy) for gx, gy in gts) / L)
                srcs.append(recs[k + j]["source"])
            if has_b:
                qx, qy, _ = peak(out_np[j, 1])
                beak_errs.append(math.hypot(cx1 + (qx + 0.5) * cw / HM - bx, cy1 + (qy + 0.5) * ch / HM - by) / L)
            if len(shows) < n_show and n_eyes > 0:
                shows.append(_picture(x[j], out_np[j], hm[j].cpu().numpy(), ec))
        k += len(meta)
    net.train()
    errs, cv, cn = np.array(errs), np.array(conf_vis), np.array(conf_none)
    m = {"val/loss": float(np.mean(losses)),
         "val/eye_err_median": float(np.median(errs)),
         "val/eye_err_p90": float(np.percentile(errs, 90)),
         "val/eye_within_2pct": float(np.mean(errs < 0.02)),
         "val/eye_within_5pct": float(np.mean(errs < 0.05)),
         "val/eye_miss_over_5pct": float(np.mean(errs >= 0.05)),
         "val/beak_err_median": float(np.median(beak_errs)) if beak_errs else float("nan"),
         "val/conf_visible_median": float(np.median(cv)),
         "val/visible_kept_at_0.5": float(np.mean(cv >= 0.5)),
         "val/eye_auc": _auc(cv, cn)}
    if len(cn):
        m["val/conf_noeye_median"] = float(np.median(cn))
        m["val/noeye_rejected_at_0.5"] = float(np.mean(cn < 0.5))
    for s in sorted(set(srcs)):
        e = errs[np.array(srcs) == s]
        m[f"val_by_source/{s}_within_2pct"] = float(np.mean(e < 0.02))
    return m, shows


def _picture(x, out, hm, conf):
    """Input crop with the predicted eye heatmap in red and the target heatmap in green."""
    img = (x.numpy().transpose(1, 2, 0) * np.array([0.229, 0.224, 0.225]) + np.array([0.485, 0.456, 0.406]))
    img = np.clip(img * 255, 0, 255).astype(np.uint8)
    pred = cv2.resize(np.clip(out[0], 0, 1), (INPUT, INPUT))[..., None]
    tgt = cv2.resize(np.clip(hm[0], 0, 1), (INPUT, INPUT))[..., None]
    img = img * (1 - 0.6 * np.maximum(pred, tgt)) + 0.6 * (pred * [255, 0, 0] + tgt * [0, 255, 0])
    return np.clip(img, 0, 255).astype(np.uint8), f"eye conf {conf:.2f} (red = model, green = label)"


class Log:
    """Weights & Biases logging when --wandb is given; otherwise does nothing.

    Every value is logged against `global_step` (optimizer steps), not wandb's own step counter, so a
    run resumed with --continue can log steps it had already reached before the crash.
    """

    def __init__(self, args, n_train, n_val):
        self.run = None
        if not args.wandb:
            return
        import wandb
        id_file = Path(args.out + ".wandb_id")
        run_id = id_file.read_text().strip() if (args.cont and id_file.exists()) else wandb.util.generate_id()
        id_file.write_text(run_id)
        cfg = {k: v for k, v in vars(args).items() if k not in ("wandb", "cont", "weights", "cmd")}
        cfg.update(n_train=n_train, n_val=n_val, input=INPUT, heatmap=HM, sigma=SIGMA)
        self.run = wandb.init(project=args.wandb, name=args.run_name, id=run_id, resume="allow", config=cfg)
        self.run.define_metric("global_step")
        self.run.define_metric("*", step_metric="global_step")
        self.wandb = wandb

    def __call__(self, step, values, pictures=None):
        if self.run is None:
            return
        values = dict(values, global_step=step)
        if pictures:
            values["val/examples"] = [self.wandb.Image(p, caption=c) for p, c in pictures]
        self.run.log(values)

    def finish(self):
        if self.run is not None:
            self.run.finish()


def train(args):
    dev = torch.device("cuda")
    tr = load_records(args.data, "train")
    tr, va = split_val(tr, args.val_share)
    print(f"train birds: {len(tr)}" + (f", validation birds: {len(va)}" if va else ""))
    log = Log(args, len(tr), len(va))
    vdl = (DataLoader(ValBirds(va), batch_size=64, shuffle=False, num_workers=args.workers)
           if va else None)
    net = EyeNet()
    if args.resume:  # continue from an earlier eye model (fp16 BirdCull weights are fine too)
        sd = torch.load(args.resume, map_location="cpu", weights_only=True)
        net.load_state_dict({k: v.float() if v.is_floating_point() else v for k, v in sd.items()})
        print(f"resumed from {args.resume}")
    else:
        net.load_imagenet_backbone()
        print("backbone from torchvision's ImageNet ResNet50 weights")
    net.to(dev)
    dl = DataLoader(Birds(tr, True, args.occlude), batch_size=args.batch, shuffle=True, num_workers=args.workers,
                    drop_last=True, persistent_workers=args.workers > 0)
    opt = torch.optim.AdamW([{"params": net.backbone.parameters(), "lr": args.lr * args.backbone_lr},
                             {"params": list(net.up.parameters()) + list(net.head.parameters()), "lr": args.lr}],
                            weight_decay=1e-4)
    steps = args.epochs * len(dl)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, max_lr=[args.lr * args.backbone_lr, args.lr], total_steps=steps, pct_start=0.05)
    scaler = torch.amp.GradScaler("cuda")
    state_path, first = args.out + ".state", 0
    if args.cont:  # pick up exactly where an interrupted run stopped (same command + --continue)
        st = torch.load(state_path, map_location="cpu", weights_only=False)  # our own file
        net.load_state_dict(st["net"])
        opt.load_state_dict(st["opt"])
        sched.load_state_dict(st["sched"])
        scaler.load_state_dict(st["scaler"])
        first = st["epoch"]
        print(f"continuing after epoch {first}/{args.epochs} from {state_path}")
    t0, step0 = time.time(), sched.last_epoch
    win_loss, win_n, win_t = 0.0, 0, time.time()
    for ep in range(first, args.epochs):
        net.train()
        tot = 0.0
        for x, hm, wt in dl:
            x, hm, wt = x.to(dev, non_blocking=True), hm.to(dev), wt.to(dev)
            with torch.autocast("cuda", dtype=torch.float16):
                out = net(x)
            loss = (((out.float() - hm) ** 2).mean((2, 3)) * wt).sum() / wt.sum() * 1000
            opt.zero_grad(set_to_none=True)
            scaler.scale(loss).backward()
            grad_norm = None
            if log.run is not None:  # size of the update direction; unscaling first does not change the step
                scaler.unscale_(opt)
                grad_norm = float(torch.nn.utils.clip_grad_norm_(net.parameters(), float("inf")))
            scaler.step(opt)
            scaler.update()
            sched.step()
            tot += loss.item()
            step = sched.last_epoch
            win_loss, win_n = win_loss + loss.item(), win_n + 1
            if log.run is not None and step % args.log_every == 0:
                log(step, {"train/loss": win_loss / win_n,
                           "train/grad_norm": grad_norm,
                           "train/amp_scale": scaler.get_scale(),
                           "lr/backbone": opt.param_groups[0]["lr"], "lr/head": opt.param_groups[1]["lr"],
                           "perf/birds_per_s": win_n * args.batch / (time.time() - win_t),
                           "perf/gpu_mem_gb": torch.cuda.max_memory_allocated() / 2**30,
                           "epoch": step / len(dl)})
                win_loss, win_n, win_t = 0.0, 0, time.time()
            if step % 400 == 0:
                print(f"  step {step}/{steps}  {(step - step0) * args.batch / (time.time() - t0):.0f} birds/s", flush=True)
        print(f"epoch {ep + 1}/{args.epochs}  loss {tot / len(dl):.3f}  {time.time() - t0:.0f}s", flush=True)
        values, pictures = {"train/epoch_loss": tot / len(dl), "epoch": ep + 1}, None
        if vdl is not None:
            m, pictures = validate(net, vdl, dev)
            values.update(m)
            print(f"  validation: eye within 2% {m['val/eye_within_2pct'] * 100:.1f}%, "
                  f"misses over 5% {m['val/eye_miss_over_5pct'] * 100:.2f}%, val loss {m['val/loss']:.3f}", flush=True)
        log(sched.last_epoch, values, pictures)
        win_t = time.time()  # validation time is not training speed
        # write to a temp file first, so a shutdown mid-save never leaves a broken checkpoint
        save_atomic(net.state_dict(), args.out)
        save_atomic({"net": net.state_dict(), "opt": opt.state_dict(), "sched": sched.state_dict(),
                     "scaler": scaler.state_dict(), "epoch": ep + 1}, state_path)
    print(f"saved {args.out}")
    log.finish()


def save_atomic(obj, path):
    tmp = path + ".tmp"
    torch.save(obj, tmp)
    os.replace(tmp, path)


@torch.inference_mode()
def evaluate(args):
    dev = torch.device("cuda")
    te = load_records(args.data, "test")
    net = EyeNet()
    net.load_state_dict(torch.load(args.weights, map_location="cpu", weights_only=True))
    net.to(dev).eval()
    ours, conf_vis, conf_none = [], [], []
    per_src, none_src = {}, {}
    for r in te:
        img = read_rgb(r["image"])
        h, w = img.shape[:2]
        cx1, cy1, cx2, cy2 = crop_box(r["bbox"], w, h)
        crop = np.ascontiguousarray(img[cy1:cy2, cx1:cx2])
        cw, ch = crop.shape[1], crop.shape[0]
        out = net(torch.from_numpy(to_input(crop))[None].to(dev))[0].float().cpu().numpy()
        ex, ey, ec = peak(out[0])
        px, py = cx1 + (ex + 0.5) * cw / HM, cy1 + (ey + 0.5) * ch / HM
        if not r["eyes"]:
            conf_none.append(ec)
            none_src.setdefault(r["source"], []).append(ec)
            continue
        conf_vis.append(ec)
        L = max(r["bbox"][2] - r["bbox"][0], r["bbox"][3] - r["bbox"][1])
        d = min(math.hypot(px - e[0], py - e[1]) for e in r["eyes"]) / L
        ours.append(d)
        per_src.setdefault(r["source"], []).append(d)

    def report(name, ds):
        ds = np.array(ds)
        print(f"{name:<22} n={len(ds):4d}  median {np.median(ds):.3f}  "
              f"within 2% {np.mean(ds < 0.02) * 100:5.1f}%  within 5% {np.mean(ds < 0.05) * 100:5.1f}%  "
              f"within 10% {np.mean(ds < 0.10) * 100:5.1f}%")
    print("eye location error / bird long side (test split)")
    report("BirdCull eye model", ours)
    for s, ds in per_src.items():
        report(f"  {s}", ds)
    if conf_none:
        cv, cn = np.array(conf_vis), np.array(conf_none)
        print(f"eye confidence: visible eyes median {np.median(cv):.2f}, birds with no visible eye median {np.median(cn):.2f}"
              f" (n={len(cn)})")
        for t in (0.3, 0.4, 0.5, 0.6, 0.7):
            print(f"  threshold {t:.1f}: keeps {np.mean(cv >= t) * 100:5.1f}% of visible eyes, "
                  f"rejects {np.mean(cn < t) * 100:5.1f}% of no-eye birds")
        for s, cs in none_src.items():
            print(f"  no-eye birds from {s}: n={len(cs)}, rejected at 0.3: {np.mean(np.array(cs) < 0.3) * 100:5.1f}%")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["train", "eval"])
    ap.add_argument("--data", nargs="+", required=True)
    ap.add_argument("--backbone-lr", type=float, default=1.0,
                    help="backbone learning rate as a share of --lr (v1/v2 used 0.3)")
    ap.add_argument("--resume", help="start from an earlier eye model instead of ImageNet weights")
    ap.add_argument("--continue", dest="cont", action="store_true",
                    help="resume an interrupted run from <out>.state (optimizer and schedule included)")
    ap.add_argument("--out", default="eye_locator.pth")
    ap.add_argument("--weights")
    ap.add_argument("--epochs", type=int, default=60)
    ap.add_argument("--batch", type=int, default=32)
    ap.add_argument("--lr", type=float, default=1e-3)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--occlude", type=float, default=0.0,
                    help="share of training birds whose eyes get covered by a synthetic leaf (taught as 'no eye')")
    ap.add_argument("--val-share", type=float, default=0.0,
                    help="hold out this share of the train split as a validation set, measured every epoch")
    ap.add_argument("--wandb", metavar="PROJECT", help="log the run to this Weights & Biases project")
    ap.add_argument("--run-name", help="name of the wandb run (default: wandb picks one)")
    ap.add_argument("--log-every", type=int, default=50, help="log training values every N steps (wandb)")
    a = ap.parse_args()
    train(a) if a.cmd == "train" else evaluate(a)
