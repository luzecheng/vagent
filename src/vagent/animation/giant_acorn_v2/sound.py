"""V2 Master Soundtrack & Foley Synthesizer for 《巨无霸橡果 · 高空对决 · V2》（24.0s @ 48 kHz stereo）.

Reuses Codex's locked `Curly-V2/library/sounds/` dry Foley WAV library (mono 48 kHz)
aligned to the exact integer 30fps master clock from `episode.py` (`sample = frame * 1600`),
layered with warm sunlit Karplus-Strong woodland acoustic waltz + bespoke acorn snap/bonk/plummet Foley.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import soundfile as sf

from giant_acorn_v2.clock import (
    BEAT_BABY_SPOT,
    BEAT_BABY_TAP,
    BEAT_BLINK_L,
    BEAT_BONK,
    BEAT_BOWTIE,
    BEAT_CHEST,
    BEAT_CHIRP,
    BEAT_CRASH,
    BEAT_CURL_END,
    BEAT_DROP,
    BEAT_FINAL_BLINK,
    BEAT_HOLD_END,
    BEAT_HOLD_START,
    BEAT_LOOKUP,
    BEAT_PIP_IN,
    BEAT_PIP_LAND,
    BEAT_PIP_PEEK,
    BEAT_REACH,
    BEAT_SLY,
    BEAT_SNAP,
    BEAT_SPARKLE,
    BEAT_SWEAT,
    BEAT_SWING,
    BEAT_TEASE,
    CURLY_V2_LIBRARY,
    FPS,
    TOTAL_FRAMES,
)

SR = 48_000
SPF = SR // FPS  # exact 1600 samples per frame
TOTAL_SAMPLES = TOTAL_FRAMES * SPF  # exact 1,152,000 samples (24.000s)


def _load_v2_sound(key: str) -> tuple[np.ndarray, str]:
    """Load a dry mono 48kHz WAV from Codex's locked Curly-V2 sound library."""
    reg = json.loads((CURLY_V2_LIBRARY / "registry.json").read_text(encoding="utf-8"))
    rec = reg["assets"][key]
    wav_path = CURLY_V2_LIBRARY / rec["file"]
    data, sr = sf.read(wav_path, dtype="float32")
    if sr != SR:
        raise ValueError(f"Expected 48kHz sound for {key}, got {sr}")
    if data.ndim == 2:
        data = data.mean(axis=1)
    return data.astype(np.float64), rec["file"]


def _ks_pluck(freq: float, dur: float, damp: float = 0.996, brightness: float = 0.65, seed: int = 1) -> np.ndarray:
    """Warm Karplus-Strong plucked acoustic guitar / pizzicato string."""
    n = max(1, int(dur * SR))
    period = max(2, int(round(SR / max(30.0, freq))))
    rng = np.random.default_rng(seed)
    buf = rng.uniform(-1.0, 1.0, period)
    # Soft lowpass on initial excitation for warm wooden nylon tone
    for _ in range(2):
        buf = 0.5 * (buf + np.roll(buf, 1))
    out = np.zeros(n, dtype=np.float64)
    for i in range(n):
        idx = i % period
        out[i] = buf[idx]
        nxt = buf[(idx + 1) % period]
        buf[idx] = damp * (brightness * buf[idx] + (1.0 - brightness) * nxt)
    t = np.arange(n) / SR
    env = np.minimum(1.0, t / 0.006) * np.exp(-t * 1.45)
    return out * env


def _marimba_note(freq: float, dur: float) -> np.ndarray:
    n = max(1, int(dur * SR))
    t = np.arange(n) / SR
    sig = (
        np.sin(2.0 * math.pi * freq * t) * np.exp(-t * 6.5)
        + 0.28 * np.sin(2.0 * math.pi * freq * 4.0 * t) * np.exp(-t * 22.0)
        + 0.08 * np.sin(2.0 * math.pi * freq * 9.2 * t) * np.exp(-t * 48.0)
    )
    return sig * np.minimum(1.0, t / 0.003)


