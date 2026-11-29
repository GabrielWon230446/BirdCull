"""Ranking and keep/delete rules inside one group (birdcull.grouping), on hand-made records."""
import numpy as np
import pytest

from birdcull import grouping as G
from birdcull.files import TRASH_DIR

P = dict(G.DEFAULTS)


def bird(eye_sharp=None, bird_sharp=500.0, eye_vis=0.9, **kw):
    r = {"status": "bird", "bbox": [100, 100, 300, 300], "bird_sharp": bird_sharp, "eye_vis": eye_vis,
         "eye_min": 0.5, "bird_luma": 0.5, "over": 0.0, "under": 0.0}
    if eye_sharp is not None:
        r["eye_sharp"] = eye_sharp
        r["head"] = [150, 150]
    r.update(kw)
    return r


# ---------- score ----------

def test_weights_are_70_sharpness_10_eye_visibility():
    assert (P["w_sharp"], P["w_eye"]) == (0.70, 0.10)
    assert not any(k in P for k in ("w_aesthetic", "w_topiq", "flying_bonus"))


def test_eye_found_sharpness_is_70_eye_30_body():
    ms = [bird(eye_sharp=800, bird_sharp=600), bird(eye_sharp=750, bird_sharp=500)]
    s = G.sharpness_term(ms)
    assert s[0] == pytest.approx(1.0)
    assert s[1] == pytest.approx(0.7 * (1 - 50 / G.EYE_SHARP_SCALE) + 0.3 * 0.0)


def test_unseen_eye_capped_when_another_frame_shows_it():
    ms = [bird(eye_sharp=800, bird_sharp=500), bird(eye_sharp=800, bird_sharp=600, eye_vis=0.1, head=[400, 400])]
    s = G.sharpness_term(ms)
    assert s[1] == pytest.approx(0.7)  # sharpest body, but its eye is not confirmed


def test_eye_point_near_a_confirmed_eye_counts_as_seen():
    ms = [bird(eye_sharp=800), bird(eye_sharp=800, eye_vis=0.1, head=[151, 151])]
    assert list(G.eye_found(ms)) == [True, True]


def test_score_is_sharpness_plus_eye_visibility():
    ms = [bird(eye_sharp=800, eye_vis=0.9), bird(eye_sharp=800, eye_vis=0.2)]
    s = G.score_group(ms, P)
    assert s[0] - s[1] == pytest.approx(P["w_eye"] * (1.0 - 0.4))


# ---------- clear failures ----------

def test_eye_and_body_must_both_trail_to_fail():
    best = bird(eye_sharp=1000, bird_sharp=1000)
    both = bird(eye_sharp=1000 - G.FAIL_GAP, bird_sharp=1000 - G.FAIL_GAP)
    eye_only = bird(eye_sharp=1000 - G.FAIL_GAP, bird_sharp=990)
    body_only = bird(eye_sharp=990, bird_sharp=1000 - G.FAIL_GAP)
    ms = [best, both, eye_only, body_only]
    G.eye_found(ms)
    assert set(G.failures(ms)) == {1}


def test_without_eye_the_body_needs_the_larger_gap():
    ms = [bird(bird_sharp=1000), bird(bird_sharp=1000 - G.FAIL_GAP_NO_EYE + 1),
          bird(bird_sharp=1000 - G.FAIL_GAP_NO_EYE)]
    G.eye_found(ms)
    assert set(G.failures(ms)) == {2}


def test_exposure_failure_when_another_frame_is_well_exposed():
    ms = [bird(bird_sharp=1000), bird(bird_sharp=1000, over=G.FAIL_OVER)]
    G.eye_found(ms)
    assert set(G.failures(ms)) == {1}
    ms[0]["over"] = G.FAIL_OVER  # no decently exposed frame: nothing to compare with
    assert G.failures(ms) == {}


def test_trashed_frame_is_not_a_reference():
    ms = [bird(bird_sharp=2000, moved=TRASH_DIR), bird(bird_sharp=1000), bird(bird_sharp=990)]
    G.eye_found(ms)
    assert G.failures(ms) == {}


# ---------- select ----------

def _keep(ms, **p):
    params = dict(P, **p)
    G.eye_found(ms)
    keep, _ = G.select(ms, G.score_group(ms, params), params)
    return keep


@pytest.mark.parametrize("mode", ["failures", "top"])
def test_single_photo_is_always_kept(mode):
    assert _keep([bird(bird_sharp=1)], cull_mode=mode) == {0}


def test_failures_mode_keeps_all_but_clear_failures():
    ms = [bird(bird_sharp=1000), bird(bird_sharp=950), bird(bird_sharp=600)]
    assert _keep(ms, cull_mode="failures") == {0, 1}


def test_top_mode_keeps_the_top_share():
    ms = [bird(bird_sharp=1000 - 10 * i) for i in range(10)]
    assert _keep(ms, cull_mode="top", keep_ratio=0.2) == {0, 1}


def test_flying_flag_from_old_caches_changes_nothing():
    ms = [bird(bird_sharp=1000 - 10 * i, flying=True) for i in range(10)]
    assert _keep(ms, cull_mode="top", keep_ratio=0.2) == {0, 1}


def test_best_frame_is_kept_even_when_all_look_failed():
    # the best of the live frames is kept although the trashed one is far sharper
    ms = [bird(bird_sharp=2000, moved=TRASH_DIR), bird(bird_sharp=500), bird(bird_sharp=100)]
    keep = _keep(ms, cull_mode="failures")
    assert 1 in keep and 0 not in keep


def test_trashed_photo_never_takes_a_top_place():
    ms = [bird(bird_sharp=2000, moved=TRASH_DIR)] + [bird(bird_sharp=1000 - 10 * i) for i in range(4)]
    keep = _keep(ms, cull_mode="top", keep_ratio=0.2)
    assert keep == {1}


# ---------- manual group edits ----------

def test_group_edits_split_and_join():
    a, b, c = ({"id": i, "time": i, "status": "bird"} for i in "abc")
    out = G.apply_group_edits([[a, b], [c]], [["own", "b"], ["join", "a", "c"]])
    assert sorted(sorted(r["id"] for r in g) for g in out) == [["a", "c"], ["b"]]


def test_people_never_join_birds():
    a = {"id": "a", "time": 0, "status": "bird"}
    p = {"id": "p", "time": 1, "status": "subject", "subject": "人"}
    out = G.apply_group_edits([[a], [p]], [["join", "a", "p"]])
    assert len(out) == 2


def test_behind_scale_is_fixed_not_stretched():
    assert list(G._behind([1000, 990], 100)) == pytest.approx([1.0, 0.9])
    assert list(G._behind(np.array([5.0]), 100)) == [1.0]
