"""Pieces of tools/build_species_data.py that need no downloads."""
import sys
import zlib
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import build_species_data as B  # noqa: E402

from birdcull import species as S  # noqa: E402


def test_name_keys():
    assert B.norm("Pere_Davids_Laughingthrush") == B.norm("Père David's Laughingthrush")
    assert B.norm("Mrs._Goulds_Sunbird") == B.norm("Mrs. Gould's Sunbird")
    assert B.norm("Black_Sawwing") != B.norm("Black Saw-wing")
    assert B.compact("Black_Sawwing") == B.compact("Black Saw-wing")


def test_subspecies_groups_count_as_their_species():
    tax = {"x": {"speciesCode": "x", "category": "species"},
           "x1": {"speciesCode": "x1", "category": "issf", "reportAs": "x"},
           "xy": {"speciesCode": "xy", "category": "hybrid"}}
    assert [B.to_species(tax[k], tax) for k in ("x", "x1", "xy")] == ["x", "x", None]


def test_ring_encoding_round_trips_through_species_reader():
    square = np.array([[100.0, 20.0], [101.0, 20.0], [101.0, 21.0], [100.0, 21.0], [100.0, 20.0]])
    (row,) = B.border_rows("T", 0, [{"geometry": {"type": "Polygon", "coordinates": [square.tolist()]}}])
    region, level, a, b, c, d, hole, blob = row
    assert (region, level, hole) == ("T", 0, 0)
    assert (a, b, c, d) == (20.0, 21.0, 100.0, 101.0)
    pts = np.frombuffer(zlib.decompress(blob), "<i4").reshape(-1, 2) / 100.0
    assert len(pts) == 4  # the closing repeat is dropped
    assert S._inside(100.5, 20.5, pts) and not S._inside(102.0, 20.5, pts)


def test_chinese_province_codes_cover_ebird():
    assert len(B.CN_LETTERS) == 31 and B.CN_LETTERS["53"] == "YN" and B.CN_LETTERS["64"] == "NX"


def test_inaturalist_queries():
    assert B.inat_queries("Humes_Warbler") == ["Humes Warbler", "Hume's Warbler"]
    assert B.inat_queries("Blue_Whistling-Thrush") == ["Blue Whistling-Thrush", "Blue Whistling Thrush"]
