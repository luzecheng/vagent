"""Speech is the master clock. Cache dry takes independently of shot direction."""

from __future__ import annotations

import hashlib
import json
import math
import re
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy import signal

from vagent.config import PROJECT
from vagent.tts import get_provider
from vagent.tts.base import SR, text_units
from vagent.tts.kokoro import MODELS
from .board import Board

FPS = 30
INTRO = 3
COVER_TIME = 1.6
OUTRO = 3


def caption_parts(text, lang):
    # Keep punctuation and attach closing quotes to their line.
    if lang == "zh":
        parts = []
        while len(text) > 16:
            cut = max(
                (i + 1 for i, ch in enumerate(text[:16]) if i >= 7 and ch in "，。？！；、"), default=14
            )
            while cut < len(text) and text[cut] in "。！？，」”":
                cut += 1
            parts.append(text[:cut])
            text = text[cut:]
        return parts + [text]
    words = text.split()
    parts = []
    while words:
        count = 1
        while count < len(words) and len(" ".join(words[: count + 1])) <= 32:
            count += 1
        if count < len(words):
            count = max(
                (j for j in range(3, count + 1) if words[j - 1].endswith((",", ";"))),
                default=count - 1 if len(words) - count == 1 and count > 2 else count,
            )
        parts.append(" ".join(words[:count]))
        words = words[count:]
    return parts


