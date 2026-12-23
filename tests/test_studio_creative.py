"""The director operates on Studio commands, with or without source media."""
from copy import deepcopy
import json
from pathlib import Path
import shutil
import subprocess

import pytest

from vagent.studio import creative, projects


@pytest.fixture
def board(tmp_path):
    projects.create(tmp_path, "出门", "小熊向右跳到桌上。\nThe bear looks left.", 24)
    project = tmp_path/"出门"
    doc = projects.source_board(project, "zh")
    a, b = doc["shots"]
    a.update(frames=24, character="仔仔", prop="铃铛", hand="左", result="铃铛掉落")
    b.update(frames=24, character="仔仔", prop="铃铛", hand="右", mood="shocked", beat="payoff")
    return doc


def test_treatment_direction_continuity_and_real_patches(tmp_path, board):
    before = deepcopy(board)
    plan = creative.propose(board)
    assert board == before
    assert plan["duration"] == 2
    a, b = plan["shots"]
    assert a["cue"] == "jump" and a["side"] == 1
    assert b["cue"] == "reaction" and b["side"] == -1
    assert a["gaze"] == "铃铛" and b["mood"] == "shocked"
    assert b["start"] == 1 and "仔仔" in a["brief"]
    assert all(any(t in w for w in plan["warnings"]) for t in ("换手", "反转", "铃铛掉落", "后果"))
    for row in plan["shots"]:
        assert len({v["patch"]["zoom"] for v in row["variants"]}) >= 3
        for variant in row["variants"]:
            new = projects.validate_patch(tmp_path, board, row["id"], variant["patch"])
            shot = projects.index(new)[row["id"]]
            assert shot["frames"] - shot["hold"] == 24
    board["shots"][1].update(bridge="转身捡起铃铛", result="铃铛响起")
    assert not creative.propose(board)["warnings"]


@pytest.mark.parametrize("bad", [{"hold": 24}, {"frames": 0}, {"id": "s002"}, {"frames": True}])
def test_reject_invalid_times_and_ambiguous_ids(board, bad):
    board["shots"][0].update(bad)
    with pytest.raises(ValueError):
        creative.propose(board)


@pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="needs ffmpeg + ffprobe")
def test_actual_animatic_is_silent_and_moving(tmp_path, board):
    board["shots"][0].update(hold=5, zoom=1.5)
    cache = tmp_path/"cache"
    result = creative.animatic(board, cache)
    assert not result["cached"]
    path = Path(result["path"])
    streams = json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-of", "json", "-show_streams", str(path)]))["streams"]
    assert len(streams) == 1 and streams[0]["codec_type"] == "video"
    assert streams[0]["nb_frames"] == "48" and float(streams[0]["duration"]) == 2.
    # Exclude progress numbers. Motion must be visible on the stage itself.
    images = subprocess.check_output(["ffmpeg", "-v", "error", "-i", str(path),
                                      "-vf", "crop=480:210:20:90,scale=60:30",
                                      "-f", "rawvideo", "-pix_fmt", "gray", "-"])
    frame = 60 * 30
    assert sum(abs(x-y) for x,y in zip(images[:frame], images[8*frame:9*frame])) > 1000
    assert creative.animatic(board, cache)["cached"]
    path.write_bytes(b"bad video")
    assert not creative.animatic(board, cache)["cached"]
    board["shots"][0]["text"] = "Change the stage."
    alternative = Path(creative.animatic(board, cache)["path"])
    assert alternative != path
    # Replacing a cache entry with an unrelated, equally long video must trigger repair.
    alternative.write_bytes(path.read_bytes())
    assert not creative.animatic(board, cache)["cached"]


def test_cross_episode_handoff(board):
    board["continuity"] = {
        "previous":{"id":1, "party":["灰风", "墨羽"], "to":"岸边", "handoff":"桥断了"},
        "current":{"id":3, "party":["灰风"], "from":"洞口", "turn":"发现另一条河道"}}
    plan = creative.propose(board)
    assert "桥断了" in plan["summary"]
    assert all(any(t in w for w in plan["warnings"]) for t in ("岸边", "墨羽", "集号"))
    board["continuity"]["current"].update(id=2, party=["灰风", "墨羽"], **{"from":"岸边"})
    assert not any("跨集" in w for w in creative.propose(board)["warnings"])


def test_presenter_prefers_question_then_diagram(board):
    board["video"] = "robot2_portrait.mp4"
    board["shots"][0]["text"] = "Do we know?"
    board["shots"][1].update(mood="",text="左侧还是右侧")
    plan = creative.propose(board)
    assert [s["cue"] for s in plan["shots"]] == ["question", "explain"]
