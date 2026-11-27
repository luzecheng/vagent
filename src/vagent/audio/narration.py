"""Narration: synthesize each sentence separately (cached), join with natural pauses.

Returns a timeline with sentence- and unit-level timestamps in the final track.
Duration policy (config.duration):
  <= target_max_s            fine
  target_max_s..hard_cap_s   fine, flagged as long in the report
  > hard_cap_s               try a speed-up of at most max_speedup; if it still does not fit,
                             the status is OVER_LIMIT (the pipeline pauses) unless allow_long.
"""
from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path

import numpy as np
import soundfile as sf

from .. import cache as cachemod
from ..script.parse import Script, spoken_text
from ..tts import get_provider
from ..tts.base import SR, Speech, Unit

DEFAULT_ASR_RETRY_THRESHOLD = float(os.environ.get("VAGENT_TTS_ASR_RETRY_THRESHOLD", "0.15"))
DEFAULT_ASR_RETRY_MAX = int(os.environ.get("VAGENT_TTS_ASR_RETRY_MAX", "3"))


def _asr_error_rate(audio: np.ndarray, text: str, lang: str) -> tuple[float, str] | None:
    """Return (error_rate, heard) via Whisper, or None if ASR is unavailable."""
    try:
        from ..qa.asr import error_rate, transcribe
    except ImportError:
        return None
    try:
        heard = transcribe(audio, SR, lang)
        return error_rate(text, heard, lang), heard
    except Exception:
        return None


def _call_provider_synth(provider, text: str, lang: str, voice: str, speed: float,
                         instruct: str = "", seed: int | None = None) -> Speech:
    kwargs: dict = {}
    if instruct:
        kwargs["instruct"] = instruct
    if seed is not None:
        kwargs["seed"] = seed
    try:
        return provider.synth(text, lang, voice, speed, **kwargs)
    except TypeError:
        if "seed" in kwargs:
            kwargs.pop("seed")
            try:
                return provider.synth(text, lang, voice, speed, **kwargs)
            except TypeError:
                pass
        if "instruct" in kwargs:
            return provider.synth(text, lang, voice, speed)
        raise


@dataclass
class Narration:
    lang: str
    audio: np.ndarray
    timeline: dict
    status: str           # OK | LONG | OVER_LIMIT
    speed: float

    @property
    def duration(self) -> float:
        return len(self.audio) / SR


def _synth_cached(provider, text: str, lang: str, voice: str, speed: float, cache: cachemod.Cache,
                  instruct: str = "", asr_retry_max: int | None = None,
                  asr_retry_threshold: float | None = None) -> Speech:
    cache_args = [provider.cache_identity(), lang, voice, round(speed, 3), text]
    if instruct:
        cache_args.append(instruct)
    digest = cachemod.key(*cache_args)
    meta = cache.get_json(digest)
    wav = cache.path(digest, ".wav")
    if meta and wav.exists():
        audio, _ = sf.read(wav, dtype="float32")
        speech = Speech(audio, [Unit(**u) for u in meta["units"]], meta["exact"], meta["engine"], meta["notes"])
        if speech.exact or meta.get("align_rev") == _align_rev():
            return speech
        # aligned by an older version: re-time the cached audio (the voice itself stays as it is)
        speech.notes = [n for n in speech.notes if not n.startswith("Whisper-aligned")]
        _align(speech, text, lang)
        _store(cache, digest, speech)
        return speech
    speech = _call_provider_synth(provider, text, lang, voice, speed, instruct=instruct)
    # Self-healing ASR guard for stochastic seeded engines (e.g. CosyVoice 2):
    # if Whisper detects stuttering or garbled words above threshold, retry with
    # nearby deterministic seeds and keep the lowest-error take before caching.
    retries = DEFAULT_ASR_RETRY_MAX if asr_retry_max is None else int(asr_retry_max)
    threshold = DEFAULT_ASR_RETRY_THRESHOLD if asr_retry_threshold is None else float(asr_retry_threshold)
    base_seed = getattr(provider, "seed", None)
    if (not speech.exact and base_seed is not None and retries > 0
            and os.environ.get("VAGENT_TTS_ASR_RETRY", "1").lower() not in {"0", "false", "no"}):
        checked = _asr_error_rate(speech.audio, text, lang)
        if checked is not None and checked[0] > threshold:
            first_err, _ = checked
            best_err, best_seed, best_speech = first_err, int(base_seed), speech
            for offset in range(1, retries + 1):
                alt_seed = int(base_seed) + offset
                cand = _call_provider_synth(provider, text, lang, voice, speed, instruct=instruct, seed=alt_seed)
                cand_check = _asr_error_rate(cand.audio, text, lang)
                if cand_check is None:
                    break
                cand_err, _ = cand_check
                if cand_err < best_err:
                    best_err, best_seed, best_speech = cand_err, alt_seed, cand
                if best_err <= threshold:
                    break
            speech = best_speech
            if best_seed != int(base_seed):
                speech.notes.append(
                    f"ASR auto-retry picked seed={best_seed} (err {first_err:.0%} -> {best_err:.0%})"
                )
    if not speech.exact:
        _align(speech, text, lang)
    sf.write(wav, speech.audio, SR)
    # continue with exactly what later runs will read back (16-bit), so fresh and cached runs agree bit for bit
    speech.audio, _ = sf.read(wav, dtype="float32")
    _store(cache, digest, speech)
    return speech


