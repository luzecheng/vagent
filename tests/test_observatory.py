"""Studio integration checks for the observatory, direction and clean text pass."""
from types import SimpleNamespace

import cairo

from robotfilm.cinematography import direct_shots
from robotfilm.robot_story import run_visual_preflight_gates
from robotfilm.speech_driver import build_speech_plan
from vagent.orchestrator import select_world_theme


def test_observatory_is_selectable_and_routes_bilingually():
    for text in ("从天文台用望远镜探索银河", "A telescope at the observatory"):
        assert select_world_theme(text)[0] == "cloud_observatory"
    assert select_world_theme("", override="云海天文台")[0] == "cloud_observatory"


def test_direction_uses_walk_gesture_and_narration():
    shots = [dict(start=5*i, end=5*i+5, framing="stage", mood="engaged", archetype="hook_direct")
             for i in range(4)]
    lines = [{"narration": s} for s in ("这是为什么？", "Compared with yesterday", "看这里", "向前走")]
    direct_shots(shots, lines, [{} for _ in shots], [dict(t0=0, t1=2)],
                 [dict(t_start=12, kind="sky_guide")], [dict(t=2.23, strength=.85)])
    cues = [s["performance"] for s in shots]
    assert [p["move"] for p in cues] == ["push", "pan", "truck", "pull"]
    assert cues[0]["track_walk"] and cues[0]["focus"] == "establish"
    assert cues[0]["accent"] == 2.23
    assert cues[2]["glance"] == 12 and cues[2]["focus"] == "reveal"


def test_camera_manual_priority_and_isolation():
    tl = {"duration": 5, "shots": [{"id": 1, "start": 0, "end": 5, "narration": "为什么？"}]}
    b = SimpleNamespace(THREE3D_WORLD_THEME="cloud_observatory",
                        BEATS={1: {"layout_mode": "sky_stage", "camera_move": "truck"}})
    def cue():
        return build_speech_plan(None, tl, b)["shots"][0].get("performance")

    assert cue()["move"] == "truck"
    b.THREE3D_AUTO_CAMERA = False
    assert cue()["move"] == "hold" and not cue()["track_walk"]
    b.THREE3D_CINEMATIC = False
    assert cue() is None


def test_reflective_floor_does_not_hide_a_real_subtitle_clip(tmp_path):
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 360, 640)
    def white_edge(ctx):
        ctx.set_source_rgb(1, 1, 1)
        ctx.rectangle(0, 500, 25, 35)
        ctx.fill()

    white_edge(cairo.Context(surface))
    film = SimpleNamespace(W=360, H=640, u=1, portrait=True, qa_full_stage=True, sky_overlay=None,
                           _sky_overlay_rect=lambda: None,
                           shots=[{"subs": [{"start": 0, "end": 2}]}], shot_at=lambda t: 0,
                           _words=lambda ctx, i, t: None)

    def errors():
        report = run_visual_preflight_gates(film, [("02_act", "body", 1.)], tmp_path, "zh",
                                            surfaces={"02_act": surface})
        return {item["code"] for item in report["errors"]}

    assert "SUBTITLE_CLIP" not in errors()
    film._words = lambda ctx, i, t: white_edge(ctx)
    assert "SUBTITLE_CLIP" in errors()
