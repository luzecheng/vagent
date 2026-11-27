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
import re

import numpy as np
import soundfile as sf

from .. import cache as cachemod
from ..config import PROJECT
from ..script.parse import Script, spoken_text
from ..tts import get_provider
from ..tts.base import SR, Speech, Unit

DEFAULT_ASR_RETRY_THRESHOLD = float(os.environ.get("VAGENT_TTS_ASR_RETRY_THRESHOLD", "0.15"))
DEFAULT_ASR_RETRY_MAX = int(os.environ.get("VAGENT_TTS_ASR_RETRY_MAX", "3"))
SHORT_ZH_QUESTION_MAX_HAN = 10
SHORT_ZH_STANDALONE_MAX_HAN = 6
_HAN_RE = re.compile(r"[\u4e00-\u9fff]")
_REF_F0_CACHE: dict[str, float | None] = {}


def _asr_error_rate(audio: np.ndarray, text: str, lang: str) -> tuple[float, str] | None:
    """Return (error_rate, heard) via Whisper, or None if ASR is unavailable."""
    try:
        from ..qa.asr import error_rate, phonetic_error_rate, transcribe
    except ImportError:
        return None
    try:
        heard = transcribe(audio, SR, lang)
        err = phonetic_error_rate(text, heard, lang) if lang == "zh" else error_rate(text, heard, lang)
        return err, heard
    except Exception:
        return None


def _reference_f0_hz(voice: str) -> float | None:
    """Estimate baseline F0 (Hz) from CosyVoice prompt wav once per voice."""
    if voice in _REF_F0_CACHE:
        return _REF_F0_CACHE[voice]
    ref_hz: float | None = None
    kind, _, name = str(voice).partition(":")
    if kind in {"cv2", "cv2x"} and name:
        prompt_wav = PROJECT / "engines/prompts" / f"{name}.wav"
        if prompt_wav.exists():
            try:
                from ..qa.audio_check import measure_f0_stats

                y, sr = sf.read(prompt_wav, dtype="float32")
                stats = measure_f0_stats(y, sr=sr)
                if stats:
                    ref_hz = float(stats["median_hz"])
            except Exception:
                ref_hz = None
    _REF_F0_CACHE[voice] = ref_hz
    return ref_hz


def _effective_instruct(provider, text: str, lang: str, voice: str, instruct: str) -> tuple[str, bool]:
    """Ground short Chinese questions / standalone titles on CosyVoice2 via zero-shot.

    CosyVoice2's ``inference_instruct2`` drops ``llm_prompt_speech_token``; on short
    standalone questions like ``什么是复利？`` (5 chars), that causes upward pitch float
    (+4 to +6 semitones). Falling back to zero-shot preserves the prompt's acoustic prosody.
    """
    if not instruct or lang != "zh":
        return instruct, False
    if getattr(provider, "name", "") != "cosyvoice" or not str(voice).startswith("cv2:"):
        return instruct, False
    stripped = text.strip().rstrip("”’」』）) ")
    han_count = len(_HAN_RE.findall(stripped))
    is_short_question = han_count <= SHORT_ZH_QUESTION_MAX_HAN and stripped.endswith(("？", "?"))
    is_ultra_short = 0 < han_count <= SHORT_ZH_STANDALONE_MAX_HAN
    if is_short_question or is_ultra_short:
        return "", True
    return instruct, False


