"""Frames showing several birds (flocks) are grouped apart from the species groups (birdcull.grouping)."""
import json

import numpy as np
import pytest

from birdcull import grouping as G

pytest.importorskip("birdcull.analyze")
BOX = [0.1, 0.1, 0.2, 0.2]


def bird(i, t=0.0, n=1, like=0.99, cand_sp=None, **kw):
    """A bird photo with n measured candidates (all equally bird-like unless `like` is a list)."""
    r = {"id": i, "time": t, "status": "bird", "landscape": True, "bbox": BOX, "bird_sharp": 600.0,
         "eye_vis": 0.9, "eye_min": 0.6, "eye_sharp": 900.0, "head": [0.15, 0.15, 0.01], "bird_luma": 100,
         "over": 0.0, "under": 0.0, "sig": [1, 2, "x"]}
    if n > 1:
        likes = like if isinstance(like, list) else [like] * n
        r["cands"] = [[BOX, x, 900] for x in likes]
        if cand_sp is not None:
            r["cand_sp"] = cand_sp
    r.update(kw)
    return r


# ---------- per frame ----------
EGRET, SPOONBILL, HERON = 849, 789, 839


def test_birds_of_different_species_make_a_flock():
    assert G.flock_hint(bird("a", n=2, cand_sp=[[EGRET, 0.97], [SPOONBILL, 0.9]]))
    assert G.flock_hint(bird("a", n=4, cand_sp=[[EGRET, 0.97], [EGRET, 0.9], [HERON, 0.8], None]))
    assert not G.flock_hint(bird("a", n=2, cand_sp=[[EGRET, 0.97], [SPOONBILL, 0.3]]))   # second answer unsure
    assert not G.flock_hint(bird("a", n=2, cand_sp=[[EGRET, 0.97], None]))


def test_several_birds_of_one_species_are_not_a_flock():
    # 云南2609: three White-browed Laughingthrushes on a palm frond keep their species group
    assert not G.flock_hint(bird("a", n=3, cand_sp=[[EGRET, 0.99]] * 3))
    assert not G.flock_hint(bird("a", n=5, cand_sp=[[EGRET, 0.99]] * 3 + [[EGRET, 0.4]] * 2))


def test_mostly_unclear_birds_make_a_flock():
    assert G.flock_hint(bird("a", n=3, cand_sp=[[EGRET, 0.9], [EGRET, 0.4], None]))
    assert not G.flock_hint(bird("a", n=2, cand_sp=[None, None]))   # two unclear birds: not enough


def test_only_bird_like_boxes_count():
    mixed = [[EGRET, 0.9], [SPOONBILL, 0.9], [EGRET, 0.9]]
    assert not G.flock_hint(bird("a", n=3, like=[0.99, 0.6, 0.98], cand_sp=mixed))   # the "spoonbill" is a leaf
    assert not G.flock_hint(bird("a", n=3, like=[0.2, 0.25, 0.1], cand_sp=mixed))    # nothing bird-like
    assert G.flock_hint(bird("a", n=3, like=[None, None, None], cand_sp=mixed))      # bird-likeness unknown


def test_one_bird_or_no_answer_per_bird_is_not_a_flock():
    assert not G.flock_hint(bird("a"))
    assert not G.flock_hint(bird("a", n=4))   # analysed before each bird got its own answer
    assert not G.flock_hint(dict(bird("a", n=2, cand_sp=[[EGRET, 0.9], [SPOONBILL, 0.9]]), status="subject"))


MIXED = [[EGRET, 0.9], [SPOONBILL, 0.9]]


def test_frames_of_a_mostly_flock_picture_join_it():
    # a, b show the mixed flock; c, d are the same picture with one bird measured; e, f-j another picture
    recs = [bird("a", n=2, cand_sp=MIXED), bird("b", n=2, cand_sp=MIXED), bird("c"), bird("d")]
    recs += [bird("e", n=2, cand_sp=MIXED)] + [bird(x) for x in "fghij"]
    S = np.full((10, 10), 0.3)
    S[:4, :4] = 0.95           # 2 of 4 show a flock: all four are flock frames
    S[4:, 4:] = 0.95           # 1 of 6: only the mixed frame itself
    np.fill_diagonal(S, 1.0)
    assert list(G.settle_flocks(recs, S)) == [True] * 5 + [False] * 5


def test_the_users_answer_wins():
    recs = [bird("a", n=2, cand_sp=MIXED, flock_mark="single"), bird("b", flock_mark="flock")]
    assert list(G.settle_flocks(recs, np.eye(2))) == [False, True]


