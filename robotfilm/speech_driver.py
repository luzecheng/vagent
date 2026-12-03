"""Audio-driven 3D storytelling planner for Vagent's Three.js talking robot actor.

Reads any episode's voiceover WAV + Whisper-aligned timeline (+ optional beats module)
and produces a deterministic 30fps ``speech_plan.json`` driving:
  - Real-time 7-band FFT mouth waveform & loudness breathing
  - Automatic vocal emphasis peaks (syllable micro-nods & hand beat impulses)
  - 6 expressive 3D storytelling archetypes mapped from shot pose/mood/position
  - Gaze targets (camera eye-contact <-> Manim sky stage check-ins)
  - Natural deterministic blink cadence aligned with gaze transitions
  - Unified physical stage track: calm integer-step human walks (walk-in + intermittent
    back-and-forth pacing + planted stand-and-talk beats) coupled 1:1 with a Steadicam
    ``cam_world_x`` that drives ``world.py`` parallax scrolling with zero foot sliding.
"""
from __future__ import annotations

import json
import math
import re
import wave
from pathlib import Path
from typing import Any

import numpy as np
from scipy.ndimage import gaussian_filter1d

ARCHETYPES = (
    "hook_direct",
    "empathy_shrug",
    "enumerate_123",
    "present_sky",
    "chest_sincere",
    "confident_closer",
)

BAND_EDGES = (
    (120, 320),
    (320, 620),
    (620, 1050),
    (1050, 1700),
    (1700, 2600),
    (2600, 4000),
    (4000, 6800),
)

# Physical calibration: 1.72m robot occupies 19.8% of portrait height (34% landscape)
ROBOT_HEIGHT_M = 1.72
PORTRAIT_H_FRAC = 0.198
LANDSCAPE_H_FRAC = 0.34
STEP_LENGTH_M = 0.52       # Calm, natural human half-stride (~0.52m per step)
CALM_STEP_SEC = 0.68       # Unhurried human walk cadence (~1.47 steps/s, ~0.76 m/s)


def pixels_per_meter(width: int, height: int) -> float:
    h_frac = PORTRAIT_H_FRAC if height > width else LANDSCAPE_H_FRAC
    return (float(height) * h_frac) / ROBOT_HEIGHT_M


def _smoothstep(e0: float, e1: float, x: float) -> float:
    t = max(0.0, min(1.0, (x - e0) / max(1e-6, e1 - e0)))
    return t * t * (3.0 - 2.0 * t)


def _smootherstep(e0: float, e1: float, x: float) -> float:
    t = max(0.0, min(1.0, (x - e0) / max(1e-6, e1 - e0)))
    return t * t * t * (t * (t * 6.0 - 15.0) + 10.0)


def _read_mono_wav(wav_path: Path) -> tuple[np.ndarray, int]:
    with wave.open(str(wav_path), "rb") as w:
        sr = int(w.getframerate())
        nch = int(w.getnchannels())
        sw = int(w.getsampwidth())
        raw = w.readframes(w.getnframes())
    if sw == 2:
        arr = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    elif sw == 4:
        arr = np.frombuffer(raw, dtype=np.int32).astype(np.float32) / 2147483648.0
    else:
        arr = np.frombuffer(raw, dtype=np.uint8).astype(np.float32) / 128.0 - 1.0
    if nch > 1:
        arr = arr.reshape(-1, nch).mean(axis=1)
    return arr, sr


