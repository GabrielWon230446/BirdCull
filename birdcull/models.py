"""The models BirdCull runs, loaded lazily.

  yolo11l-seg.pt                          Ultralytics YOLO11 segmentation (AGPL-3.0): birds,
                                          people and animals, with outlines
  eye_locator.pth (+ .json)               BirdCull's own eye/bill heatmap model (eyenet.py)
  birdtrace_fastvit_ma36_10k.safetensors  BirdTrace species model (CC BY-NC 4.0, optional):
                                          species, and "is anything bird-like in this frame"

On AMD / Intel GPUs (DirectML) the same weights run as ONNX exports from models/onnx/ (onnxrt.py).

Weights are read from BirdCull's own models folder: models/ in a source
checkout, _internal/models in the packaged app, or a folder given with
--models / BIRDCULL_MODELS. `python -m birdcull setup` downloads the
third-party ones from their publishers.
"""
import os
from pathlib import Path

from .i18n import tr

# Ultralytics pip-installs packages at run time when it thinks one is missing (e.g. a HEIC
# plugin whenever PIL cannot identify some data). Never on a user's machine.
os.environ.setdefault("YOLO_AUTOINSTALL", "false")
os.environ.setdefault("YOLO_OFFLINE", "true")

YOLO_FILE = "yolo11l-seg.pt"
BIRDTRACE_FILE = "birdtrace_fastvit_ma36_10k.safetensors"
BIRDTRACE_CLASSES = 10480
OWN_MODEL_DIR = Path(__file__).resolve().parent.parent / "models"


def find_model_dir(explicit=None):
    """The models folder holding YOLO's weights: explicit, BIRDCULL_MODELS, or BirdCull's own."""
    candidates = [Path(explicit)] if explicit else []
    if os.environ.get("BIRDCULL_MODELS"):
        candidates.append(Path(os.environ["BIRDCULL_MODELS"]))
    candidates.append(OWN_MODEL_DIR)
    for d in candidates:
        if (d / YOLO_FILE).exists():
            return d
    raise FileNotFoundError(tr("找不到模型文件 {f}。请先运行 python -m birdcull setup 下载，或用 --models 指定模型文件夹",
                               f=YOLO_FILE))


_CHOSEN = {}


def mps_check(weights, device="mps"):
    """None when the Apple GPU (MPS) gives the CPU's answer for the eye model, else what went wrong.

    BirdCull's Mac build was tested on machines without Apple GPU access: this guards against a macOS /
    PyTorch combination whose Metal kernels compute something else (or fail), on a fixed test image."""
    import numpy as np
    import torch
    from .eyenet import EyeNet, to_input
    rng = np.random.default_rng(7)
    yy, xx = np.mgrid[0:240, 0:320]
    img = np.stack([(xx * 0.7 + yy * 0.2) % 256, (yy * 0.9) % 256, (xx * yy * 0.01) % 256], -1)
    img = np.clip(img + rng.normal(0, 25, img.shape), 0, 255).astype(np.uint8)
    net = EyeNet()
    net.load_state_dict(torch.load(str(weights), map_location="cpu", weights_only=True))
    net.eval()
    x = torch.from_numpy(to_input(img))[None]
    with torch.inference_mode():
        cpu = net(x)[0].float().numpy()
        gpu = net.to(device)(x.to(device))[0].float().cpu().numpy()
    err = float(np.abs(cpu - gpu).max())
    scale = max(float(np.abs(cpu).max()), 1e-3)
    if not np.isfinite(gpu).all() or err > 0.02 * scale:
        return f"differs from the CPU (max {err:.4f} of {scale:.4f})"
    return None


def choose_backend(model_dir=None):
    """The backend the models run on (device.Backend): CUDA, Apple's GPU, DirectML or the CPU, decided once per
    models folder.

    DirectML needs the ONNX export of the eye model, and (unless BIRDCULL_DEVICE asks for it) has to
    run that model clearly faster than the CPU: a small integrated GPU can be the slower of the two.
    Apple's GPU has to give the CPU's results for the eye model (mps_check)."""
    from .device import Backend, backend
    d = find_model_dir(model_dir)
    if d in _CHOSEN:
        return _CHOSEN[d]
    b = backend()
    if b.kind == "mps":
        from .analyze import _EYE_WEIGHTS
        try:
            why = mps_check(_EYE_WEIGHTS)
        except Exception as e:  # a Metal kernel missing or failing: run on the CPU rather than fail
            why = f"failed ({type(e).__name__}: {e})"
        if why:
            b = Backend("cpu", notes=b.notes + [f"Apple GPU: {why}, the CPU is used"])
    if b.kind == "dml":
        from . import onnxrt
        from .analyze import _EYE_WEIGHTS
        eye = onnxrt.onnx_for(_EYE_WEIGHTS)
        forced = (os.environ.get("BIRDCULL_DEVICE") or "").lower().startswith("dml")
        if eye is None:
            b = Backend("cpu", notes=b.notes + [f"{b.name}: ONNX models missing or out of date"])
        elif not forced:
            try:
                speed, gpu, cpu = onnxrt.dml_speedup(eye, b.dml_id)
            except Exception as e:  # driver problems: run on the CPU rather than fail
                b = Backend("cpu", notes=b.notes + [f"{b.name}: DirectML failed ({e})"])
            else:
                if speed < onnxrt.DML_MIN_SPEEDUP:
                    b = Backend("cpu", notes=b.notes + [
                        f"{b.name}: {gpu * 1000:.0f} ms vs CPU {cpu * 1000:.0f} ms, the CPU is used"])
    _CHOSEN[d] = b
    return b


