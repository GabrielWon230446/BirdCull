"""How 应用更改 sorts the files (core.FOLDER_MODES) and the XMP information it writes for Lightroom (ratings.py):
stars (精选 5, 次片 3), the reject flag, species and verdict keywords; written only when they change, the user's
own stars / flags / keywords left alone, undone exactly."""
import json

import pytest
from PIL import Image

from birdcull import core, exiftool


def rec(path, decision="keep", status="bird", **kw):
    return {"id": path, "path": path, "decision": decision, "status": status, "dir_lang": "zh", **kw}


# ---------- folder modes ----------
def test_folder_mode_of_older_folders():
    assert core.folder_mode({}) == "species"
    assert core.folder_mode({"species_folders": False}) == "trash"
    assert core.folder_mode({"species_folders": False, "folders": "stars"}) == "stars"
    assert core.folder_mode({"folders": "bogus"}) == "species"


def test_where_each_mode_puts_a_photo():
    keep = rec("a.jpg", keep_dir="白鹭")
    pick = rec("b.jpg", keep_dir="白鹭", pick=True)
    unknown = rec("c.jpg")  # species not known: no species folder
    gone = rec("d.jpg", decision="delete")
    person = rec("e.jpg", status="subject")

    def want(mode):
        return [core.desired_dir(dict(r, fmode=mode)) for r in (keep, pick, unknown, gone, person)]
    assert want("species") == ["白鹭", "白鹭", "", "_待删", "_非鸟"]
    assert want("stars") == ["3星_保留", "5星_精选", "3星_保留", "_待删", "_非鸟"]
    assert want("species_stars") == ["白鹭/3星_保留", "白鹭/5星_精选", "", "_待删", "_非鸟"]
    assert want("trash") == ["", "", "", "_待删", ""]
    assert want("none") == ["", "", "", "", ""]
    assert core.desired_dir(dict(gone, fmode="none", moved="_待删")) == "_待删"  # stays wherever it is
    assert core.desired_dir(dict(pick, fmode="stars", dir_lang="en")) == "5-star picks"
    assert core.desired_dir(dict(pick, fmode="stars", pick_mark="no")) == "3星_保留"  # F wins


def test_mode_none_moves_nothing_and_a_new_mode_never_resorts():
    recs = [rec("a.jpg", decision="delete", fmode="none"), rec("b.jpg", keep_dir="白鹭", fmode="none", moved="白鹭")]
    assert core.sync_plan({"records": recs}, {"a.jpg": "delete"}) == []
    # sorted by species before, stars now: stays, unless changed by hand (here F)
    r = rec("c.jpg", keep_dir="白鹭", moved="白鹭", fmode="stars")
    assert core.sync_plan({"records": [r]}, {}) == []
    r["pick_mark"] = "pick"
    assert [(cur, want) for _, cur, want in core.sync_plan({"records": [r]}, {})] == [("白鹭", "5星_精选")]
    # not moved yet: goes where the mode says
    n = rec("d.jpg", keep_dir="白鹭", fmode="species_stars")
    assert [want for _, _, want in core.sync_plan({"records": [n]}, {})] == ["白鹭/3星_保留"]


def test_photos_are_found_again_in_star_folders_inside_species_folders(tmp_path):
    (tmp_path / "白鹭" / "5星_精选").mkdir(parents=True)
    (tmp_path / "白鹭" / "5星_精选" / "DSC_1.JPG").write_bytes(b"x")
    idx = core._file_index(tmp_path)
    assert idx["DSC_1.JPG"] == "白鹭/5星_精选"
    assert idx["5星_精选/DSC_1.JPG"] == "白鹭"


def test_applied_decisions_and_picks_stay_until_undone(tmp_path):
    for d in ("ratings", "confirmed", core.PICKS_DIR):
        (tmp_path / d).mkdir()
    (tmp_path / "ratings" / "b1.json").write_text("{}")  # an apply that only wrote XMP information (mode none)
    (tmp_path / "confirmed" / "b1.json").write_text(json.dumps({"a": "delete"}))
    (tmp_path / core.PICKS_DIR / "b1.json").write_text(json.dumps({"b": True}))
    assert core._settled(tmp_path, []) == {"a": "delete"}
    assert core._settled_picks(tmp_path) == {"b": True}
    (tmp_path / "ratings" / "b1.json").rename(tmp_path / "ratings" / "b1.undone")
    assert core._settled(tmp_path, []) == {} and core._settled_picks(tmp_path) == {}


