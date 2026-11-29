"""Flocks by bird count (grouping.flock_hint) and the automatic not-a-bird decision (species.auto_not_bird,
core._apply_nonbird_marks)."""
from birdcull import core, grouping, species


def bird(**kw):
    return {"id": "a", "status": "bird", "conf": 0.8, "w": 6000, "h": 4000, "bbox": [0.4, 0.4, 0.6, 0.6], **kw}


def test_many_birds_make_a_flock_whatever_the_species():
    assert grouping.flock_hint(bird(n_many=grouping.FLOCK_MANY))
    assert grouping.flock_hint(bird(n_many35=grouping.FLOCK_MANY35))
    assert grouping.flock_hint(bird(n_birds=grouping.FLOCK_CONFIDENT))
    assert not grouping.flock_hint(bird(n_many=grouping.FLOCK_MANY - 1, n_many35=grouping.FLOCK_MANY35 - 1,
                                        n_birds=grouping.FLOCK_CONFIDENT - 1))
    assert not grouping.flock_hint(bird(n_many=3, n_birds=3))  # three laughingthrushes keep their species


def test_a_spread_answer_on_a_big_subject_is_not_a_bird():
    t = species.NB_AUTO
    assert species.auto_not_bird(bird(), [t - 0.1, t - 0.1]) == "spread"
    assert species.auto_not_bird(bird(), [t - 0.1, t + 0.01]) is None  # the wider list still finds a bird
    assert species.auto_not_bird(bird(), [species.NB_AUTO_ANY - 0.1]) == "spread"  # no region chosen


def test_tiny_or_crowded_birds_are_left_to_the_user():
    t = species.NB_AUTO - 0.1
    tiny = bird(bbox=[0.5, 0.5, 0.5 + species.NB_AUTO_SIDE / 2, 0.51])
    assert species.auto_not_bird(tiny, [t, t]) is None
    assert species.auto_not_bird(bird(n_many=grouping.FLOCK_MANY), [t, t]) is None


def test_an_animal_over_the_bird_more_sure_than_the_bird():
    dog = ["狗", species.NB_BEAST_CONF + 0.2, species.NB_BEAST_IOU + 0.1]
    assert species.auto_not_bird(bird(conf=0.6, beast=dog), [0.999, 0.999]) == "beast"
    assert species.auto_not_bird(bird(conf=0.95, beast=dog), [0.999, 0.999]) is None  # surer of the bird
    off = ["狗", 0.9, species.NB_BEAST_IOU - 0.2]
    assert species.auto_not_bird(bird(conf=0.6, beast=off), [0.999, 0.999]) is None  # a dog next to the bird


def test_automatic_decisions_yield_to_the_user_and_are_not_by_hand():
    r = bird(nb_auto="spread", eye_ok=True, sp=[[1, 0.5]])
    core._apply_nonbird_marks([r], {})
    assert r["status"] == "subject" and "nb_mark" not in r and "eye_ok" not in r
    r = bird(nb_auto="spread")
    core._apply_nonbird_marks([r], {"a": "bird"})
    assert r["status"] == "bird" and r["nb_mark"] == "bird"