def _assess_take(audio: np.ndarray, text: str, lang: str, threshold: float,
                 ref_f0_hz: float | None) -> dict | None:
    """Evaluate both ASR phonetic accuracy and acoustic F0 stability on one synthesized clip."""
    checked = _asr_error_rate(audio, text, lang)
    if checked is None:
        return None
    err, heard = checked
    p_diffs: list[dict] = []
    if lang == "zh":
        try:
            from ..qa.asr import phonetic_mismatches

            p_diffs = phonetic_mismatches(text, heard, lang)
        except Exception:
            p_diffs = []
    pitch_drift = 0.0
    pitch_reason = ""
    if lang == "zh":
        try:
            from ..qa.audio_check import pitch_drift_report

            pr = pitch_drift_report(audio, SR, ref_f0_hz=ref_f0_hz)
            pitch_drift = float(pr["drift_score"])
            pitch_reason = str(pr["reason"])
        except Exception:
            pitch_drift = 0.0
    needs_retry = (err > threshold) or bool(p_diffs) or (pitch_drift > 0.0)
    # Rank strictly by: (phonetic mismatch count, pitch drift severity, error rate)
    score = (len(p_diffs), round(pitch_drift, 3), round(err, 4))
    return {
        "err": err,
        "heard": heard,
        "phonetic_diffs": p_diffs,
        "pitch_drift": pitch_drift,
        "pitch_reason": pitch_reason,
        "needs_retry": needs_retry,
        "score": score,
    }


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
    eff_instruct, grounded_short = _effective_instruct(provider, text, lang, voice, instruct)
    cache_args = [provider.cache_identity(), lang, voice, round(speed, 3), text]
    if eff_instruct:
        cache_args.append(eff_instruct)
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
    speech = _call_provider_synth(provider, text, lang, voice, speed, instruct=eff_instruct)
    if grounded_short:
        speech.notes.append("grounded short utterance via zero-shot prosody anchor")
    # Self-healing ASR + acoustic F0 guard for stochastic seeded engines (e.g. CosyVoice 2):
    # catches stuttering, single-character polyphone misreads (e.g. 单[dan] -> 善[shan]),
    # and upward-floating pitch tails, retrying deterministic seeds (plus zero-shot fallback
    # when instruct2 drifts) and keeping the cleanest take before caching.
    retries = DEFAULT_ASR_RETRY_MAX if asr_retry_max is None else int(asr_retry_max)
    threshold = DEFAULT_ASR_RETRY_THRESHOLD if asr_retry_threshold is None else float(asr_retry_threshold)
    base_seed = getattr(provider, "seed", None)
    if (not speech.exact and base_seed is not None and retries > 0
            and os.environ.get("VAGENT_TTS_ASR_RETRY", "1").lower() not in {"0", "false", "no"}):
        ref_f0 = _reference_f0_hz(voice) if lang == "zh" else None
        first_eval = _assess_take(speech.audio, text, lang, threshold, ref_f0)
        if first_eval is not None and first_eval["needs_retry"]:
            best_eval, best_seed, best_inst, best_speech = first_eval, int(base_seed), eff_instruct, speech
            # Candidate schedule: nearby deterministic seeds, plus a zero-shot fallback if instruct2 drifted
            candidates: list[tuple[int, str]] = [(int(base_seed) + offset, eff_instruct) for offset in range(1, retries + 1)]
            if eff_instruct and first_eval["pitch_drift"] > 0.0 and str(voice).startswith("cv2:"):
                candidates.insert(0, (int(base_seed), ""))
            for alt_seed, alt_inst in candidates:
                cand = _call_provider_synth(provider, text, lang, voice, speed, instruct=alt_inst, seed=alt_seed)
                cand_eval = _assess_take(cand.audio, text, lang, threshold, ref_f0)
                if cand_eval is None:
                    break
                if cand_eval["score"] < best_eval["score"]:
                    best_eval, best_seed, best_inst, best_speech = cand_eval, alt_seed, alt_inst, cand
                if not best_eval["needs_retry"]:
                    break
            speech = best_speech
            if best_seed != int(base_seed) or best_inst != eff_instruct:
                mode_tag = " zero-shot" if (eff_instruct and not best_inst) else ""
                speech.notes.append(
                    f"ASR auto-retry picked seed={best_seed}{mode_tag} "
                    f"(err {first_eval['err']:.0%} -> {best_eval['err']:.0%}, "
                    f"pdiff {len(first_eval['phonetic_diffs'])}->{len(best_eval['phonetic_diffs'])}, "
                    f"drift {first_eval['pitch_drift']:.2f}->{best_eval['pitch_drift']:.2f})"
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
