"""BirdCull - fast keep/delete culling for bird photos: group near-duplicates, keep the frames with a sharp eye."""
import os as _os

# Apple GPU (MPS): an operation PyTorch has no Metal kernel for runs on the CPU instead of failing.
# Read when torch loads, so it is set here, before any birdcull module imports torch.
_os.environ.setdefault("PYTORCH_ENABLE_MPS_FALLBACK", "1")
