"""60-Second Feature-Grade Comedy Soundtrack & Foley for 《巨无霸橡果 · 大暴走与小金鱼！》.

Exact 48 kHz 24-bit stereo WAV (`1440 * 2000 = 2,880,000 samples`, exact `60.000s`).
Reuses real dry Foley WAVs from `Curly-V2/library/sounds/` + original Pixar/Rossini-style
orchestral pizzicato gallop score + bespoke fountain geyser, vending smash, 32-can metallic
avalanche, ski-jump whoosh, giant lake splash, underwater bubbles & goldfish kiss Foley!
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import soundfile as sf

from giant_acorn_cinema.story import (
    CURLY_V2_LIBRARY,
    FPS,
    T_ACORN_BOUNCE,
    T_BUBBLES,
    T_CHASE_GO,
    T_EMERGE,
    T_FALL_CRASH,
    T_FISH_KISS,
    T_FOUNTAIN_HIT,
    T_GEYSER,
    T_HAT_DROP,
    T_HAT_FIX,
    T_HAT_WIGGLE,
    T_MEGA_SPLASH,
    T_MO_BLINK,
    T_MOUNT,
    T_PIP_IN,
    T_RAMP_JUMP,
    T_RELAND,
    T_SILLY_GRIN,
    T_SODA_SPILL,
    T_SWAGGER,
    T_VENDING_HIT,
    TOTAL_FRAMES,
)

SR = 48_000
SPF = SR // FPS  # exact 2000 samples per 24fps frame
TOTAL_SAMPLES = TOTAL_FRAMES * SPF  # exact 2,880,000 samples (60.000s)


def _load_v2_sound(key: str) -> tuple[np.ndarray, str]:
    reg = json.loads((CURLY_V2_LIBRARY / "registry.json").read_text(encoding="utf-8"))
    rec = reg["assets"][key]
    data, sr = sf.read(CURLY_V2_LIBRARY / rec["file"], dtype="float32")
    if sr != SR:
        raise ValueError(f"Expected 48kHz WAV for {key}, got {sr}")
    if data.ndim == 2:
        data = data.mean(axis=1)
    return data.astype(np.float64), rec["file"]


def _mix(L: np.ndarray, R: np.ndarray, sig: np.ndarray, t_s: float, gain: float = 1.0, pan: float = 0.0) -> int:
    s0 = int(round(t_s * SR))
    if s0 >= TOTAL_SAMPLES or len(sig) == 0:
        return s0
    a = max(0, s0)
    src0 = a - s0
    n = min(TOTAL_SAMPLES - a, len(sig) - src0)
    if n <= 0:
        return s0
    ang = (pan + 1.0) * 0.25 * math.pi
    L[a : a + n] += sig[src0 : src0 + n] * (gain * math.cos(ang))
    R[a : a + n] += sig[src0 : src0 + n] * (gain * math.sin(ang))
    return s0


def _pluck(freq: float, dur: float, damp: float = 0.992, seed: int = 1) -> np.ndarray:
    n = max(1, int(dur * SR))
    period = max(2, int(round(SR / max(35.0, freq))))
    rng = np.random.default_rng(seed)
    buf = rng.uniform(-1.0, 1.0, period)
    for _ in range(2):
        buf = 0.5 * (buf + np.roll(buf, 1))
    out = np.zeros(n, dtype=np.float64)
    for i in range(n):
        idx = i % period
        out[i] = buf[idx]
        buf[idx] = damp * 0.5 * (buf[idx] + buf[(idx + 1) % period])
    t = np.arange(n) / SR
    return out * np.minimum(1.0, t / 0.004) * np.exp(-t * 2.2)


def _xylophone(freq: float, dur: float) -> np.ndarray:
    n = max(1, int(dur * SR))
    t = np.arange(n) / SR
    return (
        np.sin(2 * math.pi * freq * t) * np.exp(-t * 9.0)
        + 0.30 * np.sin(2 * math.pi * freq * 3.0 * t) * np.exp(-t * 24.0)
    ) * np.minimum(1.0, t / 0.002)


def _whistle_tone(freq_start: float, freq_end: float, dur: float, vibrato: float = 5.5) -> np.ndarray:
    n = max(1, int(dur * SR))
    t = np.arange(n) / SR
    u = t / dur
    f = freq_start * ((freq_end / freq_start) ** u) + 12.0 * np.sin(2 * math.pi * vibrato * t)
    ph = 2 * math.pi * np.cumsum(f) / SR
    env = np.minimum(1.0, t / 0.025) * np.minimum(1.0, (dur - t) / 0.06)
    return (0.72 * np.sin(ph) + 0.14 * np.sin(2 * ph)) * env


def _bush_crash() -> np.ndarray:
    n = int(0.85 * SR)
    t = np.arange(n) / SR
    rng = np.random.default_rng(325)
    nz = rng.normal(0.0, 1.0, n)
    for _ in range(3):
        nz = 0.5 * (nz + np.roll(nz, 1))
    thump = np.sin(2 * math.pi * 68.0 * t) * np.exp(-t * 14.0)
    return (0.75 * thump + 0.65 * nz * np.exp(-t * 5.8)) * np.minimum(1.0, t / 0.003)


def _fountain_crash_geyser() -> np.ndarray:
    """Bronze clang + marble thump + 4.5s pressurized white-water geyser spray!"""
    n = int(4.6 * SR)
    t = np.arange(n) / SR
    rng = np.random.default_rng(2100)
    # Bronze sculpture bell-like clang + stone thud at t=0
    clang = (
        0.55 * np.sin(2 * math.pi * 340.0 * t) * np.exp(-t * 6.5)
        + 0.38 * np.sin(2 * math.pi * 695.0 * t) * np.exp(-t * 9.5)
        + 0.25 * np.sin(2 * math.pi * 1180.0 * t) * np.exp(-t * 13.0)
        + 0.72 * np.sin(2 * math.pi * 82.0 * t) * np.exp(-t * 15.0)
    )
    # Pressurized water geyser rushing roar starting 1.0s later
    nz = rng.normal(0.0, 1.0, n)
    for _ in range(2):
        nz = 0.5 * (nz + np.roll(nz, 1))
    g_env = np.clip((t - 0.95) / 0.35, 0.0, 1.0) * np.exp(-np.maximum(0.0, t - 2.6) * 0.9)
    return clang + 0.42 * nz * g_env


def _vending_smash_and_cans() -> np.ndarray:
    """Heavy sheet-metal cabinet smash + 32 rattling metallic aluminum soda cans cascading!"""
    n = int(4.8 * SR)
    t = np.arange(n) / SR
    rng = np.random.default_rng(3250)
    out = np.zeros(n, dtype=np.float64)
    # Heavy metallic cabinet crunch at t=0
    nz = rng.normal(0.0, 1.0, int(0.6 * SR))
    tc = np.arange(len(nz)) / SR
    crash = (0.75 * np.sin(2 * math.pi * 74.0 * tc) + 0.45 * np.sin(2 * math.pi * 210.0 * tc) + 0.55 * nz) * np.exp(-tc * 7.5)
    out[: len(crash)] += crash
    # 32 metallic aluminum can clinks/bounces cascading from t = 1.4s .. 4.4s
    for k in range(32):
        t0 = 1.45 + k * 0.068 + float(rng.uniform(0.0, 0.08))
        for b_idx in range(3):
            tb = t0 + b_idx * float(rng.uniform(0.12, 0.22))
            s0 = int(tb * SR)
            if s0 >= n - 4000:
                continue
            clen = 3600
            ct = np.arange(clen) / SR
            f1 = float(rng.uniform(1650.0, 2950.0))
            f2 = f1 * 1.48
            clink = (np.sin(2 * math.pi * f1 * ct) + 0.6 * np.sin(2 * math.pi * f2 * ct)) * np.exp(-ct * 42.0)
            out[s0 : s0 + clen] += clink * (0.20 / (b_idx + 1))
    return out


def _mega_lake_splash() -> np.ndarray:
    """Massive cartoon-cinema lake plunge splash + trailing water droplets!"""
    n = int(2.6 * SR)
    t = np.arange(n) / SR
    rng = np.random.default_rng(4650)
    plunge = np.sin(2 * math.pi * (145.0 * np.exp(-t * 5.0) + 48.0) * t) * np.exp(-t * 7.5)
    nz = rng.normal(0.0, 1.0, n)
    for _ in range(3):
        nz = 0.5 * (nz + np.roll(nz, 1))
    spray = nz * (np.exp(-t * 2.2) * np.minimum(1.0, t / 0.025))
    return 0.78 * plunge + 0.85 * spray


def _bubbles_stream(dur: float = 2.4) -> np.ndarray:
    n = int(dur * SR)
    out = np.zeros(n, dtype=np.float64)
    rng = np.random.default_rng(4850)
    for k in range(18):
        s0 = int((k * 0.11 + float(rng.uniform(0.0, 0.06))) * SR)
        blen = int(0.085 * SR)
        if s0 + blen >= n:
            continue
        bt = np.arange(blen) / SR
        f0 = float(rng.uniform(320.0, 620.0))
        f = f0 * (1.0 + 1.4 * bt / 0.085)
        out[s0 : s0 + blen] += np.sin(2 * math.pi * np.cumsum(f) / SR) * np.sin(math.pi * bt / 0.085) * 0.35
    return out


def _goldfish_kiss_pop() -> np.ndarray:
    n = int(0.18 * SR)
    t = np.arange(n) / SR
    f = 420.0 + 1450.0 * (t / 0.18) ** 1.4
    return np.sin(2 * math.pi * np.cumsum(f) / SR) * np.exp(-t * 19.0) * np.minimum(1.0, t / 0.004)


def _add_cinema_score(L: np.ndarray, R: np.ndarray) -> None:
    """60s Pixar/Rossini sunlit park orchestral pizzicato + chase gallop + warm sunset finale waltz!"""
    N = {
        "C3": 130.81, "D3": 146.83, "E3": 164.81, "F3": 174.61, "G3": 196.00, "A3": 220.00, "B3": 246.94,
        "C4": 261.63, "D4": 293.66, "E4": 329.63, "F4": 349.23, "G4": 392.00, "A4": 440.00, "B4": 493.88,
        "C5": 523.25, "D5": 587.33, "E5": 659.25, "F5": 698.46, "G5": 783.99, "A5": 880.00,
    }
    # 1. Opening sunlit park pastoral (0.0 - 6.8s)
    intro = [
        (0.0, "C3", "E5"), (0.5, "G3", "G5"), (1.0, "F3", "A5"), (1.5, "G3", "G5"),
        (2.0, "C3", "E5"), (2.5, "E3", "D5"), (4.7, "G3", "C5"), (5.3, "A3", "D5"), (5.9, "G3", "E5"),
    ]
    for i, (ts, b_n, m_n) in enumerate(intro):
        _mix(L, R, _pluck(N[b_n], 0.45, seed=10 + i), ts, gain=0.18, pan=-0.25)
        _mix(L, R, _xylophone(N[m_n], 0.35), ts, gain=0.14, pan=0.25)

    # 2. High-energy Rossini chase gallop! (7.0 - 42.5s, ducking cleanly for Mo's zen cuts 18.0..19.7s & 26.0..28.0s!)
    gallop_bass = ["C3", "G3", "C3", "G3", "F3", "C3", "G3", "D3"]
    gallop_top = ["E5", "G5", "C5", "D5", "E5", "F5", "G5", "A5", "G5", "E5", "D5", "C5"]
    t_cur = 7.0
    step_i = 0
    while t_cur < 42.6:
        # Duck music for Mo's zen deadpan comedy beats!
        in_mo_zen = (18.0 <= t_cur < 19.7) or (26.0 <= t_cur < 27.9)
        if not in_mo_zen:
            bn = gallop_bass[step_i % len(gallop_bass)]
            tn = gallop_top[step_i % len(gallop_top)]
            _mix(L, R, _pluck(N[bn], 0.22, seed=100 + step_i), t_cur, gain=0.20, pan=-0.22)
            _mix(L, R, _xylophone(N[tn], 0.18), t_cur, gain=0.14, pan=0.24)
        # Accelerates slightly after mounting the Giant Acorn!
        t_cur += 0.25 if t_cur < 11.75 else (0.2083333 if t_cur < 32.5 else 0.1875)
        step_i += 1

    # 3. Act 6: Warm joyful sunset waltz + happy whistling melody (53.25 - 59.8s)!
    finale = [
        (53.4, "F3", "A4"), (53.9, "C4", "C5"), (54.4, "F3", "D5"), (55.0, "G3", "C5"),
        (55.7, "C3", "E5"), (56.2, "G3", "G5"), (56.75, "C3", "E5"), (57.25, "G3", "G5"),
        (57.75, "A3", "A5"), (58.25, "F3", "G5"), (58.75, "G3", "E5"), (59.25, "C3", "C5"),
    ]
    for i, (ts, b_n, m_n) in enumerate(finale):
        _mix(L, R, _pluck(N[b_n], 0.65, seed=500 + i), ts, gain=0.22, pan=-0.20)
        _mix(L, R, _xylophone(N[m_n], 0.55), ts, gain=0.16, pan=0.20)

    # Curly's carefree sunset swagger whistle!
    whistles = [(56.85, 784.0, 880.0, 0.36), (57.30, 880.0, 1046.5, 0.42), (57.85, 1046.5, 987.8, 0.32), (58.28, 784.0, 1046.5, 0.65)]
    for ts, f1, f2, dur in whistles:
        _mix(L, R, _whistle_tone(f1, f2, dur), ts, gain=0.18, pan=0.05)


def render_soundtrack(out_dir: Path) -> dict:
    build_dir = out_dir / "build"
    build_dir.mkdir(parents=True, exist_ok=True)

    # Gentle sunny park wind ambiance
    rng = np.random.default_rng(770)
    L = rng.normal(0.0, 1.0, TOTAL_SAMPLES)
    R = rng.normal(0.0, 1.0, TOTAL_SAMPLES)
    for _ in range(12):
        L = 0.5 * (L + np.roll(L, 1))
        R = 0.5 * (R + np.roll(R, 1))
    L *= 0.015
    R *= 0.015

    _add_cinema_score(L, R)

    # Reused real dry Foley WAVs from Codex's Curly-V2/library/sounds/!
    v2_cues = [
        (T_FALL_CRASH - 0.15, "sound.tail_swoop",   0.52, -0.20, "sky_fall_whoosh"),
        (T_ACORN_BOUNCE,      "sound.tail_boom",    0.58, -0.15, "acorn_bowling_bounce"),
        (T_HAT_FIX,           "sound.bowtie",       0.58, -0.10, "yellow_cap_snap_straight"),
        (T_CHASE_GO,          "sound.lift",         0.55, -0.10, "chase_sprint_launch"),
        (T_MOUNT,             "sound.curl_pop",     0.65,  0.00, "mount_acorn_top"),
        (T_PIP_IN,            "sound.wing_1",       0.55, -0.35, "pip_escort_wing1"),
        (T_PIP_IN + 0.35,     "sound.wing_2",       0.55, -0.25, "pip_escort_wing2"),
        (T_PIP_IN + 0.70,     "sound.answer",       0.52, -0.20, "pip_escort_chirp"),
        (18.25,               "sound.pause",        0.42,  0.25, "mo_zen_peace"),
        (T_FOUNTAIN_HIT,      "sound.nose_hit",     0.62,  0.00, "fountain_impact_crack"),
        (T_MO_BLINK,          "sound.blink",        0.65,  0.20, "mo_deadpan_blink"),
        (T_RELAND,            "sound.settle",       0.68,  0.00, "acorn_reland_thump"),
        (T_VENDING_HIT,       "sound.tail_boom",    0.66,  0.10, "vending_impact_boom"),
        (T_RAMP_JUMP,         "sound.lift_2",       0.64,  0.05, "pier_ramp_launch"),
        (43.25,               "sound.pause",        0.44,  0.00, "hang_time_silence"),
        (T_HAT_DROP,          "sound.pat_head",     0.65,  0.00, "floating_cap_plops_back"),
        (44.15,               "sound.blink",        0.60,  0.00, "hang_time_despair_blink"),
        (T_EMERGE,            "sound.wet_pop",      0.66,  0.00, "emerge_from_lake"),
        (T_HAT_WIGGLE,        "sound.double_take",  0.62,  0.00, "yellow_cap_wiggle_surprise"),
        (53.40,               "sound.focus_ding",   0.56,  0.00, "goldfish_reveal_sparkle"),
        (T_SILLY_GRIN,        "sound.smile",        0.58,  0.00, "curly_silly_grin"),
        (T_SWAGGER,           "sound.warmth",       0.52,  0.00, "sunset_swagger_warmth"),
        (58.85,               "sound.last_chord",   0.58,  0.00, "sunset_finale_chord"),
    ]
    manifest = []
    reused = set()
    for ts, key, gain, pan, label in v2_cues:
        wav, rel = _load_v2_sound(key)
        s0 = _mix(L, R, wav, ts, gain=gain, pan=pan)
        reused.add(rel)
        manifest.append({"time_s": ts, "frame": round(ts * FPS), "sample": s0, "label": label, "source": f"Curly-V2/library/{rel}"})

    # Bespoke action-comedy Foley layers
    custom_cues = [
        (2.05,           _whistle_tone(1420.0, 320.0, 1.15), 0.36, -0.15, "custom_sky_fall_whistle"),
        (T_FALL_CRASH,   _bush_crash(),                      0.82, -0.10, "custom_bush_crash"),
        (T_FOUNTAIN_HIT, _fountain_crash_geyser(),           0.84,  0.05, "custom_fountain_crash_geyser"),
        (T_VENDING_HIT,  _vending_smash_and_cans(),          0.86,  0.10, "custom_vending_smash_32cans"),
        (45.25,          _whistle_tone(1280.0, 260.0, 1.22), 0.42,  0.00, "custom_lake_plunge_whistle"),
        (T_MEGA_SPLASH,  _mega_lake_splash(),                0.92,  0.00, "custom_mega_lake_splash"),
        (T_BUBBLES,      _bubbles_stream(2.4),               0.58,  0.00, "custom_underwater_bubbles"),
        (T_FISH_KISS,    _goldfish_kiss_pop(),               0.76,  0.00, "custom_goldfish_kiss_pop"),
    ]
    for ts, sig, gain, pan, label in custom_cues:
        s0 = _mix(L, R, sig, ts, gain=gain, pan=pan)
        manifest.append({"time_s": ts, "frame": round(ts * FPS), "sample": s0, "label": label, "source": "procedural_foley"})

    # Head/tail fades & soft broadcast limiter
    fi = np.linspace(0.0, 1.0, int(0.02 * SR))
    fo = np.linspace(1.0, 0.0, int(0.45 * SR))
    L[: len(fi)] *= fi
    R[: len(fi)] *= fi
    L[-len(fo) :] *= fo
    R[-len(fo) :] *= fo

    stereo = np.stack([L, R], axis=1)
    peak = float(np.max(np.abs(stereo)))
    if peak > 1e-6:
        stereo = np.tanh(stereo / max(peak, 0.95) * 1.12)
        stereo = stereo / float(np.max(np.abs(stereo))) * 0.89

    wav_path = build_dir / "mix.wav"
    sf.write(wav_path, stereo.astype(np.float32), SR, subtype="PCM_24")

    check_frames = [
        round(T_FALL_CRASH * FPS),
        round(T_MOUNT * FPS),
        round(T_FOUNTAIN_HIT * FPS),
        round(T_VENDING_HIT * FPS),
        round(T_MEGA_SPLASH * FPS),
        round(T_FISH_KISS * FPS),
    ]
    doc = {
        "sample_rate": SR,
        "channels": 2,
        "fps": FPS,
        "frames": TOTAL_FRAMES,
        "samples": TOTAL_SAMPLES,
        "duration_s": TOTAL_FRAMES / FPS,
        "reused_v2_sound_count": len(reused),
        "cue_count": len(manifest),
        "check_frames": check_frames,
        "cues": sorted(manifest, key=lambda c: c["time_s"]),
    }
    (build_dir / "sound.json").write_text(json.dumps(doc, indent=2, ensure_ascii=False), encoding="utf-8")
    return doc


if __name__ == "__main__":
    from giant_acorn_cinema.story import DEFAULT_OUT_DIR
    d = render_soundtrack(DEFAULT_OUT_DIR)
    print(f"Synthesized 60s mix.wav: {d['samples']} samples, {d['reused_v2_sound_count']} V2 WAVs reused, {d['cue_count']} cues")
