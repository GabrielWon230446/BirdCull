"""DirectML backend: backend choice, ONNX file checks, per-shape YOLO sessions, and (when this PC has
a DirectX 12 GPU, onnxruntime-directml and the ONNX exports) the exported eye model against PyTorch."""
import json
from pathlib import Path

import numpy as np
import pytest

from birdcull import device, models, onnxrt


@pytest.fixture(autouse=True)
def fresh_choice(monkeypatch):
    monkeypatch.setattr(device, "_BACKEND", None)
    monkeypatch.setattr(device, "_DEVICE", None)
    monkeypatch.setattr(models, "_CHOSEN", {})
    monkeypatch.delenv("BIRDCULL_DEVICE", raising=False)


def write_export(tmp_path, source_bytes=b"weights", tamper=False):
    src = tmp_path / "eye_locator.pth"
    src.write_bytes(source_bytes)
    d = tmp_path / "onnx"
    d.mkdir()
    (d / "eye_locator.onnx").write_bytes(b"onnx")
    sha = onnxrt.sha256(src)
    (d / "manifest.json").write_text(json.dumps({"eye_locator.onnx": {"source_sha256": "0" * 64 if tamper else sha}}))
    return src


def test_onnx_for_checks_the_source_weights(tmp_path):
    assert onnxrt.onnx_for(write_export(tmp_path)) == tmp_path / "onnx" / "eye_locator.onnx"


def test_onnx_for_ignores_an_export_of_other_weights(tmp_path):
    assert onnxrt.onnx_for(write_export(tmp_path, tamper=True)) is None


def test_onnx_for_without_export(tmp_path):
    src = tmp_path / "eye_locator.pth"
    src.write_bytes(b"x")
    assert onnxrt.onnx_for(src) is None


def test_pick_dml_prefers_the_card_with_most_memory(monkeypatch):
    monkeypatch.setattr(device, "dxgi_adapters", lambda: [(0, "Intel(R) Graphics", 128), (1, "AMD Radeon RX 7800 XT", 16368)])
    assert device._pick_dml(None) == (1, "AMD Radeon RX 7800 XT")
    assert device._pick_dml("dml:0") == (0, "Intel(R) Graphics")
    assert device._pick_dml("dml:5") is None


def fake_dml(monkeypatch, speed):
    monkeypatch.setattr(device.torch.cuda, "is_available", lambda: False)
    monkeypatch.setattr(device.torch.backends.mps, "is_available", lambda: False)  # when run on a Mac
    monkeypatch.setattr(device, "dml_available", lambda: True)
    monkeypatch.setattr(device, "dxgi_adapters", lambda: [(0, "AMD Radeon 780M", 512)])
    monkeypatch.setattr(onnxrt, "onnx_for", lambda p: Path("eye.onnx"))
    monkeypatch.setattr(onnxrt, "dml_speedup", lambda path, i: (speed, 0.010 / speed, 0.010))
    monkeypatch.setattr(models, "find_model_dir", lambda d=None: Path("models"))


def test_gpu_used_when_clearly_faster(monkeypatch):
    fake_dml(monkeypatch, 3.0)
    b = models.choose_backend()
    assert (b.kind, b.dml_id, b.name) == ("dml", 0, "AMD Radeon 780M")
    assert b.torch_device.type == "cpu"


def test_slow_integrated_gpu_falls_back_to_the_cpu(monkeypatch):
    fake_dml(monkeypatch, 0.35)  # Radeon 610M against a Ryzen 9 8940HX
    b = models.choose_backend()
    assert b.kind == "cpu" and "ms vs CPU" in b.notes[-1]


def test_forced_dml_skips_the_timing(monkeypatch):
    fake_dml(monkeypatch, 0.35)
    monkeypatch.setenv("BIRDCULL_DEVICE", "dml")
    monkeypatch.setattr(onnxrt, "dml_speedup", lambda *a: pytest.fail("timed although forced"))
    assert models.choose_backend().kind == "dml"


def test_missing_exports_fall_back_to_the_cpu(monkeypatch):
    fake_dml(monkeypatch, 3.0)
    monkeypatch.setattr(onnxrt, "onnx_for", lambda p: None)
    b = models.choose_backend()
    assert b.kind == "cpu" and "ONNX" in b.notes[-1]


def test_forced_cpu(monkeypatch):
    monkeypatch.setenv("BIRDCULL_DEVICE", "cpu")
    assert device.backend().kind == "cpu"


class FakeArg:
    def __init__(self, shape):
        self.shape = shape


class FakeSession:
    def __init__(self, fixed=None):
        self.fixed = fixed

    def get_inputs(self):
        return [FakeArg(["batch", 3, "height", "width"])]

    def run(self, names, feed, opts=None):
        return [self.fixed]


def test_shape_sessions_one_session_per_size(monkeypatch):
    made = []
    monkeypatch.setattr(device, "ort_session", lambda path, i, fixed=None: made.append(fixed) or FakeSession(fixed))
    s = onnxrt.ShapeSessions("y.onnx", 0, FakeSession())
    x1, x2 = np.zeros((1, 3, 704, 1024), np.float32), np.zeros((1, 3, 1024, 704), np.float32)
    assert s.run(None, {"images": x1}) == [{"batch": 1, "height": 704, "width": 1024}]
    s.run(None, {"images": x1})
    s.run(None, {"images": x2})
    assert len(made) == 2 and s.runs == 3
    assert s.get_inputs()[0].shape[2] == "height"  # metadata comes from the shape-agnostic session
    for h in range(10):  # least recently used sessions are dropped
        s.run(None, {"images": np.zeros((1, 3, 32 * (h + 1), 64), np.float32)})
    assert len(s.sessions) == onnxrt.MAX_SHAPES


# ------------------------------------------------------------------ on real hardware
def _real_dml():
    from birdcull.analyze import _EYE_WEIGHTS
    if not device.dml_available() or not device.dxgi_adapters():
        return None
    return onnxrt.onnx_for(Path(_EYE_WEIGHTS))


@pytest.mark.skipif(_real_dml() is None, reason="needs onnxruntime-directml, a DirectX 12 GPU and models/onnx")
def test_exported_eye_model_matches_pytorch():
    import torch
    from birdcull.analyze import _EYE_WEIGHTS
    from birdcull.eyenet import EyeLocator, OnnxEyeLocator
    rng = np.random.default_rng(1)
    crop = (rng.random((300, 260, 3)) * 255).astype(np.uint8)
    crop[100:140, 90:130] = 20  # something eye-like to peak on
    ref = EyeLocator(str(_EYE_WEIGHTS), torch.device("cpu")).locate(crop)
    for dml_id in [None] + [a[0] for a in device.dxgi_adapters()]:
        got = OnnxEyeLocator(str(_real_dml()), dml_id).locate(crop)
        assert np.allclose(got[0], ref[0], atol=0.5) and abs(got[1] - ref[1]) < 2e-3
        assert np.allclose(got[2], ref[2], atol=0.5) and abs(got[3] - ref[3]) < 2e-3
