"""A Little Higher. Original chamber waltz and action-synchronised stereo Foley.

The score uses the local GarageBand instrument bank if present. It renders
notes, never loops or premixed music. The portable synth can also play all
parts without a sampler. All times are measured from the first film frame.
"""
from __future__ import annotations

import json
from fractions import Fraction
from functools import lru_cache
from pathlib import Path
from tempfile import NamedTemporaryFile

import numpy as np
from scipy import ndimage, signal
from scipy.io import wavfile

from ..cinema_v3.score import SR, TAU, _Stage, _clock, _decay

DURATION = 60
MARKS = {
    "hoof_1": .52, "hoof_2": 1.42, "hoof_3": 2.34,
    "door_chime": 3.12, "tilt_up": 4.4, "gigi": 7.9, "bow": 8.5,
    "legs": 9.7, "belly": 11.35, "neck": 13., "half_face": 14.75,
    "glance_down": 17.5, "idea": 20.35,
    "stool": 21.6, "ladder": 23.65, "box_1": 25.55,
    "box_2": 26.55, "box_3": 27.55, "wobble": 29.,
    "duck_down": 33.30, "shutter_sky": 34.30, "crack": 35.40,
    "collapse": 36., "last_rung": 37.65, "leaf_pile": 37.80,
    "leaf": 39., "wave": 40.60, "reveal": 42., "piano": 46.,
    "set_down": 46.80, "nuzzle": 48.90, "shutter_portrait": 51.8,
    "print": 52.3, "paper_stop": 53.5, "climb": 56., "on_leaf": 57.6,
    "nod": 58.1, "one_mm": 58.83, "shutter_final": 59.48,
}
BANK = Path("/Library/Application Support/GarageBand/Instrument Library/Sampler/Sampler Files")
INSTRUMENTS = {
    "reed": "Clarinet Solo/Clarinet-L_pA_sus_mf/KLB-L_pA_sus_mf_",
    "short": "Clarinet Solo/Clarinet_stac_mp1/KLB_stac_mp1_",
    "flute": "Flute Solo/Flute_LV_na_sus_mf/FL1-L_LV_na_sus_mf_",
    "pipe": "Flute Solo/Flute_stac_mp1/FL1_stac_mp1_",
    "horn": "French Horns/French Horns_stac_mf1/HO-4_stac_mf1_",
}
STRINGS = {
    43: "08n7aG2", 45: "10n7aA2", 48: "13n7aC3", 51: "16n7aD#3",
    54: "19n7aF#3", 57: "22n7aA3 M", 60: "25n7aC4 M",
    63: "28n7aD#4 M", 66: "31n7aF#4 M", 70: "35n7aA#4 M",
}
PANS = {"reed": -.24, "short": -.24, "horn": .3, "flute": .22, "pipe": .22}


