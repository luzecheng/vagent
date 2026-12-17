"""Say Cheese… Eventually!  F-major quickstep, slow answer and Foley for episode three.

Time zero is picture frame zero. All contact sounds use frame-exact cue times.
The note player, room responses and limiter are shared with the second film.
"""

from __future__ import annotations

import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from scipy.io import wavfile

from ..cinema_ep2.music import _Foley, _Orchestra, _fade, _loudness, _master, _space
from ..cinema_v3.score import SR, TAU, _clock, _decay

FPS = 24
DURATION = 60
MARKS = {
    "clock": 0.5,
    "grimace": 3.5,
    "blink": 5.75,
    "banana": 7.5,
    "slip": 8.125,
    "balance": 9.5,
    "sit": 10.125,
    "laugh": 11.0,
    "smirk": 12.0,
    "idea": 13.5,
    "place": 14.0,
    "burst_switch": 15.75,
    "backstep": 16.25,
    "crouch": 17.75,
    **{f"step_{i+1}": 18 + i / 6 for i in range(9)},
    "takeoff": 19.5,
    "touchdown": 20.5,
    "scuff": 21.5,
    "rug": 22.5,
    "limbo": 24.5,
    "hook": 26.0,
    "stretch": 27.0,
    "pull": 29.0,
    "taut": 30.75,
    "launch": 31.25,
    "canvas": 32.5,
    "bounce": 33.0,
    "board": 34.25,
    "shutter_board": 35.5,
    "topple": 36.25,
    "flip": 36.5,
    "landing": 38.0,
    "applause": 39.0,
    "splat": 40.5,
    "sigh": 43.0,
    "smile": 45.0,
    "shutter_smile": 48.0,
    "print": 49.0,
    "reach": 50.0,
    "peel": 52.5,
    "ready": 54.0,
    "dash": 55.5,
    "collision": 56.0,
    "off_left": 56.75,
    "off_right": 57.125,
    "off_high": 57.5,
    "shutter_final": 58.5,
    "crash": 59.5,
}