class Models:
    """Holds every model; each one is loaded the first time it is needed."""

    def __init__(self, model_dir=None):
        self.dir = find_model_dir(model_dir)
        self.backend = choose_backend(self.dir)
        self.device = self.backend.torch_device  # the CPU under DirectML (YOLO's pre/post-processing)
        self.dml_id = self.backend.dml_id if self.backend.kind == "dml" else None
        self._yolo = None
        self._birdtrace = None
        self._bt_onnx = None
        self._eye = None
        self.on_note = None  # core.scan logs a model's fallback as it happens

    def _note(self, text):
        self.backend.notes.append(text)
        if self.on_note:
            self.on_note(text)

    def _onnx(self, source):
        """The ONNX export of a weights file when running on DirectML, else None."""
        if self.dml_id is None:
            return None
        from .onnxrt import onnx_for
        return onnx_for(Path(source))

    @property
    def yolo(self):
        if self._yolo is None:
            onnx = self._onnx(self.dir / YOLO_FILE)
            if onnx is not None:
                from .onnxrt import yolo_dml
                try:
                    self._yolo = yolo_dml(onnx, self.dml_id)
                except Exception as e:  # an Ultralytics version whose ONNX backend changed: PyTorch on the CPU
                    self._note(f"YOLO on DirectML failed, PyTorch on the CPU instead ({e})")
            if self._yolo is None:
                from ultralytics import YOLO
                self._yolo = YOLO(str(self.dir / YOLO_FILE))
        return self._yolo

    @property
    def eye_locator(self):
        """BirdCull's heatmap eye model (required: eye position, eye confidence, the eye circle)."""
        if self._eye is None:
            from .analyze import _EYE_WEIGHTS as path
            if not path.exists():
                raise FileNotFoundError(tr("找不到眼睛模型 {p}", p=path))
            onnx = self._onnx(path)
            if onnx is not None:
                from .eyenet import OnnxEyeLocator
                self._eye = OnnxEyeLocator(str(onnx), self.dml_id)
            else:
                from .eyenet import EyeLocator
                self._eye = EyeLocator(str(path), self.device)
        return self._eye

    @property
    def birdtrace(self):
        """BirdTrace (FastViT-MA36, 10,480 bird species) or None when its weights are not installed."""
        if self._birdtrace is None:
            path = self.dir / BIRDTRACE_FILE
            if not path.exists():
                self._birdtrace = False
                return None
            onnx = self._onnx(path)
            if onnx is not None:
                from .device import ort_session
                self._bt_onnx = ort_session(onnx, self.dml_id, fixed={"n": 1})
                self._birdtrace = True
                return self._birdtrace
            import timm
            import torch
            from safetensors.torch import load_file
            from timm.models.fastvit import checkpoint_filter_fn
            from timm.utils.model import reparameterize_model
            st = load_file(str(path), device="cpu")
            st = {k[len("backbone."):] if k.startswith("backbone.") else k: v for k, v in st.items()}
            m = timm.create_model("fastvit_ma36", pretrained=False, num_classes=BIRDTRACE_CLASSES)
            m.load_state_dict(checkpoint_filter_fn(st, m), strict=True)
            self._birdtrace = reparameterize_model(m.eval()).to(self.device)
            self._bt_mean = torch.tensor((0.485, 0.456, 0.406), device=self.device).view(1, 3, 1, 1)
            self._bt_std = torch.tensor((0.229, 0.224, 0.225), device=self.device).view(1, 3, 1, 1)
        return self._birdtrace or None

    def birdtrace_logits(self, rgb_square):
        """BirdTrace's 10,480 logits (numpy) for an RGB image (resized to 384), or None."""
        net = self.birdtrace
        if net is None:
            return None
        import numpy as np
        import torch
        from PIL import Image
        img = np.asarray(Image.fromarray(rgb_square).resize((384, 384), Image.BICUBIC), np.float32) / 255
        if self._bt_onnx is not None:
            x = (img - np.array((0.485, 0.456, 0.406), np.float32)) / np.array((0.229, 0.224, 0.225), np.float32)
            x = np.ascontiguousarray(x.transpose(2, 0, 1)[None], np.float32)
            return self._bt_onnx.run(None, {self._bt_onnx.get_inputs()[0].name: x})[0][0]
        x = torch.from_numpy(img.transpose(2, 0, 1)[None].copy()).to(self.device)
        with torch.inference_mode():
            return net((x - self._bt_mean) / self._bt_std)[0].float().cpu().numpy()

    def birdtrace_top5(self, rgb):
        """Sum of BirdTrace's 5 highest species probabilities on the centre square.

        Only used as a "is there anything bird-like at all" signal for frames
        where YOLO found no bird. Not a bird detector on its own: a cat can
        still score high, which is why YOLO's own subject check runs first.
        Returns None when the BirdTrace weights are not installed.
        """
        h, w = rgb.shape[:2]
        s = min(h, w)
        lg = self.birdtrace_logits(rgb[(h - s) // 2:(h - s) // 2 + s, (w - s) // 2:(w - s) // 2 + s])
        if lg is None:
            return None
        import numpy as np
        p = np.exp(lg - lg.max())
        p /= p.sum()
        return float(np.sort(p)[-5:].sum())