def test_preview_follows_the_mode(tmp_path):
    groups = [{"members": ["a.jpg", "b.jpg"], "species": 7}]
    recs = [rec("a.jpg", group=0, pick=True, fmode="species", keep_dir="白鹭"),  # as regroup left them
            rec("b.jpg", group=0, decision="delete", fmode="species")]
    result = {"records": recs, "groups": groups, "params": {"folders": "species", "folder_lang": "zh", "ratings": False}}
    import birdcull.species as species
    keep = species.folder_name
    species.folder_name = lambda sid, lang="zh": "白鹭"
    try:
        sp = core.apply_preview(result, tmp_path)
        st = core.apply_preview(result, tmp_path, "species_stars")
        no = core.apply_preview(result, tmp_path, "none", True)
    finally:
        species.folder_name = keep
    assert (sp["trash"], sp["sorted"], sp["bases"], sp["photos"]) == (1, 1, 1, 2)
    assert st["sorted"] == 1 and st["folders"] == 1 and st["bases"] == 1
    assert no["trash"] == no["sorted"] == 0 and no["photos"] == 2 and no["xmp"]["flag"] == 1
    assert recs[0].get("fmode") == "species"  # the preview works on copies


# ---------- what is written ----------
def test_keywords(monkeypatch):
    from birdcull import ratings, species
    monkeypatch.setattr(species, "name", lambda sid, lang=None: "白鹭" if lang == "zh" else "Little Egret")
    result = {"groups": [{"species": 7}, {"species": None, "flock": True}], "params": {"folder_lang": "zh"}}
    r = rec("a.jpg", group=0, pick=True)
    assert ratings.keywords(r, result) == ["BirdCull|精选", "鸟种|白鹭"]
    assert ratings.wanted(dict(r, pick=False), result) == {"r": 3, "kw": ["BirdCull|次片", "鸟种|白鹭"], "f": None}
    assert ratings.wanted(dict(r, decision="delete"), result) == {"r": 0, "kw": ["BirdCull|废片", "鸟种|白鹭"], "f": -1}
    assert ratings.keywords(rec("b.jpg", group=1), result) == ["BirdCull|次片", "BirdCull|鸟群"]
    assert ratings.keywords(rec("c.jpg", status="subject"), result) == ["BirdCull|非鸟"]
    assert ratings.keywords(rec("d.jpg", status="unsure", decision="skip"), result) == ["BirdCull|无法确定"]
    assert ratings.keywords(dict(r, dir_lang="en"), result) == ["Bird species|Little Egret", "BirdCull|Pick"]
    assert ratings.keywords(rec("e.jpg", sp_mark=3), result) == ["BirdCull|次片", "鸟种|白鹭"]  # set by hand


need_tool = pytest.mark.skipif(exiftool.find() is None, reason="ExifTool not installed")


def _jpg(path, rating=None, keywords=()):
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (64, 48), (90, 120, 80)).save(path, quality=90)
    args = ([f"-XMP-xmp:Rating={rating}"] if rating is not None else []) + [f"-XMP-dc:Subject+={k}" for k in keywords]
    if args:
        exiftool.shared().run(["-overwrite_original", *args, str(path)])


def _read(path):
    d = json.loads(exiftool.shared().run(["-j", "-n", "-XMP:all", str(path)]).decode("utf-8"))[0]
    for k in ("Subject", "HierarchicalSubject"):
        v = d.get(k)
        d[k] = sorted(str(x) for x in v) if isinstance(v, list) else ([str(v)] if v is not None else [])
    return d


