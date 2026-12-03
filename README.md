# BirdCull

**Fast keep-or-delete culling for bird photography, on Windows.**

BirdCull reads a folder of bird photos, groups the frames that show the same scene, ranks every group by how
sharp the bird is, and marks the clear failures — or everything below a share you choose — for deletion.
Kept birds can be sorted into species or star-rating folders, or left exactly where they are, and every photo
gets stars, a reject flag and keywords that Lightroom can read.

Nothing is ever deleted. Rejected photos are moved to a `_ToDelete` folder for you to check, and every change
can be undone.

**[Download for Windows](https://github.com/GabrielWon230446/BirdCull/releases/latest)** · English and Simplified Chinese interface · NVIDIA, AMD or Intel graphics, or the processor

---

## Features

### Groups by scene, not by time

- Frames that show **the same picture** are grouped by comparing whole frames, with brightness on a log scale
  so that a frame that only differs in exposure stays in its group.
- Similar groups of the **same species** in the same place are merged into one scene; a different species
  always starts a new group. The same bird turning its head or changing pose stays in one group.
- Portrait and landscape frames are never mixed. Birds, people and animals are grouped separately.
- **Flocks:** frames with several species, or with many birds, are grouped among themselves by scene and burst
  instead of being scattered over wrong species groups. Kept flock frames go to a `Flocks` folder.
- **Frames without a subject** (landscapes, an empty sky) and frames BirdCull cannot decide on are grouped too,
  but only with the same picture taken within a few seconds.
- Groups can be split or joined by hand.

### Ranks each group by sharpness

Every photo is scored against the other frames of its group:

| Part | Weight | Measured as |
| --- | --- | --- |
| Sharpness | 70% | When the eye is found: 70% head (a circle around the eye) + 30% body. Otherwise the body alone. |
| Eye visibility | 10% | Confidence of the eye model |
| Bird size | 10% | Bird box area compared with the largest bird in the group |
| Exposure | penalty / bonus | Blown highlights and blocked shadows on the bird cost points |

Sharpness is BirdCull's own measure: edge energy on log brightness inside the bird's outline (shrunk so the
contour against the background does not count as detail), so it does not rise just because a frame is brighter.

### Two culling modes

- **Rejects only** (default) — deletes only frames that are clearly worse than the best of their group: both
  the eye and the body far less sharp (the body alone when no eye is visible), or badly over- or under-exposed
  while the group has a well-exposed frame. Each deleted photo shows the reason.
- **Keep a share** — keeps the top N% of every group (adjustable from 5% to 95%, at least one photo).

In both modes a single frame and the best frame of every group are always kept. Once you have applied a
decision it stays fixed; only your own changes alter it later.

### Picks, stars, flags and keywords for Lightroom

- **Picks** are kept frames with the eye found, normal exposure and sharpness close to the group's sharpest —
  at most the top 10% of a group. Press `F` to add or remove a pick by hand.
- **Stars:** picks get 5 stars, other kept bird photos (keepers) 3 stars, everything else none.
- **Reject flag:** photos to delete get Lightroom's *Rejected* flag (`xmpDM:pick`, read by Lightroom Classic 13.2
  and later), so they can be filtered out even when no file is moved.
- **Keywords:** the group's species under `Bird species`, and BirdCull's verdict under `BirdCull` — `Pick`,
  `Keeper`, `Reject`, `Non-bird`, `Unsure`, plus `Flock` for flock frames (Chinese keywords in a folder named in
  Chinese).
- Everything goes into an XMP sidecar for RAW files (a new sidecar holds only these fields) and into the file
  itself for JPG and DNG. Stars, flags and keywords you change later in Lightroom are left alone; keywords
  BirdCull did not add are never removed. For photos already in a catalogue, *Metadata → Read Metadata from
  Files* brings the changes into Lightroom.

### Species identification

- Species come from the BirdTrace model, limited to the **eBird checklist of the shooting region**. The region
  is chosen before analysis; "Automatic" uses the photos' GPS.
- Each group's species is decided by vote; a group the model is unsure about is labelled as such.
- **Correct a species** with `E`: for one photo, the selected photos, the whole group, or every photo in the
  folder identified as that species. Corrected photos leave their old group and are grouped with that species.
  A correction can be taken back at any time.
