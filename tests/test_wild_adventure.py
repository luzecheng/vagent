"""Offline checks for the season manifest, shot board and performance clock."""
import json
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf

from vagent.animation import wild
from vagent.animation.family import read_board
from vagent.animation.viewer import write_viewer
from vagent.cli import main
from vagent.tts.base import SR, Unit, text_units

S = Path(__file__).resolve().parents[1] / "examples/animation/wildheart"


def test_one_episode_only_and_no_overwrite(tmp_path):
    target = tmp_path / "studio"
    args = ["animation", "adventure", str(S/"season.json"), "--episode", "1", "--out", str(target)]
    assert main(args) == 0
    board = read_board((target/"animation.json").read_bytes())
    assert len(board.shots) == 18 and board.shots[6].speaker == "mother"
    assert json.loads((target/"continuity.json").read_text())["previous"] is None
    assert not (target/"build").exists()
    write_viewer(board, target, list(range(20)))
    html = (target/"studio.html").read_text()
    assert "vagent.wild/1" in html and "nuzzle" in html
    assert main(args) == 1
    # Missing-board behavior is independent of the latest finished episode.
    manifest = tmp_path / "season.json"
    manifest.write_bytes((S / "season.json").read_bytes())
    with pytest.raises(ValueError, match="still in development"):
        wild.start_episode(manifest, 3, tmp_path/"third")
    assert not (tmp_path/"third").exists()


@pytest.mark.parametrize(
    "episode,count",
    [(2, 24), (3, 21), (4, 22), (5, 22), (6, 24), (7, 22), (8, 22), (9, 18), (10, 23)],
)
def test_episode_preserves_lines_and_continuity(tmp_path, episode, count):
    target = tmp_path / f"episode{episode}"
    board_path = wild.start_episode(S / "season.json", episode, target)
    board = read_board(board_path.read_bytes())
    state = json.loads((target / "continuity.json").read_text())
    assert state["previous"]["to"] == state["current"]["from"]
    party = ["灰风", "墨羽"]
    if episode >= 5:
        party.append("木牙")
    if episode >= 6:
        party.append("雪角")
    if episode == 10:
        party.append("母狼")
    assert state["current"]["party"] == party
    heading = f"## {episode:02d} {board.title}"
    script = (S / "scripts.md").read_text().split(heading)[1].split("## ")[0]
    actors = {person["id"]: name for name, person in state["characters"].items()}
    lines = [s.text if s.speaker == "narrator" else f"{actors[s.speaker]}「{s.text}」"
             for s in board.shots]
    assert len(lines) == count
    assert lines == [line for line in script.splitlines() if line.strip()]
    assert (target / "cinema.json").exists()
    assert not (target / "build").exists()


def test_path_break_caught_before_episode_creation(tmp_path):
    doc = json.loads((S/"season.json").read_text())
    assert len(doc["episodes"]) == 10
    doc["episodes"][8]["from"] = "山谷新家"
    path = tmp_path/"season.json"
    path.write_text(json.dumps(doc))
    with pytest.raises(ValueError, match="continuity at episode 9"):
        wild.start_episode(path, 1, tmp_path/"bad")


def test_takes_and_captions():
    board = read_board((S/"01.json").read_bytes())
    assert len(list(wild.groups(board.shots))) == 10
    for take in wild.groups(board.shots):
        assert len({s.speaker for s in take}) == 1
        for shot in take:
            parts = list(wild.captions(shot.text))
            assert "".join(parts) == shot.text
            assert all(0 < len(p) <= 16 for p in parts)


def test_early_final_timestamp_cannot_clip_word(tmp_path, monkeypatch):
    board = read_board((S/"01.json").read_bytes())
    board.shots = [board.shots[16]]
    shot = board.shots[0]
    tokens = text_units(shot.text, "zh")
    sig = np.zeros(SR, dtype=np.float32)
    sig[:int(.92*SR)] = np.sin(np.arange(int(.92*SR))*.14)*.24
    words = [Unit(token, i*.06, (i+1)*.06) for i, token in enumerate(tokens)]
    monkeypatch.setattr(wild, "take_audio", lambda s, folder: ("cached", sig, words))
    plan = wild.prepare(board, tmp_path)
    audio, rate = sf.read(tmp_path/"build/voice.wav")
    assert len(audio) == plan["frames"] * (rate//30)
    assert plan["subs"][-1]["end"] >= 2.55+.92
    assert abs(audio[round((2.55+.87)*rate):round((2.55+.90)*rate)]).max() > .08
    assert shot.text == "".join(s["text"] for s in plan["subs"])


def test_blank_layer_fails(monkeypatch):
    import subprocess
    monkeypatch.setattr(subprocess, "check_output",lambda *args: bytes(540*960*3*2))
    with pytest.raises(ValueError, match="caption layers"):
        wild.inspect_type("unused", {"subs":[{"start":3,"end":5}]})


def test_episode_recorder_keeps_real_voice_ids_and_exact_syllable_timings(tmp_path):
    board = read_board((S / "02.json").read_bytes())
    board.shots = [board.shots[i] for i in (0, 2, 6)]
    voices = {"narrator": "story", "ink": "bird", "ash": "pup"}
    calls = []

    def record(shots, folder):
        calls.append(shots[0].speaker)
        tokens = text_units(shots[0].text, "zh")
        words = [Unit(token, i*.1, (i+1)*.1) for i, token in enumerate(tokens)]
        samples = np.sin(np.arange(len(tokens) * (SR//10))*.17).astype(np.float32) * .1
        return shots[0].speaker, samples, words

    with pytest.raises(ValueError, match="Provide episode voices"):
        wild.prepare(board, tmp_path, record_take=record, voices={"narrator": "story"})
    assert not calls
    plan = wild.prepare(board, tmp_path, record_take=record, voices=voices)
    assert calls == ["narrator", "ink", "ash"]
    assert [s["voice"] for s in plan["lines"]] == ["story", "bird", "pup"]
    assert "".join(s["text"] for s in plan["subs"]) == "".join(s.text for s in board.shots)
    assert plan["frames"] == len(plan["mouth"])
