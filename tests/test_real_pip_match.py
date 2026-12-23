"""Independent, small camera and WAV fixtures for presenter cut-away decisions."""
from __future__ import annotations

import json

import numpy as np
import pytest
import soundfile as sf

from robotfilm import real_pip_match as real


@pytest.fixture()
def scene(tmp_path, monkeypatch):
    # Two physical takes. The longer one deliberately starts at a non-zero index.
    meta = {
        "fps": 25, "resolution": [1080, 1920], "total_frames": 105, "shot_cut_frames": [5],
        "segments": [
            {"segment_id": 0, "start_frame": 0, "end_frame": 5},
            {"segment_id": 1, "start_frame": 5, "end_frame": 105},
        ],
    }
    (tmp_path / "manifest.json").write_text(json.dumps(meta))
    crops = np.tile([76, 393, 853, 1], (105, 1))
    crops[:5, 3] = 0
    np.save(tmp_path / "circle_crops_25fps.npy", crops)
    # 1-second words with a repeated opening pattern at 25 fps. Each has quiet gaps.
    levels = np.tile(np.array([0., .15, .75, .95, .14]), 25)
    samples = np.repeat(levels, 960)
    tone = .12 * np.sin(2 * np.pi * 200 * np.arange(len(samples)) / 24000)
    sf.write(tmp_path / "voice.wav", samples * tone, 24000)
    # A plausible measured aperture, independent of the audio estimator.
    lips = np.tile(np.array([.22, .43, .82, .8, .37]), 20)
    monkeypatch.setattr(real, "_aperture", lambda pack, a, b: lips)
    cues = [{"id": f"{i+1}.1", "start": i, "end": i + 1, "text": "test"} for i in range(5)]
    return tmp_path, tmp_path / "voice.wav", cues


def test_forward_real_frame_or_content_only(scene):
    result = real.plan_presenter(*scene, fps=25, total_frames=125)
    assert result["segment"] == [5, 105]
    assert result["spans"][0]["mode"] == "real"
    src = np.array(result["frames"])
    assert src.shape == (125,)
    assert 113 <= np.count_nonzero(src >= 0) <= 125
    assert np.all((5 <= src[src >= 0]) & (src[src >= 0] < 105))
    advance = np.diff(src[:25])
    assert np.all((0 <= advance) & (advance <= 2))
    assert not np.any((advance[:-1] == 0) & (advance[1:] == 0))
    assert all(s["mode"] != "repair" for s in result["spans"])


def test_hide_and_local_repair_are_exact_half_open_intervals(scene):
    # A 4-frame line fits even when the take needs a restart.
    scene[2][0]["end"] = 4 / 25
    result = real.plan_presenter(*scene, fps=25, total_frames=125,
                                 hide_ids=["1.1"], repair_ids=["2.1", "3.1"])
    assert [s["mode"] for s in result["spans"]] == ["content", "repair", "repair", "real", "real"]
    src = np.array(result["frames"])
    assert np.all(src[:4] == -1) and src[4] >= 5 and src[-1] >= 5
    assert np.all((5 <= src[25:75]) & (src[25:75] < 105))
    assert np.all(np.isin(np.diff(src[25:75]), [0, 1, 2]))


def test_digital_silence_and_unmatched_articulation_respect_floor(scene, monkeypatch):
    monkeypatch.setattr(real, "_aperture", lambda *a: np.zeros(100))
    result = real.plan_presenter(*scene, fps=25, total_frames=125)
    assert result["frames"].count(-1) <= 12
    sf.write(scene[1], np.zeros(24000 * 5), 24000)
    result = real.plan_presenter(*scene, fps=25, total_frames=125)
    assert result["frames"].count(-1) <= 12


def test_bad_crops_and_cuts_fail_before_loading_any_faces(scene):
    pack, _, _ = scene
    crops = np.load(pack / "circle_crops_25fps.npy")
    crops[42, 1] = 650
    np.save(pack / "circle_crops_25fps.npy", crops)
    with pytest.raises(ValueError, match="subtitles"):
        real.plan_presenter(*scene, fps=25, total_frames=125)
    crops[42] = [76, 393, 853, 2]
    np.save(pack / "circle_crops_25fps.npy", crops)
    with pytest.raises(ValueError, match="cut"):
        real.plan_presenter(*scene, fps=25, total_frames=125)