class _Quickstep(_Orchestra):
    def strut(self, at, beat, bass, chord, line):
        """Two bars of 2/4. Offbeats answer walking bass, leaving space for steps."""
        for j, b in enumerate((bass, bass + 7, bass, bass + 7)):
            when = at + j * beat
            self.pluck(when, b, 0.110 if j % 2 == 0 else 0.088, -0.07, 0.51 * beat)
            for i, m in enumerate(chord):
                self.pluck(when + beat * 0.54 + 0.009 * i, m, 0.043, (-0.46, 0.33, 0.1)[i], 0.23 * beat)
        for i, m in enumerate(line):
            if m:
                self.play("short", at + (i + 0.08 * (i % 2)) * beat / 2, m, beat * 0.73, 0.060)
                if i in (0, 5):
                    self.play("pipe", at + i * beat / 2 + 0.015, m + 12, beat * 0.69, 0.031)

    def smile_request(self):
        # A small chromatic pickup and a sixth. Mo will answer it at half speed.
        self.strut(0.04, 0.49, 41, (57, 60, 62), (60, 64, 65, 0, 69, 67, 65, 0))
        self.play("horn", 2.07, 53, 0.38, 0.067)
        self.pluck(2.07, 41, 0.115, -0.08, 0.24)
        self.strut(2.96, 0.375, 43, (58, 62, 64), (62, 65, 67, 0, 70, 69, 67, 70))
        self.play("reed", 4.47, 64, 0.60, 0.061)
        self.pluck(4.47, 36, 0.110, -0.08, 0.24)
        self.play("horn", MARKS["blink"], 48, 0.40, 0.062)
        self.pluck(6.40, 55, 0.075, -0.15, 0.19)
        self.pluck(6.93, 52, 0.062, -0.06, 0.165)
        self.sparkle(MARKS["banana"], 76, 0.077, 0.22, 0.145)
        for j, n in enumerate((65, 69, 72, 70, 67, 64, 61, 58)):
            self.pluck(8.18 + j * 0.146, n, 0.052, -0.45 + 0.12 * j, 0.086)
        self.play("pipe", MARKS["balance"], 72, 0.25, 0.036)
        self.play("horn", MARKS["sit"] + 0.013, 53, 0.37, 0.077)
        self.pluck(10.14, 41, 0.129, -0.05, 0.21)
        self.play("reed", MARKS["smirk"], 60, 0.76, 0.050)
        self.felt(12.63, 64, 0.065, 0.71)
        for j, m in enumerate((65, 69, 72, 77)):
            self.pluck(13.13 + j * 0.077, m, 0.052, -0.27 + 0.13 * j, 0.135)
        self.sparkle(MARKS["idea"], 89, 0.122, -0.15, 0.28)

    def runway(self):
        self.strut(14.04, 0.375, 41, (57, 60, 62), (60, 64, 65, 0, 69, 67, 65, 0))
        for j, m in enumerate((70, 69, 67, 65, 64, 62)):
            self.play("short", 16.25 + j * 0.25, m, 0.27, 0.047, 0.23 - j * 0.1)
        self.pluck(MARKS["crouch"], 36, 0.088, -0.3, 0.1)
        for j, m in enumerate((48, 52, 55, 58, 60, 64, 67, 70, 72)):
            at = MARKS[f"step_{j+1}"]
            self.pluck(at, m, 0.085, 0.20, 0.13)
            self.play("horn" if j < 5 else "short", at + 0.02, m, 0.185, 0.049 + 0.002 * j)
        self.strings(19.38, (48, 55, 58, 64), 1.0, 0.025)
        self.play("flute", MARKS["takeoff"], 76, 0.71, 0.055)
        # No music over the unexpectedly stationary peel.
        self.strut(22.52, 0.375, 41, (57, 60, 65), (65, 0, 60, 62, 65, 69, 72, 69))
        self.strut(24.02, 0.375, 46, (58, 62, 65), (70, 69, 65, 0, 62, 0, 58, 62))
        self.play("pipe", 25.56, 77, 0.255, 0.043)

    def spring(self):
        # Quiet tremolo accelerates until the last breath before launch.
        self.pluck(MARKS["hook"], 37, 0.103, -0.28, 0.35)
        self.strings(26.63, (43, 53, 58, 62), 2.33, 0.017)
        self.strings(28.77, (48, 55, 58, 64), 1.93, 0.022)
        for i in range(29):
            at = MARKS["stretch"] + 3.61 * (1 - (1 - i / 29) ** 1.45)
            self.pluck(at, (67, 70, 72, 76)[i % 4], 0.019 + i * 0.001, 0.29, 0.072)
        for j, n in enumerate((53, 58, 62, 65)):
            self.play("horn", MARKS["launch"] + 0.018 + j * 0.071, n, 0.41, 0.052)
        for j, n in enumerate((77, 76, 72, 69, 65, 64, 60, 57)):
            self.pluck(31.53 + j * 0.096, n, 0.066, 0.31 - 0.09 * j, 0.104)
        for j, n in enumerate((60, 64, 67, 70, 72, 76, 79, 82)):
            self.play("pipe", MARKS["bounce"] + j * 0.125, n, 0.189, 0.039)
        # Posing as the strongman, then his tiny victory fanfare.
        for at, notes in ((34.66, (48, 55, 64)), (34.94, (53, 60, 69))):
            for k, n in enumerate(notes):
                self.play("horn", at + k * 0.015, n, 0.32, 0.040)
        for i, m in enumerate((76, 72, 70, 67, 64, 60, 64, 67, 70, 72)):
            self.pluck(36.54 + i * 0.126, m, 0.063, -0.30 + 0.065 * i, 0.113)
        for at, chord in ((38.03, (53, 60, 69)), (38.48, (57, 60, 69)), (38.70, (60, 65, 72))):
            for j, n in enumerate(chord):
                self.play("horn", at + 0.006 * j, n, 0.36, 0.045)
        self.sparkle(39.05, 89, 0.065, 0.19, 0.185)

    def answer(self):
        # Move from the relative minor back to F as Mo finally smiles.
        self.pluck(42.34, 38, 0.092, -0.07, 0.4)
        self.play("reed", 42.35, 57, 0.65, 0.052)
        self.felt(43.78, 53, 0.07, 1.0)
        self.felt(44.19, 50, 0.065, 0.77)
        for at, bass, chord in (
            (44.85, 41, (53, 57, 60, 62)),
            (46.6, 46, (53, 58, 62, 65)),
            (47.36, 36, (52, 55, 58, 64)),
            (48.06, 41, (53, 57, 60, 65)),
        ):
            self.strings(at, chord, 1.95 if bass == 41 else 0.88, 0.023)
            self.felt(at + 0.066, bass, 0.081, 1.39)
        for at, n, dur in (
            (45.0, 60, 0.67),
            (45.61, 64, 0.45),
            (46.0, 65, 0.79),
            (46.70, 70, 0.66),
            (47.29, 67, 0.58),
            (48.09, 65, 1.42),
        ):
            self.play("reed", at, n, dur, 0.053)
            self.felt(at + 0.035, n + 12, 0.056, 1.14)
        self.play("flute", 48.36, 81, 1.16, 0.030)
        self.sparkle(MARKS["print"], 84, 0.069, 0.13)
        for i, m in enumerate((65, 64, 60, 57)):
            self.pluck(MARKS["reach"] + i * 0.584, m, 0.066, 0.17, 0.191)
        self.sparkle(MARKS["peel"], 76, 0.077, 0.22, 0.145)
        for j, n in enumerate((48, 55, 58)):
            self.play("horn", 53.31 + j * 0.35, n, 0.255, 0.043)
        self.play("pipe", MARKS["ready"] + 0.05, 76, 0.27, 0.040)
        # The silence after the mid-air collision makes the offscreen ricochets audible.
        for j, n in enumerate((60, 64, 65, 69, 72, 77, 81)):
            self.pluck(57.73 + j * 0.086, n, 0.063, -0.39 + j * 0.13, 0.162)
        for j, n in enumerate((53, 60, 65, 69, 74, 77)):
            self.felt(MARKS["shutter_final"] + 0.038 + j * 0.014, n, 0.068, 0.86, -0.32 + 0.12 * j)
        self.play("horn", 58.59, 53, 0.45, 0.065)
        self.sparkle(58.66, 89, 0.083, 0.25, 0.16)


