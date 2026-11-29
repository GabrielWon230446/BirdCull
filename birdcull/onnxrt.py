"""Running BirdCull's models with ONNX Runtime + DirectML (AMD, Intel and other DirectX 12 GPUs).

The ONNX files are exports of the very same weights (tools/export_onnx.py writes them to
models/onnx/ with a manifest.json holding each source file's SHA-256). A file whose source weights
changed since the export is not used: that model then runs with PyTorch on the CPU instead.

DirectML is slow on inputs whose size is only known at run time (YOLO's letterboxed image: about
100 ms a call on an RTX 5070 Ti, against 22-32 ms once the size is fixed), so YOLO gets one session
per input size, created on first use with that size pinned (ShapeSessions). A folder of photos
needs 2-6 sizes (640 / 1024 / 2048 px, landscape and portrait).
"""
import hashlib
import json
import time
from collections import OrderedDict
from pathlib import Path

ONNX_SUBDIR = "onnx"
MANIFEST = "manifest.json"
ONNX_FILES = {  # source weights -> ONNX export
    "yolo11l-seg.pt": "yolo11l-seg.onnx",
    "eye_locator.pth": "eye_locator.onnx",
    "birdtrace_fastvit_ma36_10k.safetensors": "birdtrace_fastvit_ma36_10k.onnx",
}
MAX_SHAPES = 6          # YOLO sessions kept (one per input size), least recently used dropped
DML_MIN_SPEEDUP = 1.4   # use the GPU only when it runs the eye model at least this much faster than the CPU


def sha256(path, chunk=1 << 22):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(chunk), b""):
            h.update(b)
    return h.hexdigest()


def onnx_for(source: Path):
    """The ONNX export of source (a weights file), or None when missing or exported from other weights."""
    d = source.parent / ONNX_SUBDIR
    name = ONNX_FILES.get(source.name)
    if not name or not (d / name).exists() or not source.exists():
        return None
    try:
        entry = json.loads((d / MANIFEST).read_text(encoding="utf-8")).get(name, {})
    except (OSError, ValueError):
        return None
    if entry.get("source_sha256") != sha256(source):
        return None
    return d / name


class ShapeSessions:
    """Looks like an onnxruntime.InferenceSession to Ultralytics; runs each input size on its own
    DirectML session with that size fixed (free-dimension overrides)."""

    def __init__(self, path, dml_id, meta_session):
        self.path, self.dml_id, self.meta = str(path), dml_id, meta_session
        inp = meta_session.get_inputs()[0]
        self.dims = list(inp.shape)  # e.g. ['batch', 3, 'height', 'width']
        self.sessions = OrderedDict()
        self.runs = 0
        self.created = []  # (shape, seconds to create), for the log / tests

    def _session(self, shape):
        key = tuple(shape)
        s = self.sessions.get(key)
        if s is not None:
            self.sessions.move_to_end(key)
            return s
        from .device import ort_session
        fixed = {d: int(n) for d, n in zip(self.dims, shape) if isinstance(d, str)}
        t = time.perf_counter()
        s = ort_session(self.path, self.dml_id, fixed=fixed)
        self.created.append((key, round(time.perf_counter() - t, 2)))
        self.sessions[key] = s
        while len(self.sessions) > MAX_SHAPES:
            self.sessions.popitem(last=False)
        return s

    def run(self, output_names, feed, run_options=None):
        self.runs += 1
        (name, x), = feed.items()
        return self._session(x.shape).run(output_names, feed, run_options)

    def get_providers(self):
        return ["DmlExecutionProvider", "CPUExecutionProvider"]

    def __getattr__(self, item):  # get_inputs, get_outputs, get_modelmeta, ...
        return getattr(self.meta, item)


def yolo_dml(path, dml_id):
    """Ultralytics YOLO on the ONNX export, with DirectML sessions (ShapeSessions).

    Ultralytics' ONNX backend only picks CUDA / CoreML / Vitis AI / Windows ML providers itself, so
    onnxruntime.InferenceSession is swapped while it builds its session (inside this function only).
    Raises when Ultralytics did not end up running through ShapeSessions."""
    import os

    import numpy as np
    import onnxruntime as ort
    # Ultralytics looks for a package named "onnxruntime" (this one is "onnxruntime-directml") and, unless told
    # not to, pip-installs the CPU build over it
    os.environ["YOLO_AUTOINSTALL"] = "false"
    from ultralytics import YOLO
    made = []
    original = ort.InferenceSession

    def build(weight, sess_options=None, providers=None, **kw):
        ort.InferenceSession = original  # one call only: ShapeSessions' own sessions must be real ones
        so = ort.SessionOptions()
        so.log_severity_level = 3
        meta = original(str(weight), so, providers=["CPUExecutionProvider"])  # shapes and metadata only
        made.append(ShapeSessions(weight, dml_id, meta))
        return made[-1]

    ort.InferenceSession = build
    try:
        model = YOLO(str(path), task="segment")
        model.predict(np.zeros((448, 640, 3), np.uint8), imgsz=640, device="cpu", verbose=False)  # builds the session
    finally:
        ort.InferenceSession = original
    if not made or made[-1].runs == 0:
        raise RuntimeError("Ultralytics did not use the DirectML session")
    model.birdcull_sessions = made[-1]
    return model


def dml_speedup(eye_onnx, dml_id, n=5):
    """How many times faster DirectML runs the eye model than the CPU (ONNX Runtime both times).

    A small integrated GPU can be slower than the processor: an AMD Radeon 610M (2 compute units)
    took 119 ms where the Ryzen 9 8940HX's cores took 42 ms."""
    import numpy as np
    from .device import ort_session
    x = np.random.default_rng(0).standard_normal((1, 3, 384, 384)).astype(np.float32)

    def timed(s):
        name = s.get_inputs()[0].name
        for _ in range(2):
            s.run(None, {name: x})
        ts = []
        for _ in range(n):
            t = time.perf_counter()
            s.run(None, {name: x})
            ts.append(time.perf_counter() - t)
        return float(np.median(ts))

    gpu = timed(ort_session(eye_onnx, dml_id, fixed={"n": 1}))
    cpu = timed(ort_session(eye_onnx, None))
    return cpu / gpu, gpu, cpu