def _align_rev() -> int:
    from ..subtitles.align import ALIGN_REV

    return ALIGN_REV


def _align(speech: Speech, text: str, lang: str) -> None:
    from ..subtitles import align as alignmod

    units, matched = alignmod.align(speech.audio, text, lang)
    speech.units = units
    speech.notes.append(f"Whisper-aligned ({matched:.0%} of units matched)")


def _store(cache: cachemod.Cache, digest: str, speech: Speech) -> None:
    meta = {"units": [u.__dict__ for u in speech.units], "exact": speech.exact,
            "engine": speech.engine, "notes": speech.notes}
    if not speech.exact:
        meta["align_rev"] = _align_rev()
    cache.put_json(digest, meta)


def _assemble(script: Script, lang: str, spec: dict, config: dict, speed: float, log) -> tuple[np.ndarray, dict]:
    provider = get_provider(spec, config["paths"]["models"])
    cache = cachemod.Cache(config["paths"]["cache"], f"tts/{lang}")
    pauses = config["tts"]["pause_s"]
    # the video opens on its cover for cover_intro_s; speech starts 0.25 s after that
    lead = 0.25 + config["video"].get("cover_intro_s", 0.0)
    pieces = [np.zeros(int(lead * SR), np.float32)]
    cursor = lead
    sentences = []
    default_instruct = spec.get("instruct", "")
    for sentence in script.sentences:
        instruct = getattr(sentence, "instruct", "") or default_instruct
        speech = _synth_cached(provider, spoken_text(sentence.text, lang), lang, spec["voice"], speed, cache,
                               instruct=instruct)
        units = [{"text": u.text, "start": round(cursor + u.start, 3), "end": round(cursor + u.end, 3)}
                 for u in speech.units]
        sentences.append({
            "id": sentence.id, "text": sentence.text, "paragraph": sentence.paragraph,
            "start": round(cursor + (speech.units[0].start if speech.units else 0.0), 3),
            "end": round(cursor + (speech.units[-1].end if speech.units else speech.duration), 3),
            "clip_start": round(cursor, 3), "clip_end": round(cursor + speech.duration, 3),
            "units": units, "exact": speech.exact, "engine": speech.engine, "notes": speech.notes,
        })
        pieces.append(speech.audio)
        cursor += speech.duration
        gap = pauses[sentence.pause_kind]
        pieces.append(np.zeros(int(gap * SR), np.float32))
        cursor += int(gap * SR) / SR
    audio = np.concatenate(pieces)
    log.event("tts", f"{lang}: {len(sentences)} sentences, {len(audio) / SR:.1f}s at speed {speed}")
    return audio, {"lang": lang, "voice": spec["voice"], "provider": spec["provider"], "speed": speed,
                   "duration": round(len(audio) / SR, 3), "sentences": sentences}


def narrate(script: Script, lang: str, config: dict, log) -> Narration:
    spec = dict(config["tts"][lang])
    limits = config["duration"]
    speed = float(spec.get("speed", 1.0))
    audio, timeline = _assemble(script, lang, spec, config, speed, log)
    duration = len(audio) / SR
    if duration > limits["hard_cap_s"] and not limits.get("allow_long"):
        needed = speed * duration / (limits["hard_cap_s"] - 0.5)
        if needed <= limits["max_speedup"]:
            log.event("tts", f"{lang}: {duration:.1f}s over cap; re-synthesizing at speed {needed:.3f}", autofix=True)
            audio, timeline = _assemble(script, lang, spec, config, round(needed, 3), log)
            speed = round(needed, 3)
            duration = len(audio) / SR
    if duration > limits["hard_cap_s"]:
        status = "LONG" if limits.get("allow_long") else "OVER_LIMIT"
    elif duration > limits["target_max_s"]:
        status = "LONG"
    else:
        status = "OK"
    timeline["status"] = status
    return Narration(lang, audio, timeline, status, speed)


def save(narration: Narration, directory: Path, stem: str) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{stem}.wav"
    sf.write(path, narration.audio, SR)
    return path
