"""After the Rain. Local stereo score and Foley, cued in seconds by the shot."""
from __future__ import annotations

from pathlib import Path

import numpy as np
from scipy import signal
from scipy.io import wavfile

SR = 48_000
TAU = 2 * np.pi


def _clock(seconds):
    return np.arange(round(seconds * SR)) / SR


def _decay(t, attack, decay):
    return -np.expm1(-t / attack) * np.exp(-t / decay)


class _Stage:
    def __init__(self, duration):
        self.t = _clock(duration)
        self.mix = np.zeros((len(self.t), 2))
        self.rng = np.random.default_rng(316)

    def put(self, when, mono, gain, pan=0):
        start = round(when * SR)
        first = max(-start, 0)
        end = min(len(mono), len(self.t) - start)
        if first < end:
            pair = gain * np.sqrt([1 - pan, 1 + pan])
            self.mix[start + first:start + end] += mono[first:end, None] * pair

    def band(self, t, low, high):
        filt = signal.butter(2, (low, high), fs=SR, btype="bandpass", output="sos")
        raw = signal.sosfilt(filt, self.rng.standard_normal(len(t)))
        return raw / max(1e-9, raw.std())

    def drop(self, at, hz, gain, pan):
        # A trapped air bubble rings at a rising pitch as it contracts.
        t = _clock(.18)
        phase = TAU * hz * (t - .0035 * (1 - np.exp(-t / .014)))
        pop = np.sin(phase) * _decay(t, .001, .022)
        pop += .26 * self.band(t, 1400, 7800) * _decay(t, .0003, .006)
        self.put(at, pop, gain, pan)

    def lane(self):
        # Distant leaf wash, eave drips and two short calls across the street.
        for pan in (-.82, .82):
            air = self.band(self.t, 85, 400) + .5 * self.band(self.t, 600, 3100)
            self.put(0, air * (1 + .22 * np.sin(self.t * 2 + pan)), .007, pan)
        for at in self.rng.uniform(0, self.t[-1], 27):
            self.drop(at, self.rng.uniform(660, 2230), .024, self.rng.uniform(-.9, .9))
        for at, pan, base in ((.27, -.77, 2150), (2.08, .72, 1730)):
            for delay, span, pitch in ((0, .14, 1), (.16, .095, 1.12), (.30, .16, .93)):
                t = _clock(span)
                u = t / span
                f = base * pitch * (1 + .22 * np.sin(4 * u) + .03 * np.sin(24 * u))
                wave = np.sin(TAU * np.cumsum(f) / SR)
                self.put(at + delay, wave * np.sin(np.pi * u)**2, .023, pan)

    def pluck(self, at, midi, gain, pan, decay):
        # Finger noise, slightly stretched string partials and a soft felt attack.
        t = _clock(5 * decay)
        hz = 440 * 2 ** ((midi - 69) / 12)
        phase = TAU * hz * (t - .00024 * np.exp(-t / .035))
        wave = .15 * self.band(t, 360, 2400) * _decay(t, .0015, .011)
        for k, amp in enumerate((1., .43, .21, .065, .11, .037), 1):
            wave += amp * np.sin(phase * k * (1 + .00011 * k*k)) * _decay(t, .004, decay / k**.6)
        self.put(at, wave * np.minimum(1., (t[-1] - t) / .015), gain, pan)

    def phrase(self, stop, peek, click):
        # A skipping D6 phrase, a rest for the splash, then a rising answer.
        beat = stop / 12
        for i, note in enumerate((62, 66, 69, 76, 74, 69, 71, 67, 64, 66, 69, 73)):
            self.pluck((i + .21) * beat, note, .084 if i % 3 == 0 else .061,
                       -.32 + .05 * i, .23)
        for i, chord in enumerate(((38, 57), (42, 62), (43, 59), (45, 64))):
            for j, note in enumerate(chord):
                self.pluck(beat * (3*i + .11 + .12*j), note, .091 - .046*j, .18 - .52*j, .39)
        for i, note in enumerate((66, 69, 74, 78)):
            self.pluck(peek + (click - peek) * .19 * i, note, .085, -.35 + i * .2, .29)
        for i, note in enumerate((50, 57, 64, 74)):
            self.pluck(click + .072 + .022*i, note, .069, .38 - .26*i, .23)

    def foot(self, at, pan, weight):
        t = _clock(.29)
        body = self.rng.uniform(98, 128)
        knock = np.sin(TAU * (body*t - 1.6*np.exp(-87*t))) * _decay(t, .001, .023)
        heel = self.band(t, 170, 730) * _decay(t, .0009, .018)
        toes = self.band(t, 1100, 5400) * _decay(t, .007, .031)
        self.put(at, .21 * knock + .095 * heel + .040 * toes, weight, pan)
        for _ in range(3):
            self.drop(at + self.rng.uniform(.014, .075), self.rng.uniform(580, 1970), .041 * weight, pan)

    def water(self, splash, lens):
        # A soft tail sweep leads the water impact. Spray fans out, then settles.
        t = _clock(.42)
        self.put(splash - .32, self.band(t, 125, 1100) * np.sin(t * np.pi / .42)**3, .048, -.4)
        t = _clock(.82)
        for low, high, attack, release, level in (
            (70, 320, .007, .076, .135),
            (480, 1730, .013, .11, .081),
            (2150, 8400, .044, .15, .061),
        ):
            self.put(splash, self.band(t, low, high) * _decay(t, attack, release), level, -.22)
        for dt in self.rng.uniform(.01, .60, 43):
            self.drop(splash + dt, self.rng.uniform(300, 2400), .077*np.exp(-dt/.35),
                      self.rng.uniform(-.85, .74))
        self.drop(lens, 513, .38, .04)
        self.drop(lens + .037, 1060, .14, .12)

    def shutter(self, at):
        # Mirror slap, curtain travel, return spring.
        t = _clock(.19)
        for dt, gain, freq in ((0, .17, 730), (.024, .094, 2600), (.096, .134, 510), (.124, .065, 1300)):
            hit = self.band(t, freq * .5, freq * 2.8) * _decay(t, .0003, .009)
            hit += .54 * self.band(t, 2900, 9100) * _decay(t, .0002, .005)
            hit += .48 * np.sin(TAU * t * freq) * _decay(t, .0005, .018)
            self.put(at + dt, hit, gain, -.09)

    def finish(self):
        # Two different short alley responses. Early reflections preserve the direct hit.
        mono = self.mix.mean(axis=1)
        t = _clock(.61)
        for ch, delay in enumerate((.026, .041)):
            ir = self.band(t, 130, 4600) * np.exp(-12*t) * (t > .05)
            ir *= .145 / np.linalg.norm(ir)
            ir[round(delay*SR)] = .14
            self.mix[:, ch] += signal.fftconvolve(mono, ir)[:len(mono)]
        self.mix *= np.minimum(1., self.t / .003)[:, None]
        self.mix *= np.clip((self.t[-1] - self.t) / .094, 0, 1)[:, None]
        # Soft headroom for sharp impacts and subsequent AAC encoding.
        rms = np.sqrt(np.mean(self.mix**2))
        return .79 * np.tanh(self.mix * min(3., .14 / max(1e-9, rms)))


