"""Photos in folders the user made themselves are left where they are by 应用更改, and photos the user
moved since the analysis keep their record (core.mark_user_dirs / settle / desired_dir / scan)."""
import json

import numpy as np
from PIL import Image

from birdcull import analyze, core, focus, models


def rec(path, decision="keep", status="bird", **kw):
    return {"id": path, "path": path, "decision": decision, "status": status, "dir_lang": "zh", **kw}


def test_sub_folders_are_the_users_own_only_next_to_photos_in_the_shoot_folder():
    flat = [rec("DSC_1.JPG"), rec("狗/DSC_2.JPG"), rec("狗/小狗/DSC_3.JPG")]
    core.mark_user_dirs(flat)
    assert [r.get("user_dir") for r in flat] == [None, "狗", "狗"]
    # every photo in sub-folders (camera card layout, one folder per day): they are the shoot itself
    nested = [rec("DCIM/100MSDCF/DSC_1.JPG"), rec("DCIM/101MSDCF/DSC_2.JPG")]
    core.mark_user_dirs(nested)
    assert all("user_dir" not in r for r in nested)


def test_a_photo_in_the_users_folder_is_kept_unless_deleted_by_hand():
    auto = rec("狗/DSC_1.JPG", decision="delete", user_dir="狗")
    core.settle(auto, {}, {})
    assert auto["decision"] == auto["auto"] == "keep"
    by_hand = rec("狗/DSC_2.JPG", decision="delete", user_dir="狗")
    core.settle(by_hand, {}, {"狗/DSC_2.JPG": "delete"})
    assert by_hand["auto"] == "keep" and by_hand["decision"] == "delete"
    in_shoot = rec("DSC_3.JPG", decision="delete")
    core.settle(in_shoot, {}, {})
    assert in_shoot["decision"] == "delete"


def test_apply_leaves_the_users_folder_alone():
    records = [
        rec("DSC_1.JPG", keep_dir="灰背鸫"),                       # sorted into its species folder
        rec("狗/DSC_2.JPG", user_dir="狗"),                         # kept: stays in 狗
        rec("狗/DSC_3.JPG", status="not_bird", decision="skip", user_dir="狗"),  # no subject: stays too
        rec("狗/DSC_4.JPG", decision="delete", user_dir="狗"),      # deleted by hand: to _待删
    ]
    plan = core.sync_plan({"records": records}, {"狗/DSC_4.JPG": "delete"})
    assert [(r["path"], cur, want) for r, cur, want in plan] == [
        ("DSC_1.JPG", "", "灰背鸫"), ("狗/DSC_4.JPG", "", "_待删")]
    # and back out of _待删 into the user's folder, not a species folder, when kept again by hand
    back = rec("狗/DSC_4.JPG", user_dir="狗", moved="_待删", keep_dir="灰背鸫")
    assert core.desired_dir(back) == ""
    assert [(cur, want) for _, cur, want in core.sync_plan({"records": [back]}, {"狗/DSC_4.JPG": "keep"})] == [
        ("_待删", "")]


def test_a_photo_the_user_moved_keeps_its_record(tmp_path, monkeypatch):
    from birdcull.analyze import ANALYSIS_VERSION
    root = tmp_path / "photos"
    cache = root / core.CACHE_DIR
    (root / "狗").mkdir(parents=True)
    cache.mkdir()
    # 应用更改 had moved it into 蓝孔雀; the user renamed that folder to 狗
    photo = root / "狗" / "DSC_1.JPG"
    Image.fromarray(np.zeros((40, 60, 3), np.uint8)).save(photo)
    st = photo.stat()
    old = [{"id": "old_id", "path": "DSC_1.JPG", "status": "unsure", "moved": "蓝孔雀",
            "sig": [st.st_size, st.st_mtime_ns, ANALYSIS_VERSION]}]
    (cache / "analysis.json").write_text(json.dumps(old), encoding="utf-8")
    assert core.folder_status(root)["new"] == 0

    def fake_analyze(*a, **k):
        raise AssertionError("analysed again")

    monkeypatch.setattr(analyze, "analyze", fake_analyze)
    monkeypatch.setattr(models, "Models", lambda *a, **k: type("M", (), {"dir": "-", "device": "cpu"})())
    monkeypatch.setattr(focus, "read_focus_points", lambda *a, **k: None)
    records, _ = core.scan(root, cache, log=lambda *_: None)
    assert [(r["id"], r["path"], r.get("moved")) for r in records] == [("old_id", "DSC_1.JPG", "狗")]


def test_no_stars_written_in_the_users_folder(tmp_path):
    from birdcull import ratings
    records = [rec("DSC_1.JPG"), rec("狗/DSC_2.JPG", user_dir="狗"),
               rec("狗/DSC_3.JPG", decision="delete", user_dir="狗", moved="_待删")]  # deleted by hand: 0 stars
    todo = ratings.pending({"records": records}, tmp_path)
    assert {i: w["r"] for i, w in todo.items()} == {"DSC_1.JPG": 3, "狗/DSC_3.JPG": 0}
