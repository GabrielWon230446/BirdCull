"""Species vote and the "maybe not a bird" rule (birdcull.species), without the species data files."""
import numpy as np
import pytest

from birdcull import species as S


def rec(sid, p):
    return {"sp": [[sid, p]]}


def test_vote_weights_by_probability():
    sid, share, conf = S.vote([rec(1, 0.9), rec(1, 0.7), rec(2, 0.4)])
    assert sid == 1
    assert share == pytest.approx(1.6 / 2.0)
    assert conf == pytest.approx(0.8)


def test_vote_without_species():
    assert S.vote([{}, {"sp": []}]) == (None, 0.0, 0.0)


def test_known_needs_share_and_confidence():
    assert S.known((1, S.GROUP_SURE, S.GROUP_CONF)) == 1
    assert S.known((1, S.GROUP_SURE - 0.01, 0.9)) is None
    assert S.known((1, 0.9, S.GROUP_CONF - 0.01)) is None


def test_maybe_not_bird_needs_local_and_parent_spread():
    assert S.maybe_not_bird([0.5, 0.5])
    assert not S.maybe_not_bird([0.5, 0.97])       # concentrated in the parent region: a bird off the list
    assert S.maybe_not_bird([0.97, 0.97], relaxed=True)
    assert not S.maybe_not_bird([0.995, 0.5], relaxed=True)


def test_maybe_not_bird_without_region():
    assert S.maybe_not_bird([S.NB_ANY_SPREAD - 0.01])
    assert not S.maybe_not_bird([S.NB_ANY_SPREAD])


def test_top_share_merges_outputs_of_one_species(monkeypatch):
    # outputs 0 and 1 are the same species (BirdTrace has several outputs for some species)
    idx, inv = np.array([0, 1, 2, 3]), np.array([0, 0, 1, 2])
    monkeypatch.setattr(S, "_species_index", lambda region: (idx, inv, 3))
    logits = np.log([0.3, 0.3, 0.2, 0.2])
    assert S.top_share(logits, "X", 1) == pytest.approx(0.6)
    assert S.top_share(logits, "X", 3) == pytest.approx(1.0)


def test_without_species_data_nothing_is_named_or_flagged(monkeypatch):
    monkeypatch.setattr(S, "data_dir", lambda: None)
    for f in (S.class_map, S.regions, S.region_mask, S._species_index):
        f.cache_clear()
    try:
        assert S.probs([[6019, 5.0], [12, 1.0]], "CN-53") == []
        assert not S.maybe_not_bird(S.spread(np.zeros(10480), "CN-53"))
    finally:
        for f in (S.class_map, S.regions, S.region_mask, S._species_index):
            f.cache_clear()


def test_point_in_polygon():
    square = np.array([[0, 0], [10, 0], [10, 10], [0, 10]], float)
    assert S._inside(5, 5, square)
    assert not S._inside(15, 5, square)
    assert not S._inside(5, -1, square)
