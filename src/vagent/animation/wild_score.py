"""Seeded chamber score and physical sound cues placed against the performed shot clock."""

import numpy as np
import soundfile as sf
from scipy.signal import butter, sosfilt, resample_poly

SR = 48000


def mix(plan, build):
    rng = np.random.default_rng(3757)
    raw, rate = sf.read(build / "voice.wav", dtype="float32")
    voice = resample_poly(raw, SR, rate)
    length = len(voice)
    backing = np.zeros((length, 2), np.float32)
    tau = 2 * np.pi

    def time(seconds):
        return np.arange(round(seconds * SR)) / SR

    def put(start, samples, pan=0):
        i = max(0, round(start * SR))
        if i >= length:
            return
        s = samples[: length - i]
        backing[i : i + len(s)] += s[:, None] * np.sqrt([1 - pan, 1 + pan])

    def noise(n, lo, hi):
        y = sosfilt(butter(2, (lo, hi), fs=SR, btype="bandpass", output="sos"), rng.standard_normal(n))
        return y / (np.std(y) + 1e-7)

    def wash(at, seconds, lo, hi, amp, pan=0, attack=0.25, decay=0):
        t = time(seconds)
        wave = noise(len(t), lo, hi) * np.minimum(1, t / attack) * np.minimum(1, (seconds - t) / 0.38)
        put(at, amp * wave * np.exp(-t * decay) * (0.84 + 0.16 * np.sin(3.7 * t)), pan)

    def note(at, key, volume, strings=False, pan=0):
        t = time(4.3 if strings else 3.35)
        phase = tau * 440 * 2 ** ((key - 69) / 12) * t
        if strings:
            p = phase + 0.06 * np.sin(27 * t)
            wave = np.sin(p) + 0.42 * np.sin(p * 1.004) + 0.29 * np.sin(2 * p) + 0.13 * np.sin(3 * p)
            env = (1 - np.exp(-2.6 * t)) * np.clip((4.2 - t) / 2.1, 0, 1) ** 2
        else:
            wave = (
                np.sin(phase)
                + 0.35 * np.sin(phase * 2.002) * np.exp(-1.4 * t)
                + 0.117 * np.sin(phase * 3.017)
            )
            env = (1 - np.exp(-120 * t)) * np.exp(-1.92 * t)
        put(at, volume * wave * env, pan)

    def thump(at, hz, vol, pan=0):
        t = time(0.43)
        hit = np.sin(tau * hz * (t + 0.024 * (1 - np.exp(-49 * t)))) * np.exp(-21 * t)
        hit += 0.22 * noise(len(t), 470, 2900) * np.exp(-39 * t)
        put(at, hit * vol * (1 - np.exp(-400 * t)), pan)

    def birds(at):
        t = time(0.265)
        for j in range(2):
            p = tau * ((1650 + 460 * j) * t + 1840 * t * t + 0.23 * np.sin(t * 49))
            put(at + 0.23 * j, 0.013 * np.sin(p) * np.sin(np.pi * t / 0.265) ** 2, 0.61)

    def call(at, high):
        # Airy pup call with a rising onset, wavering sustain and a descending valley echo.
        t = time(1.23)
        env = np.interp(t, [0, 0.16, 0.36, 0.82, 1.23], [0, 0.44, 1, 0.81, 0])
        hz = np.interp(t, [0, 0.19, 0.4, 0.79, 1.23], [305, 425, high, high - 19, 326]) + 4 * np.sin(
            t * 29
        )
        p = tau * np.cumsum(hz) / SR
        y = (
            np.sin(p) + 0.31 * np.sin(2 * p) + 0.085 * np.sin(3 * p) + 0.047 * noise(len(t), 370, 1450)
        ) * env
        for delay, gain, pan in [(0, 0.052, -0.11), (0.31, 0.013, 0.54), (0.62, 0.007, -0.69)]:
            put(at + delay, gain * y, pan)

    lines = plan["lines"]
    notes = [(50, 57, 62, 65, 69), (46, 53, 60, 62, 65), (41, 48, 57, 60, 64), (48, 55, 60, 64, 67)]
    for i, at in enumerate(np.arange(0.05, plan["duration"] - 1.8, 3.2)):
        s = next((l for l in lines if at < l["until"]), lines[-1])
        a = s["action"]
        if a == "howl" or (a == "watch" and s["world"] == "after"):
            continue
        suspense = s["world"] in ("storm", "flood") or a == "reveal"
        chord = notes[i % 4]
        for j, k in enumerate(chord[:3]):
            note(at + 0.06 * j, k - (12 if suspense else 0), 0.015 - j * 0.003, True, 0.33 * (j - 1))
        if not suspense:
            for j, k in enumerate([3, 4, 2, 1]):
                note(
                    at + [0.05, 0.82, 1.26, 2.09][j],
                    chord[k] + 12,
                    0.034 - j * 0.004,
                    False,
                    (-1) ** j * 0.32,
                )
        elif a != "reveal":
            for j in range(4):
                note(at + 0.8 * j, chord[j % 2], 0.052)
                thump(at + 0.8 * j, 64, 0.041)
    for i, s in enumerate(lines):
        a, w = s["action"], s["world"]
        start = 0 if i == 0 else s["start"]
        dur = s["until"] - start
        wet = w in ("storm", "flood")
        for pan in [-0.65, 0.65]:
            wash(start, dur + 0.3, 52, 465, 0.008 if wet else 0.0031, pan)
            if wet:
                wash(start, dur + 0.24, 940, 8100, 0.0058, pan)
                wash(start, dur + 0.34, 70, 195, 0.011, pan)
            elif w != "memory":
                wash(start, dur + 0.21, 710, 3700, 0.0018, pan)
        if a in ("drink", "chase", "nuzzle"):
            birds(start + 0.42)
        if a in ("surge", "listen"):
            wash(start + 0.06, dur, 32, 118, 0.044, attack=0.47)
            thump(start + dur * 0.16, 51, 0.146)
        if a == "surge":
            wash(start, dur, 310, 2600, 0.019, attack=dur * 0.42)
            for j in range(7):
                wash(
                    start + dur * (0.27 + 0.09 * j),
                    0.61,
                    1250,
                    6100,
                    0.012,
                    rng.uniform(-0.71, 0.71),
                    0.057,
                    2.5,
                )
        if a == "fall":
            wash(start + 0.25, dur * 0.45, 370, 1600, 0.025, attack=dur * 0.27)
            for j in range(8):
                thump(start + dur * (0.39 + j * 0.014), rng.uniform(66, 260), 0.094, 0.21)
            wash(start + 0.44 * dur, 1.32, 36, 116, 0.083, attack=0.023, decay=2.7)
        if a in ("chase", "run", "walk", "climb", "fall"):
            hz = {"chase": 1.85, "run": 2.28, "fall": 2.28}.get(a, 1.15)
            end = start + (0.83 if a == "fall" else dur * 0.58 if a == "climb" else dur)
            for m in range(int(start * hz) - 1, int(end * hz) + 1):
                for shift in (-0.072, 0.072, 0.45):
                    at = (m + shift) / hz
                    if start <= at < end:
                        thump(at, rng.uniform(122, 176), 0.055 if wet else 0.032, shift)
        if a == "howl":
            call(start + 0.145 * dur, 541)
            call(start + 0.572 * dur, 496)
        if a == "reveal":
            for j in range(5):
                wash(
                    start + dur * (0.178 + 0.042 * j),
                    0.41,
                    1460,
                    7400,
                    0.017,
                    (-1) ** j * 0.51,
                    0.044,
                    3,
                )
            for j, k in enumerate([62, 69, 65, 76]):
                note(start + dur * 0.72 + j * 0.51, k, 0.046)
    # Leave dynamic space around the narrator; soften the bed without gating the voice.
    env = np.sqrt(np.mean(voice.reshape(-1, 1600) ** 2, axis=1))
    side = np.convolve(np.minimum(env * 17, 1), np.ones(11) / 11, mode="same")
    backing *= np.interp(np.arange(length) / 1600, np.arange(len(side)), 1 - 0.39 * side)[:, None]
    backing[-SR:] *= np.linspace(1, 0, SR)[:, None]
    sf.write(build / "mix.wav", np.tanh(voice[:, None] + backing), SR, subtype="PCM_24")
