"""Independent shot contracts, replayed against local deliveries when available.

All mutations affect in-memory measurements only. They exercise rule sensitivity,
not the ability of a pixel detector to discover the same problem.
"""
from pathlib import Path
from shutil import which

import pytest

from vagent.qa.v2.events import Intent, evaluate, window
from vagent.qa.v2.media import decode, frame_signals
from vagent.qa.v2.project import load
from vagent.qa.v2.scene import inspect_scene

BASE = Path(__file__).resolve().parents[1]
MOVIES = {
    "slice": ("Curly-V2", "animation_v2_optimized_9s.mp4"),
    "ep03": ("Curly-Cinema-E03", "animation_zh.mp4"),
    "ep04": ("Curly-Cinema-E04-Seat", "animation_zh.mp4"),
}


def contract(name):
    return Intent.model_validate_json((BASE / "examples" / "critic-v2" / f"{name}.json").read_bytes())


@pytest.mark.parametrize("name", MOVIES)
def test_examples_are_bound_and_do_not_treat_schedules_as_sound(name):
    spec = contract(name)
    assert len(bytes.fromhex(spec.board_sha256)) == 32
    assert spec.fps and spec.events and spec.relations
    for event in spec.events:
        first, stop = window(event, [])
        assert event.min_frames <= stop - first
        assert not event.signal.endswith(".cue")
    sound = {event.id for event in spec.events if event.signal == "audio.rms"}
    assert sound and any(r.right in sound and r.dimension_id == 19 for r in spec.relations)


def replay(name):
    folder, movie = MOVIES[name]
    root = BASE / "output" / "Animation-Studio" / folder
    if not (root / movie).is_file():
        pytest.skip("Local production movie absent")
    if not (which("ffmpeg") and which("ffprobe")):
        pytest.skip("Local media decoder absent")
    spec = contract(name)
    media = decode(root / movie)
    project = load(root, media)
    assert project.trusted
    assert spec.fps == media.fps
    assert spec.board_sha256 == project.sources["rendered.json"]
    scene = inspect_scene(root, project.board, trusted=project.trusted)
    assert scene["coverage"]["pose_frames"] == len(media.pts)
    signals = frame_signals(media) | scene["signals"]

    def measure(**overrides):
        _, checks = evaluate(spec, project.shots, signals | overrides, media)
        return {c["event_id"]: c for c in checks}

    baseline = measure()
    assert len(baseline) == len(spec.events) + len(spec.relations)
    assert [c for c in baseline.values() if c["verdict"] != "pass"] == []
    return baseline, signals, measure


def test_slice_reaction_order_contact_and_late_mix():
    checks, signals, measure = replay("slice")
    parts = ("rebound", "eyes", "brows", "jaw", "body", "tail")
    assert [checks[k]["start_frame"] for k in parts] == [154, 156, 158, 160, 162, 166]

    curl = signals["curl"].copy()
    curl[154:185] = [curl[153]] * 31
    frozen = measure(curl=curl)
    assert frozen["rebound"]["verdict"] == "fail"
    assert frozen["eyes_after_pop"]["verdict"] == "unknown"

    teeth = signals["feather_teeth"].copy()
    teeth[94] = 0
    assert measure(feather_teeth=teeth)["stroke_two"]["verdict"] == "fail"

    jaw = signals["jaw"].copy()
    jaw[150:180] = jaw[146:176]
    late = measure(jaw=jaw)
    assert late["jaw"]["verdict"] == "pass"
    assert late["body_after_jaw"]["verdict"] == "fail"

    audio = signals["audio.rms"].copy()
    audio[146:161] = signals["audio.rms"][143:158]
    shifted = measure(**{"audio.rms": audio})
    assert shifted["pop_mix"]["verdict"] == "pass"
    assert shifted["rebound_sync"]["verdict"] == "fail"
    assert shifted["rebound_sync"]["evidence"][0]["measured_delay_frames"] == 3


def test_ep03_rebound_must_reverse_and_cross_the_set():
    checks, signals, measure = replay("ep03")
    assert checks["pause"]["start_frame"] < checks["return"]["start_frame"]
    x = signals["lead.0"].copy()
    x[788:819] = [x[787]] * 31
    stalled = measure(**{"lead.0": x})
    assert stalled["outbound"]["verdict"] == "pass"
    for key in ("pause", "return", "cross"):
        assert stalled[key]["verdict"] == "fail"
    assert stalled["return_sync"]["verdict"] == "unknown"


def test_ep04_mirror_timing_and_teleport_to_ground():
    checks, signals, measure = replay("ep04")
    for part in ("wink", "left", "right"):
        assert checks[f"echo_{part}"]["evidence"][0]["measured_delay_frames"] == 9
    hand = signals["hands.0"].copy()
    hand[1197:1224] = signals["owl_wings.0"][1197:1224]
    simultaneous = measure(**{"hands.0": hand})
    assert simultaneous["copy_left"]["verdict"] == "pass"
    assert simultaneous["echo_left"]["verdict"] == "fail"

    z = signals["z"].copy()
    z[1353:1361] = [z[1353]] * 8
    z[1361:1365] = [0] * 4
    dropped = measure(z=z)
    assert dropped["land"]["verdict"] == "pass"
    assert dropped["drop"]["verdict"] == "fail"
    assert (dropped["drop"]["start_frame"], dropped["drop"]["end_frame_exclusive"]) == (1360, 1362)
    assert dropped["land_sync"]["verdict"] == "fail"
