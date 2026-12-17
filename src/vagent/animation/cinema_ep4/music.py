"""The copycat's canon. EP4 score and Foley locked to the 24 fps action board."""

from __future__ import annotations

import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from scipy.io import wavfile

from ..cinema_ep2.music import _Orchestra, _fade, _loudness, _master, _space
from ..cinema_ep3.music import _Slapstick
from ..cinema_v3.score import SR, TAU, _clock

FPS = 24
DURATION = 60
WINKS = (11, 12, 12.75, 13.375, 13.875, 14.25, 14.625, 14.875)
ROLLS = (20.5, 22, 23.5, 24.375, 25.125, 25.75)
MARKS = {
    "bell": 0,
    "bow": 1,
    "bow_copy": 1.5,
    "tie": 2.25,
    "tie_copy": 2.75,
    "tilt": 3.5,
    "tilt_copy": 4,
    "squint": 5,
    "shutter_left": 6,
    "print_left": 6.5,
    "shake": 8,
    "switch": 9,
    "shutter_right": 10,
    **{
        f"wink_{j}{suffix}": at + delay
        for j, at in enumerate(WINKS, 1)
        for suffix, delay in (("", 0), ("_copy", 3 / FPS))
    },
    "faint": 15.75,
    "recover": 17,
    "bulb": 18.5,
    "seat": 19.75,
    "slide_1": ROLLS[0],
    "peek_left": 21.5,
    "slide_2": ROLLS[1],
    "peek_right": 23,
    **{f"slide_{j}": at for j, at in enumerate(ROLLS[2:], 3)},
    "wall": 26.5,
    "brake": 27,
    "crate": 28,
    "basket": 30,
    "feathers": 31,
    "kicks": 32,
    "peek": 33.5,
    "turn": 35,
    "turn_stop": 36.75,
    "tongue": 37.5,
    "tongue_copy": 38,
    "idea": 39.5,
    "hop": 40.5,
    "land": 41.5,
    "ruffle": 42.25,
    "eyes_open": 43.5,
    "tail": 44.5,
    "shutter_open": 45.5,
    "print_open": 46.25,
    "cheer": 48,
    "blink": 49.25,
    "blink_copy": 49.625,
    "left": 50.125,
    "left_copy": 50.5,
    "right": 51,
    "right_copy": 51.375,
    "grin": 51.875,
    "flap": 52.25,
    "flight": 52.75,
    "jump": 53.625,
    "music_stop": 54.25,
    "look_down": 55,
    "hold": 55.875,
    "fall": 56.375,
    "crash": 56.875,
    "shutter_final": 57.125,
    "print_final": 57.625,
    "inverted": 1424 / FPS,
}


