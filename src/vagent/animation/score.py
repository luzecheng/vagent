"""Procedural music and action-synced Foley. All times come from the rendered takes."""

from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.signal import butter, fftconvolve, resample_poly, sosfilt

SR = 48000
CHORDS = [
    (50, 57, 62, 66, 69),
    (47, 54, 62, 66, 71),
    (43, 55, 59, 62, 69),
    (45, 52, 57, 61, 64),
    (40, 55, 59, 64, 66),
    (42, 54, 57, 61, 66),
]
MELODY = [
    (78, 81, 85, 83, 81),
    (78, 74, 76, 78, 73),
    (74, 71, 74, 78, 81),
    (76, 73, 71, 69, 73),
    (76, 79, 83, 81, 78),
    (73, 76, 78, 81, 78),
]


def mix(plan, build: Path):
    rng = np.random.default_rng(903)
    raw, rate = sf.read(build / "voice.wav", dtype="float32")
    voice = resample_poly(raw, SR, rate)
    length = len(voice)
    score = np.zeros((length, 2), dtype="float32")
    effects = np.zeros_like(score)

    def time(seconds):
        return np.arange(round(seconds * SR)) / SR

    def put(track, start, wave, pan=0):
        i = round(SR * start)
        if i >= length:
            return
        wave = wave[: length - i]
        track[i : i + len(wave)] += wave[:, None] * np.sqrt([1 - pan, 1 + pan])

    def chime(start, key, vol=0.05, pan=0, kind="felt"):
        t = time(3.7 if kind == "bow" else 2.6)
        w = 2 * np.pi * 440 * 2 ** ((key - 69) / 12) * t
        if kind == "felt":
            y = (
                np.sin(w)
                + 0.25 * np.sin(2.002 * w) * np.exp(-1.7 * t)
                + 0.16 * np.sin(3.01 * w) * np.exp(-4 * t)
            )
            y *= np.exp(-2.42 * t) * (1 - np.exp(-t * 106))
        elif kind == "bow":
            y = np.sin(w + 0.09 * np.sin(29 * t)) + 0.5 * np.sin(1.003 * w) + 0.15 * np.sin(1.997 * w)
            y *= (1 - np.exp(-t * 3)) * np.clip((3.5 - t) / 1.6, 0, 1) ** 2
        elif kind == "bell":
            y = (
                np.sin(w)
                + 0.28 * np.sin(2.72 * w) * np.exp(-3 * t)
                + 0.23 * np.sin(4.11 * w) * np.exp(-2 * t)
            )
            y *= np.exp(-2.9 * t) * (1 - np.exp(-t * 145))
        else:
            y = (
                (np.sin(w) + 0.41 * np.sin(2 * w) + 0.1 * np.sin(3 * w))
                * np.exp(-6.5 * t)
                * (1 - np.exp(-180 * t))
            )
        put(score, start, vol * y, pan)

    def chirp(a, f, g, duration, volume, pan=0):
        t = time(duration)
        tone = np.sin(2 * np.pi * (f * t + (g - f) * t * t / duration * 0.5))
        put(effects, a, volume * tone * np.sin(np.pi * t / duration) ** 2, pan)

    def tap(a, hz, vol, pan=0):
        t = time(0.23)
        y = 0.44 * rng.normal(size=len(t)) * np.exp(-44 * t) + np.sin(2 * np.pi * hz * t) * np.exp(
            -38 * t
        )
        put(effects, a, vol * y * (1 - np.exp(-740 * t)), pan)

    ending = plan["duration"] - plan["outro"]
    changes = [0, 1, 2, 3, 4, 1, 2, 3, 0, 2, 1, 3, 4, 5, 2, 3]
    for k, a in enumerate(np.arange(0.08, ending, 2.6)):
        line = next((s for s in plan["lines"] if a < s["until"]), plan["lines"][-1])
        lyrical = line["world"] in ("sunset", "moonlight")
        num = changes[k % len(changes)]
        chord = CHORDS[num]
        for j, note in enumerate(chord[: 4 if lyrical else 2]):
            chime(a + j * 0.05, note, 0.014 if j else 0.026, (-0.35 if j % 2 else 0.35), "bow")
        chime(a, chord[0], 0.048, 0, "pluck")
        if line["mood"] == "worried":
            continue
        for j, key in enumerate((1, 3, 2, 4, 3, 2)):
            chime(
                a + j * 2.6 / 6,
                chord[key],
                0.025,
                (-0.4 if j % 2 else 0.4),
                "felt" if lyrical or j % 3 else "pluck",
            )
        for j, note in enumerate(MELODY[num]):
            if (k % 2 or lyrical) and j % 2:
                continue
            chime(
                a + [0, 0.43, 0.86, 1.51, 1.95][j],
                note,
                0.02 if k else 0.042,
                -0.16 if j % 2 else 0.18,
                "bell" if j == 2 or lyrical else "felt",
            )
    for j, note in enumerate([50, 57, 62, 66, 69, 74, 81, 86]):
        chime(
            ending + j * 0.116,
            note,
            0.036 if j < 6 else 0.022,
            j * 0.077 - 0.3,
            "felt" if j < 6 else "bell",
        )

    duck = np.zeros(length, dtype="float32")
    for i, s in enumerate(plan["lines"]):
        a = s["start"]
        seconds = s["until"] - a
        action = s["action"]
        start, stop = round((a - 0.24) * SR), min(length, round((s["end"] + 0.54) * SR))
        t = np.arange(start, stop) / SR
        duck[start:stop] = np.maximum(
            duck[start:stop],
            np.clip(np.minimum((t - a + 0.24) / 0.24, (s["end"] + 0.54 - t) / 0.54), 0, 1),
        )
        if s["world"] in ("forest", "meadow") and i % 2 == 0:
            f = rng.uniform(1860, 3080)
            chirp(s["cut"] + 0.34, f, f * 1.32, 0.153, 0.015, 0.63)
            chirp(s["cut"] + 0.56, f * 1.15, f * 0.84, 0.24, 0.011, 0.63)
        if action in ("walk", "run", "climb") and s["subject"] != "robot":
            for at in np.arange(s["cut"] + 0.14, s["until"], 0.326 if action == "run" else 0.439):
                tap(at, 153, 0.032, -0.23)
        if s["world"] == "bedroom":
            if action == "play":
                for offset, hz in ((0.37, 325), (1.41, 405), (2.68, 362)):
                    tap(a + offset, hz, 0.058, -0.23)
            if action == "discover" and s["mood"] == "worried":
                chime(a + 0.26, 43, 0.064, -0.12, "bow")
                chime(a + 0.38, 56, 0.036, 0.15, "bow")
            if action in ("lift", "shrink"):
                tap(a + (0.3 if action == "lift" else 0.85) * seconds, 262, 0.095)
            if action in ("grow", "shrink", "test"):
                for j in range(4):
                    chime(a + seconds * (0.15 + j * 0.16), (62 if action == "grow" else 74) +
                          (1 if action == "grow" else -1) * j * 3, 0.023, 0.18, "felt")
            if action == "idea" or s.get("concept"):
                chime(a + seconds * 0.31, 86, 0.036, 0.22, "bell")
                chime(a + seconds * 0.39, 93, 0.022, -0.18, "bell")
        if action == "repair":
            for phase, hz in ((0.2, 422), (0.49, 244), (0.74, 492), (0.79, 282), (0.81, 847)):
                tap(a + phase * seconds, hz, 0.097, 0.13)
            for j, key in enumerate([76, 81, 86]):
                chime(a + 0.8 * seconds + j * 0.11, key, 0.044, 0.18, "bell")
        if action == "call":
            for shift in (0, 0.41):
                chirp(a + shift, 861, 996, 0.11, 0.038, 0.26)
        if action == "jump":
            start = a + (0.61 if s["turnBefore"] else 0.23) * seconds
            chirp(start, 387, 1044, 0.35, 0.041, 0.24)
            tap(a + (0.9 if s["turnBefore"] else 0.77) * seconds, 150, 0.125, 0.23)
        if action in ("spin", "roll") or s["turnBefore"]:
            chirp(a + seconds * 0.31, 216, 442, 0.44, 0.023, 0.25)
        if action == "watch":
            for j, key in enumerate([69, 74, 78, 81, 85, 86]):
                chime(a + j * 0.19, key, 0.033, 0.5 - j * 0.18, "bell")
    for i in range(2):
        t = time(2.1)
        ir = rng.normal(size=len(t)) * np.exp(-t * 3.4) * np.minimum(1, t * 20)
        ir *= 0.26 / np.linalg.norm(ir)
        score[:, i] += fftconvolve(score[:, i], ir.astype("float32"))[:length]
        breeze = sosfilt(
            butter(2, [160, 1100], btype="bandpass", fs=SR, output="sos"), rng.normal(size=length)
        )
        effects[:, i] += 0.0017 * breeze / np.std(breeze)
    score *= 0.69 - 0.33 * duck[:, None]
    score += effects
    score += voice[:, None]
    score[-SR:] *= np.linspace(1, 0, SR)[:, None]
    sf.write(build / "mix.wav", score * 0.85 / max(0.01, np.max(abs(score))), SR, subtype="PCM_24")
