# PyInstaller spec for the standalone BirdCull.exe (one folder: BirdCull\BirdCull.exe + _internal\).
#
#   .venv\Scripts\pyinstaller packaging\BirdCull.spec --noconfirm --distpath ..\dist --workpath ..\build_tmp
#
# Bundles BirdCull's own folders so the app needs nothing else installed:
#   models\        YOLO11 segmentation (Ultralytics), BirdTrace species model, BirdCull's eye model
#   exiftool\      ExifTool for Windows (exiftool.exe + exiftool_files\)
#   data\species\  species names, eBird region lists and borders (tools\build_species_data.py)
#   models\onnx\   optional: the same models as ONNX for AMD / Intel GPUs (DirectML, tools\export_onnx.py)
# `python -m birdcull setup` fills models\ and exiftool\ from the publishers.
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, collect_submodules

HERE = Path(SPECPATH).resolve().parent            # .../birdcull (project root with BirdCullApp.py)
PKG = HERE / "birdcull"
REQUIRED = [
    HERE / "models" / "yolo11l-seg.pt",
    HERE / "models" / "birdtrace_fastvit_ma36_10k.safetensors",
    HERE / "models" / "eye_locator.pth",
    HERE / "models" / "eye_locator.json",
    HERE / "exiftool" / "exiftool.exe",
    HERE / "data" / "species" / "class_map.json",
    HERE / "data" / "species" / "species.sqlite",
    HERE / "data" / "species" / "regions.sqlite",
]
_missing = [str(p) for p in REQUIRED if not p.exists()]
if _missing:
    raise SystemExit("missing (run `python -m birdcull setup` / tools\\build_species_data.py first):\n  "
                     + "\n  ".join(_missing))

datas = [
    (str(PKG / "review.html"), "birdcull"),
    (str(PKG / "gui" / "birdcull.ico"), "birdcull/gui"),
    (str(PKG / "gui" / "birdcull.png"), "birdcull/gui"),
    (str(HERE / "LICENSE"), "."),
    (str(HERE / "packaging" / "NOTICE.txt"), "."),
    (str(HERE / "exiftool"), "exiftool"),
    (str(HERE / "data" / "species"), "data/species"),
]
datas += [(str(p), "models") for p in REQUIRED if p.parent.name == "models"]
# OPPO Sans, when its files were put in birdcull/gui/fonts (not in the repository: see its README), always
# with OPPO's licence notice: its agreement allows bundling unmodified copies only together with the notice
_fonts = [p for p in sorted((PKG / "gui" / "fonts").glob("*")) if p.suffix.lower() in (".ttf", ".otf", ".ttc")]
_font_notices = sorted((PKG / "gui" / "fonts").glob("*License*.txt"))
if _fonts and not _font_notices:
    raise SystemExit("birdcull/gui/fonts: the font's licence notice must be bundled with it (see README.md there)")
datas += [(str(p), "birdcull/gui/fonts") for p in _fonts + _font_notices]
# ONNX exports of the same models for AMD / Intel GPUs (DirectML; tools\export_onnx.py). Optional: without
# them, or without onnxruntime-directml in the build environment, such PCs analyse on the CPU as before.
_onnx = HERE / "models" / "onnx"
if (_onnx / "manifest.json").exists():
    datas += [(str(p), "models/onnx") for p in sorted(_onnx.glob("*.onnx")) + [_onnx / "manifest.json"]]
try:  # ONNX Runtime's licence and third-party notices (its PyInstaller hook collects only the DLLs)
    import onnxruntime as _ort
    datas += [(str(p), "onnxruntime") for p in (Path(_ort.__file__).parent / n for n in ("LICENSE", "ThirdPartyNotices.txt"))
              if p.exists()]
except ImportError:
    pass
_bt_notice = HERE / "models" / "birdtrace_THIRD_PARTY_NOTICES.txt"
if _bt_notice.exists():
    datas.append((str(_bt_notice), "models"))
datas += collect_data_files("ultralytics")       # model/config yaml files
datas += collect_data_files("qfluentwidgets")
datas += collect_data_files("timm")

hiddenimports = ["rawpy", "safetensors.torch", "scipy.cluster.hierarchy", "scipy.spatial.distance"]
hiddenimports += collect_submodules("birdcull")
hiddenimports += collect_submodules("timm.models")

# OpenSSL must be the build Python's own (conda: Library\bin). Built from Git Bash, PATH put Git's
# mingw64 copies first and _ssl.pyd then failed to load ("procedure could not be found").
import sys as _sys
_conda_bin = Path(_sys.base_prefix) / "Library" / "bin"
binaries = collect_dynamic_libs("rawpy")
binaries += [(str(_conda_bin / d), ".") for d in ("libssl-3-x64.dll", "libcrypto-3-x64.dll") if (_conda_bin / d).exists()]

a = Analysis(
    [str(HERE / "BirdCullApp.py")],
    pathex=[str(HERE)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    # Optional extras the conda environment drags in (~600 MB). An analysis with all of them made
    # unavailable (sys.modules[name] = None) gives identical results. pandas is needed (Ultralytics).
    excludes=["tkinter", "IPython", "jupyter_client", "notebook", "pytest", "sphinx", "tensorflow", "tensorboard",
              "jax", "jaxlib", "polars", "pyarrow", "llvmlite", "numba", "imageio_ffmpeg", "sklearn"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="BirdCull",
    icon=str(PKG / "gui" / "birdcull.ico"),
    console=False,
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="BirdCull")
