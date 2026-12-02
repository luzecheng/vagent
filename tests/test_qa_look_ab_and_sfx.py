"""Tests for Vagent look metrics, blind A/B sheets, CLI qa commands, and Micro-SFX enhancements."""
from __future__ import annotations

import json
from pathlib import Path

import cairo
import numpy as np
from PIL import Image

from vagent.audio.mix import (
    _pitch_shift_stereo,
    _render_sfx_bed,
    _soft_lowpass_stereo,
    compute_sfx_semitones,
    dedupe_sfx_events,
)
from vagent.cli import main as cli_main
from vagent.qa.ab_sheet import build_ab_sheet
from vagent.qa.look_metrics import (
    evaluate_gates,
    measure_cairo_surface,
    measure_image,
    measure_rgb,
)


def _synthetic_night_stage_rgb(w: int = 540, h: int = 960, *, empty_stage: bool = False) -> np.ndarray:
    """Create a deterministic portrait night scene with navy sky, moon, hills, and optional sky-stage cards."""
    img = np.zeros((h, w, 3), dtype=np.uint8)
    # Navy gradient sky + subtle pine silhouettes + horizon road grid
    yy, xx = np.ogrid[:h, :w]
    sky_grad = np.clip(14 + (yy / float(h)) * 24, 14, 48).astype(np.uint8)
    img[:, :, 0] = sky_grad // 2
    img[:, :, 1] = (sky_grad * 3) // 4
    img[:, :, 2] = np.clip(sky_grad * 2 + 12, 0, 255).astype(np.uint8)
    # Deterministic stars & subtle pine/road detail so background isn't 100% flat zero-gradient
    rng = np.random.default_rng(42)
    img[int(h * 0.62) :, :, :] = (14, 34, 28)
    img[int(h * 0.72) :, :, :] = (10, 12, 22)
    # Subtle pine tree teeth along horizon & road grid lines
    for x in range(10, w - 10, 22):
        img[int(h * 0.59) : int(h * 0.63), x : x + 4] = (24, 58, 42)
    for y in range(int(h * 0.74), h, 26):
        img[y : y + 2, :] = (28, 34, 48)
    # Moon disc
    moon = (xx - int(w * 0.72)) ** 2 + (yy - int(h * 0.14)) ** 2 <= (int(w * 0.04)) ** 2
    img[moon] = (242, 236, 214)
    # Crisp sky stage cards & typography rows inside (40..1040, 385..985)
    if not empty_stage:
        for row_f, col in (
            (0.22, (255, 209, 102)),
            (0.28, (244, 247, 251)),
            (0.34, (52, 232, 184)),
            (0.40, (244, 247, 251)),
            (0.46, (255, 90, 110)),
            (0.52, (255, 209, 102)),
        ):
            y0 = int(h * row_f)
            for cx in range(int(w * 0.10), int(w * 0.88), 26):
                img[y0 : y0 + 12, cx : cx + 16] = col
        # Subtitle bar in lower third
        for cx in range(int(w * 0.18), int(w * 0.82), 20):
            img[int(h * 0.78) : int(h * 0.81), cx : cx + 13] = (240, 242, 248)
    else:
        # Keep subtle ambient noise outside stage only
        _ = rng.integers(0, 2)
    return img


def test_look_metrics_detects_empty_stage_black_frame_and_target_drift(tmp_path):
    good_rgb = _synthetic_night_stage_rgb(empty_stage=False)
    m_good = measure_rgb(good_rgb)
    ev_good = evaluate_gates(m_good, profile="robot_night")
    assert m_good["shadowWarmth"] < 0.0
    assert m_good["stageEdgeEnergy"] > 0.015
    assert ev_good["ok"] is True

    # Empty sky stage should warn on stageEdgeEnergy
    empty_rgb = _synthetic_night_stage_rgb(empty_stage=True)
    ev_empty = evaluate_gates(measure_rgb(empty_rgb), profile="robot_night")
    assert ev_empty["ok"] is False
    assert any(w["metric"] == "stageEdgeEnergy" for w in ev_empty["warnings"])

    # Pure black frame fails generic sanity checks
    black = np.zeros((320, 180, 3), dtype=np.uint8)
    ev_black = evaluate_gates(measure_rgb(black), profile="generic")
    assert ev_black["ok"] is False

    # Target drift check via measure_image
    p_ref = tmp_path / "ref.png"
    p_bright = tmp_path / "bright.png"
    Image.fromarray(good_rgb).save(p_ref)
    bright_rgb = np.clip(good_rgb.astype(np.int32) + 85, 0, 255).astype(np.uint8)
    Image.fromarray(bright_rgb).save(p_bright)
    res_drift = measure_image(p_bright, profile="robot_night", target=p_ref)
    assert res_drift["ok"] is False
    assert any("drifted" in w["hint"] or w["metric"] == "lumaP50" for w in res_drift["warnings"])