def render(path, events, duration=8.0):
    """Write 48 kHz stereo PCM16 WAV and return the sample-accurate cue sheet."""
    steps = [float(t) for t in events["steps"]]
    beats = {k: float(events[k]) for k in ("stop", "splash", "lens", "peek", "click")}
    timeline = [("step", t) for t in steps] + list(beats.items())
    if not np.isfinite(duration) or not all(0 <= t < duration for _, t in timeline):
        raise ValueError("Every sound event must fall inside the shot")
    cues = [{"sound": key, "time": t, "sample": round(t * SR)} for key, t in timeline]
    samples = [cue["sample"] for cue in cues]
    if max(samples) >= round(duration * SR):
        raise ValueError("Event too close to the end of the shot")
    if samples != sorted(samples):
        raise ValueError("Expected chronological steps, stop, splash, lens, peek, click")

    stage = _Stage(duration)
    stage.lane()
    stage.phrase(beats["stop"], beats["peek"], beats["click"])
    for i, at in enumerate(steps):
        # The gait controller can include the braking contact in both lists.
        if round(at * SR) != round(beats["stop"] * SR):
            pan = -.26 + .31 * i / len(steps) + (-1)**i * .08
            stage.foot(at, pan, .91 + .09 * (-1)**i)
    stage.foot(beats["stop"], .15, 1.29)
    t = _clock(.32)
    stage.put(beats["stop"], stage.band(t, 460, 3600) * np.sin(t*np.pi/.32)**2, .051, .14)
    stage.water(beats["splash"], beats["lens"])
    stage.shutter(beats["click"])
    pcm = np.rint(stage.finish() * 32767).astype(np.int16)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    wavfile.write(path, SR, pcm)
    return {"sample_rate": SR, "samples": len(pcm), "channels": 2,
            "peak": float(np.abs(pcm).max() / 32768), "events": {"steps": steps, **beats},
            "cues": cues, "synthesis": "local numpy/scipy"}