def extract_acoustic_frames(
    wav_path: Path | None,
    duration: float,
    fps: int = 30,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Return (frames, emphasis_peaks) at ``fps`` frames per second."""
    n_frames = max(1, int(math.ceil(max(0.1, float(duration)) * fps)))
    if wav_path is None or not Path(wav_path).is_file():
        empty_frames = [
            {
                "t": round(i / fps, 4),
                "rms": 0.0,
                "mouth": 0.0,
                "speaking": 0.0,
                "onset": 0.0,
                "bands": [0.0] * len(BAND_EDGES),
            }
            for i in range(n_frames)
        ]
        return empty_frames, []

    mono, sr = _read_mono_wav(Path(wav_path))
    if len(mono) == 0:
        return extract_acoustic_frames(None, duration, fps=fps)

    hop = sr / float(fps)
    win_len = max(256, int(sr * 0.048))
    hann = np.hanning(win_len)
    freqs = np.fft.rfftfreq(win_len, d=1.0 / sr)
    band_masks = [(freqs >= lo) & (freqs < hi) for lo, hi in BAND_EDGES]

    rms_raw = np.zeros(n_frames, dtype=np.float32)
    bands_raw = np.zeros((n_frames, len(BAND_EDGES)), dtype=np.float32)

    for i in range(n_frames):
        center = int((i + 0.5) * hop)
        start = max(0, center - win_len // 2)
        seg = mono[start : start + win_len]
        if len(seg) < win_len:
            seg = np.pad(seg, (0, win_len - len(seg)))
        rms_raw[i] = float(np.sqrt(np.mean(seg * seg)))
        spec = np.abs(np.fft.rfft(seg * hann))
        for b, mask in enumerate(band_masks):
            bands_raw[i, b] = float(np.sqrt(np.mean(spec[mask] ** 2))) if mask.any() else 0.0

    rms_scale = max(float(np.percentile(rms_raw, 96)), 1e-4)
    rms_norm = np.clip(rms_raw / rms_scale, 0.0, 1.25)
    mouth_open = np.clip(gaussian_filter1d(rms_norm, sigma=0.75) ** 0.72, 0.0, 1.0)
    speaking = np.clip(gaussian_filter1d((rms_norm > 0.14).astype(np.float32), sigma=1.4), 0.0, 1.0)

    rms_smooth = gaussian_filter1d(rms_norm, sigma=1.1)
    onset = np.maximum(0.0, np.diff(rms_smooth, prepend=rms_smooth[0]))
    onset = gaussian_filter1d(np.clip(onset * 3.8, 0.0, 1.0), sigma=0.9)

    bands_norm = np.zeros_like(bands_raw)
    for b in range(bands_raw.shape[1]):
        sc = max(float(np.percentile(bands_raw[:, b], 96)), 1e-4)
        bands_norm[:, b] = np.clip(gaussian_filter1d(bands_raw[:, b] / sc, sigma=0.65) ** 0.75, 0.0, 1.0)

    energy_score = 0.65 * rms_smooth + 0.35 * onset
    peaks: list[dict[str, Any]] = []
    min_gap = int(round(1.35 * fps))
    last_i = -min_gap
    for i in range(2, n_frames - 2):
        if i - last_i < min_gap:
            continue
        v = float(energy_score[i])
        if (
            v >= 0.48
            and speaking[i] >= 0.45
            and v >= float(energy_score[i - 1])
            and v >= float(energy_score[i + 1])
        ):
            peaks.append({
                "t": round(i / fps, 3),
                "strength": round(min(1.0, v / 0.92), 3),
            })
            last_i = i

    frames = [
        {
            "t": round(i / fps, 4),
            "rms": round(float(rms_norm[i]), 3),
            "mouth": round(float(mouth_open[i]), 3),
            "speaking": round(float(speaking[i]), 3),
            "onset": round(float(onset[i]), 3),
            "bands": [round(float(v), 3) for v in bands_norm[i]],
        }
        for i in range(n_frames)
    ]
    return frames, peaks


def _classify_shot_archetype(
    idx: int,
    total_shots: int,
    shot: dict[str, Any],
    beat: dict[str, Any],
    has_sky_overlay: bool,
) -> tuple[str, str, str]:
    """Return (archetype, mood, gaze_mode) for one shot."""
    explicit = str(beat.get("three3d_style") or "").strip().lower()
    pose = str(beat.get("pose") or "").strip().lower()
    actions = beat.get("actions") or []
    if not pose and isinstance(actions, (list, tuple)) and actions:
        first_act = actions[0]
        if isinstance(first_act, dict):
            pose = str(first_act.get("pose") or "").strip().lower()

    beat_mood = str(beat.get("mood") or "").strip().lower()
    text = f"{shot.get('text') or ''} {shot.get('narration') or ''} {shot.get('line') or ''}".lower()

    if explicit in ARCHETYPES:
        archetype = explicit
    elif idx == total_shots - 1:
        archetype = "confident_closer"
    elif idx == 0:
        archetype = "hook_direct"
    elif pose in {"shrug", "cross_arms", "shake_head", "think", "crouch"} or beat_mood == "tension" or "?" in text or "？" in text:
        archetype = "empathy_shrug"
    elif pose in {"heart", "breathe", "reflect", "bow"}:
        archetype = "chest_sincere"
    elif pose in {"look_up", "point", "celebrate", "wave", "clap", "jump"}:
        archetype = "present_sky" if has_sky_overlay else "hook_direct"
    elif pose in {"explain", "read"} or any(tok in text for tok in ("first", "second", "third", "step", "1.", "2.", "3.", "首先", "其次", "最后", "第一", "第二", "第三")):
        archetype = "enumerate_123"
    elif has_sky_overlay:
        cycle = ("present_sky", "enumerate_123", "hook_direct", "chest_sincere")
        archetype = cycle[idx % len(cycle)]
    else:
        cycle = ("hook_direct", "enumerate_123", "empathy_shrug", "chest_sincere")
        archetype = cycle[idx % len(cycle)]

    if archetype == "empathy_shrug":
        mood = "empathy"
    elif archetype in {"confident_closer", "chest_sincere"} or beat_mood == "warm":
        mood = "happy"
    elif pose in {"think", "reflect", "read"}:
        mood = "think"
    else:
        mood = "engaged"

    if archetype == "present_sky" and has_sky_overlay:
        gaze = "sky_checkin"
    elif archetype == "empathy_shrug":
        gaze = "camera_tilt"
    else:
        gaze = "camera"

    return archetype, mood, gaze


def _compute_blink_times(duration: float, shot_starts: list[float]) -> list[float]:
    blinks: list[float] = []
    t = 1.45
    step_idx = 0
    while t < duration - 0.25:
        blinks.append(round(t, 3))
        t += 2.85 + ((step_idx * 37) % 10) * 0.14
        step_idx += 1

    for st in shot_starts[1:]:
        cand = round(max(0.3, st - 0.12), 3)
        if cand < duration - 0.25 and all(abs(cand - b) > 0.85 for b in blinks):
            blinks.append(cand)
    return sorted(blinks)


SEMANTIC_CUE_KINDS = (
    "compare_ab",
    "think_temple",
    "sky_guide",
    "count_steps",
    "heart_sincere",
)

_RE_COMPARE_AB = re.compile(
    r"(\bvs\.?\b|\bversus\b|\binstead of\b|\brather than\b|\bcompare\b|\bbetter than\b|"
    r"flat\s+cutout|还是|而不是|不是.+而是|相比|对比|一边.+一边|一面.+一面|\d+\s*[万千百亿%元块]?\s*(?:vs|对|比|还是)\s*\d+)",
    re.IGNORECASE,
)
_RE_THINK_TEMPLE = re.compile(
    r"(问自己|想一想|仔细想|思考|试想|为什么|难道|有没有想过|一个问题|你会发现|"
    r"\bask yourself\b|\bwhy\s+settle\b|\bimagine\b|\bthink about\b|\bwonder\b|\bquestion\b)",
    re.IGNORECASE,
)
_RE_SKY_GUIDE = re.compile(
    r"(你看|看看|画面|图表|数据|曲线|结构|上方|动画|模型|演示|看板|榜单|"
    r"\blook at\b|\bsee how\b|\bchart\b|\bgraph\b|\bdiagram\b|\blive 3d\b|\breal-time\b|\btalking narrator\b|\bscreen\b|\bvisual\b)",
    re.IGNORECASE,
)
_RE_COUNT_STEPS = re.compile(
    r"(第一|第二|第三|第四|首先|其次|最后|步骤|三点|两点|三条|"
    r"\bfirst\b|\bsecond\b|\bthird\b|\bstep\s*[1-4]\b|\b1\.|\b2\.|\b3\.)",
    re.IGNORECASE,
)
_RE_HEART_SINCERE = re.compile(
    r"(其实|真诚|实用|排场|本质|真正|核心|记住|关键是|说到底|真心|"
    r"\bhonestly\b|\bpractical\b|\bmatters\b|\bcore\b|\bheart\b|\btruth\b|\bremember\b|\bauthenti)",
    re.IGNORECASE,
)


def extract_semantic_cues(
    shots_raw: list[dict[str, Any]],
    duration: float,
    *,
    has_sky_overlay: bool = True,
    cover_end: float = 1.55,
    walk_segments: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Extract time-stamped semantic gesture & gaze anchors from subtitles + visual keyframes.

    Kinds:
      - ``compare_ab``: left hand holds low (option A) -> right hand raises higher (option B)
      - ``think_temple``: right index finger taps temple + curious head tilt + asymmetric brow
      - ``sky_guide``: look up at Manim sky animation -> return eye contact -> friendly nod
      - ``count_steps``: rhythmic open-hand enumeration beats
      - ``heart_sincere``: left hand over glowing heart core + warm open right hand
    """
    cues: list[dict[str, Any]] = []
    min_start = max(0.25, float(cover_end) * 0.72)
    walks = list(walk_segments or [])

    def _overlaps(t0: float, t1: float, pad: float = 0.25) -> bool:
        return any(not (t1 + pad <= c["t_start"] or t0 - pad >= c["t_end"]) for c in cues)

    def _clamp_around_walks(t0: float, t1: float, max_end: float) -> tuple[float, float] | None:
        """If a semantic cue falls inside a walk segment, nudge it cleanly right after the robot plants its feet."""
        for seg in walks:
            wt0 = float(seg["t0"]) - 0.25
            wt1 = float(seg["t1"]) + 0.28
            if t0 < wt1 and t1 > wt0:
                t0 = max(t0, wt1)
                t1 = min(max_end, max(t1, t0 + 1.55))
        if t1 - t0 < 0.85:
            return None
        return t0, t1

    # 1. Subtitle-level fine-grained semantic matching (highest precision!)
    for idx, sh in enumerate(shots_raw):
        sh_end = min(float(duration) - 0.15, float(sh.get("end", duration)))
        subs = sh.get("subs") or []
        if not subs:
            txt = str(sh.get("narration") or sh.get("text") or sh.get("line") or "").strip()
            if txt:
                subs = [{"start": float(sh.get("start", 0.0)), "end": float(sh.get("end", 0.0)), "text": txt}]
        for sub in subs:
            text = str(sub.get("text") or "").strip()
            if not text:
                continue
            t0 = max(min_start, float(sub.get("start", 0.0)))
            t1 = min(sh_end, float(sub.get("end", t0 + 1.5)))
            if t1 - t0 < 0.75:
                t1 = min(sh_end, t0 + 1.45)
            clamped = _clamp_around_walks(t0, t1, sh_end)
            if clamped is None:
                continue
            t0, t1 = clamped
            if t1 <= t0 + 0.5 or _overlaps(t0, t1, pad=0.18):
                continue

            kind: str | None = None
            strength = 0.92
            if _RE_COMPARE_AB.search(text):
                kind = "compare_ab"
                t1 = min(sh_end, max(t1, t0 + 2.1))
            elif _RE_THINK_TEMPLE.search(text) or ("?" in text or "？" in text):
                kind = "think_temple"
                t1 = min(sh_end, max(t1, t0 + 1.6))
            elif has_sky_overlay and _RE_SKY_GUIDE.search(text):
                kind = "sky_guide"
                t1 = min(sh_end, max(t1, t0 + 2.2))
            elif _RE_COUNT_STEPS.search(text):
                kind = "count_steps"
            elif _RE_HEART_SINCERE.search(text):
                kind = "heart_sincere"
                strength = 0.85

            if kind:
                cues.append({
                    "t_start": round(t0, 3),
                    "t_end": round(t1, 3),
                    "kind": kind,
                    "side": -1 if (idx % 2 == 0) else 1,
                    "strength": strength,
                    "trigger": text[:48],
                })

    # 2. Automatic visual-keyframe sky gaze check-ins when a new sky panel / act appears
    if has_sky_overlay and shots_raw:
        last_sky_t = -10.0
        for idx, sh in enumerate(shots_raw):
            st = float(sh.get("start", 0.0))
            en = min(float(duration) - 0.25, float(sh.get("end", st + 2.0)))
            has_diag = bool(sh.get("diagram_zh") or sh.get("diagram_en") or idx == 0)
            if not has_diag:
                continue
            cand_t0 = max(float(cover_end) + 0.35, st + 0.45) if idx == 0 else st + 0.55
            cand_t1 = min(en, cand_t0 + 2.35)
            clamped = _clamp_around_walks(cand_t0, cand_t1, en)
            if clamped is None:
                continue
            cand_t0, cand_t1 = clamped
            if cand_t1 - cand_t0 < 1.35:
                continue
            if cand_t0 - last_sky_t < 6.5:
                continue
            if not _overlaps(cand_t0, cand_t1, pad=0.45):
                cues.append({
                    "t_start": round(cand_t0, 3),
                    "t_end": round(cand_t1, 3),
                    "kind": "sky_guide",
                    "side": -1 if (idx % 2 == 0) else 1,
                    "strength": 0.90,
                    "trigger": f"sky_keyframe_shot_{sh.get('id', idx + 1)}",
                })
                last_sky_t = cand_t0

    cues.sort(key=lambda c: c["t_start"])
    return cues


def build_stage_track(
    plan_shots: list[dict[str, Any]],
    duration: float,
    fps: int,
    *,
    walk_in_enabled: bool,
    pace_enabled: bool,
    cover_end: float,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[float]]:
    """Build deterministic always-forward walk segments + Steadicam-tracked 30fps stage track.

    Key cinema guarantees:
      1. Always walks forward along the midnight road (``dir = +1``, never walking backward!)
         so passing streetlamps, mountains, and pines create a continuous journey sensation.
      2. Every walk segment has an EXACT integer number of steps (2 or 3 calm steps at ~0.72 m/s),
         so every stop plants both boots cleanly on the road before smoothly pivoting to face camera.
      3. Exports ``stop_marks`` (the exact world X coordinates where the robot stops to speak) so
         ``stage_world.js`` automatically places streetlamps cleanly to the side of every stop mark.
    """
    segments: list[dict[str, Any]] = []
    cur_x = 0.0
    stop_marks_set: set[float] = {0.0}

    # Segment 0: Calm 3-step forward walk-in from left (~1.56m over ~2.15s)
    if walk_in_enabled and plan_shots and plan_shots[0].get("framing") != "closeup":
        steps_in = 3
        dist_in = steps_in * STEP_LENGTH_M  # 1.56m
        dur_in = max(2.05, min(2.45, steps_in * CALM_STEP_SEC + 0.15))
        start_x = -dist_in
        segments.append({
            "kind": "walk_in",
            "t0": 0.0,
            "t1": round(dur_in, 4),
            "x0": round(start_x, 4),
            "x1": 0.0,
            "steps": steps_in,
            "dir": 1,
        })
        cur_x = 0.0

    # Always-forward journey rhythm across body shots:
    # - Shot 0 (after walk-in): stands calmly planted to deliver the opening hook.
    # - Middle shots: walks 2-3 calm steps FORWARD (+X) to the next road mark, stops & turns to audience!
    # - Final shot: stands planted for the warm closing manifesto.
    n_shots = len(plan_shots)
    for idx, s in enumerate(plan_shots):
        if not pace_enabled or s.get("framing") in {"closeup", "medium"}:
            continue
        move_pref = str(s.get("move") or "auto").lower()
        st = float(s["start"])
        en = float(s["end"])
        shot_dur = en - st

        if move_pref == "stand":
            continue
        if move_pref == "auto":
            if idx == 0 or idx == n_shots - 1:
                continue
            if n_shots > 5 and (idx % 3 == 0):
                continue

        if shot_dur < 2.6:
            continue

        # Always advance forward (+1) along the midnight road unless explicitly forced left in beats.py
        d = -1 if move_pref == "left" else 1
        steps = 3 if shot_dur >= 4.2 else 2
        target_x = cur_x + d * steps * STEP_LENGTH_M

        walk_dur = round(steps * (CALM_STEP_SEC + 0.06), 4)
        t0 = round(st + 0.28, 4)
        t1 = round(min(en - 0.55, t0 + walk_dur), 4)
        if t1 - t0 < steps * 0.58:
            steps = 2
            target_x = cur_x + d * steps * STEP_LENGTH_M
            t1 = round(min(en - 0.45, t0 + steps * (CALM_STEP_SEC + 0.04)), 4)

        if t1 > t0 + 1.0:
            segments.append({
                "kind": "pace",
                "t0": t0,
                "t1": t1,
                "x0": round(cur_x, 4),
                "x1": round(target_x, 4),
                "steps": steps,
                "dir": d,
            })
            cur_x = target_x
            stop_marks_set.add(round(cur_x, 4))

    stop_marks = sorted(stop_marks_set)

    # Sample 30fps robot_world_x, step_phase, walk_blend, travel_dir, in_entrance
    n_frames = max(1, int(math.ceil(max(0.1, duration) * fps)))
    dt = 1.0 / float(fps)

    robot_xs = np.zeros(n_frames, dtype=np.float64)
    step_phases = np.zeros(n_frames, dtype=np.float64)
    walk_blends = np.zeros(n_frames, dtype=np.float64)
    profile_weights = np.zeros(n_frames, dtype=np.float64)
    travel_dirs = np.ones(n_frames, dtype=np.float64)
    in_entrances = np.zeros(n_frames, dtype=np.float64)

    for i in range(n_frames):
        t = i * dt
        # Resolve active or most recent segment
        x_val = segments[0]["x0"] if (segments and segments[0]["kind"] == "walk_in") else 0.0
        phase_val = 0.0
        blend_val = 0.0
        prof_val = 0.0
        dir_val = 1.0
        ent_val = 0.0

        for seg in segments:
            t0, t1 = seg["t0"], seg["t1"]
            is_ent = seg["kind"] == "walk_in"
            # Extra ~0.35s smooth turn-out AFTER feet plant so the robot turns cleanly to face the audience!
            turn_out_end = t1 + 0.36
            turn_in_start = t0 if is_ent else max(0.0, t0 - 0.32)

            if t < turn_in_start:
                break
            elif t < t0:
                # Smoothly pivot from front-facing to clean side profile just before stepping off
                x_val = seg["x0"]
                dir_val = float(seg["dir"])
                prof_val = _smoothstep(turn_in_start, t0, t)
                break
            elif t <= t1:
                u = (t - t0) / max(1e-6, t1 - t0)
                u_pos = 0.35 * _smootherstep(0.0, 1.0, u) + 0.65 * _smoothstep(0.0, 1.0, u)
                x_val = seg["x0"] + (seg["x1"] - seg["x0"]) * u_pos
                phase_val = u_pos * float(seg["steps"])
                ramp_in = 1.0 if is_ent else _smoothstep(0.0, 0.14, u)
                ramp_out = 1.0 - _smoothstep(0.84, 1.0, u)
                blend_val = ramp_in * ramp_out
                # Stay in clean natural side profile throughout the walk (no awkward neck-twist!)
                prof_val = 1.0
                dir_val = float(seg["dir"])
                if is_ent:
                    ent_val = 1.0
                break
            elif t <= turn_out_end:
                # Feet are planted at x1; smoothly turn whole body from side profile to face the viewer!
                x_val = seg["x1"]
                dir_val = float(seg["dir"])
                prof_val = 1.0 - _smoothstep(t1, turn_out_end, t)
                if is_ent:
                    ent_val = prof_val
                break
            else:
                x_val = seg["x1"]
                dir_val = float(seg["dir"])

        robot_xs[i] = x_val
        step_phases[i] = phase_val
        walk_blends[i] = blend_val
        profile_weights[i] = prof_val
        travel_dirs[i] = dir_val
        in_entrances[i] = ent_val

    # Stage Cameraman Steadicam tracking (`cam_world_x`):
    # - Stays locked at 0.0 during walk-in so the robot visibly walks INTO the frame from the left!
    # - After walk-in, follows `robot_world_x` with a smooth critically-damped 2nd-order spring
    #   (feels like a real stage camera operator panning gently behind the speaker!).
    cam_xs = np.zeros(n_frames, dtype=np.float64)
    cam_x = 0.0
    cam_v = 0.0
    walk_in_end = segments[0]["t1"] if (segments and segments[0]["kind"] == "walk_in") else 0.0
    omega = 2.8  # gentle Steadicam follow natural frequency (rad/s)
    for i in range(n_frames):
        t = i * dt
        if t < walk_in_end:
            target = 0.0
        else:
            target = float(robot_xs[i])
        # Critically damped spring integration: a = omega^2*(target - x) - 2*omega*v
        acc = (omega * omega) * (target - cam_x) - 2.0 * omega * cam_v
        cam_v += acc * dt
        cam_x += cam_v * dt
        cam_xs[i] = cam_x

    track = [
        {
            "rx": round(float(robot_xs[i]), 4),
            "cx": round(float(cam_xs[i]), 4),
            "phase": round(float(step_phases[i]), 4),
            "walk": round(float(walk_blends[i]), 4),
            "prof": round(float(profile_weights[i]), 4),
            "dir": int(travel_dirs[i]),
            "ent": round(float(in_entrances[i]), 4),
        }
        for i in range(n_frames)
    ]
    return segments, track, stop_marks


def build_speech_plan(
    wav_path: Path | None,
    timeline: dict[str, Any],
    beats_mod: Any = None,
    *,
    fps: int = 30,
    width: int = 1080,
    height: int = 1920,
    ground_y_ratio: float = 0.70,
    has_sky_overlay: bool = True,
    cover_end: float = 1.55,
    clip_start: float = 0.0,
    episode_folder: Path | None = None,
    fast_hook: bool = False,
) -> dict[str, Any]:
    """Build a complete deterministic 3D storytelling plan JSON dict for Three.js."""
    duration = float(timeline.get("duration") or 0.0)
    shots_raw = list(timeline.get("shots") or [])
    if duration <= 0.0 and shots_raw:
        duration = max(float(s.get("end", 0.0)) for s in shots_raw)
    duration = max(0.5, duration)

    beats_raw = getattr(beats_mod, "BEATS", None) if beats_mod is not None else None
    frames, peaks = extract_acoustic_frames(wav_path, duration, fps=fps)

    default_framing = str(getattr(beats_mod, "THREE3D_FRAMING", "") or "").strip().lower()
    if default_framing not in {"stage", "medium", "closeup"}:
        default_framing = "stage" if has_sky_overlay else "closeup"

    fast_hook_on = bool(fast_hook or getattr(beats_mod, "FAST_HOOK", False))
    walk_in_enabled = (
        (not fast_hook_on)
        and bool(getattr(beats_mod, "THREE3D_WALK_IN", default_framing == "stage"))
        and clip_start <= 0.05
    )
    pace_enabled = bool(getattr(beats_mod, "THREE3D_PACE", default_framing == "stage"))
    auto_closeups = bool(getattr(beats_mod, "THREE3D_CLOSEUPS", default_framing == "stage"))

    glb_raw = getattr(beats_mod, "THREE3D_GLB_MODEL", None) if beats_mod is not None else None
    glb_model: str | None = None
    if glb_raw:
        gp = Path(str(glb_raw)).expanduser()
        if not gp.is_absolute() and episode_folder is not None:
            gp = (Path(episode_folder) / gp).resolve()
        else:
            gp = gp.resolve()
        glb_model = str(gp)

    plan_shots: list[dict[str, Any]] = []
    shot_starts: list[float] = []
    n_shots = max(1, len(shots_raw))
    explicit_framings: list[bool] = []
    for idx, s in enumerate(shots_raw):
        st = float(s.get("start", 0.0))
        en = float(s.get("end", duration))
        sid = int(s.get("id", idx + 1))
        if isinstance(beats_raw, dict):
            beat = beats_raw.get(sid) or beats_raw.get(str(sid)) or {}
        elif isinstance(beats_raw, (list, tuple)) and idx < len(beats_raw):
            beat = beats_raw[idx] if isinstance(beats_raw[idx], dict) else {}
        else:
            beat = {}
        archetype, mood, gaze = _classify_shot_archetype(idx, n_shots, s, beat, has_sky_overlay)
        raw_framing = str(beat.get("three3d_framing") or "").strip().lower()
        has_explicit = raw_framing in {"stage", "medium", "closeup"}
        framing = raw_framing if has_explicit else default_framing
        explicit_framings.append(has_explicit)
        move_pref = str(beat.get("three3d_move") or "auto").strip().lower()
        plan_shots.append({
            "id": sid,
            "start": round(st, 4),
            "end": round(en, 4),
            "archetype": archetype,
            "mood": mood,
            "gaze": gaze,
            "framing": framing,
            "move": move_pref,
            "has_quote": bool(str(s.get("quote") or "").strip()),
            "hand_side": -1 if (idx % 2 == 0) else 1,
        })
        shot_starts.append(st)

    # P5 TED-talk framing micro-variation: smoothly push into waist-up `medium` on 1-2 stationary
    # gold-quote / climax shots (never while walking, never on opening hook) when enabled.
    if auto_closeups and default_framing == "stage" and len(plan_shots) >= 4:
        # 1. Closing manifesto beat -> warm medium push-in
        last_idx = len(plan_shots) - 1
        last_shot = plan_shots[last_idx]
        if (
            not explicit_framings[last_idx]
            and (last_shot["end"] - last_shot["start"]) >= 2.2
            and last_shot["move"] in {"auto", "stand"}
        ):
            last_shot["framing"] = "medium"
            last_shot["move"] = "stand"
        # 2. One middle climax beat (prefer explicit quote or chest_sincere in the middle third)
        mid_candidates = [
            i for i in range(2, len(plan_shots) - 1)
            if not explicit_framings[i]
            and plan_shots[i]["move"] in {"auto", "stand"}
            and (plan_shots[i]["end"] - plan_shots[i]["start"]) >= 3.0
            and (plan_shots[i]["has_quote"] or plan_shots[i]["archetype"] == "chest_sincere")
        ]
        if mid_candidates:
            pick = mid_candidates[len(mid_candidates) // 2]
            plan_shots[pick]["framing"] = "medium"
            plan_shots[pick]["move"] = "stand"

    for ps in plan_shots:
        ps.pop("has_quote", None)

    if not plan_shots:
        plan_shots.append({
            "id": 1,
            "start": 0.0,
            "end": round(duration, 4),
            "archetype": "hook_direct",
            "mood": "engaged",
            "gaze": "camera",
            "framing": default_framing,
            "move": "stand",
            "hand_side": -1,
        })

    rel_cover_end = (0.78 if fast_hook_on else max(0.0, float(cover_end) - float(clip_start)))
    segments, stage_track, stop_marks = build_stage_track(
        plan_shots,
        duration,
        fps,
        walk_in_enabled=walk_in_enabled,
        pace_enabled=pace_enabled,
        cover_end=rel_cover_end,
    )
    semantic_cues = extract_semantic_cues(
        shots_raw,
        duration,
        has_sky_overlay=bool(has_sky_overlay),
        cover_end=0.28 if fast_hook_on else rel_cover_end,
        walk_segments=segments,
    )
    blinks = _compute_blink_times(duration, shot_starts)

    out_plan: dict[str, Any] = {
        "version": 6,
        "fps": int(fps),
        "width": int(width),
        "height": int(height),
        "px_per_meter": round(pixels_per_meter(width, height), 4),
        "duration": round(duration, 4),
        "n_frames": len(frames),
        "ground_y_ratio": round(float(ground_y_ratio), 4),
        "has_sky_overlay": bool(has_sky_overlay),
        "cover_end": round(rel_cover_end, 4),
        "fast_hook": bool(fast_hook_on),
        "default_framing": default_framing,
        "walk_in_enabled": bool(walk_in_enabled),
        "pace_enabled": bool(pace_enabled),
        "walk_segments": segments,
        "stop_marks": stop_marks,
        "stage_track": stage_track,
        "semantic_cues": semantic_cues,
        "blinks": blinks,
        "emphasis_peaks": peaks,
        "shots": plan_shots,
        "frames": frames,
    }
    if glb_model:
        out_plan["glb_model"] = glb_model
    return out_plan


def write_speech_plan(plan: dict[str, Any], out_path: Path) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
    return out_path