def _mix_mono(L: np.ndarray, R: np.ndarray, sig: np.ndarray, start_sample: int, gain: float = 1.0, pan: float = 0.0) -> None:
    if start_sample >= TOTAL_SAMPLES or len(sig) == 0:
        return
    s0 = max(0, start_sample)
    src0 = s0 - start_sample
    avail = min(TOTAL_SAMPLES - s0, len(sig) - src0)
    if avail <= 0:
        return
    angle = (pan + 1.0) * 0.25 * math.pi
    gl = gain * math.cos(angle)
    gr = gain * math.sin(angle)
    seg = sig[src0 : src0 + avail]
    L[s0 : s0 + avail] += seg * gl
    R[s0 : s0 + avail] += seg * gr


def _wood_snap() -> np.ndarray:
    """Crisp dry oak twig fracture snap (two-stage fiber crack + sharp transient)."""
    n = int(0.18 * SR)
    t = np.arange(n) / SR
    rng = np.random.default_rng(104)
    noise = rng.normal(0.0, 1.0, n)
    # Sharp woody crack bursts at 0ms and 14ms
    env = np.exp(-t * 95.0) + 0.65 * np.exp(-np.maximum(0.0, t - 0.014) * 115.0) * (t >= 0.014)
    body = np.sin(2.0 * math.pi * 1650.0 * t) * np.exp(-t * 75.0) + 0.5 * np.sin(2.0 * math.pi * 2950.0 * t) * np.exp(-t * 110.0)
    return (0.72 * noise * env + 0.42 * body) * np.minimum(1.0, t / 0.001)


def _giant_acorn_bonk() -> np.ndarray:
    """Comedic hollow hardwood BONK! (deep skull thump + resonant walnut pitch bend)."""
    n = int(0.42 * SR)
    t = np.arange(n) / SR
    # Characteristic cartoon hardwood pitch bend upward slightly on shell resonance
    f_shell = 215.0 + 95.0 * (1.0 - np.exp(-t * 28.0))
    phase = 2.0 * math.pi * np.cumsum(f_shell) / SR
    shell = np.sin(phase) * np.exp(-t * 11.5)
    sub = np.sin(2.0 * math.pi * 88.0 * t) * np.exp(-t * 16.0)
    over = 0.35 * np.sin(2.0 * math.pi * 640.0 * t) * np.exp(-t * 32.0)
    rng = np.random.default_rng(534)
    knock = rng.normal(0.0, 1.0, n) * np.exp(-t * 140.0)
    return (0.75 * shell + 0.65 * sub + 0.32 * over + 0.40 * knock) * np.minimum(1.0, t / 0.0015)


def _slide_whistle_fall(dur: float = 1.65) -> np.ndarray:
    """Classic silent-comedy descending slide whistle as Curly plummets hugging the Giant Acorn."""
    n = int(dur * SR)
    t = np.arange(n) / SR
    u = t / dur
    freq = 1280.0 * (0.24 ** (u ** 1.15)) + 16.0 * np.sin(2.0 * math.pi * 9.0 * t)
    phase = 2.0 * math.pi * np.cumsum(freq) / SR
    env = np.minimum(1.0, t / 0.03) * np.minimum(1.0, (dur - t) / 0.08)
    return (0.65 * np.sin(phase) + 0.16 * np.sin(2.0 * phase)) * env


def _distant_bush_boing() -> np.ndarray:
    """Muffled leafy bush crash + elastic bungee boing far below the canopy."""
    n = int(0.75 * SR)
    t = np.arange(n) / SR
    rng = np.random.default_rng(606)
    rustle = rng.normal(0.0, 1.0, n)
    # Soften high frequencies (distant foliage)
    for _ in range(4):
        rustle = 0.5 * (rustle + np.roll(rustle, 1))
    crash = rustle * np.exp(-t * 6.5) * 0.55 + np.sin(2.0 * math.pi * 72.0 * t) * np.exp(-t * 12.0) * 0.5
    # Bungee spring boing starting 90ms after impact
    tb = np.maximum(0.0, t - 0.09)
    fb = 118.0 + 48.0 * np.sin(2.0 * math.pi * 11.5 * tb) * np.exp(-tb * 4.2)
    boing = np.sin(2.0 * math.pi * np.cumsum(fb) / SR) * np.exp(-tb * 5.2) * (t >= 0.09) * 0.58
    return crash + boing


