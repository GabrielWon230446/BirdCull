"""What the review page says about a photo: sharpness against its group (grouping.mark_sharpness),
manual decisions (core.settle), camera / exposure info (focus.photo_info)."""
from birdcull import core, focus, grouping


def bird(i, eye=1300.0, body=1000.0, **kw):
    return {"id": f"p{i}", "status": "bird", "decision": "keep", "eye_ok": True, "eye_vis": 0.9,
            "eye_sharp": eye, "bird_sharp": body, "bbox": [0.1, 0.1, 0.3, 0.3], **kw}


def test_sharpness_verdicts_follow_the_failure_rule():
    ms = [bird(0), bird(1, eye=1260, body=980), bird(2, eye=1150, body=900), bird(3, eye=1050, body=780)]
    grouping.mark_sharpness(ms)
    assert [m["sharp_word"] for m in ms] == ["clear", "clear", "soft", "blurry"]
    assert all(m["ref"] == "p0" for m in ms)
    assert (ms[3]["gap_eye"], ms[3]["gap_body"]) == (250.0, 220.0)
    # only one of the two far behind: a pose change, not a failure
    ms = [bird(0), bird(1, eye=1050, body=990)]
    grouping.mark_sharpness(ms)
    assert ms[1]["sharp_word"] == "soft"


def test_a_photo_already_in_the_trash_still_gets_its_verdict_but_is_no_reference():
    ms = [bird(0, eye=1500, body=1200, moved="_待删"), bird(1), bird(2, eye=1050, body=780, moved="_待删")]
    grouping.mark_sharpness(ms)
    assert ms[1]["sharp_word"] == "clear" and ms[1]["ref"] == "p1"  # the trashed sharper frame doesn't count
    assert ms[2]["sharp_word"] == "blurry"


def test_without_an_eye_the_whole_bird_decides():
    ms = [bird(0), bird(1, eye_ok=False, body=650)]
    grouping.mark_sharpness(ms)
    assert "gap_eye" not in ms[1] and ms[1]["sharp_word"] == "blurry"  # 350 behind >= 300


def test_manual_decisions_are_flagged_also_after_a_move():
    r = {"id": "a", "decision": "delete", "status": "bird", "moved": "_待删"}
    core.settle(r, {}, {"a": "delete"})
    assert r["manual"] and r["auto"] == "delete"
    r = {"id": "b", "decision": "keep", "status": "bird"}
    core.settle(r, {}, {})
    assert "manual" not in r


def test_photo_info_keeps_what_is_there():
    md = {"Model": "ILCE-7M5", "LensModel": "FE 200-600mm F5.6-6.3 G OSS", "FocalLength": 600,
          "FocalLengthIn35mmFormat": 900, "FNumber": 6.3, "ExposureTime": 0.002, "ISO": 5000,
          "ExposureCompensation": 0}
    assert focus.photo_info(md) == {"model": "ILCE-7M5", "lens": "FE 200-600mm F5.6-6.3 G OSS", "focal": 600.0,
                                    "focal35": 900.0, "f": 6.3, "t": 0.002, "iso": 5000.0, "ev": 0.0}
    assert focus.photo_info({"Model": "COOLPIX P1000", "FNumber": "undef"}) == {"model": "COOLPIX P1000"}
    assert focus.photo_info(None) == {}


def test_review_texts():
    from birdcull.gui import info
    assert info.shutter(0.002) == "1/500s" and info.shutter(2) == "2s"
    assert info.exposure_short({"t": 0.002, "f": 6.3, "iso": 5000.0}) == "1/500s · f/6.3 · ISO 5000"
    assert info.ev(0) == "±0 EV" and info.ev(-0.7) == "-0.7 EV" and info.ev(1.0) == "+1 EV"
