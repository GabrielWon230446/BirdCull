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


# ---------- species set by hand for single photos (改鸟种 on a photo, the selected ones or a group) ----------

def test_a_photo_set_by_hand_takes_that_species(tmp_path):
    rs = [{"id": "a", "status": "bird", "sp": [[2, 0.9], [1, 0.05]]},
          {"id": "b", "status": "bird", "sp": [[3, 0.6]]},
          {"id": "c", "status": "subject"}]
    core.mark_species(tmp_path, ["a", "c"], 1)
    marks = core._load_json(tmp_path / core.SPECIES_MARKS, {})
    assert marks == {"a": "litswi1", "c": "litswi1"}  # kept by eBird code
    core._apply_species_marks(rs, marks)
    assert rs[0]["sp"] == [[1, 1.0]] and rs[0]["sp_mark"] == 1 and rs[0]["sp_from"] == 2
    assert rs[0]["sp_auto"] == [[2, 0.9], [1, 0.05]]  # the model's answer, for the dialog's suggestions
    assert rs[0]["flock_mark"] == "single"            # a species by hand takes it out of the flock groups
    assert rs[1]["sp"] == [[3, 0.6]] and "sp_mark" not in rs[1]
    assert "sp" not in rs[2]                            # not a bird: the mark waits, unused
    core.mark_species(tmp_path, ["a"], None)            # back to the model
    assert core._load_json(tmp_path / core.SPECIES_MARKS, {}) == {"c": "litswi1"}


def test_a_hand_set_species_wins_over_the_folder_fix_and_keeps_the_first_answer():
    rs = [{"id": "a", "status": "bird", "sp": [[2, 0.9]]}]
    core.apply_species_edits(rs, {"asipas1": {"to": "comswi"}})   # 2 -> 3 for the folder
    core._apply_species_marks(rs, {"a": "pacswi"})                # then this photo -> 4
    assert rs[0]["sp"] == [[4, 1.0]] and rs[0]["sp_from"] == 2      # "corrected, the model said 2"
    rs = [{"id": "a", "status": "bird", "sp": [[2, 0.9]], "flock_mark": "flock"}]
    core._apply_species_marks(rs, {"a": "asipas1"})                 # the model's own answer, by hand
    assert "sp_from" not in rs[0] and rs[0]["flock_mark"] == "flock"  # the user's flock answer stays


def test_hand_set_species_never_share_a_group_with_another_species():
    import numpy as np
    from birdcull import grouping as G

    def r(i, sp, mark=False):
        d = {"id": i, "time": float(i), "status": "bird", "landscape": True, "bbox": [0.4, 0.4, 0.5, 0.5],
             "sp": [[sp, 1.0 if mark else 0.6]]}
        if mark:
            d["sp_mark"] = sp
        return d
    # one burst: eight frames the model thinks (unsure) are species 2, two the user set to 1
    rs = [r(k, 2) for k in range(8)] + [r(8, 1, True), r(9, 1, True)]
    S = np.full((10, 10), 0.97, np.float32)
    groups = G.scene_clusters(rs, None, S)
    assert sorted(len(g) for g in groups) == [2, 8]
    assert {x["id"] for g in groups for x in g if len(g) == 2} == {8, 9}
    # without the marks the same unsure answers stay in one group
    plain = [dict(x, sp=[[x["sp"][0][0], 0.6]]) for x in rs]
    for x in plain:
        x.pop("sp_mark", None)
    assert len(G.scene_clusters(plain, None, S)) == 1


def test_a_moved_photo_given_another_species_moves_again():
    r = {"id": "a", "path": "a.jpg", "status": "bird", "decision": "keep", "keep_dir": "白鹭", "moved": "苍鹭",
         "dir_lang": "zh"}
    assert core.sync_plan({"records": [r]}, {}) == []   # sorted already, nothing changed by hand
    r["sp_mark"] = 5
    assert core.sync_plan({"records": [r]}, {}) == [(r, "苍鹭", "白鹭")]
