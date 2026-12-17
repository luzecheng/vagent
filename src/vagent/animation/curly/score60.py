"""Curly's Photo Studio, episode one. Local stereo music and Foley, seconds 0–60.

Use the Vagent interpreter, not Blender's Python:
    python -m vagent.animation.curly.score60 output/Animation-Studio/Curly-S01E01
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import soundfile as sf
from scipy.signal import butter, sosfilt

from . import sound

SR = sound.SR
FPS = 30
SECONDS = 60
SEED = 71360
TAU = 2 * np.pi
SPLICE = (7, 16)
_TIME = sound._time
_PHASE = sound._phase
_NOISE = sound._noise


def _edge(x, attack=.003, release=.015):
    """Very short cosine taper, including dry sounds cut from a longer take."""
    x = np.asarray(x, dtype=float).copy()
    for a, size in ((x, attack), (x[::-1], release)):
        n = min(len(x), round(size * SR))
        if n:
            a[:n] *= np.sin(np.linspace(0, np.pi / 2, n)) ** 2
    return x


def _unit(x):
    return x / max(float(np.max(np.abs(x))), 1e-9)


def _layer(length, *takes):
    result = np.zeros(round(length * SR))
    for at, wave, gain in takes:
        start = round(at * SR)
        span = result[start:start + len(wave)]
        span += gain * _unit(wave[:len(span)])
    return _edge(result, .0004, .01)


def _slide(length, knots, *, harmonic=.12, attack=.014, release=.09):
    t = _TIME(length)
    f = np.interp(t / length, np.linspace(0, 1, len(knots)), knots)
    phase = _PHASE(f)
    return _edge(np.sin(phase) + harmonic * np.sin(2 * phase + .3), attack, release)


def _tap(rng, hz, *, decay=36., metal=False):
    t = _TIME(min(.7, 7 / decay))
    wave = np.zeros_like(t)
    modes = (1, 1.41, 2.61, 3.59) if metal else (1, 2.33, 4.12, 5.71)
    for k, ratio in enumerate(modes):
        wave += .57**k * np.exp(-t * decay * (1 + .32 * k)) * np.sin(TAU * hz * ratio * t)
    wave += .49 * _NOISE(rng, len(t), 920, 8200) * np.exp(-t * 470)
    return _edge(wave, .00055, .01)


def _fabric(rng, length, low=170, high=1550, beats=1):
    t = _TIME(length)
    u = t / length
    fibres = _NOISE(rng, len(t), low, high)
    silk = _NOISE(rng, len(t), high, min(9800, high * 3))
    level = np.sin(np.pi * u) ** 1.7 * (.28 + .72 * np.sin(np.pi * beats * u) ** 2)
    return np.tanh((fibres + .24 * silk) * .86) * level


def _spring(rng, length, pitch, rate, hit):
    """Hollow impact and a spring whose pitch wobbles about its resting frequency."""
    t = _TIME(length)
    u = t / length
    wobble = np.sin(TAU * rate * t - 1.08) * np.exp(-4.35 * u)
    p = _PHASE(pitch * (1 + .84 * wobble))
    resonance = np.sin(p) + .33 * np.sin(2 * p) + .17 * np.sin(3 * p)
    air = _NOISE(rng, len(t), 190, 3400)
    impact = np.sin(_PHASE(pitch * .79 + hit * np.exp(-t * 73))) + .19 * air
    return _edge(impact * np.exp(-t * 37) + .94 * resonance * np.exp(-5.3 * u), .0018, .03)


def _droplet(rng, pitch):
    t = _TIME(.17)
    p = _PHASE(pitch * (1.68 - .98 * np.exp(-t * 39)))
    return _edge((np.sin(p) + .12 * _NOISE(rng, len(t), 1700, 7600)) * np.exp(-t * 30),
                 .0014, .018)


def _spritz(rng, pitch):
    t = _TIME(.49)
    nozzle = _NOISE(rng, len(t), 1500, 4750)
    mist = _NOISE(rng, len(t), 3900, 11500)
    fog = np.tanh(.55 * nozzle + .37 * mist) * np.exp(-t * 6.6) * (1 - np.exp(-t * 48))
    pump = _slide(.14, [pitch, pitch * 1.28, pitch * .59], release=.08)
    drops = [(at, _droplet(rng, hz), .055) for at, hz in ((.18, 1087), (.23, 1818), (.34, 1574))]
    return _layer(.53, (0, _tap(rng, 720), .76), (.012, pump, .19), (.018, fog, 1),
                  (.194, _tap(rng, 455, decay=72), .26), *drops)


def _comb(rng, length, *, fur=False, curl=False):
    t = _TIME(length)
    u = t / length
    sweep = .5 - .5 * np.cos(np.pi * u)
    teeth = np.zeros_like(t)
    for pos in np.linspace(.015, .985, 13):
        d = sweep - pos - rng.uniform(-.009, .009)
        teeth += rng.uniform(.35, .79) * np.exp(-(d / .022) ** 2)
    surface = _NOISE(rng, len(t), 160 if fur else 540, 1030 if fur else 2770)
    fuzz = _NOISE(rng, len(t), 1230, 6600)
    brush = np.tanh(.72 * surface + .32 * fuzz) * (.33 + teeth)
    if fur:
        # A tight, progressively faster creak underneath the friction.
        phase = _PHASE(89 + 275 * u**1.9 + 5 * np.sin(TAU * 8 * t))
        brush += (.12 + .28 * u) * (np.sin(phase) + .34 * np.sin(3 * phase))
    elif curl:
        brush *= .75 + .25 * np.cos(TAU * 2.5 * u)
        brush += .14 * np.sin(_PHASE(415 + 467 * sweep + 24 * np.sin(TAU * 1.4 * t)))
    else:
        # Water rattles between the teeth.
        brush += .21 * np.sin(_PHASE(773 + 145 * teeth)) * teeth
    return _edge(brush * np.sin(np.pi * u) ** .53, .015, .04)


def _paper(rng, length, *, motor=False):
    t = _TIME(length)
    u = t / length
    friction = _NOISE(rng, len(t), 890, 4700)
    crackle = _NOISE(rng, len(t), 2900, 9400) * .18
    wrinkles = np.zeros_like(t)
    for at in rng.uniform(.06, .94, round(17 * length)):
        wrinkles += np.exp(-((u - at) / rng.uniform(.001, .011)) ** 2)
    paper = .38 * np.tanh(friction + crackle) * (.61 + wrinkles)
    if motor:
        hz = 128 + 8 * np.sin(TAU * 3.8 * t) - 35 * (np.exp(-27 * t) + u**12)
        p = _PHASE(hz)
        drive = np.sin(p) + .56 * np.sin(2 * p) + .24 * np.sin(7 * p)
        return _edge(paper + .33 * drive * (.85 + .15 * np.cos(p / 6)), .04, .095)
    bend = np.sin(_PHASE(365 + 294 * u + 14 * np.sin(TAU * 6 * t)))
    return _edge((paper + .12 * bend) * np.sin(np.pi * u) ** .86)


def _instrument(rng, instrument, midi, length):
    """Bright bars identify Pip. Curly gets dry bass pizzicato and muted strings."""
    t = _TIME(length)
    hz = 440 * 2 ** ((midi - 69) / 12)
    if instrument == "felt":
        return _unit(_edge(sound._pluck(rng, midi)[:len(t)], .0015, .045))
    if instrument == "bow":
        p = _PHASE(hz * (1 + .0032 * np.sin(TAU * 4.6 * t)))
        part = sum(.54**i * np.sin((i + 1) * p + .21 * i) for i in range(5))
        part += .48 * np.sin(.995 * p) + .37 * np.sin(1.006 * p + .5)
        part += .041 * _NOISE(rng, len(t), 640, 2600)
        return _unit(_edge(part, .21, min(.38, .32 * length)))
    if instrument == "bass":
        modes, damp, contact = (1, 2.002, 3.009, 4.01, 5.02), 6.4, .21
    elif instrument == "bar":
        modes, damp, contact = (1, 4.009, 9.07), 7.7, .085
    elif instrument == "celesta":
        modes, damp, contact = (1, 2.009, 3.99, 6.83), 3.63, .045
    else:
        raise ValueError(instrument)
    p = TAU * hz * (t + .00051 * (1 - np.exp(-61 * t)))
    partials = sum(.55**i * np.sin(p * ratio) * np.exp(-damp * t * (1 + .88 * i))
                   for i, ratio in enumerate(modes))
    attack = _NOISE(rng, len(t), 540, 3400) * np.exp(-168 * t)
    return _unit(_edge(partials + contact * attack, .0024, min(.092, .36 * length)))


class _Session:
    def __init__(self):
        self.rng = np.random.default_rng(SEED)
        self.mix = np.zeros((SECONDS * SR, 2), dtype=np.float32)
        self.takes = []

    def put(self, name, label, at, wave, level, pan=0., kind="foley"):
        start = round(at * SR)
        wave = np.asarray(wave, dtype=np.float32)
        stop = start + len(wave)
        if not (0 <= start < stop <= len(self.mix)):
            raise ValueError(f"{name} outside film")
        if start < SPLICE[1] * SR and stop > SPLICE[0] * SR:
            raise ValueError(f"{name} overlaps pilot")
        if kind == "music" and start < 46 * SR and stop > 41 * SR:
            raise ValueError(f"{name} overlaps the silent reaction")
        if isinstance(pan, tuple):
            pan = np.linspace(*pan, len(wave))
        gains = np.sqrt(np.stack((1 - pan, 1 + pan), axis=-1))
        normal = _unit(wave)
        self.mix[start:stop] += level * normal[:, None] * gains
        self.takes.append((start, name, label, kind, normal * .84))

    def line(self, name, label, at, instrument, notes, level, pan):
        """One dry take per musical part. Notes are (offset, MIDI, length, weight)."""
        length = max(offset + duration for offset, _, duration, _ in notes)
        wave = np.zeros(round(SR * length))
        for offset, key, duration, weight in notes:
            tone = _instrument(self.rng, instrument, key, duration)
            begin = round(SR * offset)
            region = wave[begin:begin + len(tone)]
            region += weight * tone[:len(region)]
        self.put(name, label, at, wave, level, pan, "music")

    def pilot(self):
        with TemporaryDirectory() as tmp:
            home = Path(tmp)
            data = sound.render(home)
            original, rate = sf.read(home / "build/mix.wav", dtype="float32")
            first, last = SPLICE
            if rate != SR or original.shape != ((last - first) * SR, 2):
                raise ValueError("Unexpected pilot audio format")
            self.mix[first * SR:last * SR] = original
            labels = {"lift": "举梳拨弦", "stroke_1": "第一梳", "stroke_2": "第二梳",
                      "accent": "拨弦重音", "release": "收梳木琴", "curl_pop": "第一次回弹",
                      "brow": "眉毛一跳", "head_tilt": "歪头", "double_take": "再看一眼",
                      "wing_1": "扑翅一", "wing_2": "扑翅二", "wing_3": "扑翅三",
                      "answer": "木琴回应", "deadpan": "卷卷发愣"}
            for item in data["cues"]:
                name = item["name"]
                wave, _ = sf.read(home / item["asset"], dtype="float32")
                kind = "foley" if name.startswith(("stroke", "wing", "brow", "curl")) else "music"
                self.takes.append((item["sample"] + first * SR, name, labels[name], kind, wave))

    def master(self):
        # Early stereo reflections only. Leave the pilot and its exact PCM values untouched.
        for begin, end in ((0, SPLICE[0]), (SPLICE[1], SECONDS)):
            region = self.mix[begin * SR:end * SR]
            region[:] = sosfilt(butter(2, 39, "highpass", fs=SR, output="sos"), region, axis=0)
            dry = region.copy()
            for ms, gain in ((13, .095), (23, .066), (37, .042), (58, .027), (89, .014)):
                delay = round(ms * SR / 1000)
                region[delay:] += gain * dry[:-delay, ::-1]
            # Rounding loud transients leaves room for the AAC encoder.
            region[:] = .74 * np.tanh(region / .74)
            n = round(.012 * SR)
            region[-n:] *= np.linspace(1., 0., n)[:, None]

    def export(self, project):
        build = project / "build"
        library = project / "assets/sounds"
        build.mkdir(parents=True, exist_ok=True)
        library.mkdir(parents=True, exist_ok=True)
        cues = []
        for i, (sample, name, label, kind, wave) in enumerate(sorted(self.takes, key=lambda k: k[0]), 1):
            path = library / f"{i:02d}_{name}.wav"
            sf.write(path, wave, SR, subtype="PCM_24")
            cues.append(dict(name=name, label=label, kind=kind, asset=path.relative_to(project).as_posix(),
                             start=sample / SR, episode_s=sample / SR, sample=sample,
                             frame_0based=(sample * FPS + SR // 2) // SR, samples=len(wave)))
        result = dict(file="mix.wav", rate=SR, channels=2, samples_per_channel=len(self.mix),
                      episode_in_s=0, duration=SECONDS, fps=FPS, seed=SEED, cues=cues)
        sf.write(build / "mix.wav", self.mix, SR, subtype="PCM_24")
        (build / "sound.json").write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n",
                                          encoding="utf-8")
        return result


def _opening(s):
    r = s.rng
    s.line("pickup", "卷卷的三音动机", .02, "felt",
           [(0, 62, .32, 1), (.17, 69, .25, .66), (.33, 78, .15, .43)], .39, -.15)
    cock = _layer(.28, (0, _tap(r, 740, metal=True), .91), (.034, _tap(r, 322), 1),
                  (.058, _fabric(r, .11, 590, 2700), .5))
    s.put("half_press", "半按快门", .50, cock, .51, -.32)
    ding = _layer(1.19, (0, _instrument(r, "celesta", 86, 1.17), 1),
                  (.007, _tap(r, 1757, decay=13, metal=True), .36))
    s.put("focus_ding", "发现卷毛", 1.22, ding, .34, .19)
    s.put("curl_sway", "卷毛摆动", 2.20, _spring(r, .52, 543, 4.7, 446), .26, (.27, .05))
    s.line("curly_walk", "卷卷整理仪容", 2.97, "bass",
           [(0, 38, .59, 1), (.86, 45, .5, .78), (1.29, 49, .28, .69)], .34, -.14)
    s.put("bowtie", "整理领结", 3.50, _fabric(r, .39, 300, 1800, 2), .19, -.27)
    s.put("squint", "招牌眯眼", 4.55, _slide(.23, [285, 411, 397, 327], harmonic=.32), .22, -.3)
    s.line("inspect", "眯眼端详", 4.88, "felt",
           [(0, 54, .44, 1), (.27, 57, .42, .7), (.54, 61, .29, .61)], .31, -.18)
    draw = _layer(.53, (0, _fabric(r, .25, 390, 2750), .65), (.087, _tap(r, 365), .75),
                  (.15, _slide(.29, [287, 472, 950, 1190], release=.16), .7),
                  (.29, _tap(r, 857, decay=46), .38))
    s.put("draw_comb", "掏出红梳", 5.75, draw, .43, (-.32, .14))
    s.line("ready", "预备", 6.36, "bass", [(0, 45, .46, 1)], .32, -.08)


def _water(s):
    r = s.rng
    s.line("try_again", "再试一次", 16.09, "felt",
           [(0, 54, .38, 1), (.23, 57, .34, .73), (.46, 62, .49, .59)], .37, -.19)
    bottle = _layer(.6, (0, _tap(r, 445), 1), (.069, _tap(r, 848, metal=True), .55),
                    (.10, _fabric(r, .38, 290, 1020), .34),
                    (.12, _droplet(r, 396), .46), (.21, _droplet(r, 510), .21))
    s.put("bottle", "提起喷壶", 16.61, bottle, .41, -.27)
    s.put("spray_1", "第一次喷雾", 17.28, _spritz(r, 508), .35, (-.37, .17))
    s.put("spray_2", "第二次喷雾", 17.91, _spritz(r, 620), .4, (-.35, .22))
    s.line("pump_bass", "按泵的低音", 17.28, "bass",
           [(0, 43, .49, 1), (.63, 45, .46, .83), (1.34, 38, .69, .92), (2.32, 45, .66, .66)],
           .36, -.18)
    s.put("wet_comb", "湿梳压下卷毛", 18.62, _comb(r, 1.86), .245, (-.08, .42))
    s.line("smoothing", "压平的木琴", 18.76, "bar",
           [(0, 69, .48, 1), (.36, 67, .48, .65), (.74, 66, .48, .7),
            (1.03, 64, .45, .75), (1.37, 62, .48, .66)], .245, .21)
    s.put("lift_wet_comb", "梳子离开", 20.85, _fabric(r, .189, 550, 3050), .18, (.28, -.2))
    for k, at in enumerate((21.62, 22.62)):
        tick = _layer(.18, (0, _tap(r, 916 - k * 204, decay=44), 1),
                      (.011, _tap(r, 380 + k * 58, decay=62), .43))
        s.put(f"tick_{k+1}", f"滴答 {k+1}", at, tick, .34, -.07 + k * .14)
    s.put("wet_pop", "第二次回弹", 23.52, _spring(r, .65, 332, 5, 760), .89, .29)
    s.put("droplet_flight", "水珠飞过", 23.55, _slide(.28, [733, 1274, 1520, 680]), .135, (.42, -.29))
    drop = _layer(.35, (0, _tap(r, 245, decay=34), .71), (.008, _droplet(r, 596), 1),
                  (.027, _droplet(r, 1047), .3))
    s.put("nose_hit", "水珠落上鼻尖", 23.83, drop, .71, -.28)
    cross = _layer(.6, (0, _slide(.37, [306, 355, 501, 477], harmonic=.26), 1),
                   (.031, _slide(.45, [723, 602, 507, 485], harmonic=.26), .59))
    s.put("cross_eyes", "眼珠交会", 24.40, cross, .38, -.23)
    s.put("blink", "眨眼", 25.40, _layer(.19, (0, _tap(r, 762, decay=69), 1),
          (.084, _tap(r, 1129, decay=91), .59)), .28, -.2)


def _turnabout(s):
    r = s.rng
    s.line("turn", "转身", 26.10, "bass", [(0, 45, .48, 1), (.46, 42, .33, .73)], .35, -.19)
    s.put("wipe", "擦鼻尖", 26.60, _fabric(r, .52, 240, 1490, 2), .235, (-.17, -.38))
    s.put("comb_down", "放下红梳", 27.12,
          _layer(.34, (0, _tap(r, 343), 1), (.054, _tap(r, 826), .58)), .49, .06)
    s.put("tail_swoop", "大尾巴转入视线", 27.63, _fabric(r, .73, 81, 710), .22, (-.4, .07))
    s.line("tail_bass", "大尾巴亮相", 28.45, "bass",
           [(0, 38, .77, 1), (.023, 50, .52, .48)], .57, -.25)
    s.line("glance_up", "看小卷毛", 29.50, "bar", [(0, 81, .5, 1)], .27, .3)
    s.line("glance_back", "回看大尾巴", 30.28, "bass", [(0, 45, .58, 1)], .42, -.26)
    s.line("copy", "模仿摄影师", 31.04, "bar",
           [(0, 74, .38, 1), (.18, 81, .33, .72), (.36, 86, .25, .56)], .25, .25)
    s.put("mimic_squint", "啾啾眯眼", 31.65, _slide(.23, [570, 822, 794, 654]), .19, .34)
    s.line("mimic_tilt", "啾啾歪头", 32.17, "felt",
           [(0, 66, .4, 1), (.21, 69, .4, .77), (.43, 73, .4, .72)], .33, .24)
    s.put("take_comb", "小翅膀捡起梳子", 33.38,
          _layer(.57, (0, _tap(r, 610), 1), (.035, _fabric(r, .23), .55),
                 (.088, _slide(.36, [492, 1072, 920], release=.19), .48)), .42, (.37, .11))
    s.line("wing_lift", "举梳回应", 33.76, "bass",
           [(0, 38, .5, 1), (.28, 45, .39, .81), (.56, 54, .36, .61)], .38, -.15)
    s.put("tail_press", "梳尾巴蓄力", 34.72, _comb(r, 2.08, fur=True), .34, (.15, -.26))
    s.line("wind_up", "越拧越紧", 34.79, "felt",
           [(0, 54, .33, .56), (.40, 57, .31, .63), (.72, 61, .28, .66),
            (.98, 64, .25, .71), (1.19, 67, .23, .74), (1.37, 70, .21, .81),
            (1.52, 73, .22, 1)], .32, -.14)
    s.put("look_back", "卷卷猛回头", 36.52,
          _layer(.4, (0, _slide(.255, [321, 891, 864]), 1), (.01, _fabric(r, .23), .8)), .29, -.31)
    s.put("tail_boom", "尾巴回弹", 37.13, _spring(r, 1.18, 129, 3.2, 424), 1.03, (-.21, .1))
    s.put("tail_swipe", "大尾巴横扫", 37.15, _fabric(r, .34, 79, 1320), .38, (-.4, .41))
    impact = _layer(.41, (0, _tap(r, 140, decay=31), 1), (.005, _fabric(r, .23, 240, 2630), .88),
                    (.018, _slide(.17, [675, 220, 114], release=.13), .67))
    s.put("tail_hit", "扑地压平", 37.38, impact, .84, .35)
    fall = _layer(.61, (0, _tap(r, 401), 1), (.035, _tap(r, 928), .67),
                  (.194, _tap(r, 492), .57), (.285, _tap(r, 513), .35), (.334, _tap(r, 545), .14))
    s.put("comb_drop", "红梳掉落", 38.15, fall, .55, .04)
    s.put("settle", "最后一缕贴平", 39.25, _slide(.19, [804, 714, 258, 285]), .17, .27)
    s.line("smug", "满意的两声", 40.62, "felt",
           [(0, 50, .29, 1), (.127, 62, .151, .76)], .42, -.22)


def _quiet(s):
    # No tonal underscore. Minute cloth, breathing and wing gestures are audible in the pause.
    r = s.rng
    s.put("thumb", "竖起大拇指", 41.12, _fabric(r, .19, 385, 2130), .16, -.24)
    s.put("pat_head", "摸摸头顶", 42.31, _fabric(r, .47, 380, 2050, 2), .165, .29)
    s.put("sigh", "啾啾垂下头", 43.15, _fabric(r, .96, 210, 1090), .102, .23)
    s.put("check_tail", "回望自己的尾巴", 44.50, _fabric(r, .34, 136, 795), .091, -.31)
    s.put("soften", "卷卷放下手", 45.22, _fabric(r, .52, 199, 1290), .077, -.16)


def _reunion(s):
    r = s.rng
    # Gmaj7, D/F#, Em7, A7, D6. Curly plays Pip's high theme over softer string pairs.
    chords = [(0, 55, 62), (1.5, 54, 62), (3, 52, 59), (4.5, 57, 61), (6, 54, 62)]
    pad = [(beat + shift, key, 1.70, gain)
           for beat, lo, hi in chords for shift, key, gain in ((0, lo, 1), (.041, hi, .67))]
    s.line("warmth", "弦乐渐暖", 46., "bow", pad, .186, -.13)
    s.line("for_pip", "给啾啾的旋律", 46.04, "celesta",
           [(0, 71, 1.03, .81), (.52, 69, .94, .61), (1.01, 67, .78, .63),
            (1.50, 66, 1.12, .84), (2.25, 69, 1.04, .71), (3.00, 71, .99, .88),
            (3.50, 74, .77, .71), (4.00, 76, .72, .82), (4.50, 73, 1.05, .88),
            (5., 71, .79, .65), (5.50, 69, .75, .72), (6., 74, 1.45, 1),
            (6.20, 78, 1.26, .6), (6.5, 81, 1, .53)], .235, .17)
    s.line("together", "弓弦下的拨弦", 46.04, "bass",
           [(0, 43, .77, .86), (1.5, 42, .81, .85), (3., 40, .79, .86),
            (4.5, 45, .64, .87), (5.25, 49, .57, .6), (6., 38, .95, 1)], .237, -.14)
    s.put("retrieve", "重新拾梳", 46.30,
          _layer(.36, (0, _tap(r, 470), 1), (.040, _fabric(r, .29), .73)), .26, -.13)
    s.put("turn_comb", "转到圆柄", 47.08, _fabric(r, .33, 530, 3500, 2), .20, (-.21, .21))
    s.put("restore_curl", "用梳柄卷回羽毛", 47.60, _comb(r, 2.32, curl=True), .158, (-.1, .28))
    s.put("smile", "啾啾笑了", 50.38, _tap(r, 1108.73, decay=9, metal=True), .215, .26)
    s.put("pull_close", "拉到身边", 51.78,
          _layer(.63, (0, _fabric(r, .43), .71), (.113, _tap(r, 176), 1),
                 (.314, _tap(r, 221), .61)), .33, (.24, -.05))


def _print(s):
    r = s.rng
    s.put("pose", "摆好姿势", 53.25, _fabric(r, .276, 215, 2340), .21)
    shutter = _layer(.53, (0, _tap(r, 740, metal=True), .86), (.023, _tap(r, 266), 1.1),
                     (.027, _fabric(r, .093, 640, 5700), .69), (.106, _tap(r, 510), .89),
                     (.138, _tap(r, 1260, decay=46, metal=True), .52),
                     (.165, _tap(r, 311, decay=40), .36))
    s.put("shutter", "合影快门", 53.88, shutter, .89, -.06)
    s.line("flash", "闪光灯余晖", 53.946, "celesta",
           [(0, 86, .93, 1), (.021, 81, .83, .66)], .21, .1)
    s.put("print", "相纸送出", 54.46, _paper(r, 1.39, motor=True), .28, -.07)
    s.put("paper_stop", "滚轮停转", 55.85, _tap(r, 365, decay=43), .36, .02)
    s.put("right_corner", "右上角翘起", 56.25, _paper(r, .49), .24, .42)
    s.line("one_curl", "一个卷儿", 56.31, "bar",
           [(0, 69, .41, .66), (.105, 78, .51, 1)], .25, .37)
    s.put("reach", "习惯性伸爪", 57.0, _fabric(r, .42, 240, 1110), .18, (-.25, .21))
    s.put("pause", "停在半空", 57.51, _tap(r, 481, decay=85), .16, .11)
    s.put("left_corner", "把左上角也卷起", 58.36, _paper(r, .89), .257, -.4)
    s.line("two_curls", "两个卷儿", 58.43, "bar",
           [(0, 62, .43, .61), (.17, 69, .42, .76), (.36, 78, .49, 1)], .279, -.32)
    s.line("last_chord", "弦乐回应", 59.48, "bass",
           [(0, 38, .51, 1), (.011, 57, .49, .59)], .415, -.13)
    s.line("button", "一起收尾", 59.48, "celesta",
           [(0, 74, .515, 1), (.019, 78, .49, .66), (.051, 81, .46, .42)], .304, .15)


def render(project: Path) -> dict:
    s = _Session()
    _opening(s)
    _water(s)
    _turnabout(s)
    _quiet(s)
    _reunion(s)
    _print(s)
    s.master()
    s.pilot()
    return s.export(project)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    root = parser.parse_args().project
    sheet = render(root)
    print(f"{root / 'build/mix.wav'} | {sheet['duration']} s | {len(sheet['cues'])} cues")
