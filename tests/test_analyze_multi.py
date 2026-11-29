"""Choosing the bird a frame is judged by when it shows several (birdcull.analyze)."""
import numpy as np
import pytest

A = pytest.importorskip("birdcull.analyze")


def test_candidates_skip_small_and_unsure_birds():
    birds = np.array([0, 1, 2, 3])
    conf = np.array([0.9, 0.4, 0.8, 0.7])
    xyxy = np.array([[0, 0, 200, 100],     # long side 200
                     [0, 0, 400, 100],     # largest, but YOLO is unsure
                     [0, 0, 120, 60],      # 120 >= half of 200
                     [0, 0, 90, 40]])      # 90 < half of 200: far-off bird
    assert A.bird_candidates(birds, conf, xyxy) == [0, 2]


def test_candidates_capped_largest_first():
    n = A.MULTI_MAX + 3
    xyxy = np.array([[0, 0, 100 + i, 50] for i in range(n)], float)
    got = A.bird_candidates(np.arange(n), np.full(n, 0.9), xyxy)
    assert got == list(range(n - 1, n - 1 - A.MULTI_MAX, -1))


def test_clearness_uses_eye_when_found():
    found = {"eye_vis": 0.9, "eye_min": 0.3, "eye_sharp": 1400, "bird_sharp": 1000}
    hidden = dict(found, eye_vis=0.1)
    assert A._clearness(found) == pytest.approx(0.7 * 1400 + 0.3 * 1000)
    assert A._clearness(hidden) == 1000


def test_only_bird_like_boxes_compete():
    assert A.bird_like_pool([1.0, 0.408, 0.913]) == [0]        # sunbird, blur, flower (DSC_0921)
    assert A.bird_like_pool([0.99, 1.0, 0.98]) == [0, 1, 2]    # three real birds
    assert A.bird_like_pool([0.2, 0.25]) == [0, 1]             # nothing bird-like: all compete
    assert A.bird_like_pool([None, 0.9]) == [1]
    assert A.bird_like_pool([None, None]) == [0, 1]            # BirdTrace not installed
