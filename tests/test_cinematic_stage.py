"""Full-stage preflight, compatibility controls and deterministic cache isolation."""

import json
from types import SimpleNamespace

from robotfilm import three_actor
from robotfilm.speech_driver import build_speech_plan
from vagent.orchestrator import WORLD_THEMES


TIMELINE = {"duration": 2.0, "shots": [{"id": 1, "start": 0, "end": 2, "narration": "早上好。"}]}


def test_cinema_stage_has_legacy_switch_and_separate_cache():
    for theme in WORLD_THEMES:
        beats = SimpleNamespace(THREE3D_WORLD_THEME=theme)
        plan = build_speech_plan(None, TIMELINE, beats)
        assert plan["world_theme"] == theme
        assert plan["cinematic"] is True
        beats.THREE3D_CINEMATIC = False
        legacy = build_speech_plan(None, TIMELINE, beats)
        assert legacy["cinematic"] is False
        assert three_actor.compute_cache_key(plan, 1080, 1920, 30) != three_actor.compute_cache_key(
            legacy, 1080, 1920, 30
        )


def test_preflight_renders_full_world_without_actor_crop(tmp_path, monkeypatch):
    runs = []
    monkeypatch.setattr(three_actor, "resolve_node_bin", lambda: "node")
    monkeypatch.setattr(three_actor.subprocess, "run", lambda args, check: runs.append(args))
    beats = SimpleNamespace(THREE3D_WORLD_THEME="morning_metropolis")
    args = (tmp_path, TIMELINE, beats, "zh", 1080, 1920, None)
    stage = three_actor.prepare_three3d_actor(*args, qa_times=[.5], qa_full_stage=True)
    actor = three_actor.prepare_three3d_actor(*args, qa_times=[.5])
    assert "--stage-world" in runs[0] and "--clip" not in runs[0]
    assert "--stage-world" not in runs[1]
    assert stage.cache_dir != actor.cache_dir
    assert json.loads(stage.plan_path.read_text())["world_theme"] == "morning_metropolis"


def test_fingerprint_tracks_set_and_lens(tmp_path, monkeypatch):
    monkeypatch.setattr(three_actor, "ENGINE_DIR", tmp_path)
    first = three_actor.engine_fingerprint()
    (tmp_path / "cinema.js").write_text("lens")
    second = three_actor.engine_fingerprint()
    (tmp_path / "set_dressing.js").write_text("set")
    assert len({first, second, three_actor.engine_fingerprint()}) == 3


def test_morning_uses_daylight_exposure_but_still_checks_clipping():
    from vagent.qa.look_metrics import evaluate_gates, robot_look_profile

    daylight = robot_look_profile({"world_theme": "morning_metropolis"})
    assert robot_look_profile({"world_theme": "rainy_metropolis",
                               "world_spec": {"city_mode": "morning_clear"}}) == daylight
    night = robot_look_profile({"world_theme": "rainy_metropolis"})
    assert night == "robot_night"
    metrics = {"lumaP50": 0.44, "clipPct": 10.0}
    def warned(profile):
        return {w["metric"] for w in evaluate_gates(metrics, profile=profile)["warnings"]}

    assert "lumaP50" in warned(night)
    assert "lumaP50" not in warned(daylight)
    assert "clipPct" in warned(daylight)