class _Slapstick(_Foley):
    def whistle(self, at, dur, hz, gain, pan=0.0, elastic=0.0):
        """Continuous pitch across the air column, with optional decaying rubber flutter."""
        t = _clock(dur)
        u = t / dur
        pitch = np.interp(u, np.linspace(0, 1, len(hz)), hz)
        pitch *= 1 + elastic * np.exp(-4 * u) * np.sin(TAU * 11 * t)
        phase = TAU * np.cumsum(pitch) / SR
        tone = np.sin(phase) + 0.20 * np.sin(2 * phase) + 0.09 * self.band(t, 700, 2600)
        self.put(at, tone * _fade(t, min(0.016, dur * 0.13), dur * 0.32), gain, pan)

    def hit(self, at, base, gain, pan=0.0, edge=0.34):
        """A low body and a higher crack keep the action readable on small speakers."""
        self.impact(at, base, gain, pan, False)
        self.impact(at + 0.004, base * 3.4, gain * edge, pan)
        t = _clock(0.28)
        wave = self.band(t, 290, 4600) * _decay(t, 0.0008, 0.031)
        self.put(at + 0.002, wave, gain * edge * 0.85, pan)

    def patter(self, at, count, step, level, start, stop):
        for j in range(count):
            pan = start + (stop - start) * j / max(1, count - 1)
            self.hit(at + j * step, 112 + j % 2 * 21, level * (1 - 0.12 * (j % 2)), pan)
            self.rustle(at + j * step - 0.031, 0.115, level * 0.16, pan)

    def room(self):
        for pan in (-0.78, 0.78):
            for at in range(-1, DURATION, 4):
                t = _clock(5)
                air = self.band(t, 85, 315) + 0.26 * self.band(t, 630, 2520)
                self.put(at, air * _fade(t, 1.0, 1.0), 0.0047, pan)
        for at, pitch, pan in ((0.21, 1650, -0.8), (2.4, 2100, 0.8), (6.11, 1780, 0.73), (41.55, 1650, -0.8)):
            self.bird(at, pitch, pan, 0.013)
        for j in range(14):
            self.click(MARKS["clock"] + 0.5 * j, 0.023 if j % 2 else 0.033, 0.48, 685 + j % 2 * 280)
        self.hinge(MARKS["grimace"], 0.47, 230, 510, 0.032, -0.2)
        self.drop(MARKS["blink"], 690, 0.097, 0.22)

    def peel(self):
        self.rustle(MARKS["banana"], 0.26, 0.029, 0.29)
        at = MARKS["slip"]
        self.hit(at, 148, 0.121, 0.25)
        self.whistle(at, 0.61, [405, 940, 1320, 1100, 270], 0.091, 0.14)
        self.swish(at, 0.66, 0.061)
        for j in range(5):
            self.swish(8.59 + j * 0.126, 0.16, 0.037, 0.22 * (-1) ** j)
        self.click(MARKS["balance"], 0.048, -0.08, 1800)
        self.swish(9.88, 0.245, 0.052)
        self.hit(MARKS["sit"], 62, 0.309, -0.07, 0.51)
        self.whistle(10.16, 0.45, [275, 123, 178, 81], 0.102, -0.12, 0.55)
        self.hit(10.37, 113, 0.079)
        # Pip's nonverbal chuckle, with shorter and brighter re-attacks.
        for j in range(5):
            at = MARKS["laugh"] + j * 0.136
            pitch = 460 + 66 * j
            self.whistle(at, 0.143, [pitch * 0.82, pitch * 1.36, pitch * 0.69], 0.054, 0.43, 0.14)
            self.rustle(at, 0.112, 0.024, 0.43)
        self.drop(MARKS["smirk"], 690, 0.065, 0.28)
        self.click(MARKS["idea"], 0.070, -0.21, 1400)
        self.rustle(13.89, 0.21, 0.031)
        self.hit(MARKS["place"], 187, 0.099, 0.08)
        self.rustle(14.38, 0.33, 0.026)
        self.rustle(15.03, 0.21, 0.028)
        for i in range(3):
            self.click(MARKS["burst_switch"] + i * 0.053, 0.134 - 0.026 * i, 0.34, 710 + i * 471)

    def chase(self):
        self.patter(MARKS["backstep"], 6, 0.25, 0.077, 0.02, -0.59)
        self.hinge(MARKS["crouch"], 0.18, 486, 223, 0.043, -0.48)
        for i in range(9):
            at = MARKS[f"step_{i+1}"]
            pan = -0.62 + 0.109 * i
            self.hit(at, 103 + i % 2 * 28, 0.094 + 0.009 * i, pan)
            self.rustle(at, 0.111, 0.028, pan)
        self.swish(18.59, 0.86, 0.044)
        self.hit(MARKS["takeoff"], 92, 0.187, 0.26)
        self.whistle(19.50, 0.92, [335, 780, 1000, 945, 360], 0.045, 0.03)
        self.swish(19.77, 0.64, 0.062)
        self.hit(MARKS["touchdown"], 87, 0.218, 0.12)
        self.drop(20.515, 429, 0.122, 0.12)
        for i in range(2):
            at = MARKS["scuff"] + i * 0.302
            self.rustle(at - 0.034, 0.22, 0.047)
            self.hinge(at, 0.159, 740, 387, 0.047, 0.09)
        self.hit(MARKS["rug"], 103, 0.155, -0.40)
        self.swish(22.43, 0.531, 0.080, -0.24)
        self.whistle(22.50, 0.59, [163, 359, 610, 255], 0.064, -0.17)
        t = _clock(3.50)
        scrape = self.band(t, 95, 820) + 0.53 * self.band(t, 680, 4500)
        scrape *= _fade(t, 0.032, 0.163) * (0.77 + 0.18 * np.sin(13 * t) + 0.12 * np.sin(82 * t))
        for side in (-1, 1):
            self.put(22.50, scrape * (0.5 + side * (t / 3.5 - 0.5)), 0.039, side * 0.67)
        self.swish(MARKS["limbo"] - 0.21, 0.42, 0.082)
        self.whistle(MARKS["limbo"], 0.29, [780, 358, 224], 0.056, -0.04)
        self.click(MARKS["hook"], 0.152, -0.51, 693)
        self.hit(MARKS["hook"], 112, 0.215, -0.51, 0.62)
        self.whistle(26.04, 0.54, [101, 187, 153], 0.099, -0.51, 0.37)

    def ricochet(self):
        for i in range(3):
            at = MARKS["stretch"] + i * 0.88
            self.hinge(at, 0.79, 142 + i * 109, 230 + i * 160, 0.039 + i * 0.008, -0.4 + 0.19 * i)
            self.rustle(at + 0.26, 0.59, 0.020, 0.18)
        self.hit(MARKS["pull"], 133, 0.132, 0.29)
        self.patter(29.23, 12, 0.106, 0.073, 0.39, 0.25)
        self.whistle(29.84, 0.89, [227, 482, 735], 0.045, -0.04, 0.16)
        self.click(MARKS["taut"], 0.082, 0.17, 861)
        at = MARKS["launch"]
        self.hit(at, 81, 0.293, 0.33, 0.64)
        self.whistle(at, 0.67, [330, 174, 385, 142, 96], 0.116, 0.22, 0.59)
        self.swish(at - 0.03, 0.73, 0.087, -0.2)
        self.swish(31.97, 0.52, 0.070, -0.48)
        self.hit(MARKS["canvas"], 47, 0.314, -0.58, 0.31)
        self.rustle(32.49, 0.261, 0.086, -0.58, 0.68)
        self.hinge(32.54, 0.25, 194, 384, 0.064, -0.58)
        self.hit(MARKS["bounce"], 76, 0.222, -0.55, 0.49)
        self.whistle(33.0, 0.63, [133, 421, 520, 164], 0.095, -0.46, 0.48)
        self.swish(33.04, 1.09, 0.098)
        self.hit(MARKS["board"], 73, 0.296, 0.35, 0.66)
        for i in range(16):
            dt = self.rng.uniform(0, 0.34)
            pan = self.rng.uniform(-0.2, 0.78)
            self.impact(34.25 + dt, self.rng.uniform(186, 519), 0.086 * np.exp(-dt * 5), pan)
            self.rustle(34.25 + dt, 0.12, 0.035 * np.exp(-dt * 6), pan)
        self.shutter(MARKS["shutter_board"])
        self.hinge(35.91, 0.36, 349, 103, 0.055, 0.29)
        self.hit(MARKS["topple"], 65, 0.238, 0.29, 0.62)
        self.swish(MARKS["flip"], 0.523, 0.073)
        self.swish(37.11, 0.46, 0.070)
        self.whistle(36.52, 1.43, [216, 624, 912, 862, 660, 198], 0.052)
        self.hit(MARKS["landing"], 84, 0.237, -0.09, 0.48)
        self.hit(38.051, 126, 0.129, 0.09)
        for i in range(6):
            at = MARKS["applause"] + 0.142 * i
            t = _clock(0.137)
            wave = self.band(t, 750, 5700) * _decay(t, 0.0005, 0.021)
            self.put(at, wave, 0.068, 0.45)
            self.impact(at + 0.005, 340 + i % 2 * 110, 0.066, 0.45)
        self.swish(40.19, 0.314, 0.076)
        self.hit(MARKS["splat"], 52, 0.347, -0.03, 0.53)
        self.rustle(40.49, 0.312, 0.071, -0.06, 0.66)
        self.whistle(40.51, 0.349, [473, 124, 77], 0.090, -0.03, 0.29)
        for dt in (0.14, 0.236, 0.53):
            self.drop(40.50 + dt, 610 + dt * 717, 0.073, 0.23)

    def encore(self):
        self.rustle(41.88, 0.61, 0.024, -0.15)
        self.rustle(42.51, 0.38, 0.021, -0.08)
        self.swish(MARKS["sigh"], 0.72, 0.030, -0.19)
        self.drop(MARKS["smile"], 690, 0.078, 0.25)
        self.shutter(MARKS["shutter_smile"])
        self.click(MARKS["print"], 0.106, -0.17, 769)
        self.hinge(49.033, 0.52, 117, 119, 0.023, -0.19)
        self.rustle(49.14, 0.66, 0.027, -0.18)
        self.click(49.61, 0.075, -0.17, 647)
        self.rustle(MARKS["reach"], 0.58, 0.016, 0.16)
        self.hinge(51.68, 0.51, 177, 223, 0.018, 0.12)
        self.rustle(MARKS["peel"], 0.327, 0.039, 0.16)
        self.rustle(53.26, 0.39, 0.018, 0.21)
        self.hit(MARKS["ready"], 147, 0.091, 0.15)
        self.drop(54.63, 556, 0.093, 0.14)
        self.hit(MARKS["dash"], 91, 0.237)
        self.whistle(55.50, 0.43, [403, 1070, 1360, 261], 0.099)
        self.swish(55.48, 0.46, 0.115)
        self.hit(MARKS["collision"], 62, 0.289, 0, 0.54)
        self.whistle(56.01, 0.291, [476, 194, 106], 0.088, 0.08, 0.33)
        # Three discrete impacts move across the room, away from the on-screen pair.
        for key, pan, hz in (("off_left", -0.86, 66), ("off_right", 0.84, 98), ("off_high", -0.44, 144)):
            at = MARKS[key]
            self.hit(at, hz, 0.203, pan, 0.61)
            self.impact(at + 0.079, hz * 3.75, 0.083, pan * 0.71)
            self.impact(at + 0.126, hz * 4.7, 0.038, -pan * 0.58)
        self.swish(57.72, 0.73, 0.090)
        self.shutter(MARKS["shutter_final"])
        self.hit(MARKS["crash"], 55, 0.254, -0.59, 0.59)
        for j in range(6):
            self.impact(59.554 + j * 0.052, 237 + 97 * j, 0.095 - 0.011 * j, -0.48 + 0.15 * j)


