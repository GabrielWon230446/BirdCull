"""Comparing two photos (gui/compare.py): which layout shows them bigger the first time."""
from birdcull.gui.compare import SIDE, STACK, best_layout


def test_portrait_photos_go_side_by_side():
    assert best_layout(1400, 860, [(4000, 6000), (4000, 6000)]) == SIDE


def test_landscape_photos_in_a_tall_window_go_one_above_the_other():
    assert best_layout(900, 1300, [(6000, 4000), (6000, 4000)]) == STACK


def test_wide_window_and_landscape_photos():
    # 3:2 photos in a 16:10 window: side by side shows them a little bigger
    assert best_layout(1440, 854, [(6000, 4000), (6000, 4000)]) == SIDE
    # panoramas stack
    assert best_layout(1440, 854, [(9000, 3000), (9000, 3000)]) == STACK