def _forest_breeze_bed() -> tuple[np.ndarray, np.ndarray]:
    """Gentle dappled sunlit woodland breeze stereo bed."""
    rng = np.random.default_rng(777)
    n = TOTAL_SAMPLES
    t = np.arange(n) / SR
    raw_l = rng.normal(0.0, 1.0, n)
    raw_r = rng.normal(0.0, 1.0, n)
    for _ in range(12):
        raw_l = 0.5 * (raw_l + np.roll(raw_l, 1))
        raw_r = 0.5 * (raw_r + np.roll(raw_r, 1))
    sway = 0.65 + 0.35 * np.sin(2.0 * math.pi * 0.18 * t)
    return raw_l * sway * 0.022, raw_r * sway * 0.022


def _add_woodland_waltz_bed(L: np.ndarray, R: np.ndarray) -> None:
    """Charming French/Pixar-inspired acoustic pizzicato & marimba woodland waltz (ducks on comedy holds!)."""
    # F major sunlit waltz: S01-S02 upbeat curiosity (0..8s), S03 light tiptoe tension (8..12s),
    # S04 stealth pizzicato -> SILENT 22-frame hold (f 425..447) -> S06 warm tender music-box coda (21..24s)
    notes_f_major = {
        "F3": 174.61, "G3": 196.00, "A3": 220.00, "Bb3": 233.08, "C4": 261.63,
        "D4": 293.66, "E4": 329.63, "F4": 349.23, "G4": 392.00, "A4": 440.00,
        "Bb4": 466.16, "C5": 523.25, "D5": 587.33, "E5": 659.25, "F5": 698.46,
    }
    # Part 1 (0.00s - 8.00s, beats every 0.333s = 10 frames)
    melody_1 = [
        (0, "F3", "C5", 0.24), (10, "A3", "A4", 0.18), (20, "C4", "F5", 0.20),
        (30, "C4", "E5", 0.22), (40, "G3", "D5", 0.18), (50, "Bb3", "C5", 0.18),
        (60, "F3", "A4", 0.24), (70, "A3", "C5", 0.18), (80, "C4", "D5", 0.20),
        (90, "C4", "C5", 0.24), (100, "G3", "Bb4", 0.18), (110, "C4", "A4", 0.18),
        (120, "F3", "C5", 0.24), (130, "A3", "D5", 0.20), (140, "C4", "F5", 0.22),
        (150, "Bb3", "E5", 0.22), (160, "D4", "D5", 0.20), (170, "C4", "C5", 0.20),
        (180, "A3", "A4", 0.22), (190, "C4", "C5", 0.18), (200, "F4", "D5", 0.20),
        (210, "G3", "C5", 0.19), (220, "Bb3", "Bb4", 0.17), (230, "C4", "A4", 0.16),
    ]
    for idx, (f, bass, top, gain) in enumerate(melody_1):
        s0 = f * SPF
        _mix_mono(L, R, _ks_pluck(notes_f_major[bass], 0.55, seed=10 + idx), s0, gain=gain * 0.72, pan=-0.22)
        _mix_mono(L, R, _marimba_note(notes_f_major[top], 0.42), s0, gain=gain * 0.55, pan=0.22)

    # Part 2 (S03/S04 sneaky tiptoe pizzicato, stops cleanly BEFORE the 22-frame silent hold at f=425!)
    sneak = [
        (285, "D4", 0.16), (300, "F4", 0.15), (315, "E4", 0.16), (330, "D4", 0.15),
        (345, "C4", 0.16), (366, "A3", 0.18), (378, "Bb3", 0.18), (390, "C4", 0.20), (402, "D4", 0.20),
    ]
    for idx, (f, n_name, gain) in enumerate(sneak):
        _mix_mono(L, R, _ks_pluck(notes_f_major[n_name], 0.28, damp=0.985, seed=90 + idx), f * SPF, gain=gain, pan=-0.10)

    # Part 3 (S06 warm tender woodland coda, f=642..715)
    coda = [
        (642, "F3", "A4", 0.22), (654, "A3", "C5", 0.20), (666, "C4", "D5", 0.20),
        (678, "Bb3", "F5", 0.26), (690, "C4", "E5", 0.22), (700, "F3", "F5", 0.26),
    ]
    for idx, (f, bass, top, gain) in enumerate(coda):
        s0 = f * SPF
        _mix_mono(L, R, _ks_pluck(notes_f_major[bass], 0.75, seed=200 + idx), s0, gain=gain * 0.65, pan=-0.18)
        _mix_mono(L, R, _marimba_note(notes_f_major[top], 0.65), s0, gain=gain * 0.60, pan=0.18)