def _sample_name(part, midi):
    if part == "strings":
        key = min(STRINGS, key=lambda n: abs(n-midi))
        return BANK / "String Ensemble" / (STRINGS[key]+".wav"), key
    key = midi - midi % 2
    pitch = ("C", "D", "E", "F#", "G#", "A#")[key % 12 // 2]
    return BANK / (INSTRUMENTS[part] + pitch + str(key//12-1) + ".wav"), key


@lru_cache(maxsize=28)
def _voice(part, midi):
    path, key = _sample_name(part, midi)
    if not path.is_file():
        return None
    import soundfile as sf
    raw, rate = sf.read(path, frames=4*SR, dtype="float32", always_2d=True)
    sound = raw.mean(axis=1)
    # Remove preroll, leaving a sliver of the player's breath.
    onset = np.argmax(np.abs(sound) > np.abs(sound).max()*.025)
    sound = sound[max(0, onset-400):]
    ratio = Fraction(SR/rate*2**((key-midi)/12)).limit_denominator(512)
    sound = signal.resample_poly(sound, ratio.numerator, ratio.denominator)
    window = np.mean(sound[:len(sound)//2400*2400].reshape(-1, 2400)**2, axis=1)
    return sound / max(np.sqrt(window.max()), 1e-7)


def _freq(note):
    return 440 * 2**((note-69)/12)


def _synthetic_voice(part, midi, duration):
    t = _clock(duration)
    freq = _freq(midi)
    amount = .0016 if part in ("flute", "pipe") else .004
    phase = TAU * freq * (t + amount / 32 * np.sin(32*t))
    if part == "strings":
        tone = sum(np.sin(phase*k*detune)/k**1.25
                   for k in range(1, 7) for detune in (.9965, .999, 1.002, 1.005)) * .48
    elif part in ("reed", "short"):
        tone = np.sin(phase) + .46*np.sin(3*phase) + .14*np.sin(5*phase)
    elif part == "horn":
        tone = .76*np.sin(phase) + .82*np.sin(2*phase) + .34*np.sin(3*phase)
    else:
        tone = 1.21*np.sin(phase) + .22*np.sin(2*phase)
    if part in ("short", "pipe", "horn"):
        tone *= np.exp(-t/.165)
    return tone


def _fade(t, attack, release):
    return np.sin(.25*TAU*np.clip(t/attack, 0, 1))**2 * np.sin(
        .25*TAU*np.clip((t[-1]-t)/release, 0, 1))**2


class _Orchestra(_Stage):
    def __init__(self, duration=DURATION):
        super().__init__(duration)
        self.voices = set()

    def play(self, part, at, midi, duration, gain, pan=None):
        if pan is None:
            pan = PANS[part]
        wav = _voice(part, midi)
        if wav is None:
            self.voices.add("synth/"+part)
            wav = _synthetic_voice(part, midi, duration)
        else:
            self.voices.add("sampler/"+part)
        wav = wav[:round(duration*SR)]
        attack = .19 if part == "strings" else .012
        release = min(.35 if part == "strings" else .145, .31*duration)
        env = _fade(np.arange(len(wav))/SR, attack, release)
        self.put(at, wav*env, gain, pan)

    def strings(self, at, chord, length, level):
        for i, midi in enumerate(chord):
            place = (-.35, .47, -.54, .16)[i % 4]
            self.play("strings", at+.012*i, midi, length, level, place)

    def felt(self, at, midi, level=.089, length=1.62, pan=None):
        # A felt hammer, a pair of beating strings and a more slowly decaying bridge.
        if pan is None:
            pan = np.clip((midi-63)/48, -.37, .37)
        t = _clock(length)
        hz = _freq(midi)
        q = TAU * hz * (t - .000053*np.exp(-t/.012))
        tone = .078*self.band(t, 520, 4100)*_decay(t, .0008, .023)
        for k, amp in enumerate((.83, .61, .38, .27, .15, .065, .12, .05, .034, .012), 1):
            phase = q*k*(1+.000075*k*k)
            decay = .68*(330/hz)**.3/k**.45
            pair = np.sin(phase) + .37*np.sin(phase*1.0018)
            tone += amp*pair*(_decay(t, .0026, decay)+.21*_decay(t, .019, .81))
        self.put(at, tone*_fade(t, .001, min(length*.32, .25)),
                 level*(.58 if midi < 46 else .78), pan)

    def sparkle(self, at, midi, gain, pan=.12, decay=.30):
        t = _clock(6*decay)
        phase = TAU*_freq(midi)*t
        tone = np.sin(phase)*_decay(t, .002, decay)
        for ratio, amp in [(2.001, .18), (2.756, .24), (5.4, .095), (8.94, .033)]:
            tone += amp*np.sin(phase*ratio)*_decay(t, .001, decay*1.8/ratio)
        self.put(at, tone*_fade(t, .001, .06), gain, pan)

    def waltz(self, at, beat, bass, upper, level=1.):
        # The afterbeats lean away from the downbeat, as in a miniature Viennese waltz.
        self.pluck(at, bass, .126*level, -.07, .31)
        for k, offset in enumerate((.92, 2.036)):
            for i, note in enumerate(upper):
                self.pluck(at+offset*beat+i*.011, note,
                           level*(.048-.01*k), (-.42, .29, -.07)[i], .112)

    def introduction(self):
        self.strings(-.16, (50, 57, 61, 66), 3.24, .015)
        self.felt(.07, 50, .064, 2.72)
        self.felt(.13, 69, .056, 1.97)
        self.felt(1.91, 66, .047)
        self.play("reed", 2.49, 57, .51, .045)
        # D6/9. The little question introduced here returns on the piano in the portrait.
        self.strings(3.27, (50, 57, 62, 66), 2.23, .023)
        self.strings(5.18, (43, 55, 59, 66), 1.70, .029)
        self.strings(6.65, (45, 55, 61, 64), 1.21, .027)
        for when, pitch, length in ((3.50, 66, .52), (3.97, 69, .40), (4.32, 71, .77),
                                    (5.03, 76, .41), (5.39, 74, 1.14), (6.56, 73, .59)):
            self.play("reed", when, pitch, length, .058)
        for k, note in enumerate([50, 57, 62, 66, 69, 71, 74, 78]):
            self.pluck(4.43+.127*k, note, .057, -.32+.09*k, .29)
        for k, note in enumerate([69, 71, 73, 76]):
            self.play("pipe", 6.96+k*.188, note, .29, .040+.004*k)
        self.felt(7.90, 50, .074)
        self.play("flute", 7.87, 78, 1.03, .052)
        self.strings(7.75, (50, 57, 62, 66), 1.45, .026)
        for at, midi in ((7.93, 74), (8.22, 78), (8.63, 81)):
            self.sparkle(at, midi, .063)

    def viewfinder(self):
        # Every failed attempt transposes the same three-note cell a little higher.
        for i, (cue, bass, chord, figure) in enumerate((
            ("legs", 38, (57, 66), (54, 57, 62)),
            ("belly", 40, (59, 67), (55, 59, 64)),
            ("neck", 42, (61, 69), (57, 61, 66)),
            ("half_face", 43, (59, 66), (59, 62, 67)))):
            start = MARKS[cue]
            self.waltz(start, .548, bass, chord)
            self.play("horn", start+.026, figure[0], .40, .061)
            self.play("short", start+.57, figure[1], .34, .060)
            self.play("short", start+.84, figure[2], .41, .069)
            if i >= 2:
                self.play("pipe", start+1.13, figure[2]+12, .38, .033)
        self.waltz(16.4, .46, 45, (55, 61, 64), .91)
        self.play("flute", 16.36, 76, .81, .039)
        for t, n in ((17.5, 67), (17.73, 64), (18.02, 61), (18.33, 57)):
            self.play("short", t, n, .41, .065)
        self.pluck(18.61, 45, .134, -.09, .24)
        self.play("horn", 18.72, 52, .46, .057)
        self.pluck(19.62, 61, .061, -.35, .105)
        for i, n in enumerate([64, 69, 73, 76]):
            self.pluck(19.99+.078*i, n, .046, .18, .13)
        self.sparkle(MARKS["idea"], 86, .142, -.18)
        self.felt(20.36, 74, .066)
        self.felt(20.39, 78, .041)

    def tower(self):
        # Six short bars of 6/8, with each new prop taking half as much time.
        bars = [
            (21.6, 38, (57, 66), (62, 66, 69, 74, 73, 69)),
            (23.65, 43, (59, 67), (64, 67, 71, 76, 74, 71)),
            (25.55, 42, (57, 62), (66, 69, 74)),
            (26.55, 43, (59, 67), (67, 71, 76)),
            (27.55, 44, (59, 65), (68, 71, 77)),
        ]
        for at, bass, chord, melody in bars:
            for j in range(len(melody)//3):
                start = at+j
                self.waltz(start, .333, bass + 7*j, chord, 1.02)
                self.play("horn", start+.03, chord[0]-6 if bass==44 else bass+12, .41, .059)
            for i, midi in enumerate(melody):
                self.play("short", at+i*.333+.038, midi, .29, .052)
                if i >= 3 or at >= 26:
                    self.play("pipe", at+i*.333+.054, midi, .33, .031)
        self.strings(28.41, (45, 52, 61, 67), 2.65, .022)
        self.strings(30.78, (45, 55, 61, 66), 2.68, .024)
        for i, midi in enumerate([69, 76, 73, 69, 64]):
            self.play("short", 28.57+i*.199, midi, .23, .048)
        for k, n in enumerate([61, 64, 67, 66, 64, 67, 69, 73]):
            self.pluck(29.02+k*.51, n, .047, (-1)**k*.4, .21)
        for i in range(24):
            # Light measured tremolo. The platform sways in growing half-circles.
            t = 30.23+.126*i
            self.pluck(t, 76 if i%2 else 79, .017+.0015*i, .29, .083)
        for t, midi in ((32.54, 52), (32.88, 55), (33.08, 61)):
            self.play("horn", t, midi, .31, .042)
        for i, midi in enumerate((76, 73, 69, 64, 61, 55)):
            self.pluck(33.30+i*.067, midi, .066, .31-i*.1, .102)
        # The shutter, splinter and leaf pile occupy the gap in the score.
        for i, midi in enumerate((76, 73, 71, 67, 64, 61, 59, 55, 52, 49, 45, 40)):
            self.pluck(36+i*.125, midi, .077+.003*i, -.22, .13)

    def portrait(self):
        self.sparkle(MARKS["wave"], 81, .078, .3, .22)
        self.sparkle(40.89, 86, .089, .34, .32)
        self.play("pipe", 41.18, 85, .35, .030)
        self.play("flute", 41.46, 81, .68, .039)
        self.strings(41.85, (43, 50, 59, 66), 2.42, .026)
        self.strings(44.02, (45, 55, 62, 64), 1.26, .022)
        self.strings(45.03, (45, 55, 61, 64), .93, .025)
        for at, midi, dur in ((42., 59, .72), (42.64, 62, .48), (43.04, 66, 1.1),
                              (44.05, 64, .52), (44.50, 62, .63), (45.04, 61, .84)):
            self.play("reed", at, midi, dur, .052)
        for i, note in enumerate((62, 67, 71, 74, 76, 78)):
            self.pluck(42.82+.172*i, note, .036, -.3+i*.10, .31)
        self.play("flute", 44.26, 76, .92, .030)
        self.play("flute", 45.08, 73, .68, .028)
        # Answer the first camera tilt with the same theme played by the piano.
        for start, length, bass, chord in [
            (46., 1.71, 38, (50, 57, 62, 66)),
            (47.59, 1.55, 35, (47, 54, 62, 69)),
            (48.96, 1.35, 31, (43, 50, 59, 66)),
            (50.15, 1.49, 33, (45, 55, 61, 64)),
            (51.87, 2., 38, (50, 57, 62, 66)),
            (53.56, 2.51, 31, (43, 50, 59, 66)),
        ]:
            self.strings(start-.08, chord, length+.20, .019 if start<51.8 else .024)
            self.felt(start, bass, .056, length)
            self.felt(start+.144, bass+19, .048, length)
            self.felt(start+.31, chord[2], .046, length-.25)
        for t, n, g in [
            (46.01, 66, .105), (46.52, 69, .087), (46.99, 71, .106),
            (47.61, 76, .111), (48.28, 74, .090), (48.98, 71, .098),
            (49.42, 69, .082), (49.82, 67, .081), (50.13, 64, .106),
            (50.72, 67, .074), (51.10, 73, .070), (51.92, 74, .090),
            (52.55, 69, .058), (53.59, 71, .094), (54.43, 74, .089),
            (54.81, 78, .082), (55.19, 81, .060),
        ]:
            self.felt(t, n, g)
        self.play("flute", 49.05, 78, .91, .024)
        self.play("flute", 50.17, 76, 1.24, .025)
        self.play("reed", 53.68, 67, .77, .043)
        self.play("reed", 54.37, 69, .48, .045)
        self.play("reed", 54.78, 71, 1.09, .047)
        # Four very small steps, a nod, a tiny click, and a tutti stinger.
        for i, n in enumerate((64, 67, 69, 73)):
            self.pluck(56.+.407*i, n, .063, .13, .111)
            self.play("pipe", 56.10+.407*i, n+12, .24, .029)
        self.sparkle(MARKS["on_leaf"], 88, .065)
        self.play("horn", MARKS["nod"], 57, .36, .065)
        self.pluck(58.17, 45, .097, -.15, .20)
        for i, n in enumerate((50, 57, 62, 66, 69, 74)):
            self.felt(59.50+.009*i, n, .071, .53, (i-3)*.12)
        self.play("horn", 59.54, 50, .40, .071)
        self.sparkle(59.58, 86, .072, decay=.21)


class _Foley(_Stage):
    def impact(self, at, freq, gain, pan=0, wood=True):
        t = _clock(.46)
        # Body of a hollow box with three modes plus its short, brittle edge.
        snap = self.band(t, 1200, 7250)*_decay(t, .0004, .009)
        if wood:
            wave = .45*snap + .32*self.band(t, 140, 1150)*_decay(t, .001, .04)
            for k, amp in ((1., 1.), (1.59, .44), (2.61, .68), (3.8, .24)):
                wave += amp*np.sin(TAU*freq*k*t)*_decay(t, .0007, .061/k**.55)
        else:
            thud = np.sin(TAU * (freq*t - 2.13*np.exp(-t/.027)))
            wave = thud*_decay(t, .002, .083) + .116*snap
            wave += .47*self.band(t, 58, 400)*_decay(t, .003, .06)
        self.put(at, wave, gain, pan)

    def rustle(self, at, dur, gain, pan=0, brightness=1):
        t = _clock(dur)
        # Folded fabric and leaves produce clusters of microscopic, uneven attacks.
        carrier = self.band(t, 310*brightness, 3900*brightness)
        env = self.band(t, 8, 88)
        wave = carrier*(.66+.59*np.abs(env)) + .32*self.band(t, 2800, 9800)
        self.put(at, wave*_fade(t, dur*.27, dur*.57), gain, pan)

    def swish(self, at, dur, level, pan=0):
        t = _clock(dur)
        u = t/dur
        body = self.band(t, 85, 630)
        air = self.band(t, 630, 1800)
        wave = (body + .34*air*u)*np.sin(.5*TAU*u)**2
        for i in (-1, 1):
            self.put(at, wave*(.5+i*(u-.5)), level, np.clip(pan+i*.4, -.94, .94))

    def hinge(self, at, duration, start, end, level, pan):
        t = _clock(duration)
        u = t/duration
        hz = (start+(end-start)*u)*(1+.018*np.sin(TAU*t*38)+.16*np.sin(np.pi*u))
        phase = TAU*np.cumsum(hz)/SR
        tone = np.sin(phase)+.51*np.sin(2*phase)+.24*np.sin(3*phase+3)
        tone *= .68+.32*np.sin(TAU*(26*u+7*u*u))
        scrape = .24*self.band(t, 700, 3800)
        self.put(at, (tone+scrape)*_fade(t, .025, duration*.31), level, pan)

    def click(self, at, gain, pan, hz=1200):
        t = _clock(.09)
        metal = np.sin(TAU*t*hz) + .4*np.sin(TAU*t*hz*1.71)
        wave = metal*_decay(t, .0003, .009)
        wave += self.band(t, 1100, 8200)*_decay(t, .00025, .005)
        self.put(at, wave, gain, pan)

    def bird(self, at, pitch, pan, level=.017):
        for delay, dur, key in ((0, .17, 1.), (.175, .073, 1.18), (.27, .21, .92)):
            t = _clock(dur)
            u = t/dur
            trill = pitch*key*(1+.19*np.sin(4*u)+.032*np.sin(24*u))
            wave = np.sin(TAU*np.cumsum(trill)/SR)
            self.put(at+delay, wave*np.sin(.5*TAU*u)**2, level, pan)

    def street(self):
        # A quiet stereo bed continues in the two places where the music drops out.
        for pan in (-.89, .89):
            for start in range(-1, DURATION, 4):
                t = _clock(5)
                air = self.band(t, 80, 380) + .41*self.band(t, 630, 3000)
                self.put(start, air*_fade(t, 1., 1.), self.rng.uniform(.0043, .007), pan)
        for at, pitch, pan in [(.025, 2080, -.69), (1.7, 1730, .62), (7.06, 1810, -.37),
                               (16.23, 2450, .75), (34.68, 1870, .72), (44.3, 2120, -.66),
                               (53.87, 1890, .71)]:
            self.bird(at, pitch, pan)
        for at in self.rng.uniform(.05, 55., 50):
            if not 33.63 < at < 41:
                self.drop(at, self.rng.uniform(610, 2740), .021, self.rng.uniform(-.93, .93))
        # Three alternating hoof impacts. The displaced water lands a little later.
        for i, pan in enumerate((-.26, .37, -.06)):
            at = MARKS[f"hoof_{i+1}"]
            self.swish(at-.24, .24, .022, pan)
            self.impact(at, 67-i*4, .225, pan, False)
            self.impact(at+.004, 177-i*11, .106, pan)
            self.impact(at+.030, 302+i*31, .052, pan+.05)
            for low, high, gain, delay in ((350, 1470, .066, .011), (1550, 8460, .044, .024)):
                t = _clock(.72)
                self.put(at, self.band(t, low, high)*_decay(t, delay, .109), gain, pan)
            for dt in self.rng.uniform(.011, .51, 25):
                self.drop(at+dt, self.rng.uniform(420, 1930), .059*np.exp(-dt/.39),
                          pan+self.rng.uniform(-.39, .39))
        at = MARKS["door_chime"]
        self.click(at, .079, -.34, 670)
        for offset, note, level in ((.002, 81, .078), (.142, 86, .091), (.326, 81, .055)):
            t = _clock(1.7)
            q = TAU*_freq(note)*t
            wave = np.sin(q)*_decay(t, .0009, .28)
            wave += .67*np.sin(2.007*q)*_decay(t, .0007, .15)
            wave += .41*np.sin(3.19*q)*_decay(t, .0003, .069)
            self.put(at+offset, wave, level, -.34)
        self.swish(MARKS["tilt_up"], 2.82, .011)
        self.rustle(MARKS["bow"], .214, .024, .3)
        self.rustle(8.733, .185, .017, .3)

    def rig(self):
        for i, key in enumerate(("legs", "belly", "neck", "half_face")):
            at = MARKS[key]
            self.swish(at-.23, .24, .026)
            # The little rack clicks faster and rises in pitch with each extension.
            for j in range(5+i):
                self.click(at-.20+.17*(j/(4+i))**1.39, .032, -.31, 510+110*i+25*j)
            self.impact(at, 252+i*41, .089, -.24)
            self.click(at+.018, .080, -.22, 950+i*192)
        self.swish(MARKS["glance_down"], .50, .025, .26)
        self.rustle(18.62, .38, .016, -.25)
        self.click(MARKS["idea"], .062, -.18, 1145)
        for i, key in enumerate(("stool", "ladder", "box_1", "box_2", "box_3")):
            at = MARKS[key]
            pan = -.37+.093*i
            self.swish(at-.305, .34, .033+.003*i, pan)
            self.impact(at, 230-i*24, .151, pan)
            self.impact(at, 68, .121, pan, False)
            self.impact(at+.061, 324-i*18, .094, pan+.17)
            self.impact(at+.133, 463-i*29, .046, pan)
            self.hinge(at+.083, .23, 370+i*30, 190, .036, pan)
        self.hinge(23.92, .48, 160, 337, .032, .2)
        for j in range(4):
            self.impact(24.07+j*.221, 349+j*47, .050, .22)
        for i in range(6):
            at = MARKS["wobble"]+.69*i
            pan = .45*(-1)**i
            self.hinge(at, .49, 218+i*10, 330+(-1)**i*136, .042+i*.003, pan)
            self.impact(at+.54, 182, .063, pan)
            self.swish(at+.19, .41, .018, pan)
        self.swish(MARKS["duck_down"]-.035, .48, .067, .11)
        self.shutter(MARKS["shutter_sky"])

    def crash(self):
        at = MARKS["crack"]
        for d, hz, gain in ((0, 680, .155), (.018, 370, .084), (.100, 520, .068),
                            (.208, 284, .107), (.234, 411, .087)):
            self.impact(at+d, hz, gain, -.05)
        self.hinge(at+.024, .46, 830, 182, .048, -.1)
        self.rustle(at+.041, .41, .021, .13, 1.48)
        start = MARKS["collapse"]
        self.swish(start-.053, .81, .063)
        for i, dt in enumerate((0, .21, .45, .615, .85, .957, 1.193, 1.365, 1.47, 1.58)):
            pan = .69*np.sin(i*2.6)
            self.impact(start+dt, self.rng.uniform(108, 346), .135, pan)
            self.impact(start+dt+.064, self.rng.uniform(275, 526), .076, pan-.10)
            self.impact(start+dt, self.rng.uniform(48, 84), .128, pan, False)
        self.impact(MARKS["last_rung"], 269, .136, -.4)
        self.swish(37.19, .62, .076, -.27)
        at = MARKS["leaf_pile"]
        self.impact(at, 54, .28, -.14, False)
        for k in range(3):
            self.rustle(at+k*.1, .39+.12*k, .062-.017*k, .5*k-.5, .84)
        for i in range(29):
            self.rustle(at+self.rng.uniform(.084, .85), self.rng.uniform(.024, .084),
                        .026, self.rng.uniform(-.78, .78), self.rng.uniform(1, 1.65))
        self.rustle(MARKS["leaf"], .164, .011, .28)
        self.rustle(39.31, .212, .013, -.19)
        self.rustle(39.71, .078, .023, -.05)
        self.impact(39.71, 445, .025, -.06)

    def picture(self):
        self.drop(MARKS["wave"], 1210, .058, .33)
        self.swish(MARKS["reveal"], 1.73, .022, .13)
        self.rustle(43.85, .58, .011, .29)
        at = MARKS["set_down"]
        self.impact(at, 148, .128, -.31)
        self.impact(at+.021, 79, .118, -.31, False)
        self.click(at+.037, .077, -.24, 639)
        self.rustle(MARKS["nuzzle"], .42, .025, .14, .59)
        self.rustle(49.33, .23, .017, .08)
        self.shutter(MARKS["shutter_portrait"])
        at = MARKS["print"]
        self.click(at, .119, 0, 604)
        t = _clock(MARKS["paper_stop"]-at)
        speed = 149+1.2*np.sin(42*t)+.48*np.sin(185*t)-31*np.exp(-t/.019)
        phase = TAU*np.cumsum(speed)/SR
        motor = np.sin(phase) + .63*np.sin(3*phase)+.41*np.sin(6*phase)
        roller = self.band(t, 490, 3210) * (.86+.4*np.sin(91*t))
        self.put(at, (motor+.87*roller)*_fade(t, .024, .055), .018)
        self.rustle(at+.263, .82, .012, -.17)
        self.click(MARKS["paper_stop"], .087, .09, 872)
        self.impact(53.537, 241, .057)
        for i in range(4):
            start = MARKS["climb"]+.407*i
            self.rustle(start, .17, .015, .1+.1*i)
            self.drop(start+.095, 494+i*66, .057, .1+.1*i)
        self.rustle(MARKS["on_leaf"], .116, .022, .41)
        self.swish(MARKS["nod"]-.1, .21, .017, -.23)
        # One tooth of the same rack after the long, upward ratchets.
        at = MARKS["one_mm"]
        self.click(at, .13, -.2, 1512)
        self.impact(at+.009, 428, .070, -.24)
        self.click(at+.048, .055, -.17, 1240)
        self.shutter(MARKS["shutter_final"])


def _space(stage, tail, wet):
    """Direct signal stays sharp. The orchestra gets a longer tail than the street."""
    t = _clock(tail)
    narrow = stage.mix.mean(axis=1, dtype=np.float32)
    for ch, early in enumerate((.028, .043)):
        response = stage.band(t, 155, 5580)*np.exp(-t*6.8/tail)
        response *= _fade(t, .059, .081)*(t > .039)
        response *= wet/np.sqrt(np.sum(response**2))
        response[round(early*SR)] += wet*.63
        stage.mix[:, ch] += signal.oaconvolve(
            narrow, response.astype(np.float32), mode="full")[:len(narrow)]
    return stage.mix


def _loudness(samples):
    # K weighting at 48 kHz and gated 400 ms windows with 75 percent overlap.
    sos = np.array([[1.53512485958697, -2.69169618940638, 1.19839281085285,
                     1., -1.69065929318241, .73248077421585],
                    [1., -2., 1., 1., -1.99004745483398, .99007225036621]])
    weighted = signal.sosfilt(sos, samples, axis=0)
    energy = np.mean(np.square(weighted.reshape(-1, SR//10, 2)), axis=1).sum(axis=1)
    blocks = np.convolve(energy, np.ones(4)/4, "valid")
    blocks = blocks[blocks > 10**((-70+.691)/10)]
    if not len(blocks):
        raise ValueError("Empty score")
    return float(-.691+10*np.log10(blocks[blocks > blocks.mean()/10].mean()))


def _master(mix):
    mix = signal.sosfilt(signal.butter(2, 28, fs=SR, btype="highpass", output="sos"),
                         mix, axis=0)
    mix[:480] *= np.linspace(0, 1, 480)[:, None]
    mix[-5280:] *= np.linspace(1, 0, 5280)[:, None]
    mix *= 10**((-15.8-_loudness(mix))/20)
    # Linked stereo limiter with lookahead to avoid changes of direction on impacts.
    envelope = ndimage.maximum_filter1d(np.abs(mix).max(axis=1), 1641)
    gain = np.minimum(1., .677/np.maximum(envelope, 1.e-7))
    gain = ndimage.uniform_filter1d(gain, 1439)
    mix *= gain[:, None]
    return np.rint(mix*32767).astype(np.int16)


def render(path):
    """Write 60 seconds of PCM16 to path. Cue offsets are integer samples."""
    music = _Orchestra()
    music.introduction()
    music.viewfinder()
    music.tower()
    music.portrait()
    _space(music, 1.68, .268)
    street = _Foley(DURATION)
    street.street()
    street.rig()
    street.crash()
    street.picture()
    music.mix += _space(street, .64, .146)
    del street
    pcm = _master(music.mix)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, suffix=".wav", delete=False) as f:
        tmp = Path(f.name)
        try:
            wavfile.write(f, SR, pcm)
            f.flush()
            tmp.replace(path)
        finally:
            tmp.unlink(missing_ok=True)
    return {
        "sample_rate": SR, "samples": len(pcm), "channels": 2, "duration": DURATION,
        "peak": float(np.abs(pcm).max()/32768), "events": dict(MARKS),
        "cues": [{"sound": name, "time": at, "sample": round(SR*at)} for name, at in MARKS.items()],
        "synthesis": "Original local arrangement with procedural Foley, piano, plucks and celesta",
        "voices": sorted(music.voices),
        "instrument_bank": ("GarageBand Instrument Library"
                            if any(k.startswith("sampler/") for k in music.voices) else "synth"),
    }


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path, help="Stereo WAV destination")
    args = parser.parse_args()
    report = render(args.path)
    meta = args.path.with_name("sound.json")
    meta.write_text(json.dumps(report, indent=2)+"\n", encoding="utf-8")
    print(args.path, meta, report["instrument_bank"], report["voices"])
