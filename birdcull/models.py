"""The models BirdCull runs, loaded lazily.

  yolo11l-seg.pt                          Ultralytics YOLO11 segmentation (AGPL-3.0): birds,
                                          people and animals, with outlines
  eye_locator.pth (+ .json)               BirdCull's own eye/bill heatmap model (eyenet.py)
  birdtrace_fastvit_ma36_10k.safetensors  BirdTrace species model (CC BY-NC 4.0, optional):
                                          species, and "is anything bird-like in this frame"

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


class Models:
    """Holds every model; each one is loaded the first time it is needed."""

    def __init__(self, model_dir=None):
        from .device import best_device
        self.dir = find_model_dir(model_dir)
        self.device = best_device()
        self._yolo = None
        self._birdtrace = None
        self._eye = None

    @property
    def yolo(self):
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