- Kept bird photos of groups with a known species can be **sorted into one folder per species** when changes
  are applied.

### Knows what is not a bird

- **People and animals** are ranked too, by the sharpness of the subject only. Kept ones go to `_NonBird`,
  duplicates to `_ToDelete`.
- **Frames without a subject** and frames BirdCull cannot decide on are ranked by the sharpest part of the
  picture, so blurred repeats are marked for deletion like any other. Kept frames without a subject go to
  `_NonBird`; kept undecided frames stay where they are.
- Squirrels, leaves and insects that the detector took for a bird are flagged **"maybe not a bird"** when the
  species model's answer is spread over many species; obvious cases such as crabs are taken out of the bird
  groups automatically. Press `N` to mark or unmark a photo.

### Review built for the keyboard

- Culling works entirely from the keyboard: arrow keys move, `Tab` jumps to the next group, `Enter` keeps,
  `X` deletes, `Space` opens the large view.
- **Select several photos** with `Shift`+click or `Shift`+arrow keys (`Ctrl`+`Shift`+click adds or removes one);
  `Enter`, `X`, `E` and `N` then act on all of them.
- The **large view** shows the AF area the camera recorded (Nikon Z, Sony, OM System / Olympus — for reference
  only, it never affects the ranking), the eye circle and the bird's outline; `P` highlights the areas that are
  in focus, measured at full resolution around the bird so it works on small birds too. Zoom and position are
  kept from photo to photo, and a zoomed photo always fills the window.
- The **detail panel** shows camera, lens and exposure, where the AF area lies on the bird, a 100% crop of the
  head next to the group's sharpest frame, why a photo is marked for deletion, and how its score is made up.
  The large view has the same panel; `I` shows or hides it.
- **Compare** any two photos side by side or one above the other (`C`), each side zoomed and moved on its own
  or both together.
- A **live preview** shows each photo while it is being analysed, with the detected bird, eye and AF point.

### Safe with your files

- Analyses **JPG or RAW**. In RAW mode the camera's embedded preview is used. Files with the same name — the
  other format, XMP sidecars, DxO `.dop` files — always move together.
- **Apply changes** sorts the files the way you choose each time:
  - **Don't move any files** — only the XMP information is written; best for photos already in Lightroom.
  - **Move only photos to delete** — into `_ToDelete`; everything else stays where it is.
  - **Folders by species** — `_ToDelete`, `_NonBird`, `Flocks` and one folder per species.
  - **Folders by stars** — kept birds into `5-star picks` and `3-star keepers`.
  - **Species folders, then stars** — both: the two star folders inside every species folder.
- After applying, a summary shows how many photos and files were moved, what was kept, picked and marked for
  deletion, and which species went where.
- **Undo last apply** puts every file back and restores the previous stars, flags and keywords.
- Sub-folders you created yourself are left untouched.
- Results are cached in a hidden `.birdcull` folder inside the photo folder, so a folder opens again instantly.
- Folder names follow the interface language (`_待删` / `_非鸟` in Chinese).

---

## Models

