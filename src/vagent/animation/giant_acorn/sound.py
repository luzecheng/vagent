"""Synchronized 150-second silent-comedy score & cartoon Foley synthesizer for 《第 1 集：巨无霸橡果》.

Produces 48 kHz 24-bit stereo `build/mix.wav` + sample-accurate `build/sound.json`.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.signal import butter, sosfilt

SR = 48_000
TAU = 2.0 * np.pi
DURATION_S = 150.0
SEED = 2026


def _t(sec: float) -> np.ndarray:
    return np.arange(max(1, round(sec * SR))) / SR


def _midi_hz(midi: float) -> float:
    return 440.0 * 2.0 ** ((midi - 69.0) / 12.0)


def _bp(rng, n: int, lo: float, hi: float) -> np.ndarray:
    sos = butter(2, (max(20.0, lo), min(SR * 0.45, hi)), fs=SR, btype="bandpass", output="sos")
    y = sosfilt(sos, rng.standard_normal(n))
    std = np.std(y)
    return y / std if std > 1e-9 else y


def _phase(hz: np.ndarray) -> np.ndarray:
    return TAU * np.cumsum(hz) / SR


def _pluck(rng, midi: float, dur: float = 0.52, *, bell: bool = False, bass: bool = False) -> np.ndarray:
    t = _t(dur)
    hz = _midi_hz(midi)
    p = TAU * hz * t
    if bell:
        modes = (1.0, 2.756, 5.404)
        dec = 5.5
    elif bass:
        modes = (1.0, 2.0, 3.01)
        dec = 4.5
    else:
        modes = (1.0, 2.003, 3.01, 4.02)
        dec = 8.5
    y = sum(np.sin(p * r) * np.exp(-(dec + 3.5 * i) * t) * (0.48**i) for i, r in enumerate(modes))
    y += 0.08 * _bp(rng, len(t), 900, 3800) * np.exp(-95.0 * t)
    env = (1.0 - np.exp(-500.0 * t)) * np.minimum(1.0, (dur - t) / 0.06)
    return y * env


def _pad_chord(midis: tuple[float, ...], dur: float) -> np.ndarray:
    t = _t(dur)
    y = np.zeros_like(t)
    for m in midis:
        hz = _midi_hz(m)
        y += 0.55 * np.sin(TAU * hz * t) + 0.25 * np.sin(TAU * 2.0 * hz * t) + 0.12 * np.sin(TAU * 3.0 * hz * t)
    env = np.minimum(1.0, t / 0.45) * np.minimum(1.0, (dur - t) / 0.55)
    return (y / max(1, len(midis))) * env


def _whistle(f0: float, f1: float, dur: float, vib: float = 0.0) -> np.ndarray:
    t = _t(dur)
    u = t / dur
    hz = f0 * (f1 / f0) ** u
    if vib > 0:
        hz = hz * (1.0 + 0.03 * np.sin(TAU * vib * t))
    p = _phase(hz)
    y = np.sin(p) + 0.18 * np.sin(2.0 * p)
    env = np.minimum(1.0, t / 0.04) * np.minimum(1.0, (dur - t) / 0.08)
    return y * env


def _pop(rng, f_lo: float = 170.0, f_hi: float = 780.0, dur: float = 0.45) -> np.ndarray:
    t = _t(dur)
    p = _phase(f_lo + (f_hi - f_lo) * np.exp(-t * 58.0))
    y = np.sin(p) * np.exp(-26.0 * t) + 0.22 * _bp(rng, len(t), 600, 3600) * np.exp(-42.0 * t)
    return y * (1.0 - np.exp(-700.0 * t))


def _boing(rng, base_hz: float = 165.0, dur: float = 0.85) -> np.ndarray:
    t = _t(dur)
    wob = np.sin(TAU * 5.2 * t) * np.exp(-3.4 * t)
    p = _phase(base_hz * (1.0 + 0.55 * wob))
    y = (np.sin(p) + 0.32 * np.sin(2.0 * p) + 0.14 * np.sin(3.0 * p)) * np.exp(-3.8 * t)
    return y * (1.0 - np.exp(-400.0 * t))


def _clang(rng, f0: float = 340.0, dur: float = 1.65) -> np.ndarray:
    t = _t(dur)
    ratios = (1.0, 1.41, 1.97, 2.74, 3.88, 5.12)
    y = sum(np.sin(TAU * f0 * r * t) * np.exp(-(2.4 + 1.4 * i) * t) * (0.72**i) for i, r in enumerate(ratios))
    y += 0.55 * _bp(rng, len(t), 400, 5500) * np.exp(-38.0 * t)
    return np.tanh(y * 0.75) * (1.0 - np.exp(-900.0 * t)) * np.minimum(1.0, (dur - t) / 0.15)


def _thud(rng, f0: float = 135.0, dur: float = 0.35) -> np.ndarray:
    t = _t(dur)
    p = _phase(f0 * np.exp(-t * 14.0) + 38.0)
    y = np.sin(p) * np.exp(-14.0 * t) + 0.35 * _bp(rng, len(t), 90, 900) * np.exp(-28.0 * t)
    return np.tanh(y * 1.1)


def _whoosh(rng, dur: float = 0.65, lo: float = 280.0, hi: float = 2600.0) -> np.ndarray:
    t = _t(dur)
    n = _bp(rng, len(t), lo, hi)
    env = np.sin(np.pi * (t / dur)) ** 1.6
    return n * env


def _splash(rng, dur: float = 2.1, big: bool = True) -> np.ndarray:
    t = _t(dur)
    low = _bp(rng, len(t), 75, 420) * np.exp(-t * (2.6 if big else 6.0))
    mid = _bp(rng, len(t), 450, 2600) * np.exp(-t * (1.8 if big else 4.8))
    hi = _bp(rng, len(t), 2200, 7500) * np.exp(-t * (1.4 if big else 3.8))
    boom = np.sin(_phase(115.0 * np.exp(-t * 9.0) + 32.0)) * np.exp(-9.0 * t) if big else 0.0
    y = (1.1 * low + 0.9 * mid + 0.7 * hi + 0.9 * boom) * (1.0 - np.exp(-260.0 * t))
    return np.tanh(y * 0.68) * np.minimum(1.0, (dur - t) / 0.25)


def _bubble(rng) -> np.ndarray:
    t = _t(0.16)
    p = _phase(280.0 + 520.0 * (t / 0.16) ** 1.7)
    return np.sin(p) * np.sin(np.pi * t / 0.16)


def _scratch(rng, dur: float = 0.32) -> np.ndarray:
    t = _t(dur)
    p = _phase(1400.0 * np.exp(-t * 11.0) + 180.0 * np.sin(TAU * 28.0 * t))
    return np.tanh((np.sin(p) + 0.6 * _bp(rng, len(t), 900, 4800)) * 1.4) * np.minimum(1.0, (dur - t) / 0.04)


def _coo(rng) -> np.ndarray:
    t = _t(0.42)
    hz = 420.0 + 38.0 * np.sin(TAU * 4.5 * t) - 70.0 * (t / 0.42)
    p = _phase(hz)
    y = (np.sin(p) + 0.25 * np.sin(2.0 * p)) * np.sin(np.pi * t / 0.42) ** 0.9
    return y


def _snap(rng) -> np.ndarray:
    t = _t(0.11)
    y = _bp(rng, len(t), 1200, 6500) * np.exp(-65.0 * t) + 0.6 * np.sin(_phase(1150.0 * np.exp(-t * 45.0) + 280.0)) * np.exp(-42.0 * t)
    return np.tanh(y * 1.4)


def _can_clink(rng, pitch_mult: float = 1.0) -> np.ndarray:
    t = _t(0.28)
    y = sum(np.sin(TAU * 1450.0 * pitch_mult * r * t) * np.exp(-(14.0 + 5.0 * i) * t) * (0.65**i) for i, r in enumerate((1.0, 1.53, 2.31)))
    return y * (1.0 - np.exp(-900.0 * t))


def render(project: Path) -> dict:
    rng = np.random.default_rng(SEED)
    total_samples = round(DURATION_S * SR)
    mix = np.zeros((total_samples, 2), dtype=np.float64)
    cues: list[dict] = []

    def put(name: str, at: float, wave: np.ndarray, level: float = 0.25, pan: float = 0.0, record: bool = True):
        start = round(at * SR)
        if start < 0 or start >= total_samples:
            return
        end = min(total_samples, start + len(wave))
        w = wave[: end - start]
        pan_c = float(np.clip(pan, -0.85, 0.85))
        g_l = np.sqrt(0.5 * (1.0 - pan_c))
        g_r = np.sqrt(0.5 * (1.0 + pan_c))
        mix[start:end, 0] += level * w * g_l
        mix[start:end, 1] += level * w * g_r
        if record:
            cues.append({"name": name, "start": round(start / SR, 3), "duration": round(len(w) / SR, 3)})

    # -------------------------------------------------------------------------
    # ACT 1 (0 - 22s): Sunny park pizzicato, grooming, Giant Acorn heavenly reveal!
    # -------------------------------------------------------------------------
    melody1 = [60, 64, 67, 72, 71, 67, 64, 62, 60, 64, 67, 69, 67, 64, 62, 67, 60, 64, 67, 72, 74, 72, 67, 64]
    for i, m in enumerate(melody1):
        at = 0.25 + i * 0.40
        if at < 9.7:
            put("pizz", at, _pluck(rng, m), 0.16, -0.15 if i % 2 == 0 else 0.15, record=False)
            if i % 2 == 0:
                put("bass", at, _pluck(rng, m - 24, 0.55, bass=True), 0.14, 0.0, record=False)

    # Tail grooming swishes & fluff pop
    for at in (5.5, 6.6, 7.8, 8.9):
        put("groom_brush", at, _whoosh(rng, 0.35, 1100, 4200), 0.14, 0.1)
    put("tail_fluff", 7.3, _pop(rng, 220, 650, 0.28), 0.24, 0.05)

    # S03 (10-13s): Golden shimmer harp glissando
    for i, m in enumerate((67, 71, 74, 79, 83, 86, 91)):
        put("glint_harp", 10.15 + i * 0.14, _pluck(rng, m, 0.9, bell=True), 0.17, -0.2 + 0.07 * i, record=(i == 0))

    # S04 (13-18s): Heavenly Giant Acorn chord + sparkling chimes
    put("acorn_choir", 13.1, _pad_chord((60, 64, 67, 71, 76), 4.7), 0.24, 0.0)
    for i, m in enumerate((79, 84, 88, 91, 88, 84, 91, 96)):
        put("acorn_sparkle", 13.4 + i * 0.52, _pluck(rng, m, 0.85, bell=True), 0.14, 0.25 * np.sin(i), record=(i == 0))

    # S05 (18-22s): Drool slurp, yellow cap tap, confident double chest thump!
    put("starry_ding", 18.1, _pluck(rng, 88, 0.7, bell=True), 0.24, 0.0)
    put("slurp", 19.8, _whistle(240, 920, 0.32), 0.22, 0.0)
    put("cap_adjust", 20.4, _whoosh(rng, 0.22, 600, 2600), 0.16, 0.1)
    put("chest_thump_1", 21.0, _thud(rng, 145, 0.25), 0.34, 0.0)
    put("chest_thump_2", 21.45, _thud(rng, 160, 0.28), 0.38, 0.0)

    # -------------------------------------------------------------------------
    # ACT 2 ROUND 1 (22 - 44s): Tree climb -> wedged belly -> POP -> trash can!
    # -------------------------------------------------------------------------
    for i in range(10):
        put("spin_step", 22.1 + i * 0.11, _pluck(rng, 52 + i, 0.12), 0.16, -0.2, record=(i == 0))
    put("dash_zip", 23.3, _whistle(380, 1450, 0.55), 0.22, 0.0)
    # Rapid climbing xylophone + wood taps (26-30s)
    for i in range(16):
        put("climb_tap", 26.0 + i * 0.23, _pluck(rng, 55 + i * 1.4, 0.22, bell=True), 0.15, -0.1, record=(i == 0))
    # S08 (30-36s): Wedged in fork!
    put("fork_stuck_duang", 30.05, _boing(rng, 145, 0.75), 0.42, 0.0)
    for at in (31.2, 32.5, 33.8, 35.0):
        put("belly_strain", at, _whistle(155, 225, 0.45, vib=9.0), 0.18, 0.0)
    # S09 (36-40s): Pull & POP + falling slide whistle!
    put("pull_stretch", 36.1, _whistle(180, 380, 1.0), 0.18, 0.0)
    put("cork_pop", 37.2, _pop(rng, 160, 960, 0.45), 0.55, 0.0)
    put("fly_whistle", 37.45, _whistle(1250, 260, 2.35), 0.28, 0.2)
    # S10 (40-44s): Trash can CLANG + sad trombone/tuba wah-wah!
    put("trash_clang", 40.0, _clang(rng, 290, 1.4), 0.48, 0.25)
    put("sad_tuba_1", 41.6, _whistle(220, 196, 0.65), 0.22, 0.15)
    put("sad_tuba_2", 42.4, _whistle(196, 148, 1.05), 0.24, 0.15)

    # -------------------------------------------------------------------------
    # ACT 2 ROUND 2 (44 - 68s): Seesaw backfire -> flying trash lid CLANG!
    # -------------------------------------------------------------------------
    put("banana_fling", 46.4, _whoosh(rng, 0.35, 500, 2400), 0.22, 0.15)
    put("idea_ding", 47.6, _pluck(rng, 84, 0.85, bell=True), 0.28, 0.0)
    # Sneaky seesaw setup bassoon/marimba (49-55s)
    sneak = [48, 51, 55, 54, 53, 51, 48, 55, 58, 55, 51, 48, 53, 55]
    for i, m in enumerate(sneak):
        put("sneak", 49.0 + i * 0.42, _pluck(rng, m, 0.38, bass=True), 0.18, -0.2, record=False)
    for at in (50.8, 52.6, 54.1):
        put("boulder_thud", at, _thud(rng, 98, 0.38), 0.30, -0.35)
    # S13 (55-60s): Suspenseful timpani roll -> trigger snap -> boulder drop
    for i in range(22):
        put("timpani_roll", 55.2 + i * 0.13, _thud(rng, 95 + i * 2.0, 0.18), 0.11 + 0.008 * i, -0.2, record=(i == 0))
    put("trigger_snap", 58.2, _snap(rng), 0.35, -0.25)
    put("boulder_fall", 58.35, _whistle(520, 175, 1.6), 0.20, -0.3)
    # S14 (60-64s): Off-center CRACK -> lid spins like frisbee!
    put("bench_whack", 60.15, _thud(rng, 110, 0.45), 0.46, -0.3)
    put("trash_smack", 61.9, _clang(rng, 420, 0.7), 0.34, 0.3)
    put("lid_frisbee", 62.1, _whoosh(rng, 2.2, 650, 3200), 0.24, 0.0)
    # S15 (64-68s): CLANG-BONG on Ali's head + dizzy star twinkles!
    put("lid_head_clang", 64.55, _clang(rng, 270, 2.1), 0.62, 0.0)
    for i, m in enumerate((84, 88, 91, 86, 91, 96)):
        put("dizzy_star", 65.4 + i * 0.35, _pluck(rng, m, 0.45, bell=True), 0.16, 0.3 * np.sin(i * 1.4), record=(i == 0))

    # -------------------------------------------------------------------------
    # ACT 2 ROUND 3 (68 - 92s): Bungee swing -> Waltz -> SCRATCH -> Deadpan Pigeon!
    # -------------------------------------------------------------------------
    put("bungee_stretch", 68.4, _boing(rng, 185, 0.8), 0.32, -0.2)
    put("tarzan_whoosh", 69.6, _whoosh(rng, 2.5, 220, 1800), 0.26, 0.0)
    for i, m in enumerate((60, 64, 67, 72, 76, 79)):
        put("hero_rise", 69.0 + i * 0.55, _pluck(rng, m, 0.65), 0.18, 0.0, record=False)
    # S17 (73-79s): Romantic slow-mo waltz!
    put("waltz_pad_1", 73.1, _pad_chord((65, 69, 72, 76), 2.9), 0.22, 0.0)
    put("waltz_pad_2", 76.0, _pad_chord((67, 71, 74, 79), 2.9), 0.22, 0.0)
    for at in (74.2, 75.6, 77.0, 78.2):
        put("heartbeat", at, _thud(rng, 72, 0.22), 0.22, 0.0, record=(at == 74.2))
    # S18 (79-84s): RECORD SCRATCH -> silence -> pigeon wing flaps -> deadpan COO!
    put("record_scratch", 79.05, _scratch(rng, 0.34), 0.46, 0.0)
    for at in (79.55, 79.88, 80.22, 80.55):
        put("pigeon_wing", at, _whoosh(rng, 0.22, 220, 1400), 0.20, 0.35, record=(at == 79.55))
    put("pigeon_coo", 81.9, _coo(rng), 0.30, 0.32)
    # S19 (84-88s): Dead silence -> casual SNAP of acorn stem at 86.2s!
    put("stem_snap", 86.2, _snap(rng), 0.52, 0.18)
    # S20 (88-92s): Coconut BONK -> 0.7s hang freeze -> screaming fall!
    put("acorn_bonk", 88.6, _thud(rng, 195, 0.38), 0.54, 0.0)
    put("hang_ding", 89.05, _pluck(rng, 81, 0.45, bell=True), 0.24, 0.0)
    put("plummet_whistle", 89.4, _whistle(1380, 220, 2.5), 0.28, 0.0)

    # -------------------------------------------------------------------------
    # ACT 3 (92 - 130s): Chain-reaction chase gallop -> Fountain -> Vending -> Lake!
    # -------------------------------------------------------------------------
    put("lawn_crash", 93.2, _thud(rng, 95, 0.48), 0.48, 0.0)
    put("acorn_boing", 93.45, _boing(rng, 190, 0.75), 0.44, 0.0)

    # High-tempo Can-Can / chase gallop (94.0s to 124.2s)
    chase_notes = [62, 62, 65, 69, 67, 65, 64, 62, 60, 64, 67, 72, 71, 69, 67, 64]
    step_t = 94.0
    idx = 0
    while step_t < 124.0:
        dt = 0.21 if step_t < 108.0 else 0.175  # accelerates during climax!
        m = chase_notes[idx % len(chase_notes)]
        put("chase_m", step_t, _pluck(rng, m + (12 if step_t > 114.0 else 0), 0.24), 0.16, -0.2 if idx % 2 else 0.2, record=False)
        if idx % 2 == 0:
            put("chase_b", step_t, _pluck(rng, m - 24, 0.26, bass=True), 0.17, 0.0, record=False)
        step_t += dt
        idx += 1

    # Hoverboard rapid footsteps (102-108s)
    for i in range(28):
        put("hover_patter", 102.2 + i * 0.20, _thud(rng, 260, 0.09), 0.16, 0.0, record=(i == 0))

    # S24 (108-115s): Fountain stone CRASH + towering water jet spray!
    put("fountain_crash", 110.2, _thud(rng, 82, 0.65), 0.56, -0.15)
    put("fountain_splash", 110.45, _splash(rng, 1.5, big=False), 0.36, -0.1)
    put("water_jet_roar", 110.7, _whoosh(rng, 4.1, 650, 4800), 0.26, 0.0)

    # S25 (115-122s): Vending machine SMASH + jackpot cascade of 14 clinking soda cans!
    put("vm_smash", 117.5, _clang(rng, 210, 1.3), 0.58, 0.3)
    for i in range(14):
        put("can_clink", 117.75 + i * 0.22, _can_clink(rng, 0.85 + 0.06 * (i % 6)), 0.24, -0.35 + 0.06 * i, record=(i == 0))
    put("can_bonk_cap", 119.3, _pop(rng, 240, 820, 0.25), 0.42, 0.0)

    # S26 (122-130s): Ramp launch -> slow-mo air shimmer -> MASSIVE LAKE SPLASH!
    put("ramp_launch", 124.1, _whistle(320, 1350, 0.75), 0.28, 0.0)
    put("air_freeze_shimmer", 124.8, _pad_chord((72, 79, 84), 1.5), 0.16, 0.0)
    put("plunge_whistle", 126.25, _whistle(1100, 210, 0.75), 0.26, 0.0)
    put("giant_lake_splash", 127.0, _splash(rng, 2.6, big=True), 0.68, 0.0)

    # -------------------------------------------------------------------------
    # ACT 4 (130 - 150s): Quiet ripples -> sinking acorn -> lively fish -> joyful swagger!
    # -------------------------------------------------------------------------
    for i, at in enumerate((130.6, 131.2, 131.9, 132.4, 133.1)):
        put("bubble", at, _bubble(rng), 0.22, -0.1 + 0.05 * i, record=(i == 0))
    for i, m in enumerate((76, 72, 79)):
        put("quiet_piano", 130.8 + i * 1.1, _pluck(rng, m, 1.2, bell=True), 0.12, 0.0, record=False)

    # S28 (134-139s): Soggy emerge + wistful underwater sinking acorn
    put("emerge_splash", 134.2, _splash(rng, 0.75, big=False), 0.26, 0.0)
    put("sink_sigh", 136.6, _whistle(245, 138, 1.85), 0.20, 0.0)
    put("lakebed_settle", 138.55, _thud(rng, 75, 0.55), 0.28, 0.0)
    put("last_bubble", 138.75, _bubble(rng), 0.24, 0.0)

    # S29 (139-144s): Playful harp surprise + lively splashing fish in yellow cap!
    put("fish_surprise_harp", 139.5, _pluck(rng, 84, 0.9, bell=True), 0.24, 0.0)
    for i, at in enumerate((140.0, 141.05, 142.15, 143.2)):
        put("fish_splash", at, _splash(rng, 0.42, big=False), 0.24, 0.05, record=(i == 0))
        put("fish_hop", at + 0.04, _pop(rng, 320, 860, 0.18), 0.20, 0.05, record=False)

    # S30 (144-150s): Staggered double-blink -> Happy triumphant theme reprise & strut!
    put("blink_left", 144.75, _pluck(rng, 86, 0.35, bell=True), 0.24, -0.25)
    put("blink_right", 145.05, _pluck(rng, 91, 0.40, bell=True), 0.26, 0.25)
    finale = [60, 64, 67, 72, 76, 74, 72, 67, 69, 72, 74, 76, 79]
    for i, m in enumerate(finale):
        at = 145.65 + i * 0.30
        put("finale_pizz", at, _pluck(rng, m, 0.52), 0.20, -0.15 if i % 2 else 0.15, record=(i == 0))
        if i % 2 == 0:
            put("finale_bass", at, _pluck(rng, m - 24, 0.55, bass=True), 0.18, 0.0, record=False)
    put("finale_pop", 149.45, _pop(rng, 280, 920, 0.35), 0.32, 0.0)

    # Gentle stereo park-air room reflections + clean broadcast limiter
    dry = mix.copy()
    for ms, g in ((17, 0.08), (31, 0.05), (53, 0.03)):
        d = round(ms * SR / 1000.0)
        mix[d:] += g * dry[:-d, ::-1]
    mix = np.tanh(mix * 1.45)
    peak = float(np.max(np.abs(mix)))
    if peak > 1e-6:
        mix *= (10 ** (-1.5 / 20.0)) / peak

    build = project / "build"
    build.mkdir(parents=True, exist_ok=True)
    wav_path = build / "mix.wav"
    sf.write(wav_path, mix, SR, subtype="PCM_24")

    sheet = {
        "file": "mix.wav",
        "rate": SR,
        "channels": 2,
        "duration": DURATION_S,
        "samples_per_channel": len(mix),
        "seed": SEED,
        "cues": cues,
    }
    (build / "sound.json").write_text(json.dumps(sheet, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Synthesized {DURATION_S:.1f}s stereo score & {len(cues)} Foley cues -> {wav_path}", flush=True)
    return sheet


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("project", type=Path)
    render(p.parse_args().project)
