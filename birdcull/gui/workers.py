"""Background threads, so the window never freezes while models run or files move."""
import threading
import traceback
from pathlib import Path

from PySide6.QtCore import QThread, Signal

from ..i18n import tr

_TORCH_LOCK = threading.Lock()


def import_torch():
    """First import of torch from one thread at a time: two threads importing it at once can deadlock on Windows."""
    with _TORCH_LOCK:
        import torch
    return torch


class ScanWorker(QThread):
    """Analyse a folder (only new/changed photos), then group and decide."""
    progress = Signal(int, int)
    log = Signal(str)
    photo = Signal(object, object, object)  # (record, downscaled RGB, sharpness overlay or None): live view
    tally = Signal(object)  # {status: photos analysed so far}: live view
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, root: Path, source: str, params: dict, restore_superpicky=False):
        super().__init__()
        self.root, self.source, self.params = root, source, params
        self.restore_superpicky = restore_superpicky

    def run(self):
        try:
            from ..core import cache_dir, regroup, restore_superpicky, scan
            cache = cache_dir(self.root)
            if self.restore_superpicky:
                self.log.emit(tr("正在把 SuperPicky 整理过的照片放回原位…"))
                n, errs = restore_superpicky(self.root, cache)
                self.log.emit(tr("已放回 {n} 个文件", n=n) + (tr("；{k} 个出错，例如 {e}", k=len(errs), e=errs[0]) if errs else ""))
            import_torch()
            scan(self.root, cache, source=self.source, log=self.log.emit,
                 progress=lambda d, t: self.progress.emit(d, t), preview=self._preview)
            self.log.emit(tr("正在分组…"))
            self.done.emit(regroup(self.root, cache, self.params))
        except FileNotFoundError as e:
            self.failed.emit(str(e))
        except Exception:
            self.failed.emit(traceback.format_exc(limit=6))

    PREVIEW_GAP = 0.5  # s: show at most two photos a second, so the preview costs the scan little

    def _preview(self, rec, rgb):
        """The photo just analysed, downscaled here (not on the UI thread), plus where it is in focus
        when the camera recorded no AF point. Skipped while the last one is still fresh."""
        import time
        import cv2
        import numpy as np
        from .viewer import sharpness_overlay
        st = rec.get("status")
        key = st if st in ("bird", "subject", "not_bird") else "unsure"
        self._tally = getattr(self, "_tally", {})
        self._tally[key] = self._tally.get(key, 0) + 1
        now = time.time()
        if now - getattr(self, "_last_preview", 0) < self.PREVIEW_GAP:
            return
        self.tally.emit(dict(self._tally))
        h, w = rgb.shape[:2]
        s = 1280 / max(h, w)
        small = cv2.resize(rgb, (int(w * s), int(h * s)), interpolation=cv2.INTER_AREA) if s < 1 else rgb
        small = np.ascontiguousarray(small)
        peak = sharpness_overlay(rgb) if rec.get("status") in ("bird", "subject") and not rec.get("focus") else None
        self.photo.emit(dict(rec), small, peak)
        self._last_preview = time.time()


class TaskWorker(QThread):
    """Run fn(*args) off the UI thread; emits its return value."""
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, fn, *args):
        super().__init__()
        self.fn, self.args = fn, args

    def run(self):
        try:
            self.done.emit(self.fn(*self.args))
        except Exception:
            self.failed.emit(traceback.format_exc(limit=6))


class DeviceProbe(QThread):
    """Which device the models will use (imports torch, so not on the UI thread)."""
    done = Signal(str)

    def run(self):
        try:
            import_torch()
            from ..models import choose_backend
            b = choose_backend()  # may time the GPU against the CPU (a second or two)
            if b.kind == "cuda":
                self.done.emit(tr("GPU：{name}", name=b.name))
            elif b.kind == "mps":
                self.done.emit(tr("GPU：Apple 芯片（Metal）"))
            elif b.kind == "dml":
                self.done.emit(tr("GPU（DirectML）：{name}", name=b.name))
            elif any(n.startswith("Apple GPU") for n in b.notes):
                self.done.emit(tr("CPU · Apple 芯片的 GPU 未通过运算校验，因此使用处理器"))
            elif any("ms vs CPU" in n for n in b.notes):
                self.done.emit(tr("CPU · 这台电脑的显卡比处理器慢，因此使用处理器"))
            else:
                self.done.emit(tr("CPU · 未检测到可用的显卡，分析速度会明显降低"))
        except Exception as e:
            self.done.emit(tr("无法检测：{e}", e=e))
