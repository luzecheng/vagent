"""Offline score and Foley for Curly S01E01, episode seconds 7 to 16.

Run with the Vagent Python interpreter, outside Blender:
    python -m vagent.animation.curly.sound <project>
"""

from __future__ import annotations

import argparse
import ast
import json
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.signal import butter, sosfilt

SR = 48_000
TAU = 2 * np.pi
SEED = 713
EPISODE_IN = 7.0


def read_clock() -> dict:
    """Read numeric literals only. The scene module itself needs Blender's bpy."""
    script = Path(__file__).with_name("ep01_slice.py")
    clock = {}
    for node in ast.parse(script.read_text(encoding="utf-8")).body:
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
            name = node.targets[0].id
            if name in {"DURATION_S", "FPS"} or name.startswith("BEAT_"):
                clock[name] = ast.literal_eval(node.value)
    return clock


def _time(seconds):
    return np.arange(round(seconds * SR)) / SR


def _noise(rng, n, low, high):
    sos = butter(2, (low, high), fs=SR, btype="bandpass", output="sos")
    y = sosfilt(sos, rng.standard_normal(n))
    return y / np.std(y)


def _phase(hz):
    return TAU * np.cumsum(hz) / SR


def _pluck(rng, midi, *, bell=False):
    """Muted string for Curly, lightly struck wooden bars for Pip."""
    t = _time(0.65)
    hz = 440 * 2 ** ((midi - 69) / 12)
    p = TAU * hz * (t + 0.00054 * (1 - np.exp(-66 * t)))
    modes = (1, 4.01, 9.16) if bell else (1, 2.003, 3.012, 4.03, 5.08)
    y = sum(np.sin(p * ratio) * np.exp(-(8 + 5 * i) * t) * 0.47**i
            for i, ratio in enumerate(modes))
    y += 0.13 * _noise(rng, len(t), 890, 4200) * np.exp(-110 * t)
    return y * (1 - np.exp(-600 * t)) * np.minimum(1, (0.65 - t) / 0.1)


def _brush(rng, duration, firm):
    """Slow in, fast across the feather, slow out. Each tooth rubs briefly."""
    t = _time(duration)
    u = t / duration
    travel = u**3 * (10 - 15 * u + 6 * u**2)  # same easing as the comb
    pressure = (4 * u * (1 - u)) ** 2
    teeth = np.zeros_like(t)
    for pos in np.linspace(0.02, 0.98, 14):
        offset = travel - pos - rng.uniform(-0.012, 0.012)
        teeth += rng.uniform(0.4, 1) * np.exp(-(offset / 0.021) ** 2)
    silk = _noise(rng, len(t), 1400, 5000)
    wood = _noise(rng, len(t), 360, 1300)
    y = (0.50 + 0.66 * teeth) * silk + (0.67 if firm else 0.40) * wood
    return np.tanh(y * 0.62) * pressure, 0.10 + 0.35 * travel


def _pop(rng):
    t = _time(0.85)
    # Short hollow pop on contact, followed by a stretched spring settling at D4.
    air = _noise(rng, len(t), 540, 3900)
    pop = np.sin(_phase(175 + 620 * np.exp(-t * 81))) + 0.16 * air
    wobble = np.sin(TAU * 3.6 * t - 1.19) * np.exp(-3.85 * t)
    p = _phase(293.66 * (1 + 0.89 * wobble))
    spring = np.sin(p) + 0.26 * np.sin(2 * p) + 0.11 * np.sin(3 * p)
    y = pop * np.exp(-35 * t) + 0.77 * spring * np.exp(-5.4 * t)
    return y * (1 - np.exp(-750 * t)) * np.minimum(1, (0.85 - t) / 0.15)


def _brow():
    t = _time(0.26)
    p = _phase(988 - 550 * np.exp(-t * 36) + 98 * np.sin(35 * t))
    y = np.sin(p) + 0.21 * np.sin(2 * p)
    return y * (1 - np.exp(-260 * t)) * np.exp(-17 * t) * np.minimum(1, (0.26 - t) / 0.05)


