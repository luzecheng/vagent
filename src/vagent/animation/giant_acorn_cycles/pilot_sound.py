"""Upgraded 2.0 Theatrical Score & Foley for 《巨无霸橡果 · 高空对决》（卷卷 × 啾啾）.

Features Karplus-Strong physical plucked harp strings, lush stereo-detuned chamber waltz strings,
exact zero-sample comedic sync (2.62s scratch, 3.45s branch dip, 3.82s chirp, 5.75s wood SNAP,
7.10s hardwood BONK, 7.28s/7.46s staggered blink dings, 7.75s plummet & oak leaf rustle).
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
DURATION_S = 10.0
SEED = 20260


def _t(sec: float) -> np.ndarray:
    return np.arange(max(1, round(sec * SR))) / SR


def _bp(rng, n: int, lo: float, hi: float) -> np.ndarray:
    sos = butter(2, (max(20.0, lo), min(SR * 0.45, hi)), fs=SR, btype="bandpass", output="sos")
    y = sosfilt(sos, rng.standard_normal(n))
    std = np.std(y)
    return y / std if std > 1e-9 else y


def _phase(hz: np.ndarray) -> np.ndarray:
    return TAU * np.cumsum(hz) / SR


def _midi(m: float) -> float:
    return 440.0 * 2.0 ** ((m - 69.0) / 12.0)


def _ks_harp(rng, midi: float, dur: float = 1.45, decay: float = 0.9965) -> np.ndarray:
    """True Karplus-Strong physical waveguide plucked harp string!"""
    hz = _midi(midi)
    period = max(8, int(round(SR / hz)))
    n = max(period + 1, round(dur * SR))
    buf = rng.uniform(-1.0, 1.0, period).astype(np.float64)
    # Soften initial pluck impulse for warm wooden-harp finger tone
    buf = np.convolve(buf, np.array([0.2, 0.6, 0.2]), mode="same")
    out = np.zeros(n, dtype=np.float64)
    out[:period] = buf
    # Fast block waveguide feedback
    p = period
    cur = buf.copy()
    idx = period
    while idx < n:
        nxt = decay * 0.5 * (cur + np.roll(cur, 1))
        take = min(p, n - idx)
        out[idx : idx + take] = nxt[:take]
        cur = nxt
        idx += take
    t = np.arange(n) / SR
    out *= (1.0 - np.exp(-380.0 * t)) * np.minimum(1.0, (dur - t) / 0.14)
    peak = np.max(np.abs(out))
    return out / peak if peak > 1e-9 else out


def _chamber_waltz_stereo(midis: tuple[float, ...], dur: float) -> np.ndarray:
    """Warm stereo-detuned multi-voice orchestral waltz strings with natural bowed vibrato."""
    t = _t(dur)
    st = np.zeros((len(t), 2), dtype=np.float64)
    for k, m in enumerate(midis):
        hz0 = _midi(m)
        for voice, detune, pan in ((0, -0.0022, -0.35), (1, 0.0, 0.0), (2, 0.0024, 0.35)):
            vib = 1.0 + 0.0045 * np.sin(TAU * (5.1 + 0.3 * voice) * t + k * 0.9)
            p = _phase(hz0 * (1.0 + detune) * vib)
            bow = 0.58 * np.sin(p) + 0.25 * np.sin(2.0 * p) + 0.11 * np.sin(3.0 * p) + 0.05 * np.sin(4.0 * p)
            st[:, 0] += bow * np.sqrt(0.5 * (1.0 - pan))
            st[:, 1] += bow * np.sqrt(0.5 * (1.0 + pan))
    env = np.minimum(1.0, t / 0.42) * np.minimum(1.0, (dur - t) / 0.06)
    st *= (env[:, None] / (len(midis) * 3.0))
    return st


def _scratch(rng, dur: float = 0.27) -> np.ndarray:
    t = _t(dur)
    p = _phase(1620.0 * np.exp(-t * 14.0) + 230.0 * np.sin(TAU * 34.0 * t))
    return np.tanh((np.sin(p) + 0.65 * _bp(rng, len(t), 1100, 5600)) * 1.5) * np.minimum(1.0, (dur - t) / 0.025)


def _wing(rng) -> np.ndarray:
    t = _t(0.20)
    down = _bp(rng, len(t), 155, 720) * np.exp(-((t - 0.044) / 0.028) ** 2)
    up = 0.52 * _bp(rng, len(t), 1000, 3900) * np.exp(-((t - 0.135) / 0.034) ** 2)
    return np.tanh(down + up) * np.minimum(1.0, t / 0.016) * np.minimum(1.0, (0.20 - t) / 0.022)


def _chirp() -> np.ndarray:
    t = _t(0.22)
    u = t / 0.22
    hz = 960.0 + 540.0 * np.sin(np.pi * u) ** 0.72 - 150.0 * u
    p = _phase(hz)
    return (np.sin(p) + 0.28 * np.sin(2.0 * p) + 0.09 * np.sin(3.0 * p)) * (np.sin(np.pi * u) ** 0.85)


def _snap(rng) -> np.ndarray:
    t = _t(0.14)
    crack = _bp(rng, len(t), 1400, 7400) * np.exp(-58.0 * t)
    wood = np.sin(_phase(1220.0 * np.exp(-t * 50.0) + 310.0)) * np.exp(-38.0 * t)
    splinter = 0.45 * _bp(rng, len(t), 2800, 8200) * np.exp(-((t - 0.032) / 0.012) ** 2)
    return np.tanh((crack + 0.78 * wood + splinter) * 1.55)


def _curl_boing(rng) -> np.ndarray:
    t = _t(0.65)
    wob = np.sin(TAU * 4.4 * t) * np.exp(-4.0 * t)
    p = _phase(335.0 * (1.0 + 0.68 * wob))
    return (np.sin(p) + 0.24 * np.sin(2.0 * p)) * np.exp(-5.2 * t) * (1.0 - np.exp(-680.0 * t))


def _bonk(rng) -> np.ndarray:
    t = _t(0.45)
    p1 = _phase(305.0 * np.exp(-t * 15.0) + 90.0)
    p2 = _phase(590.0 * np.exp(-t * 22.0) + 215.0)
    wood = (0.90 * np.sin(p1) + 0.44 * np.sin(p2)) * np.exp(-12.8 * t)
    hit = 0.48 * _bp(rng, len(t), 200, 2600) * np.exp(-45.0 * t)
    return np.tanh((wood + hit) * 1.4)


def _whistle(f0: float, f1: float, dur: float) -> np.ndarray:
    t = _t(dur)
    hz = f0 * (f1 / f0) ** (t / dur)
    p = _phase(hz)
    return (np.sin(p) + 0.16 * np.sin(2.0 * p)) * np.minimum(1.0, t / 0.04) * np.minimum(1.0, (dur - t) / 0.08)


def _breeze(rng, dur: float) -> np.ndarray:
    t = _t(dur)
    y = _bp(rng, len(t), 340, 2200) * (0.65 + 0.35 * np.sin(TAU * 0.24 * t))
    return y * np.minimum(1.0, t / 0.35) * np.minimum(1.0, (dur - t) / 0.45)


def render(project: Path) -> Path:
    rng = np.random.default_rng(SEED)
    n = round(DURATION_S * SR)
    mix = np.zeros((n, 2), dtype=np.float64)
    cues = []

    def put_mono(name: str, at: float, wave: np.ndarray, level: float, pan: float = 0.0):
        st = round(at * SR)
        if st < 0 or st >= n:
            return
        en = min(n, st + len(wave))
        w = wave[: en - st]
        p = float(np.clip(pan, -0.85, 0.85))
        mix[st:en, 0] += level * w * np.sqrt(0.5 * (1.0 - p))
        mix[st:en, 1] += level * w * np.sqrt(0.5 * (1.0 + p))
        cues.append({"name": name, "start": round(st / SR, 4), "sample": st})

    def put_stereo(name: str, at: float, wave2: np.ndarray, level: float):
        st = round(at * SR)
        en = min(n, st + len(wave2))
        mix[st:en] += level * wave2[: en - st]
        cues.append({"name": name, "start": round(st / SR, 4), "sample": st})

    # Subtle treetop breeze bed throughout
    put_mono("breeze_bed", 0.0, _breeze(rng, DURATION_S), 0.028, 0.0)

    # 0.00 - 2.60s: Lush stereo chamber waltz + true Karplus-Strong harp arpeggios + soft heartbeat
    put_stereo("waltz_strings", 0.0, _chamber_waltz_stereo((55, 60, 64, 67, 71, 76), 2.62), 0.30)
    for i, m in enumerate((67, 71, 76, 79, 83, 88, 83, 79)):
        put_mono(f"ks_harp_{i}", 0.10 + i * 0.29, _ks_harp(rng, m, 1.2), 0.15, -0.28 + 0.08 * i)
    for hb in (0.65, 1.55, 2.32):
        t_hb = _t(0.18)
        put_mono("heartbeat", hb, np.sin(_phase(68.0 * np.exp(-t_hb * 14.0) + 34.0)) * np.exp(-16.0 * t_hb), 0.24, -0.15)

    # 2.60 - 4.50s: Abrupt vinyl scratch -> silence -> Pip wing flutters + elastic branch dip + adorable chirp!
    put_mono("record_scratch", 2.62, _scratch(rng, 0.27), 0.54, 0.0)
    for k, at in enumerate((2.78, 3.02, 3.24)):
        put_mono(f"pip_wing_{k}", at, _wing(rng), 0.26, 0.32 - 0.05 * k)
    t_br = _t(0.22)
    put_mono("branch_land", 3.45, np.sin(_phase(135.0 * np.exp(-t_br * 18.0) + 50.0)) * np.exp(-18.0 * t_br), 0.26, 0.25)
    put_mono("pip_chirp", 3.82, _chirp(), 0.36, 0.28)

    # 4.50 - 6.60s: Comedic silence -> razor-sharp dry stem SNAP (5.75s) + golden curl boing + drop whoosh!
    put_mono("stem_snap", 5.75, _snap(rng), 0.72, 0.12)
    put_mono("pip_curl_boing", 5.80, _curl_boing(rng), 0.26, 0.26)
    t_wh = _t(0.65)
    put_mono("acorn_fall_whoosh", 6.45, _bp(rng, len(t_wh), 280, 1950) * np.sin(np.pi * t_wh / 0.65), 0.24, -0.1)

    # 6.60 - 10.00s: Hollow hardwood BONK (7.10s) -> exact 7.28s/7.46s staggered blink dings -> plummet whistle & leaves -> Pip flutter!
    put_mono("acorn_bonk", 7.10, _bonk(rng), 0.76, -0.10)
    put_mono("blink_ding_l", 7.28, _ks_harp(rng, 86, 0.45, 0.992), 0.26, -0.28)
    put_mono("blink_ding_r", 7.46, _ks_harp(rng, 91, 0.48, 0.992), 0.28, 0.28)
    put_mono("plummet_whistle", 7.75, _whistle(1420.0, 215.0, 1.32), 0.35, -0.14)
    t_lf = _t(1.25)
    put_mono("leaf_rustle", 7.88, _bp(rng, len(t_lf), 900, 5400) * np.sin(np.pi * t_lf / 1.25) ** 1.3, 0.24, -0.1)
    put_mono("final_wing_1", 9.34, _wing(rng), 0.21, 0.22)
    put_mono("final_wing_2", 9.58, _wing(rng), 0.16, 0.22)

    # Rich multi-tap woodland studio early reflections + clean broadcast limiter
    dry = mix.copy()
    for ms, g in ((13, 0.085), (27, 0.055), (43, 0.032)):
        d = round(ms * SR / 1000.0)
        mix[d:] += g * dry[:-d, ::-1]
    mix = np.tanh(mix * 1.42)
    peak = float(np.max(np.abs(mix)))
    if peak > 1e-6:
        mix *= (10 ** (-1.5 / 20.0)) / peak

    out = project / "build" / "mix.wav"
    out.parent.mkdir(parents=True, exist_ok=True)
    sf.write(out, mix, SR, subtype="PCM_24")
    (project / "build" / "sound.json").write_text(
        json.dumps({"file": "mix.wav", "rate": SR, "channels": 2, "duration": DURATION_S, "cues": cues}, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Synthesized 2.0 Karplus-Strong studio Foley mix -> {out}", flush=True)
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("project", type=Path)
    render(ap.parse_args().project)
