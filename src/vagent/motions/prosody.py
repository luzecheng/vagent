"""Locate a presenter's accents using existing word alignment and local speech audio."""

from __future__ import annotations

from bisect import bisect_left
from pathlib import Path
import re

import numpy as np
import soundfile as sf

from ..tts.base import SR

TOKEN = re.compile(r"[\u3400-\u9fff]|[a-z0-9]+(?:['’][a-z]+)?", re.I)
RATE = 50


def tokens(text):
    return [x.replace("’", "'").lower() for x in TOKEN.findall(text)]


class Speech:
    """Times are always relative to the requested clip, including the alignment."""

    def __init__(self, timeline: dict, wav: Path | None, clip_start: float, duration: float):
        self.units = []
        for sentence in timeline.get("sentences") or []:
            base = float(sentence.get("start_sample", 0)) / SR - clip_start
            for u in sentence.get("units") or []:
                if not isinstance(u, dict) or "start" not in u or "end" not in u:
                    continue
                mid = base + (float(u["start"]) + float(u["end"])) / 2
                self.units.extend((mid, word) for word in tokens(u.get("text", "")))
        self.units.sort(key=lambda item: item[0])
        self.times = [item[0] for item in self.units]
        self.audio = None
        if wav is None or not Path(wav).is_file():
            return
        with sf.SoundFile(str(wav)) as stream:
            self.sr = stream.samplerate
            stream.seek(min(len(stream), max(0, round(clip_start * self.sr))))
            audio = stream.read(round(duration * self.sr), dtype="float32", always_2d=True).mean(axis=1)
        self.audio = audio
        block = max(1, round(self.sr / RATE))
        padded = np.pad(audio, (0, (-len(audio)) % block))
        rms = np.sqrt(np.mean(padded.reshape(-1, block) ** 2, axis=1))
        active = rms[rms > 0.003]
        ref = max(0.012, float(np.percentile(active, 90))) if active.size else 1.0
        self.rms = np.clip(rms / ref, 0, 1.4)
        self.frame_rate = self.sr / block

    def _target(self, start, end, text, keyword):
        query = tokens(keyword)
        words = tokens(text)
        if query:
            lo = bisect_left(self.times, start - 0.08)
            hi = bisect_left(self.times, end + 0.08)
            window = self.units[lo:hi]
            for i in range(len(window) - len(query) + 1):
                if [v for _, v in window[i : i + len(query)]] == query:
                    return (window[i][0] + window[i + len(query) - 1][0]) / 2, "aligned"
            for i in range(len(words) - len(query) + 1):
                if words[i : i + len(query)] == query:
                    return start + (end - start) * (i + 0.5 * len(query)) / len(words), "estimated"
        return start + 0.51 * (end - start), "phrase"

    def measure(self, start, end, text, keyword):
        target, source = self._target(start, end, text, keyword)
        length = end - start
        stats = dict(
            energy=None, pitch_ratio=1.0, voiced=None, tempo=round(len(tokens(text)) / length, 2)
        )
        if self.audio is not None:
            a = max(0, round(start * self.frame_rate))
            values = self.rms[a : round(end * self.frame_rate)]
            voiced = np.flatnonzero(values > 0.105)
            stats.update(energy=0.0, voiced=0.0)
            if len(voiced):
                times = (voiced + a + 0.5) / self.frame_rate
                # Do not hold a gesturing arm aloft through an internal silence.
                gaps = np.flatnonzero(np.diff(times) > 0.5)
                if gaps.size:
                    stats["pauses"] = [
                        [round(float(times[i]), 3), round(float(times[i + 1]), 3)] for i in gaps
                    ]
                onset = np.maximum(0, np.diff(values, prepend=0))
                # Prefer a stressed syllable near the semantic target. Do not jump
                # to an unrelated louder phrase across a pause.
                spread = 0.19 if source == "aligned" else min(0.55, 0.19 * length)
                proximity = np.exp(-0.5 * ((times - target) / max(0.08, spread)) ** 2)
                score = (0.75 * values[voiced] + 0.25 * onset[voiced]) * (0.1 + 0.9 * proximity)
                target = float(times[score.argmax()])
                source += "+voice"
                stats.update(
                    energy=round(float(np.percentile(values[voiced], 78)), 3),
                    voiced=round(len(voiced) / len(values), 3),
                    speech_start=round(max(start, float(times[0]) - 0.035), 3),
                    speech_end=round(min(end, float(times[-1]) + 0.055), 3),
                )
                # Reuse the voice QA pitch tracker. Pitch motion is one cue,
                # never sufficient on its own to turn a statement into a question.
                from ..qa.audio_check import measure_f0_stats

                pitch = measure_f0_stats(
                    self.audio[round(start * self.sr) : round(end * self.sr)], self.sr
                )
                if pitch:
                    stats["pitch_ratio"] = round(pitch["tail_median_hz"] / pitch["median_hz"], 3)
        pad = min(0.22, 0.24 * length)
        stats.update(accent=round(min(end - pad, max(start + pad, target)), 3), timing=source)
        return stats
