"""Regression coverage for reusable Pulse Steps actions, without requiring Blender."""

import json
import math
from types import SimpleNamespace

import pytest

from vagent.cli import main
from vagent.episode.check import Report, _check_one_beat
from vagent.motions import BPM, LABELS, ORIGINAL, Dance
from vagent.motions.timeline import dance_cues, phrases


def test_registered_names_and_rig_targets():
    from robotfilm.poses import POSES, resolve
    from robotfilm.walker import KEYS

    assert set(ORIGINAL) == set(LABELS)
    assert len(ORIGINAL) == 42 and len(LABELS) == 16
    assert resolve("dance") is resolve("dance_groove")
    assert resolve("wave") is not resolve("pulse_wave")
    for move in LABELS:
        assert resolve(move) is POSES[move]
        animation = Dance([move], 120)
        assert animation.beats == 8 and animation.duration == 4
        frames = [resolve(move)(i / 10, 4) for i in range(41)]
        assert all(set(KEYS) <= set(p) and all(map(math.isfinite, p.values())) for p in frames)
        assert len({tuple(p.values()) for p in frames}) > 20
        for i in range(65):
            body = animation.at_beat(i / 8)
            heights = [p[2] for p, _ in body.feet]
            assert min(heights) >= 0.056 - 1e-6
            if move != "pulse_spring":
                assert min(heights) == pytest.approx(0.056)
            assert all(math.isfinite(x) for point in body.hands for x in point)


def test_native_impact_turn_jump_and_finale_are_retimable():
    dance = Dance(("pulse_spin", "pulse_spring", "pulse_finish"), 120)
    assert math.isclose(abs(dance.sample(3).turn), math.tau)
    assert min(p[2] for p, _ in dance.at_beat(8 + 6.25).feet) > 0.36
    assert dance.sample(11.6).face == "happy_cam"
    assert Dance().sample(0).face == "blink"
    assert Dance().duration == pytest.approx(336 * 60 / BPM)
    assert dance.sample(6.5) == Dance(dance.moves, 60).sample(13)
    assert Dance(("pulse_wave",)).at_beat(1.5).hands != dance.at_beat(1.5).hands
    # Sampling other sequences must not change the current phrase.
    earlier = dance.at_beat(14.5)
    Dance().at_beat(42)
    assert dance.at_beat(14.5) == earlier


def test_all_ordered_step_pairs_have_continuous_foot_and_pelvis_targets():
    for first in LABELS:
        for second in LABELS:
            seq = Dance((first, second))
            a, b = seq.at_beat(8 - 1e-5), seq.at_beat(8)
            for foot_a, foot_b in zip(a.feet, b.feet):
                assert math.dist(foot_a[0], foot_b[0]) < 1e-4
            assert math.dist(a.hips, b.hips) < 1e-4
            assert math.dist(a.spine, b.spine) < 1e-4
            assert all(math.dist(x, y) < 1e-4 for x, y in zip(a.hands, b.hands))


@pytest.mark.parametrize("bpm", [0, -3, math.nan, math.inf, False])
def test_bad_tempos(bpm):
    with pytest.raises(ValueError, match="BPM"):
        Dance(("pulse_wake",), bpm)


def test_cli_json_can_be_used_in_a_new_shot(capsys):
    assert main(["motion", "list", "--json"]) == 0
    rows = json.loads(capsys.readouterr().out)
    assert [r["pose"] for r in rows] == list(LABELS)
    assert main(["motion", "plan", "pulse_glide", "pulse_spin", "--bpm", "120"]) == 0
    beat = json.loads(capsys.readouterr().out)
    assert beat == {
        "walk": 0,
        "actions": [{"pose": "pulse_glide", "duration": 4}, {"pose": "pulse_spin", "duration": 4}],
    }
    tl = {"shots": [{"id": 7, "start": 10, "end": 18}]}
    # Seek into the first move rather than restarting from its first key.
    cues = dance_cues(tl, {7: beat}, clip_start=11)
    (group,) = phrases(json.loads(json.dumps(cues)))
    assert group.at(1, hook=0, limit=7)[0].beat == 4
    assert group.at(3, hook=0, limit=7)[0].beat == 8
    assert group.at(3, hook=0, limit=7)[1] == 1
    assert group.at(7, hook=0, limit=7) is None
    assert main(["motion", "plan", "--original"]) == 0
    assert tuple(x["pose"] for x in json.loads(capsys.readouterr().out)["actions"]) == ORIGINAL
    for opt in ([], ["pulse_typo"], ["--original", "pulse_spin"], ["pulse_spin", "--bpm", "nan"]):
        assert main(["motion", "plan", *opt]) == 2


def test_preserve_speech_gaps_hook_and_shot_limits():
    tl = {"shots": [{"id": 1, "start": 0.0, "end": 7.0}, {"id": 2, "start": 7.0, "end": 14.0}]}
    assert not dance_cues(tl, {1: {"pose": "dance"}, 2: {"pose": "wave"}})
    plan = {
        1: {"pose": "pulse_sway"},
        2: {
            "actions": [
                {"pose": "explain", "duration": 1},
                {"pose": "pulse_tut", "duration": 4},
                {"pose": "pulse_shuffle", "duration": 4},
            ]
        },
    }
    cues = dance_cues(tl, plan)
    g1, g2 = phrases(cues)
    assert g1.at(4, hook=4.5, limit=14) is None
    assert g1.at(4.5, hook=4.5, limit=14)[1] == 0
    assert g1.at(7, hook=4.5, limit=14) is None
    assert g2.at(7.5, hook=4.5, limit=14) is None
    assert g2.at(13, hook=4.5, limit=14)[0].beat == 10
    assert g2.at(14, hook=4.5, limit=14) is None
    assert g2.at(11, hook=4.5, limit=10) is None


def test_invalid_action_reports_the_shot_before_rendering(tmp_path):
    for name in ("pulse_spring", "pulse_sprng"):
        beat = {"actions": [{"pose": name, "duration": 4}]}
        report = Report(tmp_path, "pre-render", 1)
        _check_one_beat(3, beat, [], {3}, set(), False, report)
        assert ("BEATS007" in [e.code for e in report.issues]) == (name == "pulse_sprng")
    with pytest.raises(ValueError, match="pulse_sprng"):
        dance_cues({"shots": [{"id": 3, "start": 0, "end": 4}]}, {3: beat})


def test_3d_stage_cache_and_explicit_action_delivery(tmp_path, monkeypatch):
    from robotfilm import blender_cycles_episode as cycles

    made = []

    def stub(**kwargs):
        made.append(kwargs["dance_cues"])
        kwargs["out_mp4"].write_bytes(b"x" * 300_000)
        kwargs["out_sfx_wav"].write_bytes(b"RIFFdemo")

    monkeypatch.setattr(cycles, "render_full_cycles_episode_video", stub)
    tl = {"shots": [{"id": 1, "start": 5, "end": 9}], "duration": 9}
    settings = SimpleNamespace(CYCLES_LAKESIDE={"opening_headline": False})

    def stage(pose):
        settings.BEATS = {1: {"pose": pose}}
        return cycles.prepare_cycles_lakeside_stage(
            tmp_path, tl, settings, "zh", 1080, 1920, tmp_path / "voice.wav"
        )["mp4"]

    normal = stage("think")
    a = stage("pulse_wave")
    b = stage("pulse_spin")
    assert len({normal, a, b}) == 3
    assert stage("pulse_wave") == a
    assert len(made) == 3 and made[0] == []
    assert made[1] == [{"pose": "pulse_wave", "start": 5, "end": 9, "duration": 4}]