def build(root: Path) -> dict:
    """Produce a stereo 48 kHz master and a sample-accurate cue sheet in root/build."""
    stage = _Quickstep()
    stage.smile_request()
    stage.runway()
    stage.spring()
    stage.answer()
    _space(stage, 1.37, 0.238)
    effects = _Slapstick(DURATION)
    effects.room()
    effects.peel()
    effects.chase()
    effects.ricochet()
    effects.encore()
    stage.mix += _space(effects, 0.65, 0.174)
    del effects
    pcm = _master(stage.mix)
    report = {
        "sample_rate": SR,
        "fps": FPS,
        "samples": len(pcm),
        "channels": 2,
        "duration": DURATION,
        "peak": float(np.abs(pcm).max() / 32768),
        "lufs": round(_loudness(pcm / 32768.0), 2),
        "events": dict(MARKS),
        "cues": [
            {"sound": name, "time": at, "frame": round(at * FPS), "sample": round(at * SR)}
            for name, at in MARKS.items()
        ],
        "synthesis": "Original local F-major quickstep, stereo Foley and procedural percussion",
        "voices": sorted(stage.voices),
        "instrument_bank": (
            "GarageBand Instrument Library"
            if any(v.startswith("sampler/") for v in stage.voices)
            else "synth"
        ),
    }
    folder = Path(root) / "build"
    folder.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=folder) as temp:
        tmp = Path(temp)
        wavfile.write(tmp / "mix.wav", SR, pcm)
        (tmp / "sound.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        for name in ("mix.wav", "sound.json"):
            (tmp / name).replace(folder / name)
    return report