def _wing(rng):
    t = _time(0.22)
    down = _noise(rng, len(t), 155, 720)
    up = _noise(rng, len(t), 1000, 3900)
    y = down * np.exp(-((t - 0.047) / 0.031) ** 2)
    y += 0.51 * up * np.exp(-((t - 0.15) / 0.038) ** 2)
    return np.tanh(y) * np.minimum(1, t / 0.023) * np.minimum(1, (0.22 - t) / 0.025)


def render(project: Path) -> dict:
    """Render a stereo PCM mix and its sample-accurate cue sheet."""
    clock = read_clock()
    rng = np.random.default_rng(SEED)
    mix = np.zeros((round(clock["DURATION_S"] * SR), 2))
    cues = []
    library = project / "assets" / "sounds"
    library.mkdir(parents=True, exist_ok=True)

    def put(name, at, wave, level, pan):
        start = round(at * SR)
        if start < 0 or start + len(wave) > len(mix):
            raise ValueError(f"Cue {name} falls outside the animation")
        gains = np.sqrt(np.stack((1 - pan, 1 + pan), axis=-1))
        mix[start:start + len(wave)] += level * wave[:, None] * gains
        # Mono dry takes can be reused in another room, at a different pan or tempo.
        asset = f"{len(cues)+1:02d}_{name}.wav"
        sf.write(library / asset, wave * (.84 / np.max(np.abs(wave))), SR, subtype="PCM_24")
        cues.append({
            "asset": f"assets/sounds/{asset}",
            "name": name, "start": start / SR, "episode_s": (start + round(EPISODE_IN * SR)) / SR,
            "sample": start, "frame_0based": (start * clock["FPS"] + SR // 2) // SR,
            "samples": len(wave),
        })

    # Three small steps up as Curly raises the comb. His second stroke digs in.
    for at, key, gain in [(0.09, 50, 0.26), (0.51, 57, 0.21), (0.94, 66, 0.19)]:
        put("lift", at, _pluck(rng, key), gain, -0.23)
    for i in (1, 2):
        start, end = clock[f"BEAT_STROKE{i}_START"], clock[f"BEAT_STROKE{i}_END"]
        rub, pan = _brush(rng, end - start, firm=i == 2)
        put(f"stroke_{i}", start, rub, 0.18 if i == 1 else 0.22, pan)
        put("accent", start, _pluck(rng, 59 if i == 1 else 57), 0.15, -0.13)

    # Let the final note decay completely before the twitch. No warning sting.
    put("release", clock["BEAT_STROKE2_END"], _pluck(rng, 62, bell=True), 0.20, -0.10)
    put("curl_pop", clock["BEAT_BOING"], _pop(rng), 0.49, 0.25)
    put("brow", clock["BEAT_SHOCK_LAG"], _brow(), 0.27, -0.36)
    put("head_tilt", 6.54, _pluck(rng, 69, bell=True), 0.17, 0.23)
    put("double_take", 6.97, _pluck(rng, 54), 0.20, -0.22)
    for j, gain in enumerate((0.18, 0.12, 0.065)):
        put(f"wing_{j + 1}", clock["BEAT_PIP_FLUTTER"] + j / 4.2, _wing(rng), gain, 0.26)
    put("answer", 8.03, _pluck(rng, 74, bell=True), 0.17, 0.23)
    put("deadpan", 8.26, _pluck(rng, 50), 0.25, -0.20)

    # Short, quiet reflections from opposite studio walls survive mono playback.
    dry = mix.copy()
    for ms, gain in ((13, 0.095), (23, 0.066), (37, 0.042), (58, 0.027)):
        delay = round(ms * SR / 1000)
        mix[delay:] += gain * dry[:-delay, ::-1]
    mix = np.tanh(1.85 * mix)
    mix *= 10 ** (-2.5 / 20) / np.max(np.abs(mix))
    build = project / "build"
    build.mkdir(parents=True, exist_ok=True)
    sf.write(build / "mix.wav", mix, SR, subtype="PCM_24")
    sheet = {
        "file": "mix.wav", "rate": SR, "channels": 2, "samples_per_channel": len(mix),
        "episode_in_s": EPISODE_IN, "duration": len(mix) / SR, "fps": clock["FPS"],
        "seed": SEED, "cues": cues,
    }
    (build / "sound.json").write_text(json.dumps(sheet, indent=2) + "\n", encoding="utf-8")
    return sheet


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    render(parser.parse_args().project)
