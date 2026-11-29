"""Export BirdCull's models to ONNX for the DirectML backend (AMD / Intel GPUs): models/onnx/.

Build-time only (needs the `onnx` package, which the app itself does not):
    python tools/export_onnx.py [models folder]

Writes yolo11l-seg.onnx, eye_locator.onnx, birdtrace_fastvit_ma36_10k.onnx (fp32, opset 17) and
manifest.json with each source file's SHA-256: the app ignores an export whose source weights
changed since (a new eye model, say), so re-run this whenever a weights file is replaced.
Exporting takes a few seconds; the files total about 470 MB.
"""
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("YOLO_AUTOINSTALL", "false")
os.environ.setdefault("YOLO_OFFLINE", "true")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import torch  # noqa: E402

from birdcull.onnxrt import MANIFEST, ONNX_FILES, ONNX_SUBDIR, sha256  # noqa: E402

OPSET = 17


def export_eye(src, dst):
    from birdcull.eyenet import EyeNet
    net = EyeNet()
    net.load_state_dict(torch.load(src, map_location="cpu", weights_only=True))
    torch.onnx.export(net.float().eval(), torch.zeros(1, 3, 384, 384), str(dst), opset_version=OPSET,
                      input_names=["x"], output_names=["heatmaps"], dynamic_axes={"x": {0: "n"}, "heatmaps": {0: "n"}})


def export_birdtrace(src, dst):
    import timm
    from safetensors.torch import load_file
    from timm.models.fastvit import checkpoint_filter_fn
    from timm.utils.model import reparameterize_model
    from birdcull.models import BIRDTRACE_CLASSES
    st = load_file(str(src), device="cpu")
    st = {k[len("backbone."):] if k.startswith("backbone.") else k: v for k, v in st.items()}
    m = timm.create_model("fastvit_ma36", pretrained=False, num_classes=BIRDTRACE_CLASSES)
    m.load_state_dict(checkpoint_filter_fn(st, m), strict=True)
    m = reparameterize_model(m.eval()).float().eval()
    torch.onnx.export(m, torch.zeros(1, 3, 384, 384), str(dst), opset_version=OPSET,
                      input_names=["x"], output_names=["logits"], dynamic_axes={"x": {0: "n"}, "logits": {0: "n"}})


def export_yolo(src, dst):
    """Ultralytics' own exporter (keeps the class names, task and stride it reads back), dynamic input size."""
    from ultralytics import YOLO
    with tempfile.TemporaryDirectory() as tmp:  # it writes next to the .pt
        pt = Path(tmp) / src.name
        shutil.copy2(src, pt)
        out = YOLO(str(pt)).export(format="onnx", dynamic=True, simplify=False, opset=OPSET, imgsz=1024, verbose=False)
        shutil.move(out, dst)


def main():
    models = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "models"
    from birdcull.analyze import _EYE_WEIGHTS
    out = models / ONNX_SUBDIR
    out.mkdir(exist_ok=True)
    jobs = [(models / "yolo11l-seg.pt", export_yolo), (Path(_EYE_WEIGHTS) if len(sys.argv) <= 1 else models / "eye_locator.pth", export_eye),
            (models / "birdtrace_fastvit_ma36_10k.safetensors", export_birdtrace)]
    manifest = {}
    for src, fn in jobs:
        if not src.exists():
            print("skipped (missing):", src)
            continue
        dst = out / ONNX_FILES[src.name]
        fn(src, dst)
        manifest[dst.name] = {"source": src.name, "source_sha256": sha256(src), "sha256": sha256(dst),
                              "bytes": dst.stat().st_size, "opset": OPSET, "torch": torch.__version__}
        print(f"{dst.name}: {dst.stat().st_size / 2**20:.0f} MB")
    (out / MANIFEST).write_text(json.dumps(manifest, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