def render_soundtrack(out_dir: Path) -> dict:
    """Synthesize the complete 24.0s V2 soundtrack (`build/mix.wav` + `build/sound.json`)."""
    build_dir = out_dir / "build"
    build_dir.mkdir(parents=True, exist_ok=True)

    L, R = _forest_breeze_bed()
    _add_woodland_waltz_bed(L, R)

    # Locked V2 dry Foley cues directly reused from Curly-V2/library/sounds/!
    v2_cues = [
        # (frame, library_sound_key, gain, pan, label)
        (BEAT_SPARKLE,    "sound.focus_ding",   0.48,  0.10, "acorn_sparkle_ding"),
        (BEAT_BOWTIE,     "sound.bowtie",       0.55, -0.25, "curly_bowtie_adjust"),
        (BEAT_CHEST,      "sound.ready",        0.52, -0.20, "curly_chest_puff"),
        (BEAT_SWING,      "sound.lift",         0.62, -0.15, "bungee_swing_up"),
        (BEAT_REACH,      "sound.reach",        0.48, -0.05, "slowmo_paw_reach"),
        (BEAT_PIP_IN,     "sound.wing_1",       0.58,  0.55, "pip_wing_enter_1"),
        (BEAT_PIP_IN + 9, "sound.wing_2",       0.58,  0.42, "pip_wing_enter_2"),
        (BEAT_PIP_IN + 18,"sound.wing_3",       0.55,  0.30, "pip_wing_enter_3"),
        (BEAT_PIP_LAND,   "sound.settle",       0.66,  0.24, "pip_perch_land"),
        (BEAT_CHIRP - 4,  "sound.head_tilt",    0.50,  0.22, "pip_head_tilt"),
        (BEAT_CHIRP,      "sound.answer",       0.62,  0.24, "pip_innocent_chirp"),
        (BEAT_SWEAT,      "sound.deadpan",      0.52, -0.22, "curly_sweat_freeze"),
        (BEAT_SLY,        "sound.smug",         0.52,  0.18, "pip_sly_smirk"),
        (BEAT_SLY + 8,    "sound.brow",         0.44,  0.18, "pip_sly_brow"),
        (BEAT_TEASE,      "sound.tick_1",       0.65,  0.12, "pip_tease_tap"),
        (BEAT_TEASE + 2,  "sound.double_take",  0.58, -0.20, "curly_double_take_gasp"),
        (BEAT_HOLD_START, "sound.pause",        0.38,  0.00, "silent_22f_hold_beat"),
        (BEAT_SNAP,       "sound.accent",       0.64,  0.08, "stem_snap_accent"),
        (BEAT_SNAP + 2,   "sound.curl_pop",     0.66,  0.20, "pip_golden_curl_pop"),
        (BEAT_LOOKUP,     "sound.glance_up",    0.58, -0.14, "curly_looks_up"),
        (BEAT_BONK,       "sound.tail_boom",    0.62, -0.10, "bonk_impact_boom"),
        (BEAT_BONK,       "sound.nose_hit",     0.65, -0.10, "bonk_impact_hit"),
        (BEAT_BLINK_L,    "sound.blink",        0.58, -0.12, "staggered_blink_l"),
        (BEAT_DROP,       "sound.tail_swoop",   0.56, -0.08, "plummet_start_swoop"),
        (BEAT_CRASH,      "sound.comb_drop",    0.54, -0.06, "distant_bush_thud"),
        (BEAT_PIP_PEEK,   "sound.wing_lift",    0.55,  0.16, "pip_peers_down"),
        (BEAT_BABY_SPOT,  "sound.inspect",      0.56,  0.18, "pip_spots_baby_acorn"),
        (BEAT_BABY_TAP,   "sound.pat_head",     0.62,  0.18, "pip_happy_baby_tap"),
        (BEAT_CURL_END,   "sound.restore_curl", 0.64,  0.16, "pip_finale_curl_boing"),
        (BEAT_CURL_END+4, "sound.warmth",       0.48,  0.00, "finale_warmth_swell"),
        (BEAT_FINAL_BLINK,"sound.last_chord",   0.54,  0.00, "finale_last_chord"),
    ]

    manifest_cues = []
    reused_sources = set()
    for frame, key, gain, pan, label in v2_cues:
        wav_data, rel_path = _load_v2_sound(key)
        sample_idx = frame * SPF
        _mix_mono(L, R, wav_data, sample_idx, gain=gain, pan=pan)
        reused_sources.add(rel_path)
        manifest_cues.append({
            "frame": frame,
            "time_s": round(frame / FPS, 4),
            "sample": sample_idx,
            "label": label,
            "source": f"Curly-V2/library/{rel_path}",
            "sound_key": key,
        })

    # Layer bespoke acorn physics Foley at exact integer frame offsets!
    custom_cues = [
        (BEAT_SNAP,  _wood_snap(),          0.88,  0.05, "custom_oak_stem_snap"),
        (BEAT_BONK,  _giant_acorn_bonk(),   0.92, -0.10, "custom_hardwood_bonk"),
        (BEAT_DROP,  _slide_whistle_fall(), 0.42, -0.08, "custom_plummet_whistle"),
        (BEAT_CRASH, _distant_bush_boing(), 0.68, -0.04, "custom_distant_bush_boing"),
    ]
    for frame, sig, gain, pan, label in custom_cues:
        sample_idx = frame * SPF
        _mix_mono(L, R, sig, sample_idx, gain=gain, pan=pan)
        manifest_cues.append({
            "frame": frame,
            "time_s": round(frame / FPS, 4),
            "sample": sample_idx,
            "label": label,
            "source": "procedural_foley",
        })

    # Clean head/tail fade (15ms in, 350ms out) + gentle broadcast limiter (-1.0 dBFS peak)
    fade_in = np.linspace(0.0, 1.0, int(0.015 * SR))
    fade_out = np.linspace(1.0, 0.0, int(0.35 * SR))
    L[: len(fade_in)] *= fade_in
    R[: len(fade_in)] *= fade_in
    L[-len(fade_out) :] *= fade_out
    R[-len(fade_out) :] *= fade_out

    stereo = np.stack([L, R], axis=1)
    # Soft tanh saturation + exact -1.0 dBFS peak normalization
    peak = float(np.max(np.abs(stereo)))
    if peak > 1e-6:
        stereo = np.tanh(stereo / max(peak, 0.95) * 1.12)
        stereo = stereo / float(np.max(np.abs(stereo))) * 0.89

    wav_out = build_dir / "mix.wav"
    sf.write(wav_out, stereo.astype(np.float32), SR, subtype="PCM_24")

    # Key frames for v2.media.soundtrack_check (0-sample AAC offset proof)
    check_frames = [BEAT_SPARKLE, BEAT_SWING, BEAT_PIP_LAND, BEAT_TEASE, BEAT_SNAP, BEAT_BONK, BEAT_CRASH, BEAT_BABY_TAP]

    sound_doc = {
        "sample_rate": SR,
        "channels": 2,
        "fps": FPS,
        "frames": TOTAL_FRAMES,
        "samples": TOTAL_SAMPLES,
        "duration_s": TOTAL_FRAMES / FPS,
        "reused_v2_sound_count": len(reused_sources),
        "cue_count": len(manifest_cues),
        "check_frames": check_frames,
        "cues": sorted(manifest_cues, key=lambda c: c["frame"]),
    }
    (build_dir / "sound.json").write_text(json.dumps(sound_doc, indent=2, ensure_ascii=False), encoding="utf-8")
    return sound_doc


if __name__ == "__main__":
    from giant_acorn_v2.clock import DEFAULT_OUT_DIR
    doc = render_soundtrack(DEFAULT_OUT_DIR)
    print(f"Synthesized mix.wav: {doc['samples']} samples, reused {doc['reused_v2_sound_count']} V2 Foley WAVs, {doc['cue_count']} cues")
