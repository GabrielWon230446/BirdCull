"""Frames without a subject (no bird / person / animal found, or a bird too unsure to rank): measured as a whole
picture (analyze.measure_frame), then grouped and culled like people and animals (user, 2026-11-30)."""
import cv2
import numpy as np
import pytest
from PIL import Image

from birdcull import core
from birdcull import grouping as G

pytest.importorskip("birdcull.analyze")
from birdcull.analyze import FRAME_VERSION, measure_frame, needs_frame  # noqa: E402


def picture(seed=0, blur=0.0):
    """A textured 1200 x 800 picture (a small sharp subject on a soft background), optionally blurred."""
    rng = np.random.default_rng(seed)
    img = cv2.GaussianBlur(rng.integers(0, 255, (800, 1200, 3), dtype=np.uint8), (0, 0), 6)
    img[300:500, 500:700] = rng.integers(0, 255, (200, 200, 3), dtype=np.uint8)  # the sharp part
    if blur:
        img = cv2.GaussianBlur(img, (0, 0), blur)
    return img


def test_the_sharp_part_decides_and_blur_costs_points():
    sharp = measure_frame({"status": "unsure"}, picture())
    soft = measure_frame({"status": "unsure"}, picture(blur=2.0))
    assert sharp["frame_v"] == FRAME_VERSION and {"bird_luma", "over", "under"} <= set(sharp)
    assert sharp["bird_sharp"] - soft["bird_sharp"] > G.FAIL_GAP_NO_EYE  # a 2 px blur is a clear failure
    # one stop darker is not (log brightness: exposure hardly counts)
    darker = measure_frame({"status": "unsure"}, (picture() * 0.5).astype(np.uint8))
    assert abs(darker["bird_sharp"] - sharp["bird_sharp"]) < 60


def test_the_sharpest_spot_is_kept_for_the_crop_and_the_zoom():
    r = measure_frame({"status": "unsure"}, picture())
    x, y = r["spot"]
    assert 500 / 1200 - 0.03 <= x <= 700 / 1200 + 0.03 and 300 / 800 - 0.03 <= y <= 500 / 800 + 0.03


def test_which_frames_need_measuring():
    assert needs_frame({"status": "not_bird"}) and needs_frame({"status": "low_conf"})
    assert not needs_frame({"status": "unsure", "frame_v": FRAME_VERSION})
    assert not needs_frame({"status": "bird"}) and not needs_frame({"status": "error"})


def test_kinds_and_ranking():
    assert G.kind({"status": "not_bird"}) == "无主体" and G.kind({"status": "low_conf"}) == "无法确定"
    assert not G.is_ranked({"status": "unsure"})               # not measured yet: stays unranked
    assert G.is_ranked({"status": "unsure", "bird_sharp": 700.0})
    assert not G.is_ranked({"status": "error", "bird_sharp": 700.0})


def frame(i, t, status="unsure", sharp=800.0):
    return {"id": i, "time": t, "status": status, "landscape": True, "bird_sharp": sharp, "bird_luma": 100,
            "over": 0.0, "under": 0.0, "sig": [1, 2, "x"]}


def _thumbs(tmp_path, recs, pictures):
    (tmp_path / "thumbs").mkdir(exist_ok=True)
    rng = np.random.default_rng(1)
    pics = {k: rng.integers(0, 255, (40, 60), dtype=np.uint8) for k in set(pictures)}
    for r, k in zip(recs, pictures):
        Image.fromarray(pics[k]).save(tmp_path / "thumbs" / f"{r['id']}.jpg", quality=95)


def test_frames_are_grouped_by_picture_and_the_blurred_one_is_culled(tmp_path):
    recs = [frame("u1", 0, sharp=800), frame("u2", 1, sharp=790), frame("u3", 2, sharp=420),  # one scene
            frame("n1", 3, "not_bird", 700), frame("n2", 4, "not_bird", 690),               # a landscape
            frame("x", 5, "unsure", None)]                                                   # not measured
    recs[-1].pop("bird_sharp")
    _thumbs(tmp_path, recs, ["a", "a", "a", "a", "a", "b"])
    groups = G.build_groups(recs, G.DEFAULTS, cache_dir=tmp_path)
    kinds = sorted((g["kind"], sorted(g["members"])) for g in groups)
    # the same picture, but uncertain frames and frames without a subject are never one group
    assert kinds == [("无主体", ["n1", "n2"]), ("无法确定", ["u1", "u2", "u3"])]
    by = {r["id"]: r for r in recs}
    assert by["u3"]["decision"] == "delete" and by["u3"]["why"] == "画面明显不如组内最清晰的照片"
    assert by["u1"]["decision"] == by["u2"]["decision"] == "keep" == by["n1"]["decision"]
    assert by["x"]["decision"] == "skip" and "group" not in by["x"]


def test_where_kept_and_culled_frames_go():
    keep_nb = {"status": "not_bird", "decision": "keep", "dir_lang": "zh"}
    keep_unsure = {"status": "unsure", "decision": "keep", "dir_lang": "zh"}
    assert core.desired_dir(keep_nb) == "_非鸟"
    assert core.desired_dir(keep_unsure) == ""       # possibly a bird: stays where it is
    assert core.desired_dir(dict(keep_unsure, decision="delete")) == "_待删"
    assert core.desired_dir({"status": "unsure", "decision": "skip"}) == ""  # not measured: as before


def test_counts_keep_frames_apart_from_birds():
    res = {"records": [{"status": "bird", "decision": "keep"}, {"status": "unsure", "decision": "delete"},
                       {"status": "not_bird", "decision": "keep"}, {"status": "unsure", "decision": "skip"}],
           "groups": []}
    c = core.counts(res)
    assert (c["keep"], c["delete"], c["frame_keep"], c["frame_delete"], c["unsure"]) == (1, 0, 1, 1, 1)


def test_the_same_empty_sky_later_is_another_group(tmp_path):
    # a distant gull, then 26 s later the same grey sky with a heron close by: never compared
    recs = [frame("a1", 0, sharp=700), frame("a2", 0.3, sharp=760), frame("b1", 26.5, sharp=1190)]
    _thumbs(tmp_path, recs, ["sky"] * 3)
    G.build_groups(recs, G.DEFAULTS, cache_dir=tmp_path)
    assert recs[0]["group"] == recs[1]["group"] != recs[2]["group"]
    assert all(r["decision"] == "keep" for r in recs)
