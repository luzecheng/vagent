"""Build real offline documents against small metadata fixtures. Media is not decoded here."""
import json
from pathlib import Path
import re

import pytest

from vagent.animation.v2.reviewer import write


def data(path: Path):
    html = path.read_text(encoding="utf-8")
    return json.loads(re.search(r'<script id="manifest" type="application/json">(.*?)</script>', html)[1])


def metadata(path, doc):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc), encoding="utf-8")


def movie(path):
    # Discovery uses nonempty files. Playback is covered by the offline browser test.
    path.write_bytes(b"test clip")


def test_empty_then_partial_then_complete(tmp_path):
    page = write(tmp_path)
    assert page == tmp_path/"animation_v2_review.html"
    assert data(page)["reels"] == []
    assert not data(page)["report"]
    movie(tmp_path/"animation_v1_baseline_9s.mp4")
    (tmp_path/"animation_v2_optimized_9s.mp4").touch()
    write(tmp_path)
    assert [v["id"] for v in data(page)["reels"][0]["sources"]] == ["v1"]
    movie(tmp_path/"animation_v2_optimized_9s.mp4")
    metadata(tmp_path/"build/slice/plan.json", {"plan": {
        "beats": [{"start": 10, "id": "raise", "type": "anticipation"}],
        "tracks": [{"start": 141, "character": "squirrel", "delays": {"eyes": 2, "brows": 6}},
                   {"start": 144, "character": "duck", "emotion": "neutral"}],
        "cameras": [{"frame": 110, "camera": "pair"}],
        "audio": [{"frame": 141, "sound": "curl_pop"}],
    }})
    write(tmp_path)
    reel, = data(page)["reels"]
    assert reel["id"] == "slice" and reel["frames"] == 270
    assert [v["id"] for v in reel["sources"]] == ["v1", "v2"]
    assert reel["markers"] == [
        [10,"动作","举起红梳"], [110,"机位","双人景"], [141,"声音","回弹声"],
        [143,"反应","卷卷 · 睁眼"], [144,"反应","啾啾 · 若无其事"], [147,"反应","卷卷 · 眉毛弹起"],
    ]
    assert page.read_bytes() == (tmp_path/"studio.html").read_bytes()
    for x in ("http://", "https://", "<script src", "fetch(", str(tmp_path)):
        assert x not in page.read_text(encoding="utf-8")
    initial = page.stat().st_mtime_ns
    assert write(tmp_path).stat().st_mtime_ns == initial


def test_episode_shot_jump_and_reel_labels(tmp_path):
    for stem in ("animation_v2_optimized_60s","animation_v2_emotions","animation_v2_timing",
                 "animation_v2_physics","animation_v2_episode02","animation_v1_v2_comparison"):
        movie(tmp_path/(stem+".mp4"))
        if stem not in ("animation_v2_optimized_60s", "animation_v1_v2_comparison"):
            metadata(tmp_path/(stem+".json"), {"frames": 90, "labels": [[0,"开场","intro"],[55,"反转"]]})
    metadata(tmp_path/"baseline/timeline.json", {"shots": [
        {"id": 1, "start": 0, "visual": "取景"}, {"id": 2, "start": 7, "visual": "举梳"}]})
    reels = {r["id"]: r for r in data(write(tmp_path))["reels"]}
    assert reels["first"]["markers"] == [[0, "分镜", "01 · 取景"], [210, "分镜", "02 · 举梳"]]
    assert reels["first"]["frames"] == 1800
    assert reels["comparison"]["frames"] == 270
    for key in ("second","physics","timing","emotions"):
        assert reels[key]["markers"][-1] == [55,"段落","反转"]
        assert reels[key]["frames"] == 90


def test_uses_measured_qc_not_requested_timing(tmp_path):
    label = "</script><script>alert(1)</script>"
    metadata(tmp_path/"animation_v2_qa_report.json", {
        "acceptance": {"cue_frame": 149, "requested_delays": {"mouth": 6}, "measured_delays": {"mouth": 8},
                       "gates": {"reaction_order": False}},
        "manual_review": [{"category": "gaze", "evidence": label}],
        "evidence": {"frames": {"decoded": 270}, "geometry": {"planted_slips": [[19,"foot",2.]]}},
        "baseline": {"median_tooth_axis_mm": 5.5},
        "spec": {"aac_offset_samples": {"149": 0, "154": None}},
    })
    page = write(tmp_path)
    assert label not in page.read_text(encoding="utf-8")
    doc = data(page)
    assert doc["report"] and doc["evidence"]["decoded"] == 270
    assert doc["evidence"]["manual"] == [["视线", label]]
    assert doc["evidence"]["detected"] == {"planted_slips": 1}
    assert doc["evidence"]["errors"] == {"149": 0, "154": None}
    assert doc["evidence"]["measures"]["measured_delays"]["mouth"] == 8
    assert not doc["evidence"]["measures"]["gates"]["reaction_order"]


@pytest.mark.parametrize("bad", [270, -1, True, 145.5])
def test_invalid_marker_leaves_existing_review_untouched(tmp_path, bad):
    movie(tmp_path/"animation_v2_optimized_9s.mp4")
    page = write(tmp_path)
    original = page.read_bytes()
    metadata(tmp_path/"build/slice/plan.json", {"plan": {"audio": [{"frame":bad,"sound":"lift"}]}})
    with pytest.raises(ValueError, match="Invalid clip marker"):
        write(tmp_path)
    assert page.read_bytes() == original


@pytest.mark.parametrize("redirect", [True,False])
def test_preserves_foreign_studio_page(tmp_path, redirect):
    target = tmp_path/"kept.html" if redirect else tmp_path/"studio.html"
    target.write_text("artist draft")
    if redirect:
        (tmp_path/"studio.html").symlink_to(target)
    with pytest.raises(ValueError):
        write(tmp_path)
    assert target.read_text() == "artist draft"
    assert not (tmp_path/"animation_v2_review.html").exists()



def test_motion_flags_are_seekable_candidates_separate_from_directed_beats(tmp_path):
    movie(tmp_path/"animation_v2_optimized_60s.mp4")
    metadata(tmp_path/"animation_v2_full_qa.json", {"evidence": {
        "geometry": {"planted_slips": [[182,"foot_l",2.], [182,"foot_r",2.9]],
                     "gaze_over_45": [[71,"duck"]], "head_intersections": [555]},
        "frames": {"jump_candidates": [71,99]},
    }})
    reel, = data(write(tmp_path))["reels"]
    assert reel["report"] == "animation_v2_full_qa.json"
    assert [x[0] for x in reel["markers"]] == [71,71,99,182,555]
    assert all(x[1] == "复核" for x in reel["markers"])