class _Canon(_Orchestra):
    def echo(self, key, pitch, swap=False):
        # A descending pair from one side, imitated an octave up on the other.
        for copy in (False, True):
            at = MARKS[key + ("_copy" if copy else "")]
            high = copy != swap
            pan = 0.40 if high else -0.40
            n = pitch + 12 * high
            self.play("pipe" if high else "short", at, n, 0.20, 0.047, pan)
            self.pluck(at + 0.125, n - 2, 0.062, pan, 0.091)
            self.pluck(at, pitch - 24 + 7 * copy, 0.096, -0.05, 0.185)

    def mirror(self):
        self.sparkle(MARKS["bell"], 83, 0.104, 0.37, 0.32)
        self.sparkle(0.19, 79, 0.091, 0.37, 0.26)
        self.pluck(0.51, 50, 0.093, -0.17, 0.18)
        for key, pitch in (("bow", 67), ("tie", 69), ("tilt", 71)):
            self.echo(key, pitch)
        self.play("reed", 4.55, 62, 0.48, 0.044)
        self.play("horn", MARKS["squint"], 50, 0.26, 0.057)
        self.felt(6.81, 59, 0.060, 0.83)
        self.felt(7.18, 57, 0.055, 0.63)
        for i, note in enumerate((55, 50, 55, 50)):
            self.play("short", MARKS["shake"] + 0.155 * i, note, 0.156, 0.043)
        self.play("horn", MARKS["switch"], 54, 0.34, 0.054)
        self.pluck(10.53, 38, 0.099, -0.1, 0.22)
        for j, (at, note) in enumerate(zip(WINKS, (55, 57, 59, 60, 62, 64, 66, 67)), 1):
            self.pluck(at, note, 0.077, -0.38, 0.084)
            self.pluck(MARKS[f"wink_{j}_copy"], note + 12, 0.061, 0.38, 0.065)
            if j % 2:
                self.play("horn", at, note - 12, 0.23, 0.044)
        self.play("horn", MARKS["faint"], 43, 0.38, 0.073)
        for i, n in enumerate((59, 62, 67, 71)):
            self.pluck(MARKS["recover"] + i * 0.161, n, 0.066, -0.25 + i * 0.13, 0.149)
        self.sparkle(MARKS["bulb"], 74, 0.075, -0.14, 0.15)
        self.play("short", 19.02, 55, 0.28, 0.055)
        self.play("short", 19.27, 59, 0.28, 0.055)

    def chair(self):
        # The same figure runs backwards on the return trip. Each leg gets shorter.
        for j, (at, end) in enumerate(zip(ROLLS, (21.5, 23, *ROLLS[3:], 26.5))):
            step = (end - at) / 6
            line = (62, 64, 66, 67, 69, 71) if j < 2 else (64, 66, 67, 69, 71, 72)
            for k, n in enumerate(line[::-1] if j % 2 else line):
                pan = (0.32 - 0.128 * k) * (-1) ** j
                self.play("short", at + k * step, n, step * 1.35, 0.052, pan)
                if k in (0, 3):
                    self.pluck(at + k * step, 43 + j + k // 3 * 7, 0.109, -0.05, 0.135)
            if j < 2:
                self.play("pipe", end, 83 - j * 9, 0.23, 0.045, pan)
        self.play("horn", MARKS["wall"], 50, 0.31, 0.064)
        self.pluck(MARKS["wall"], 38, 0.101, -0.05, 0.23)
        for j, n in enumerate((50, 54, 57, 60, 62, 66, 69, 72, 78, 74, 72, 69, 66, 62, 57)):
            self.pluck(28.20 + j * 0.105, n, 0.058, 0.32 - j * 0.048, 0.097)
        self.play("horn", MARKS["basket"], 43, 0.43, 0.060)
        for i, n in enumerate((86, 83, 79)):
            self.sparkle(MARKS["feathers"] + i * 0.226, n, 0.048, 0.21 - 0.21 * i, 0.17)
        for i, n in enumerate((55, 62, 55, 62)):
            self.pluck(MARKS["kicks"] + i * 0.228, n, 0.064, -0.23, 0.141)
        self.play("pipe", MARKS["peek"], 76, 0.30, 0.047)
        self.pluck(MARKS["peek"], 48, 0.089, -0.21, 0.17)
        for i, n in enumerate((60, 59, 58, 57, 56, 55, 54)):
            self.pluck(MARKS["turn"] + 0.25 * i, n, 0.065, 0.14, 0.092)
        self.echo("tongue", 69, swap=True)

    def reprise(self):
        # A legato variation when Curly understands what the owl is doing.
        self.sparkle(MARKS["idea"], 86, 0.090, -0.13, 0.28)
        for at, chord, length in (
            (39.5, (43, 55, 59, 62), 2.1),
            (41.5, (48, 55, 60, 64), 2.1),
            (43.5, (50, 54, 57, 60), 1.85),
            (45.66, (43, 55, 59, 64), 2.28),
        ):
            self.strings(at, chord, length, 0.023)
            self.felt(at, chord[0], 0.083, length)
        for at, n in (
            (39.54, 67),
            (40, 65),
            (40.5, 67),
            (41.54, 69),
            (42, 67),
            (42.5, 64),
            (43.5, 71),
            (44, 69),
            (44.5, 66),
            (45.68, 67),
        ):
            self.play("reed", at, n, 0.52 if at % 1 < 0.1 else 0.88, 0.046)
            self.felt(at + 0.026, n + 12, 0.045, 0.83)
        self.play("flute", 46.34, 79, 1.45, 0.032)
        for i, n in enumerate((55, 59, 62, 67)):
            self.play("horn", MARKS["cheer"] + i * 0.135, n, 0.36, 0.046)
        for key, n in (("blink", 67), ("left", 69), ("right", 71)):
            self.echo(key, n, swap=True)
        for i, n in enumerate((62, 66, 69, 72, 74, 78, 81)):
            self.play("pipe", MARKS["flap"] + i * 0.125, n, 0.204, 0.038)
        self.strings(52.64, (50, 57, 60, 66), 1.76, 0.029)
        self.play("flute", MARKS["jump"], 78, 0.74, 0.051)
        for i, n in enumerate((55, 59, 62, 67, 71, 74, 79)):
            self.felt(MARKS["print_final"] + 0.117 * i, n, 0.070, 1.04)
        self.sparkle(58.52, 86, 0.074, 0.16, 0.146)
        self.play("horn", MARKS["inverted"], 43, 0.39, 0.065)
        self.pluck(MARKS["inverted"], 31, 0.124, -0.12, 0.158)
        # Cut the room return too. Only air and Foley survive the suspended beat.
        _space(self, 1.26, 0.23)
        stop = round(MARKS["music_stop"] * SR)
        self.mix[stop - 960 : stop] *= np.linspace(1, 0, 960)[:, None]
        self.mix[stop : round(MARKS["print_final"] * SR)] = 0


class _Studio(_Slapstick):
    def cameras(self):
        for pan in (-0.76, 0.76):
            air = self.band(self.t, 85, 315) + 0.27 * self.band(self.t, 610, 2700)
            self.put(0, air, 0.0041, pan)
        for name, at in MARKS.items():
            if name.startswith("shutter_"):
                self.shutter(at)
            elif name.startswith("print_"):
                self.click(at, 0.129, -0.18, 736)
                self.hinge(at + 0.03, 0.53, 121, 131, 0.023, -0.18)
                self.rustle(at + 0.08, 0.62, 0.030, -0.18)
                self.click(at + 0.62, 0.085, -0.18, 542)

    def mimic(self):
        self.click(MARKS["bell"], 0.11, 0.37)
        for suffix, pan in (("", -0.34), ("_copy", 0.34)):
            self.swish(MARKS["bow" + suffix], 0.37, 0.048, pan)
            self.rustle(MARKS["tie" + suffix], 0.24, 0.041, pan)
            self.hinge(MARKS["tilt" + suffix], 0.24, 253, 480, 0.033, pan)
        self.hinge(MARKS["squint"], 0.18, 574, 339, 0.036, -0.3)
        for i in range(4):
            self.rustle(MARKS["shake"] + i * 0.155, 0.16, 0.025, -0.3)
        self.drop(MARKS["switch"], 712, 0.094, 0.31)
        for i in range(1, len(WINKS) + 1):
            self.drop(MARKS[f"wink_{i}"], 481 + i * 18, 0.105, -0.52)
            self.drop(MARKS[f"wink_{i}_copy"], 890 + i * 36, 0.097, 0.52)
        self.whistle(15.11, 0.56, [890, 960, 702, 240], 0.047, 0.05, 0.07)
        self.hit(MARKS["faint"], 82, 0.236, 0.12, 0.48)
        self.whistle(MARKS["recover"], 0.38, [194, 610, 361], 0.054, 0.12, 0.29)
        self.rustle(18.19, 0.29, 0.024, -0.13)
        self.drop(MARKS["bulb"], 338, 0.120, 0.09)
        self.hit(MARKS["seat"], 91, 0.210, -0.26)
        self.hinge(19.78, 0.32, 376, 130, 0.052, -0.26)

    def wheels(self):
        # Swivelling castors. Two independent noise bands and a pulse per floor joint.
        for i, (at, end) in enumerate(zip(ROLLS, (21.5, 23, *ROLLS[3:], 26.5))):
            pan = (-1) ** i * 0.61
            self.hit(at, 128, 0.132, pan)
            t = _clock(end - at)
            u = t / (end - at)
            noise = self.band(t, 85, 650) + 0.41 * self.band(t, 720, 2140)
            noise *= _fade(t, 0.075, 0.13) * (1 + 0.37 * np.sin(TAU * 13 * u))
            self.put(at, noise * (1 - u), 0.043, pan)
            self.put(at, noise * u, 0.043, -pan)
            for j in range(1, 6):
                self.impact(at + j * (end - at) / 6, 164 + j % 2 * 62, 0.038, pan * (1 - j / 3))
        self.drop(MARKS["peek_left"], 763, 0.093, -0.57)
        self.drop(MARKS["peek_right"], 619, 0.093, 0.57)
        self.hit(MARKS["wall"], 90, 0.244, 0.67, 0.53)
        self.swish(26.51, 0.49, 0.081)
        self.hinge(MARKS["brake"], 0.72, 953, 258, 0.068, -0.34)
        self.rustle(27.04, 0.81, 0.046, -0.34, 0.67)
        self.hit(MARKS["crate"], 66, 0.322, -0.41, 0.64)
        for j in range(7):
            self.impact(28.065 + j * 0.057, 169 + 63 * j, 0.132 - 0.014 * j, -0.6 + 0.11 * j)
        self.whistle(28.14, 1.75, [182, 780, 960, 905, 635, 139], 0.049)
        self.swish(28.28, 0.79, 0.06)
        self.swish(29.34, 0.64, 0.06)
        self.hit(MARKS["basket"], 54, 0.323, 0.28, 0.43)
        self.rustle(30.01, 0.64, 0.066, 0.28, 0.67)
        self.hinge(30.11, 0.36, 287, 141, 0.041, 0.3)

    def reverse(self):
        for i in range(5):
            self.rustle(MARKS["feathers"] + i * 0.194, 0.26, 0.021, 0.54 - i * 0.27)
        for i in range(4):
            self.swish(MARKS["kicks"] + i * 0.228, 0.215, 0.049, 0.21 * (-1) ** i)
        self.drop(MARKS["peek"], 520, 0.109, 0.21)
        self.rustle(33.47, 0.41, 0.039, 0.22)
        self.hinge(MARKS["turn"], 1.74, 340, 88, 0.032, 0.32)
        self.click(MARKS["turn_stop"], 0.12, 0.32, 735)
        for at, pan in ((MARKS["tongue"], 0.31), (MARKS["tongue_copy"], -0.31)):
            self.whistle(at, 0.18, [383, 230, 123], 0.065, pan, 0.23)
            self.drop(at + 0.03, 578, 0.083, pan)
        self.click(MARKS["idea"], 0.068, -0.26)
        self.rustle(40.14, 0.34, 0.023, -0.26)
        self.hit(MARKS["hop"], 93, 0.194, -0.3)
        self.whistle(40.5, 0.85, [244, 654, 818, 411], 0.045)
        self.swish(40.59, 0.84, 0.052)
        self.hit(MARKS["land"], 82, 0.224, 0.12)
        for i in range(6):
            self.rustle(MARKS["ruffle"] + i * 0.144, 0.183, 0.036, 0.21 * (-1) ** i)
        self.drop(MARKS["eyes_open"], 718, 0.11, 0.26)
        self.swish(44.24, 0.28, 0.063, -0.18)
        self.hit(MARKS["tail"], 119, 0.142, -0.29)
        self.drop(44.53, 354, 0.12, -0.29)
        for i in range(5):
            self.impact(MARKS["cheer"] + 0.135 * i, 431 + i % 2 * 71, 0.042, -0.28)

    def flight(self):
        for suffix, pan in (("", 0.36), ("_copy", -0.36)):
            self.drop(MARKS["blink" + suffix], 708 + pan * 490, 0.106, pan)
            for side in ("left", "right"):
                self.rustle(MARKS[side + suffix], 0.224, 0.043, pan)
        self.hinge(MARKS["grin"], 0.196, 260, 582, 0.040, 0.3)
        for i in range(6):
            at = MARKS["flap"] + i * 0.228
            self.swish(at, 0.214, 0.069, 0.33)
            self.rustle(at, 0.192, 0.032, 0.33, 0.76)
        self.hit(MARKS["flight"], 89, 0.177, 0.31)
        self.whistle(MARKS["flight"], 0.66, [288, 741, 946], 0.042, 0.31)
        self.hit(MARKS["jump"], 78, 0.224, -0.33)
        self.whistle(MARKS["jump"], 0.599, [191, 712, 887], 0.057, -0.33)
        self.hinge(MARKS["look_down"], 0.35, 472, 161, 0.037, -0.22)
        self.whistle(MARKS["fall"], 0.494, [1106, 912, 703, 416, 129], 0.074, -0.31)
        self.swish(MARKS["fall"], 0.495, 0.11, -0.31)
        self.hit(MARKS["crash"], 54, 0.35, -0.61, 0.65)
        for j in range(3):
            self.impact(56.923 + j * 0.051, 284 + j * 152, 0.103 - 0.023 * j, -0.54)
        self.whistle(MARKS["inverted"], 0.29, [441, 162, 266, 132], 0.075, -0.15, 0.35)


def build(root: Path) -> dict:
    """Render the editable project master and cue sheet using only local instruments."""
    stage = _Canon(DURATION)
    stage.mirror()
    stage.chair()
    stage.reprise()
    effects = _Studio(DURATION)
    effects.cameras()
    effects.mimic()
    effects.wheels()
    effects.reverse()
    effects.flight()
    stage.mix += _space(effects, 0.63, 0.17)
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
        "synthesis": "Original local G-major mirror canon, castors, flight and studio Foley",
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
