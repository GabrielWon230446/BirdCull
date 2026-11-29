"""A photo re-analysed (new analysis version) keeps the id it had, also after a rename (core.scan)."""
import json

import numpy as np
from PIL import Image

from birdcull import analyze, core, focus, models


def test_reanalysed_photo_keeps_its_id(tmp_path, monkeypatch):
    root, cache = tmp_path / "photos", tmp_path / "cache"
    root.mkdir()
    Image.fromarray(np.zeros((40, 60, 3), np.uint8)).save(root / "DSC_1_精选.JPG")
    Image.fromarray(np.zeros((40, 60, 3), np.uint8)).save(root / "DSC_2.JPG")
    core.cache_dir(root, cache)
    old = [{"id": "renamed_id", "path": "DSC_1_精选.JPG", "status": "bird", "sig": [1, 1, "old-version"]}]
    (cache / "analysis.json").write_text(json.dumps(old), encoding="utf-8")

    def fake_analyze(models_, root_, jpg, comps, t, rgb, thumbs, pid):
        return {"id": pid, "path": jpg.relative_to(root_).as_posix(), "status": "unsure", "time": t}, None

    monkeypatch.setattr(analyze, "analyze", fake_analyze)
    monkeypatch.setattr(models, "Models", lambda *a, **k: type("M", (), {"dir": "-", "device": "cpu"})())
    monkeypatch.setattr(focus, "read_focus_points", lambda *a, **k: None)
    records, _ = core.scan(root, cache, log=lambda *_: None)
    ids = {r["path"]: r["id"] for r in records}
    assert ids["DSC_1_精选.JPG"] == "renamed_id"
    assert ids["DSC_2.JPG"] == core._pid("DSC_2.JPG")