def test_measure_cairo_surface_matches_rgb():
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 270, 480)
    cr = cairo.Context(surf)
    cr.set_source_rgb(0.08, 0.12, 0.24)
    cr.paint()
    cr.set_source_rgb(1.0, 0.82, 0.40)
    cr.rectangle(30, 120, 210, 40)
    cr.fill()
    surf.flush()
    m = measure_cairo_surface(surf, short_side=270)
    assert m["lumaP50"] > 0.05
    assert m["stageEdgeEnergy"] > 0.01


def test_ab_sheet_blind_shuffle_crops_key_and_cli(tmp_path):
    a_path = tmp_path / "old_render.png"
    b_path = tmp_path / "new_render.png"
    Image.fromarray(_synthetic_night_stage_rgb(270, 480, empty_stage=True)).save(a_path)
    Image.fromarray(_synthetic_night_stage_rgb(270, 480, empty_stage=False)).save(b_path)

    sheet_out = tmp_path / "ab" / "sheet_01.png"
    res = build_ab_sheet(
        [b_path],
        sheet_out,
        ref=a_path,
        crops=["0.1,0.2,0.8,0.3"],
        nearest=True,
    )
    assert Path(res["sheet"]).is_file()
    assert Path(res["key"]).is_file()
    assert res["labels"] == ["A", "B"]
    assert res["blind"] is True

    key_data = json.loads(Path(res["key"]).read_text(encoding="utf-8"))
    roles = {v["role"] for v in key_data["labels"].values()}
    assert roles == {"reference", "candidate"}
    assert len(key_data["crops"]) == 1

    # Deterministic re-run produces identical label assignment
    sheet_out_2 = tmp_path / "ab" / "sheet_02.png"
    res2 = build_ab_sheet([b_path], sheet_out_2, ref=a_path, crops=["0.1,0.2,0.8,0.3"], nearest=True)
    key2 = json.loads(Path(res2["key"]).read_text(encoding="utf-8"))
    assert [v["file"] for v in key_data["labels"].values()] == [v["file"] for v in key2["labels"].values()]

    # CLI wiring: vagent qa ab & vagent qa measure
    reveal_out = tmp_path / "ab" / "reveal.png"
    assert cli_main(["qa", "ab", str(a_path), str(b_path), "--out", str(reveal_out), "--reveal"]) == 0
    assert reveal_out.is_file()
    assert cli_main(["qa", "measure", str(b_path), "--profile", "robot_night", "--compact", "--strict"]) == 0


def test_sfx_dedupe_priority_and_anti_repeat_pitch():
    # Overlapping cluster inside 0.42s keeps highest-priority cue (chime > click)
    raw = [
        (1.00, "click", 0.24),
        (1.12, "chime", 0.22),
        (1.30, "pop", 0.25),
        (2.00, "click", 0.24),
        (2.60, "click", 0.24),
        (3.20, "click", 0.24),
    ]
    kept = dedupe_sfx_events(raw, min_gap_s=0.42)
    assert [ev[1] for ev in kept] == ["chime", "click", "click", "click"]

    # Consecutive same-name cues must differ by >= 1.0 semitones
    sts = compute_sfx_semitones(kept, seed=19)
    assert len(sts) == len(kept)
    click_sts = [st for (_, name, _), st in zip(kept, sts) if name == "click"]
    for a, b in zip(click_sts, click_sts[1:]):
        assert abs(b - a) >= 1.05

    # Deterministic on repeat
    assert compute_sfx_semitones(kept, seed=19) == sts


def test_sfx_dsp_pitch_lowpass_and_render_bed(tmp_path):
    t = np.linspace(0.0, 0.1, 4800, dtype=np.float32)
    tone = np.sin(2.0 * np.pi * 1000.0 * t)[:, None].repeat(2, axis=1)
    shifted = _pitch_shift_stereo(tone, 1.5)
    assert shifted.ndim == 2 and shifted.shape[1] == 2
    assert len(shifted) < len(tone)

    # High-frequency signal attenuated by warm low-pass and micro-faded cleanly at ends
    hf = np.sin(2.0 * np.pi * 12000.0 * t)[:, None].repeat(2, axis=1)
    softened = _soft_lowpass_stereo(hf, cutoff_hz=3000.0, sr=48000)
    assert float(np.std(softened)) < float(np.std(hf)) * 0.55
    assert abs(float(softened[0, 0])) < 1e-4
    assert abs(float(softened[-1, 0])) < 1e-4

    # Real bundled SFX cues render cleanly and deduplicate overlapping bursts
    bed, count = _render_sfx_bed(
        [(0.2, "click", 0.24), (0.3, "chime", 0.28), (1.0, "pop", 0.22)],
        n_samples=48000 * 2,
        work=tmp_path,
        seed=19,
    )
    assert bed.shape == (96000, 2)
    assert count == 2
    assert float(np.max(np.abs(bed))) > 0.01
