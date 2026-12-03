"""Where the models run: an NVIDIA GPU (CUDA), any DirectX 12 GPU through DirectML (AMD, Intel,
and NVIDIA cards whose CUDA is unusable), Apple's GPU, or the CPU.

CUDA and Apple's GPU run the PyTorch models. DirectML runs ONNX copies of the same models
(models/onnx/, exported by tools/export_onnx.py) with ONNX Runtime; whatever torch still does around
them (YOLO's pre/post-processing) stays on the CPU.

BIRDCULL_DEVICE overrides the choice (testing, or a user whose GPU misbehaves):
  cuda | mps | dml | dml:<adapter index> | cpu
"""
import os
from dataclasses import dataclass, field

import torch

_DEVICE = None
_BACKEND = None


@dataclass
class Backend:
    kind: str                 # "cuda" | "mps" | "dml" | "cpu"
    name: str = ""            # GPU name, for the log and the settings page
    dml_id: int = None        # DXGI adapter index (DirectML's device_id)
    notes: list = field(default_factory=list)  # why a faster backend was not used

    @property
    def torch_device(self):
        return torch.device(self.kind if self.kind in ("cuda", "mps") else "cpu")

    def __str__(self):
        return f"{self.kind} ({self.name})" if self.name else self.kind


def _forced():
    v = (os.environ.get("BIRDCULL_DEVICE") or "").strip().lower()
    return v or None


def dxgi_adapters():
    """Hardware DirectX adapters as (index, name, dedicated video memory in MB), in DirectML's device_id order.

    Software adapters (Microsoft Basic Render Driver) are left out. [] when DXGI is unavailable."""
    import ctypes
    from ctypes import wintypes
    if os.name != "nt":
        return []

    class GUID(ctypes.Structure):
        _fields_ = [("a", ctypes.c_uint32), ("b", ctypes.c_uint16), ("c", ctypes.c_uint16), ("d", ctypes.c_ubyte * 8)]

    class LUID(ctypes.Structure):
        _fields_ = [("Low", wintypes.DWORD), ("High", wintypes.LONG)]

    class DESC1(ctypes.Structure):
        _fields_ = [("Description", ctypes.c_wchar * 128), ("VendorId", ctypes.c_uint), ("DeviceId", ctypes.c_uint),
                    ("SubSysId", ctypes.c_uint), ("Revision", ctypes.c_uint), ("DedicatedVideoMemory", ctypes.c_size_t),
                    ("DedicatedSystemMemory", ctypes.c_size_t), ("SharedSystemMemory", ctypes.c_size_t),
                    ("AdapterLuid", LUID), ("Flags", ctypes.c_uint)]

    def method(obj, index, *argtypes):
        vtbl = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
        return ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *argtypes)(vtbl[index])

    iid = GUID(0x770aae78, 0xf26f, 0x4dba, (ctypes.c_ubyte * 8)(0xa8, 0x29, 0x25, 0x3c, 0x83, 0xd1, 0xb3, 0x87))
    factory = ctypes.c_void_p()
    try:
        if ctypes.windll.dxgi.CreateDXGIFactory1(ctypes.byref(iid), ctypes.byref(factory)) != 0:
            return []
    except (OSError, AttributeError):
        return []
    out, i = [], 0
    enum = method(factory, 12, ctypes.c_uint, ctypes.POINTER(ctypes.c_void_p))  # IDXGIFactory1::EnumAdapters1
    try:
        while i < 16:
            a = ctypes.c_void_p()
            if enum(factory, i, ctypes.byref(a)) != 0:  # DXGI_ERROR_NOT_FOUND: no more adapters
                break
            d = DESC1()
            method(a, 10, ctypes.POINTER(DESC1))(a, ctypes.byref(d))  # IDXGIAdapter1::GetDesc1
            method(a, 2)(a)  # Release
            if not d.Flags & 2:  # DXGI_ADAPTER_FLAG_SOFTWARE
                out.append((i, d.Description, d.DedicatedVideoMemory // 2 ** 20))
            i += 1
    finally:
        method(factory, 2)(factory)
    return out


def dml_available():
    """True when ONNX Runtime with the DirectML execution provider can be imported."""
    try:
        import onnxruntime
        return "DmlExecutionProvider" in onnxruntime.get_available_providers()
    except Exception:
        return False


def _pick_dml(forced):
    """(adapter index, name) for DirectML, or None. The adapter with the most dedicated memory: a
    discrete card before the integrated GPU on laptops that have both."""
    ads = dxgi_adapters()
    if not ads:
        return None
    if forced and ":" in forced:
        want = int(forced.split(":", 1)[1])
        hit = [a for a in ads if a[0] == want]
        return (hit[0][0], hit[0][1]) if hit else None
    i, name, _ = max(ads, key=lambda a: a[2])
    return i, name


def backend() -> Backend:
    """The backend the models use, decided once per process."""
    global _BACKEND
    if _BACKEND is not None:
        return _BACKEND
    forced = _forced()
    notes = []
    if forced in (None, "cuda") and torch.cuda.is_available():
        _BACKEND = Backend("cuda", torch.cuda.get_device_name(0))
        return _BACKEND
    if forced in (None, "mps") and getattr(torch.backends, "mps", None) and torch.backends.mps.is_available():
        _BACKEND = Backend("mps", "Apple GPU")
        return _BACKEND
    if forced is None or forced.startswith("dml"):
        if not dml_available():
            notes.append("onnxruntime-directml not installed")
        else:
            pick = _pick_dml(forced)
            if pick is None:
                notes.append("no DirectX 12 GPU")
            else:  # each model still falls back to PyTorch on the CPU when its ONNX file is missing (models.py)
                _BACKEND = Backend("dml", pick[1], dml_id=pick[0])
                return _BACKEND
    _BACKEND = Backend("cpu", notes=notes)
    return _BACKEND


def best_device() -> torch.device:
    """The torch device for the PyTorch side: CUDA, Apple MPS, or the CPU (also the CPU under DirectML)."""
    global _DEVICE
    if _DEVICE is None:
        _DEVICE = backend().torch_device
    return _DEVICE


def ort_session(path, dml_id=None, fixed=None):
    """An ONNX Runtime session on DirectML adapter dml_id (falls back to the CPU per node), or on the CPU.

    fixed: {dimension name: size} pins dimensions that the model leaves open (DirectML runs much
    faster when every shape is known when the session is created)."""
    import onnxruntime as ort
    so = ort.SessionOptions()
    so.log_severity_level = 3
    for name, size in (fixed or {}).items():
        so.add_free_dimension_override_by_name(name, int(size))
    if dml_id is None:
        return ort.InferenceSession(str(path), so, providers=["CPUExecutionProvider"])
    so.enable_mem_pattern = False  # the DirectML EP requires both of these
    so.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    return ort.InferenceSession(str(path), so, providers=[("DmlExecutionProvider", {"device_id": int(dml_id)}),
                                                           "CPUExecutionProvider"])
