"""Which torch device the models run on: an NVIDIA GPU, Apple's GPU, or the CPU."""
import torch

_DEVICE = None


def best_device() -> torch.device:
    """CUDA when available, then Apple MPS, else the CPU. Decided once per process."""
    global _DEVICE
    if _DEVICE is None:
        if torch.cuda.is_available():
            _DEVICE = torch.device("cuda")
        elif getattr(torch.backends, "mps", None) and torch.backends.mps.is_available():
            _DEVICE = torch.device("mps")
        else:
            _DEVICE = torch.device("cpu")
    return _DEVICE
