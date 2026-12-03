"""Bird size in the ranking score and 精选 decided within the group (grouping.size_term / score_group /
mark_picks, core.is_pick)."""
import pytest

from birdcull import core, grouping


def bird(i, eye=1300.0, body=1000.0, area=0.04, rank=None, decision="keep", **kw):
    side = area ** 0.5
    return {"id": f"p{i}", "status": "bird", "decision": decision, "rank": rank or i + 1, "eye_ok": True,
            "eye_vis": 0.9, "eye_sharp": eye, "bird_sharp": body, "over": 0.0, "under": 0.0, "bird_luma": 120,
            "bbox": [0.1, 0.1, 0.1 + side, 0.1 + side], "head": [0.12, 0.12, 0.01], **kw}


def test_size_term_is_the_birds_length_against_the_groups_largest():
    assert grouping.size_term([bird(0, area=0.04), bird(1, area=0.01)]) == pytest.approx([1.0, 0.5])
    assert list(grouping.size_term([{"id": "x"}])) == [0.0]


def test_a_bigger_bird_ranks_higher_when_equally_sharp():
    p = dict(grouping.DEFAULTS)
    s = grouping.score_group([bird(0, area=0.01), bird(1, area=0.04)], p)
    assert s[1] - s[0] == pytest.approx(p["w_size"] * 0.5, abs=1e-6)


def test_sharpness_still_leads():
    p = dict(grouping.DEFAULTS)
    # 50 behind on both measures outweighs a bird twice as long
    s = grouping.score_group([bird(0, area=0.04, eye=1250, body=950), bird(1, area=0.01)], p)
    assert s[1] > s[0]


def picks(members):
    grouping.mark_picks(members)
    return [m["id"] for m in members if m["pick"]]


def test_picks_are_the_best_ranked_frames_close_to_the_sharpest():
    # 12 frames: at most ceil(1.2) = 2 picks, in ranking order, within 60 of the sharpest
    ms = [bird(i, eye=1300 - 10 * i) for i in range(12)]
    assert picks(ms) == ["p0", "p1"]
    # the best-ranked frame is not the sharpest: it still has to be within 60 of it
    ms = [bird(0, eye=1200, rank=1), bird(1, eye=1300, rank=2)]
    assert picks(ms) == ["p1"]


def test_every_group_gets_one_without_any_absolute_floor():
    assert picks([bird(0, eye=600, body=500)]) == ["p0"]  # a smooth bird scores low however sharp


def test_no_pick_without_an_eye_or_good_exposure():
    assert picks([bird(0, eye_ok=False)]) == []
    assert picks([bird(0, under=0.3)]) == []


def test_a_deleted_frame_is_neither_picked_nor_the_bar():
    assert picks([bird(0, decision="delete"), bird(1, eye=1200)]) == ["p1"]


def test_a_backlit_silhouette_is_no_reference():
    # hard edges make silhouettes score highest; they are not pickable, so they don't set the bar
    ms = [bird(0, eye=1600, under=0.44), bird(1, eye=1300)]
    assert picks(ms) == ["p1"]


def test_flock_frames_compare_with_the_same_bird_only():
    egret = bird(0, eye=900, rank=2, flock=True)
    heron = bird(1, eye=1300, rank=1, flock=True)
    heron["bbox"] = [0.6, 0.6, 0.8, 0.8]
    picks([heron, egret])
    assert heron["pick"]
    # in a flock group of 2 only one can be picked (ceil(0.2) = 1), but the egret is not ruled out by
    # the heron's sharpness: alone with its own frames it would be
    egret2 = bird(2, eye=890, rank=1, flock=True)
    assert picks([egret2, dict(egret, rank=2), dict(heron, rank=3)]) == ["p2"]


def test_the_users_marks_win():
    r = bird(0, pick=False)
    assert not core.is_pick(r)
    assert core.is_pick(dict(r, pick_mark="pick"))
    assert not core.is_pick(dict(r, pick=True, pick_mark="no"))
    assert not core.is_pick(dict(r, pick=True, decision="delete"))
    assert core.star_rating(dict(r, pick=True)) == 5 and core.star_rating(r) == 3
