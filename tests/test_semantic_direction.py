from types import SimpleNamespace

import numpy as np

from robotfilm.speech_driver import build_speech_plan
from story.narrate import listen
from vagent.audio import narration
from vagent.cache import Cache
from vagent.episode.director import plan_six_acts
from vagent.qa import speaker
from vagent.tts.base import SR, Speech, proportional_timings


def test_clean_transcription_cannot_hide_a_different_voice(monkeypatch, tmp_path):
    class Provider:
        name = "cosyvoice"
        seed = 42
        reference_profile = "zero_shot:cv2:test:hash:text"

        def cache_identity(self):
            return {"profile": self.reference_profile}

        def synth(self, text, lang, voice, speed, **kwargs):
            signal = 0.1 if kwargs.get("seed", 42) == 42 else 0.2
            return Speech(
                np.full(SR, signal, np.float32), proportional_timings(text, lang, 0, 1), False, "test"
            )

    def measure(audio, profile):
        bad = audio.mean() < 0.15
        return {"reference": 0.4 if bad else 0.85, "flagged": bad}, None

    monkeypatch.setattr(speaker, "measure", measure)
    monkeypatch.setattr(narration, "_align", lambda *args: None)
    monkeypatch.setattr(
        narration,
        "_assess_take",
        lambda *args: {
            "heard": "测试",
            "err": 0,
            "needs_retry": False,
            "score": (0, 0, 0),
            "phonetic_diffs": [],
            "pitch_drift": 0,
        },
    )
    monkeypatch.setenv("VAGENT_TTS_ASR_RETRY", "1")
    args = (Provider(), "测试", "zh", "cv2:test", 1.0, Cache(tmp_path, "takes"))
    take = narration._synth_cached(*args)
    assert take.audio.mean() > 0.15
    assert narration._synth_cached(*args).from_cache
    flagged = listen(
        [("测试", take.audio)],
        alignment=[
            {
                "heard": "测试",
                "speaker_check": {"flagged": True, "reference": 0.4},
            }
        ],
    )
    assert flagged[0]["speaker_check"]["flagged"]


def test_final_audio_uses_trim_and_same_speaker_history(monkeypatch):
    segments = []

    def measure(clip, profile, previous):
        segments.append((clip[0], previous))
        return {"flagged": False}, clip[0]

    monkeypatch.setattr(speaker, "measure", measure)
    takes = [
        {
            "id": i + 1,
            "notes": [f"zero_shot:cv2:{name}:hash:text"],
            "start_sample": SR + i * 4,
            "end_sample": SR + (i + 1) * 4,
        }
        for i, name in enumerate(["me", "guest", "me"])
    ]
    speaker.audit_track(np.arange(12), takes, offset=1.0)
    assert segments == [(0, None), (4, None), (8, 0)]


def test_director_keeps_comparison_visible_and_respects_authored_camera():
    shots = [
        {
            "id": i + 1,
            "start": 5 * i,
            "end": 5 * i + 5,
            "narration": text,
            "subs": [{"text": text, "start": 5 * i + 0.35, "end": 5 * i + 4.5}],
        }
        for i, text in enumerate(["同样跑五公里", "很少运动", "马拉松跑者", "看见变化"])
    ]
    timeline = {"duration": 20.0, "shots": shots}
    act = plan_six_acts(timeline)[0]
    assert (act["builder"], act["turn"], act["t_end"]) == ("pace", 10.35, 15)
    beats = SimpleNamespace(
        THREE3D_SEMANTIC_DIRECTION=True,
        THREE3D_LAYOUT_MODES=True,
        BEATS={2: {"camera_rig": "low_hero", "three3d_style": "hook_direct"}},
    )
    plan = build_speech_plan(None, timeline, beats, fast_hook=True)
    assert all(s["layout_mode"] == "sky_stage" and s["move"] == "stand" for s in plan["shots"][:3])
    assert plan["shots"][1]["archetype"] == "hook_direct"
    assert plan["shots"][1]["world_state"]["camera_rig"] == "low_hero"
    assert plan["reserve_caption_space"]


def test_english_forest_reveals_guide_when_mentioned():
    shots = [
        {
            "start": 0.0,
            "end": 10.0,
            "subs": [
                {"start": 1.0, "text": "Two people enter a forest."},
                {"start": 6.0, "text": "The other knows the trails."},
            ],
        }
    ]
    act = plan_six_acts({"duration": 10.0, "shots": shots}, lang="en")[0]
    assert act["builder"] == "paths"
    assert act["turn"] == 6.0