def test_explicit_overrides_do_not_silently_miss(scene):
    with pytest.raises(ValueError, match="Unknown"):
        real.plan_presenter(*scene, fps=25, total_frames=125, repair_ids=["2.9"])
    with pytest.raises(ValueError, match="hide and repair"):
        real.plan_presenter(*scene, fps=25, total_frames=125, hide_ids=["1.1"], repair_ids=["1.1"])


def test_missing_audio_after_eof_stays_silent(scene):
    signal = real._energy(scene[1], 25, 200)
    assert len(signal) == 200 and np.all(signal[132:] == 0)


def test_excessive_manual_hide_is_bounded_and_reported(scene):
    result = real.plan_presenter(*scene, fps=25, total_frames=125, hide_ids=["1.1"])
    assert 0 < result["frames"][:25].count(-1) < 25
    assert result["frames"].count(-1) == 12
    assert result["spans"][0]["reason"] == "manual_hide_limited"


def test_detect_open_mouth_during_pause():
    # The last four frames are an audible stop, but the whole source has an open mouth.
    target = np.r_[np.full(40, .65), np.zeros(4)]
    path, reason = real._match(target, np.full(120, .65), np.zeros(120, bool))
    assert path is not None and reason == "open_during_pause"


def test_long_narration_restarts_only_when_invisible(scene):
    pack, voice, _ = scene
    audio, sr = sf.read(voice)
    sf.write(voice, np.tile(audio, 12), sr)
    cues = [{"id": str(i), "start": i, "end": i + 1, "text": ""} for i in range(60)]
    plan = real.plan_presenter(pack, voice, cues, fps=25, total_frames=1500)
    src = np.array(plan["frames"])
    assert np.count_nonzero(src >= 0) >= 1350
    assert src[0] >= 5 and src[-1] >= 5
    for take in np.split(src, np.where(src == -1)[0]):
        visible = take[take >= 0]
        if not len(visible):
            continue
        assert min(visible) >= 5 and max(visible) < 105
        steps = np.diff(visible)
        assert np.all(np.isin(steps, [0, 1, 2]))
        assert not np.any((steps[:-1] != 1) & (steps[1:] != 1))


def test_single_short_matched_cue_can_stay_visible(scene):
    pack, voice, cues = scene
    result = real.plan_presenter(pack, voice, cues[:1], fps=25, total_frames=25)
    assert result["spans"][0]["mode"] == "real"
    assert all(5 <= frame < 105 for frame in result["frames"])
    long = [dict(cues[0], end=5)]
    result = real.plan_presenter(pack, voice, long, fps=25, total_frames=125)
    assert result["frames"].count(-1) <= 12


def test_manual_cutaway_keeps_every_other_cue_fixed(scene):
    baseline = real.plan_presenter(*scene, fps=25, total_frames=125)
    hidden = real.plan_presenter(*scene, fps=25, total_frames=125, hide_ids=["1.1"])
    assert -1 in hidden["frames"][:25]
    assert hidden["frames"][25:] == baseline["frames"][25:]
    fixed = real.plan_presenter(*scene, fps=25, total_frames=125, repair_ids=["5.1"])
    assert fixed["frames"][:100] == baseline["frames"][:100]
    assert min(fixed["frames"][100:]) >= 5


@pytest.mark.parametrize("length", [1, 26, 125, 451, 1500])
def test_whole_film_coverage_includes_uncaptioned_time(scene, length):
    pack, voice, _ = scene
    cues = [dict(id="only", start=.2, end=2.)] if length > 25 else []
    plan = real.plan_presenter(pack, voice, cues, fps=25, total_frames=length)
    frames = np.asarray(plan["frames"])
    assert len(frames) == length
    assert 10 * np.count_nonzero(frames >= 0) >= 9 * length
    assert np.all((frames == -1) | ((5 <= frames) & (frames < 105)))
    # A new excerpt may only start behind a cutaway.
    adjacent = (frames[1:] >= 0) & (frames[:-1] >= 0)
    assert np.all(np.isin(np.diff(frames)[adjacent], [0, 1, 2]))