| Model | What BirdCull uses it for | Source | Licence |
| --- | --- | --- | --- |
| **YOLO11l-seg** | Finds and outlines birds, people and animals; counts the birds in a flock | [Ultralytics](https://github.com/ultralytics/ultralytics) | AGPL-3.0 |
| **BirdTrace FastViT-MA36 10K** | Species (10,480 classes); checks whether a "bird" is really a bird | [warden123 on Hugging Face](https://huggingface.co/warden123/BirdTrace-FastViT-MA36-10K) | CC BY-NC 4.0 |
| **BirdCull eye locator (v3)** | Position of the eye and the bill tip, and whether an eye is visible | Trained for BirdCull, included in `models/` | Non-commercial (training data) |

**Eye locator.** A ResNet-50 backbone, started from torchvision's ImageNet weights, with three deconvolution
layers that output 96 × 96 heatmaps for the eye and the bill tip from a 384-pixel crop of the bird. It was
trained for 25 epochs on 62,408 birds from CUB-200-2011, NABirds, the Ningxia wild bird dataset and
PASCAL-Part. On 10,601 test birds with a visible eye, the median error is 0.5% of the bird's length; 97.0% of
predictions land within 2% and 99.3% within 5%. An eye counts as found at a confidence of 0.6 or more.
The training and evaluation code is in [`eyemodel/`](eyemodel), the evaluation in
[`eyemodel/results/eval_v3.txt`](eyemodel/results/eval_v3.txt).

**Other components**

- **Species data** — the eBird taxonomy with English and Chinese names, eBird regional checklists, and
  country and province borders from Natural Earth, built by [`tools/build_species_data.py`](tools/build_species_data.py).
- **ONNX Runtime with DirectML** runs the three models on AMD and Intel graphics (and on NVIDIA cards without
  CUDA), from ONNX exports made by [`tools/export_onnx.py`](tools/export_onnx.py).
- **ExifTool** reads AF points and shooting information and writes the star ratings.
- **LibRaw** (through rawpy) reads RAW previews, with a fallback that extracts the embedded JPEG directly.
- Sharpness, the in-focus highlight and the scene grouping are BirdCull's own algorithms, without learned weights.

---

## Installation

Download **all three** installer files from the [latest release](https://github.com/GabrielWon230446/BirdCull/releases/latest)
into one folder — `BirdCull-Setup-2.2.exe`, `BirdCull-Setup-2.2-1.bin` and `BirdCull-Setup-2.2-2.bin`, 3.9 GB in all —
and run `BirdCull-Setup-2.2.exe`. The installer contains everything BirdCull needs and works without an internet
connection. It asks for its own language, whether to install for all users or only for you, the install location,
and BirdCull's interface language. The release notes list the SHA-256 of each file.

**Graphics cards.** NVIDIA cards run the models through CUDA, AMD and Intel graphics through DirectML; how much
faster BirdCull runs depends on the card itself. A small integrated GPU can be slower than the processor, so
BirdCull times the graphics card against the processor when it starts and uses the faster of the two (Settings
shows which). To force a choice, set the environment variable `BIRDCULL_DEVICE` to `cuda`, `dml` or `cpu`.

**Requirements:** 64-bit Windows 10 or 11 and about 6 GB of disk space. A graphics card that supports DirectX 12
makes the analysis much faster.

The installer is not code-signed, so Windows SmartScreen may warn about it: choose **More info → Run anyway**.

## Running from source

Tested with Python 3.9 on Windows 11 (PyTorch 2.7.1 with CUDA 12.8, PySide6 6.8.3, PySide6-Fluent-Widgets 1.7.7,
Ultralytics 8.4).

```powershell
# PyTorch first, for your CUDA version or CPU: see pytorch.org
pip install torch torchvision
pip install ultralytics timm safetensors opencv-python pillow numpy scipy rawpy PySide6 PySide6-Fluent-Widgets==1.7.7

python -m birdcull setup                       # YOLO11, BirdTrace and ExifTool, checked against their SHA-256
$env:EBIRD_API_KEY = "<your key>"              # free key: https://ebird.org/api/keygen
python -I tools/build_species_data.py          # species names, regional checklists and borders
python -m birdcull.gui                         # the desktop app
```

For AMD or Intel graphics, install `onnxruntime-directml` and export the models once with
`python tools/export_onnx.py` (needs the `onnx` package); BirdCull then picks CUDA, DirectML or the processor by
itself.

`python -m pytest` runs the tests. `packaging/BirdCull.spec` (PyInstaller) builds the app folder and
`packaging/installer.iss` (Inno Setup 6) the installer.

**macOS (experimental).** The code also runs on Apple-silicon Macs (the models on the Apple GPU through Metal).
`packaging/mac/build.sh` builds an ad-hoc-signed `BirdCull.app` and a DMG with Python 3.11 and the versions in
`packaging/mac/requirements.txt`; the app needs macOS 14 or later. It has been built and tested on GitHub's
macOS 15 runners, not yet on a physical Mac, and no Mac build is released.

## Licence

BirdCull is released under the [GNU AGPL-3.0](LICENSE). The species model and the eye model's training data
may only be used non-commercially, so **BirdCull as a whole is for non-commercial use only**.
All bundled components and their licences are listed in [`packaging/NOTICE.txt`](packaging/NOTICE.txt).
The app's fonts (Geist and OPPO Sans) are bundled with the installer but not kept in this repository.