@need_tool
def test_round_trip_with_exiftool(tmp_path, monkeypatch):
    from birdcull import ratings, species
    monkeypatch.setattr(species, "name", lambda sid, lang=None: "白鹭")
    root, cache = tmp_path / "shoot", tmp_path / "shoot" / ".birdcull"
    cache.mkdir(parents=True)
    _jpg(root / "a.jpg")                                 # JPG only: written inside the file
    (root / "b.NEF").write_bytes(b"not really a raw")    # RAW only: a sidecar b.xmp is created
    _jpg(root / "c.jpg", rating=2, keywords=["白鹭"])    # SuperPicky's stars and species keyword
    _jpg(root / "d.jpg")                                 # RAW+JPG: the RAW's sidecar carries it, the JPG is left
    (root / "d.NEF").write_bytes(b"raw")
    before_c = _read(root / "c.jpg")
    recs = [rec("a.jpg", group=0, pick=True), rec("b.NEF", group=0), rec("c.jpg", group=0, decision="delete"),
            rec("d.jpg", group=0, companions=["d.NEF"])]
    (cache / "analysis.json").write_text(json.dumps([{"id": r["id"], "path": r["path"],
                                                      "companions": r.get("companions", [])} for r in recs]))
    result = {"records": recs, "groups": [{"species": 7}], "params": {"folder_lang": "zh"}}
    n, errs = ratings.write_ratings(root, cache, result, "b1")
    assert not errs and n == 4
    a, b, c, d = (_read(root / f) for f in ("a.jpg", "b.xmp", "c.jpg", "d.xmp"))
    assert a["Rating"] == 5 and a["Subject"] == ["白鹭", "精选"]
    assert a["HierarchicalSubject"] == ["BirdCull|精选", "鸟种|白鹭"] and "Pick" not in a
    assert b["Rating"] == 3 and b["Subject"] == ["次片", "白鹭"]
    assert c["Rating"] == 0 and c["Pick"] == -1 and c["Subject"] == ["废片", "白鹭"]
    assert d["Rating"] == 3 and "Rating" not in _read(root / "d.jpg") and not _read(root / "d.jpg")["Subject"]
    assert ratings.write_ratings(root, cache, result, "b2") == (0, [])  # nothing changed: nothing written

    # c kept after all; in Lightroom the user flagged a as a pick and took 精选 off it, and a is now deleted
    recs[2]["decision"] = "keep"
    exiftool.shared().run(["-overwrite_original", "-XMP-xmpDM:Pick=1", "-XMP-dc:Subject-=精选",
                           "-XMP-lr:HierarchicalSubject-=BirdCull|精选", str(root / "a.jpg")])
    recs[0]["decision"] = "delete"
    n, errs = ratings.write_ratings(root, cache, result, "b3")
    a, c = _read(root / "a.jpg"), _read(root / "c.jpg")
    assert not errs and c.get("Pick") is None and c["Rating"] == 3 and c["Subject"] == ["次片", "白鹭"]
    assert a["Pick"] == 1 and a["Rating"] == 0 and a["Subject"] == ["废片", "白鹭"]  # the user's own flag stays

    ratings.undo_ratings(root, cache, "b3")
    ratings.undo_ratings(root, cache, "b1")
    assert not (root / "b.xmp").exists() and not (root / "d.xmp").exists()
    after_c = _read(root / "c.jpg")
    keys = ("Rating", "Pick", "Good", "Subject", "HierarchicalSubject")
    assert {k: after_c.get(k) for k in keys} == {k: before_c.get(k) for k in keys}
    a = _read(root / "a.jpg")
    assert a.get("Pick") == 1 and a.get("Rating") is None and a["Subject"] == [] and a["HierarchicalSubject"] == []


@need_tool
def test_old_four_stars_become_three_unless_changed_since(tmp_path):
    from birdcull import ratings
    root, cache = tmp_path / "shoot", tmp_path / "shoot" / ".birdcull"
    cache.mkdir(parents=True)
    _jpg(root / "a.jpg", rating=4)   # as BirdCull 2.1 wrote it
    _jpg(root / "b.jpg", rating=2)   # changed in Lightroom since
    (cache / "ratings.json").write_text(json.dumps({"a.jpg": 4, "b.jpg": 4}))
    (cache / "analysis.json").write_text(json.dumps([{"id": "a.jpg", "path": "a.jpg"}, {"id": "b.jpg", "path": "b.jpg"}]))
    result = {"records": [rec("a.jpg"), rec("b.jpg")], "groups": [], "params": {"folder_lang": "zh"}}
    ratings.write_ratings(root, cache, result, "b1")
    a, b = _read(root / "a.jpg"), _read(root / "b.jpg")
    assert a["Rating"] == 3 and b["Rating"] == 2
    assert a["Subject"] == b["Subject"] == ["次片"]
