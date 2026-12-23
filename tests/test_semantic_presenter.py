"""Speaking gestures use both the script and actual delivery."""

import json
from types import SimpleNamespace

import numpy as np
import pytest
import soundfile as sf

from robotfilm import blender_cycles_episode as cycles
from vagent.cli import main
from vagent.episode.check import Report, _check_one_beat
from vagent.motions.timeline import accent_at, speech_layers, speech_phase
from vagent.tts.base import SR


def script(*lines, duration=3, start=0):
    shots = [
        dict(id=i + 1, start=start + i * duration, end=start + (i + 1) * duration, narration=line)
        for i, line in enumerate(lines)
    ]
    return dict(duration=shots[-1]["end"], shots=shots)


def plan(tl, beats=None, voice=None, **kwargs):
    return cycles.plan_presenter(tl, beats or {}, voice, hook_duration=0, **kwargs)


@pytest.mark.parametrize(
    "line,intent,move",
    [
        ("让我们换一个角度来看", "perspective", "pulse_glide"),
        ("Look from a different angle.", "perspective", "pulse_glide"),
        ("人生需要迈出第一步", "step", "pulse_shuffle"),
        ("We made a breakthrough today.", "breakthrough", "pulse_spring"),
        ("你会发现新的可能性", "discovery", "pulse_breeze"),
        ("让我们继续探索", "transition", "pulse_groove"),
        ("最重要的是持续学习", "takeaway", None),
        ("为什么没有结果？", "question", None),
        ("We did not make a breakthrough.", "restraint", None),
        ("没能取得突破", "restraint", None),
        ("要警惕盲目突破的风险", "caution", None),
    ],
)
def test_intent(line, intent, move):
    t = script(line)
    c = plan(t)["gesture_cues"][0]
    assert c["intent"] == intent
    assert c.get("motion", {}).get("pose") == move
    assert c == plan(t)["gesture_cues"][0]


@pytest.mark.parametrize(
    "lines",
    [
        ("过去需要学机器的语言", "现在机器学人的语言"),
        ("一个喜欢汽车", "一个喜欢恐龙"),
        ("We used to learn its language", "Now it learns ours"),
    ],
)
def test_spatial_contrast(lines):
    a, b = plan(script(*lines))["gesture_cues"]
    assert a["intent"] == "contrast_a" and b["intent"] == "contrast_b"
    assert speech_phase(a, a["accent"]) < 0.35 < 0.65 < speech_phase(b, b["accent"])


def test_question_restored_and_enumeration():
    tl = script("这真的有用吗？", "第一点", "第二点", "第三点")
    tl["shots"][0]["subs"] = [dict(text="这真的有用吗", start=0, end=2)]
    a, *rest = plan(tl)["gesture_cues"]
    assert a["intent"] == "question"
    assert [c["step"] for c in rest] == [0, 1, 2]
    assert all(c["gesture"] == "count_sequence" for c in rest)
    assert not list(speech_layers([a], 2.5))


def test_aligned_audio_peak_pause_pitch_and_clip(tmp_path):
    tl = script("我们终于取得了突破", "很轻的一次突破", "又一次突破", start=4)
    tl["sentences"] = [
        dict(
            start_sample=4 * SR,
            units=[dict(text="突", start=1.0, end=1.2), dict(text="破", start=1.2, end=1.4)],
        )
    ]
    t = np.arange(13 * SR) / SR
    amp = np.where((t > 4.4) & (t < 6.55), 0.24, 0.0)
    amp[(t > 5.16) & (t < 5.26)] = 0.44
    amp[(t > 7.3) & (t < 9.8)] = 0.04
    wave = amp * np.sin(2 * np.pi * t * np.where(t > 6.05, 230, 150))
    path = tmp_path / "voice.wav"
    sf.write(path, wave, SR)
    a, b, c = plan(tl, voice=path, clip_start=4)["gesture_cues"]
    assert a["timing"] == "aligned+voice" and 1.15 < a["accent"] < 1.28
    assert 0 < a["start"] < a["end"] < 3 and a["pitch_ratio"] > 1.14
    assert b["strength"] < a["strength"] and b["tone"] == "restrained"
    assert c["tone"] == "silent" and c["gesture"] == "rest"
    assert "motion" not in b and "motion" not in c
    m = a["motion"]
    assert m["peak"] == a["accent"]
    assert accent_at(m, m["start"]) is None and accent_at(m, m["end"]) is None
    body, weight = accent_at(m, m["peak"])
    assert weight == m["weight"] and all(pos[2] > 0 for pos, _ in body.feet)