# ---------- grouping ----------

def test_flock_frames_far_apart_in_time_are_never_one_group():
    recs = [bird("a", 0), bird("b", 5), bird("c", 5 + G.FLOCK_GAP + 60)]
    S = np.full((3, 3), 0.99)   # the same mudflat all day
    groups = G.flock_clusters(recs, S)
    assert sorted(sorted(r["id"] for r in g) for g in groups) == [["a", "b"], ["c"]]


def test_one_burst_is_one_group_even_when_the_picture_changes():
    recs = [bird(x, t) for x, t in (("a", 0), ("b", 0.07), ("c", 0.14), ("d", 5.0))]
    S = np.eye(4)              # a flock in flight: every frame looks different
    groups = G.flock_clusters(recs, S)
    assert sorted(sorted(r["id"] for r in g) for g in groups) == [["a", "b", "c"], ["d"]]


def test_flock_frames_ignore_species():
    recs = [bird("a", 0, sp=[[849, 0.99]]), bird("b", 1, sp=[[789, 0.99]])]
    S = np.array([[1.0, 0.95], [0.95, 1.0]])
    assert len(G.flock_clusters(recs, S)) == 1
    assert len(G.scene_clusters(recs, None, S)) == 2   # the species groups would split them


def test_flock_and_species_groups_never_merge_by_hand():
    a, b = bird("a", flock=True), bird("b")
    assert len(G.apply_group_edits([[a], [b]], [["join", "a", "b"]])) == 2


def _thumbs(tmp_path, recs, pictures):
    from PIL import Image
    (tmp_path / "thumbs").mkdir()
    rng = np.random.default_rng(0)
    pics = {k: rng.integers(0, 255, (40, 60), dtype=np.uint8) for k in set(pictures)}
    for r, k in zip(recs, pictures):
        Image.fromarray(pics[k]).save(tmp_path / "thumbs" / f"{r['id']}.jpg", quality=95)


def test_build_groups_puts_a_mixed_flock_in_one_group(tmp_path):
    # one burst of a mixed flock: the measured bird is an egret in some frames, a spoonbill in others
    recs = [bird(f"f{i}", i, n=3, sp=[[849 if i % 2 else 789, 0.99]], cand_sp=MIXED + [[849, 0.9]])
            for i in range(6)]
    recs += [bird("s1", 100, sp=[[849, 0.99]]), bird("s2", 101, sp=[[849, 0.99]])]  # a lone egret elsewhere
    _thumbs(tmp_path, recs, ["flock"] * 6 + ["egret"] * 2)
    groups = G.build_groups(recs, G.DEFAULTS, cache_dir=tmp_path)
    by = {g["id"]: g for g in groups}
    flock = [g for g in groups if g.get("flock")]
    assert len(flock) == 1 and sorted(flock[0]["members"]) == [f"f{i}" for i in range(6)]
    assert flock[0]["species"] is None and flock[0]["kind"] == "bird"
    egret = by[recs[-1]["group"]]
    assert not egret.get("flock") and egret["species"] == 849
    assert all(r.get("flock") for r in recs[:6]) and not any(r.get("flock") for r in recs[6:])
    # the second run comes from scenes.json, flocks included
    saved = json.loads((tmp_path / "scenes.json").read_text(encoding="utf-8"))
    assert sorted(saved["flocks"]) == [f"f{i}" for i in range(6)]
    for r in recs:
        r.pop("flock", None)
    groups2 = G.build_groups(recs, G.DEFAULTS, cache_dir=tmp_path)
    assert [g["members"] for g in groups2] == [g["members"] for g in groups]
    assert all(r.get("flock") for r in recs[:6])


def test_flock_frames_only_fail_against_the_same_bird():
    left, right = [0.1, 0.4, 0.2, 0.6], [0.6, 0.4, 0.7, 0.6]
    heron = bird("h", bbox=left, eye_sharp=1400.0, bird_sharp=1290.0, flock=True, eye_ok=True)
    egret = bird("e", bbox=right, eye_sharp=1110.0, bird_sharp=1050.0, flock=True, eye_ok=True)  # just as sharp, smoother
    soft = bird("s", bbox=left, eye_sharp=1150.0, bird_sharp=1050.0, flock=True, eye_ok=True)  # the heron, out of focus
    assert set(G.failures([heron, egret, soft])) == {2}
    # the same three frames in an ordinary group: everything is compared with the best
    plain = [dict(r, flock=False) for r in (heron, egret, soft)]
    assert set(G.failures(plain)) == {1, 2}