def test_quiet_boundaries_do_not_exhaust_long_film_allowance(tmp_path, monkeypatch):
    monkeypatch.setattr(real, "_segment", lambda *_: (790, 1168, 25))
    monkeypatch.setattr(real, "_aperture", lambda *_: np.full(378, .6))
    samples = np.arange(51 * 48000)
    tone = .3 * np.sin(2 * np.pi * 200 * samples / 48000)
    tone[(samples // 1920 + 5) % 127 < 10] = 0
    wav = tmp_path / "voice.wav"
    sf.write(wav, tone, 48000)
    cues = [dict(id=i, start=i / 25, end=(i + 117) / 25) for i in range(0, 1275, 127)]
    result = real.plan_presenter(tmp_path, wav, cues, fps=25, total_frames=1275)
    assert result["frames"].count(-1) <= 127


def test_manual_hide_has_priority_over_optional_restarts(tmp_path, monkeypatch):
    monkeypatch.setattr(real, "_segment", lambda *_: (790, 1168, 25))
    monkeypatch.setattr(real, "_aperture", lambda *_: np.full(378, .6))
    monkeypatch.setattr(real, "_energy", lambda *_: np.full(450, .6))
    cues = [dict(id=i, start=i, end=i + 1) for i in range(18)]
    result = real.plan_presenter(tmp_path, tmp_path / "voice.wav", cues, fps=25,
                                 total_frames=450, hide_ids=["2"])
    assert result["frames"][50:75] == [-1] * 25
    assert result["frames"].count(-1) <= 45


@pytest.mark.parametrize("length", [1, 23, 125, 1817])
def test_continuous_presenter_spans_pauses_and_reuses_only_forward_takes(scene, length, monkeypatch):
    # Long example exceeds both the WAV's duration and a dozen source passes.
    # Every alternative splice has a visible jump, except 81 -> 17.
    pack, voice, cues = scene
    delta = np.full((100, 100), 11.)
    delta[76, 12] = delta[12, 76] = 1.
    monkeypatch.setattr(real, "_camera_distances", lambda *_: delta)
    plan = real.plan_presenter(pack, voice, cues, fps=25, total_frames=length,
                               continuous=True, hide_ids=["1.1", "stale"])
    src = np.array(plan["frames"])
    assert len(src) == length and np.all((src >= 5) & (src < 105))
    assert plan["cutaways"] == []
    assert all(s["mode"] == "real" for s in plan["spans"])
    resets = np.flatnonzero(np.diff(src) < 0) + 1
    assert resets.tolist() == plan["joins"]
    if length >= 125:
        assert len(resets)
        assert all((src[j-1], src[j]) == (81, 17) for j in resets)
    steps = np.diff(src)
    assert np.all(np.isin(steps[steps >= 0], [0, 1, 2]))
    assert not np.any((steps[1:] == 0) & (steps[:-1] == 0))


def test_continuous_short_repair_takes_precedence_over_hide(scene, monkeypatch):
    monkeypatch.setattr(real, "_camera_distances", lambda *_: np.ones((100, 100)))
    result = real.plan_presenter(*scene, fps=25, total_frames=50, continuous=True,
                                 hide_ids=["1.1"], repair_ids=["1.1"])
    assert [span["mode"] for span in result["spans"]] == ["repair", "real"]
    assert result["spans"][0]["visible_frames"] == 25
    assert result["joins"] == []
    assert min(result["frames"]) >= 5


def test_native_size_change_inside_a_nominal_take_is_not_a_valid_step(scene):
    # The only discontinuity is a hard zoom between indices 54 and 55.
    from PIL import Image
    pack, voice, cues = scene
    camera = pack / "frames_25fps"
    camera.mkdir()
    for level, indices in ((20, range(5, 55)), (185, range(55, 105))):
        image = Image.new("L", (1080, 1920), level)
        for i in indices:
            image.save(camera / f"{i+1:05d}.jpg", quality=75)
    result = real.plan_presenter(pack, voice, cues, fps=25, total_frames=250, continuous=True)
    frames = np.array(result["frames"])
    assert np.all(frames < 55) or np.all(frames >= 55)
    assert np.diff(frames).min() < -2