def test_restrain_repetition_speed_and_mood():
    line = "终于取得了突破"
    a, b, c, d = plan(script(*([line] * 4)))["gesture_cues"]
    assert ["motion" in x for x in (a, b, c, d)] == [True, False, False, True]
    assert "motion" not in plan(script("我们终于可以从这里获得新的突破", duration=2))["gesture_cues"][0]
    assert "motion" not in plan(script(line), {1: {"mood": "tension"}})["gesture_cues"][0]


def test_authored_choices_and_legacy_mode():
    tl = script(*(["终于取得了突破"] * 4))
    p = plan(
        tl,
        {
            1: {"pose": "pulse_spin"},
            2: {"gesture": "heart_sincere"},
            3: {"pose": "stand", "auto_motion": False},
            4: {"actions": [dict(pose="point", duration=3)]},
        },
    )
    assert p["dance_cues"][0]["pose"] == "pulse_spin"
    assert all(c["manual"] and "motion" not in c for c in p["gesture_cues"])
    assert [c["gesture"] for c in p["gesture_cues"][1:]] == ["heart_sincere", "rest", "sky_point_right"]
    assert plan(tl, enabled=False)["gesture_cues"] == cycles.build_semantic_gesture_timeline(
        tl, hook_duration=0
    )
    with pytest.raises(ValueError, match="bogus"):
        plan(tl, {1: {"gesture": "bogus"}})


def test_verify_options(tmp_path):
    report = Report(tmp_path, "pre-render", 1)
    _check_one_beat(1, dict(gesture="typo", auto_motion="false"), [], {1}, set(), False, report)
    assert {e.code for e in report.issues} == {"BEATS007", "BEATS004"}


def test_cli_static_preview(tmp_path, capsys):
    path = tmp_path / "robot2"
    path.mkdir()
    (tmp_path / "timeline_en.json").write_text(
        json.dumps(script("We made a breakthrough today.", start=6))
    )
    (path / "beats.py").write_text(
        'BEATS = {1: {"gesture": "think_ponder"}}\nraise RuntimeError("must not execute")'
    )
    assert main(["motion", "preview", str(tmp_path), "--lang", "en", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["gesture_cues"][0]["gesture"] == "think_ponder"
    assert main(["motion", "preview", str(tmp_path)]) == 2


def test_real_stage_records_plan_on_cache_hits(tmp_path, monkeypatch):
    seen = []

    def stub(**kwargs):
        seen.append(kwargs["gesture_cues"])
        kwargs["out_mp4"].write_bytes(b"x" * 300_000)
        kwargs["out_sfx_wav"].write_bytes(b"RIFFdemo")

    monkeypatch.setattr(cycles, "render_full_cycles_episode_video", stub)
    tl = script("终于取得了突破", start=6)
    settings = SimpleNamespace(BEATS={}, CYCLES_LAKESIDE={"opening_headline": False})

    def stage():
        return cycles.prepare_cycles_lakeside_stage(
            tmp_path, tl, settings, "zh", 1080, 1920, tmp_path / "voice.wav"
        )["mp4"]

    a = stage()
    saved = tmp_path / "robot2/motion_plan_zh.json"
    saved.unlink()
    assert stage() == a and len(seen) == 1
    assert json.loads(saved.read_text())["gesture_cues"] == seen[0]
    assert seen[0][0]["motion"]["pose"] == "pulse_spring"
    settings.CYCLES_LAKESIDE["auto_motion"] = False
    assert stage() != a and len(seen) == 2
    assert "accent" not in seen[1][0]


def test_single_card_comparison_and_negation_across_subtitles():
    tl = script("一个喜欢汽车，一个喜欢恐龙", "我们没能", "取得真正的突破")
    a, _, b = plan(tl)["gesture_cues"]
    assert a["intent"] == "contrast" and a["gesture"] == "compare_left_right"
    assert b["intent"] == "restraint" and "motion" not in b


def test_arc_across_cards_settles_during_internal_pause(tmp_path):
    tl = script("转过身，发现它依然存在", duration=5)
    tl["shots"][0]["subs"] = [
        dict(start=0, end=2, text="转过身"),
        dict(start=2, end=5, text="发现它依然存在"),
    ]
    times = np.arange(5 * SR) / SR
    samples = 0.2 * np.sin(2 * np.pi * 170 * times)
    samples[(times > 0.65) & (times < 1.4)] = 0
    wav = tmp_path / "voice.wav"
    sf.write(wav, samples, SR)
    (cue,) = plan(tl, voice=wav)["gesture_cues"]
    assert cue["gesture"] == "look_back_check" and cue["end"] == 5
    assert next(speech_layers([cue], 1))[2] == 0
    assert next(speech_layers([cue], 3))[2] > 0.5