def _take(provider, voice, lang, shot, cache, fingerprint):
    text = re.sub('[“”「」"]', "", getattr(shot, "spoken_text", shot.text)).strip()
    if not text_units(text, lang):
        raise ValueError(f"No speakable text in {shot.text!r}")
    key = json.dumps([fingerprint, lang, text, voice.model_dump(), shot.speaker], sort_keys=True)
    path = cache / (hashlib.sha256(key.encode()).hexdigest() + ".npz")
    if path.exists():
        with np.load(path, allow_pickle=False) as take:
            return take["audio"], take["times"].tolist(), bool(take["exact"])
    speech = provider.synth(text, lang, voice.voice, voice.speed)
    samples = speech.audio
    active = np.flatnonzero(abs(samples) > 0.003)
    if not len(active) or not np.isfinite(samples).all():
        raise ValueError(f"Silent or invalid speech for {shot.text}")
    lo, hi = max(0, active[0] - 1200), min(len(samples), active[-1] + 2200)
    pitch = round(voice.pitch * 1000)
    x = signal.resample_poly(samples[lo:hi], 1000, pitch)
    x = signal.sosfilt(signal.butter(2, 76, fs=SR, btype="highpass", output="sos"), x)
    if shot.speaker == "robot":
        dry = x.copy()
        x *= 0.94 + 0.073 * np.cos(2 * np.pi * 47 * np.arange(len(x)) / SR)
        for shift, gain in ((352, 0.17), (782, 0.08)):
            x[shift:] += gain * dry[:-shift]
    x = np.tanh(x * 0.115 / max(0.001, np.sqrt(np.mean(x * x))))
    fade = min(420, len(x) // 2)
    x[:fade] *= np.linspace(0, 1, fade)
    x[-fade:] *= np.linspace(1, 0, fade)
    times = [float(max(0, u.start - lo / SR) * 1000 / pitch) for u in speech.units]
    np.savez(path, audio=x, times=times, exact=speech.exact)
    return x, times, speech.exact


def _captions(shot, lang, times, start, end):
    # Retain authored reading breaks only while the dialogue still matches.
    phrases = getattr(shot, "phrases", [])
    parts = (phrases if phrases and all(phrases) and " ".join(phrases) == shot.text
             else caption_parts(shot.text, lang))
    counts = [len(text_units(part, lang)) for part in parts]
    boundaries = np.cumsum(counts)[:-1]
    cuts = [start]
    for pos in boundaries:
        dt = (
            times[pos]
            if sum(counts) == len(times) and pos < len(times)
            else (end - start) * pos / sum(counts)
        )
        cuts.append(start + dt)
    cuts.append(end)
    cues = getattr(shot, "phrase_cues", [])
    if cues and parts == phrases and len(cues) == len(parts) - 1:
        authored = [start, *(start + offset for offset in cues), end]
        if all(b - a > .07 for a, b in zip(authored, authored[1:])):
            cuts = authored
    if any(b - a < 0.07 for a, b in zip(cuts, cuts[1:])):
        cuts = np.linspace(start, end, len(parts) + 1)
    return [
        dict(start=round(float(a), 4), end=round(float(b), 4), speaker=shot.speaker, text=text)
        for a, b, text in zip(cuts, cuts[1:], parts)
    ]


def _timeline_states(lines):
    # State travels across cuts. A new break after a repair starts a second cycle.
    first = next((s["action"] for s in lines if s["action"] in {"broken", "repair"}), None)
    wheel = "broken" if first else "normal"
    for i, line in enumerate(lines):
        if line["action"] in ("broken", "repair"):
            wheel = "broken"
        line["wheel"] = wheel
        line["rollBefore"] = line["action"] == "jump" and bool(
            re.search(r"\broll|滚动", line["text"], re.I)
        )
        line["turnBefore"] = line["action"] == "jump" and bool(
            re.search(r"turn(?:ed)? around|spin|转圈|转身", line["text"], re.I)
        )
        line["butterfly"] = bool(re.search(r"butterfl|蝴蝶", line["text"], re.I))
        if line["action"] == "repair":
            wheel = "wood"
        line["cut"] = 0 if not i else line["start"]
        line["until"] = lines[i + 1]["start"] if i + 1 < len(lines) else line["end"] + 0.65


def prepare(board: Board, folder: Path):
    model = "v1.0" if board.lang == "en" else "v1.1-zh"
    directory = PROJECT / "models"
    provider = get_provider({"model": model, "provider": "kokoro"}, directory)
    stamp = [
        (p.name, p.stat().st_mtime_ns, p.stat().st_size) for p in (directory / f for f in MODELS[model])
    ]
    fingerprint = [1, provider.cache_identity(), stamp]
    cache = folder / "build" / "takes"
    cache.mkdir(parents=True, exist_ok=True)
    chunks = [np.zeros(SR * INTRO)]
    cursor = len(chunks[0])
    subs, lines = [], []
    for shot in board.shots:
        x, times, exact = _take(
            provider, board.voices[shot.speaker], board.lang, shot, cache, fingerprint
        )
        pause = round(shot.pause * SR)
        start, end = cursor / SR, (cursor + len(x)) / SR
        chunks.extend([x, np.zeros(pause)])
        cursor += len(x) + pause
        subs.extend(_captions(shot, board.lang, times, start, end))
        lines.append(dict(**shot.model_dump(), start=start, end=end, exact=exact))
    _timeline_states(lines)
    span = SR // FPS
    n_frames = math.ceil(cursor / span) + OUTRO * FPS
    voice = np.concatenate([*chunks, np.zeros(n_frames * span - cursor)])
    envelope = np.sqrt(np.mean(voice.reshape(-1, span) ** 2, axis=1))
    plan = dict(
        title=board.title,
        animal=getattr(board, "animal", None),
        lang=board.lang,
        lines=lines,
        subs=subs,
        fps=FPS,
        frames=n_frames,
        duration=n_frames / FPS,
        intro=INTRO,
        coverTime=COVER_TIME,
        outro=OUTRO,
        mouth=np.minimum(1, envelope * 6).round(3).tolist(),
    )
    sf.write(folder / "build" / "voice.wav", voice, SR)
    (folder / "build" / "timeline.json").write_text(json.dumps(plan, ensure_ascii=False, indent=2))
    return plan


def subtitles(plan):
    def stamp(t):
        minutes, ms = divmod(round(t * 1000), 60000)
        return f"{minutes//60:02}:{minutes%60:02}:{ms//1000:02},{ms%1000:03}"

    return (
        "\n\n".join(
            f"{i}\n{stamp(s['start'])} --> {stamp(s['end'])}\n{s['text']}"
            for i, s in enumerate(plan["subs"], 1)
        )
        + "\n"
    )
