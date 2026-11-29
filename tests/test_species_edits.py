"""The user's species fixes for a folder (core.apply_species_edits / edit_species)."""
import pytest

from birdcull import core, species

CODES = {1: "litswi1", 2: "asipas1", 3: "comswi", 4: "pacswi"}


@pytest.fixture(autouse=True)
def fake_species(monkeypatch):
    monkeypatch.setattr(species, "code_of", lambda sid: CODES.get(int(sid)))
    monkeypatch.setattr(species, "id_of", lambda code: {c: i for i, c in CODES.items()}.get(code))
    yield
    species.set_custom_names({})


def recs():
    return [{"id": "a", "sp": [[2, 0.9], [1, 0.05]]}, {"id": "b", "sp": [[3, 0.6], [2, 0.3]]}, {"id": "c"}]


def test_photos_taken_for_x_count_as_y():
    rs = recs()
    names = core.apply_species_edits(rs, {"asipas1": {"to": "litswi1"}})
    assert names == {}
    assert rs[0]["sp"] == [[1, 0.95]] and rs[0]["sp_from"] == 2
    assert rs[1]["sp"] == [[3, 0.6], [1, 0.3]] and "sp_from" not in rs[1]  # only its runner-up moved
    assert "sp" not in rs[2]


def test_name_only_keeps_the_species():
    rs = recs()
    names = core.apply_species_edits(rs, {"litswi1": {"name": "小白腰雨燕"}})
    assert names == {1: "小白腰雨燕"} and rs == recs()
    species.set_custom_names(names)
    assert species.name(1) == "小白腰雨燕" and species.folder_name(1) == "小白腰雨燕"


def test_fixes_for_species_no_longer_in_the_data_are_skipped():
    rs = recs()
    assert core.apply_species_edits(rs, {"gone1": {"to": "litswi1"}, "asipas1": {"to": "gone2"}}) == {}
    assert rs == recs()


def test_edit_species_chain_and_undo(tmp_path):
    assert core.edit_species(tmp_path, 2, 1) == {"asipas1": {"to": "litswi1"}}
    # then the user moves everything shown as 1 on to 3: the 2 -> 1 photos follow
    assert core.edit_species(tmp_path, 1, 3) == {"asipas1": {"to": "comswi"}, "litswi1": {"to": "comswi"}}
    # renaming 3 keeps the moves
    e = core.edit_species(tmp_path, 3, "  Common  Swift ")
    assert e["comswi"] == {"name": "Common Swift"} and e["asipas1"] == {"to": "comswi"}
    # back to the model for 3: drops what was moved onto it and its name
    assert core.edit_species(tmp_path, 3, None) == {}


def test_everything_shown_as_a_species_moves(tmp_path):
    core.edit_species(tmp_path, 2, 1)
    # all photos now shown as 1 (its own and the former 2) go to 2; 2 -> 2 is dropped
    assert core.edit_species(tmp_path, 1, 2) == {"litswi1": {"to": "asipas1"}}
