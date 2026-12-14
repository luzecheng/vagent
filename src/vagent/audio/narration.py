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
from datetime import datetime
from io import BytesIO
import json
import os
from pathlib import Path
import re
from time import perf_counter

import numpy as np
import soundfile as sf

from .. import cache as cachemod
from ..config import PROJECT
from ..script.parse import Script, spoken_text
from ..tts import get_provider
from ..tts.base import SR, Speech, Unit, initialism_spans, text_units

DEFAULT_ASR_RETRY_THRESHOLD = float(os.environ.get("VAGENT_TTS_ASR_RETRY_THRESHOLD", "0.15"))
DEFAULT_ASR_RETRY_MAX = int(os.environ.get("VAGENT_TTS_ASR_RETRY_MAX", "3"))
SHORT_ZH_QUESTION_MAX_HAN = 10
SHORT_ZH_STANDALONE_MAX_HAN = 6
_HAN_RE = re.compile(r"[\u4e00-\u9fff]")
_REF_F0_CACHE: dict[str, float | None] = {}
_CLAUSE_SPLIT_MIN_HAN = 36
_CLAUSE_MIN_SIDE_HAN = 10


def _split_zh_clause_for_fluency(text: str) -> tuple[str, str, float] | None:
    """Split a long Chinese sentence at its most balanced internal punctuation mark.

    Returns ``(part_a, part_b, pause_s)`` or ``None`` if the sentence is short or has
    no balanced internal clause boundary. Used as a fluency recovery when CosyVoice 2
    exhibits staccato fragmentation on long (>36 Han char) single-shot utterances.
    """
    han_total = len(_HAN_RE.findall(text))
    if han_total < _CLAUSE_SPLIT_MIN_HAN:
        return None
    target = han_total / 2.0
    for punct_group, pause_s in (("。！？!?", 0.36), ("；;：:", 0.28), ("，,", 0.22)):
        best: tuple[float, int] | None = None
        for idx, ch in enumerate(text[:-1]):
            if ch not in punct_group:
                continue
            left_s = text[: idx + 1].strip()
            right_s = text[idx + 1 :].strip()
            lh = len(_HAN_RE.findall(left_s))
            rh = len(_HAN_RE.findall(right_s))
            if lh < _CLAUSE_MIN_SIDE_HAN or rh < _CLAUSE_MIN_SIDE_HAN:
                continue
            dist = abs(lh - target)
            if best is None or dist < best[0]:
                best = (dist, idx + 1)
        if best is not None:
            cut = best[1]
            return text[:cut].strip(), text[cut:].strip(), pause_s
    return None


def _trim_and_stitch_clauses(audio_a: np.ndarray, audio_b: np.ndarray, pause_s: float) -> np.ndarray:
    """Trim outer dead air, match active RMS loudness, and join two clause takes smoothly."""
    def _trim(x: np.ndarray, pad_lead: float, pad_tail: float) -> np.ndarray:
        arr = np.asarray(x, dtype=np.float32).reshape(-1)
        frame = max(1, int(0.01 * SR))
        n_frames = len(arr) // frame
        if n_frames == 0:
            return arr
        rms = np.sqrt(np.mean(arr[: n_frames * frame].reshape(n_frames, frame) ** 2, axis=1) + 1e-12)
        idx = np.flatnonzero(rms >= 0.006)
        if idx.size == 0:
            return arr
        i0 = max(0, int(idx[0]) * frame - int(pad_lead * SR))
        i1 = min(len(arr), (int(idx[-1]) + 1) * frame + int(pad_tail * SR))
        out = arr[i0:i1].copy()
        fade = min(int(0.012 * SR), len(out) // 4)
        if fade > 0:
            out[:fade] *= np.linspace(0.0, 1.0, fade, dtype=np.float32)
            out[-fade:] *= np.linspace(1.0, 0.0, fade, dtype=np.float32)
        return out

    def _active_rms(x: np.ndarray) -> float:
        m = np.abs(x) > 0.02
        return float(np.sqrt(np.mean(x[m] ** 2))) if np.any(m) else float(np.sqrt(np.mean(x ** 2) + 1e-12))

    a_t = _trim(audio_a, 0.03, 0.05)
    b_t = _trim(audio_b, 0.03, 0.08)
    gain = float(np.clip(_active_rms(a_t) / max(1e-6, _active_rms(b_t)), 0.75, 1.35))
    b_t = np.clip(b_t * gain, -0.98, 0.98).astype(np.float32)
    gap = np.zeros(int(round(pause_s * SR)), dtype=np.float32)
    return _pcm16_round_trip(np.concatenate([a_t, gap, b_t]))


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
    if voice == getattr(provider, "reference_voice", None):
        return "", False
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
    if os.environ.get("VAGENT_FAST_SCREEN", "1").lower() not in {"0", "false", "no"}:
        from ..qa.fast_screen import acoustic_fast_screen

        fs = acoustic_fast_screen(audio, SR, text, lang)
        if not fs.ok:
            return {
                "err": 1.0,
                "heard": "",
                "phonetic_diffs": [],
                "pitch_drift": 0.0,
                "pitch_reason": "",
                "fast_screen_reasons": fs.reasons,
                "needs_retry": True,
                "score": (99, round(fs.severity, 3), 1.0),
            }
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


def _pcm16_round_trip(audio: np.ndarray) -> np.ndarray:
    """Use the samples that will actually be written to the narration cache."""
    with BytesIO() as buffer:
        sf.write(buffer, audio, SR, format="WAV", subtype="PCM_16")
        buffer.seek(0)
        return sf.read(buffer, dtype="float32")[0]


def _cache_digest(provider, text: str, lang: str, voice: str, speed: float, instruct: str,
                  *, legacy: bool = False) -> str:
    parts = [provider.cache_identity(), lang, voice, round(speed, 3), text]
    if instruct:
        parts.append(instruct)
    prepare_text = getattr(provider, "prepare_text", None)
    if prepare_text is not None and not legacy:
        prepared = prepare_text(text, lang)
        if prepared != text:
            parts.append({"engine_text": prepared})
    return cachemod.key(*parts)


def _retry_pronunciation(text: str, previous: dict, current: dict) -> str:
    """Isolate a consistently misread term without changing the intended words."""
    from ..qa.asr import normalise

    earlier = [(d["ref_start"], d["ref_end"]) for d in previous["phonetic_diffs"] if d.get("ref")]
    for diff in current["phonetic_diffs"]:
        word = diff.get("ref", "")
        if not word or not any(a < diff["ref_end"] and diff["ref_start"] < b for a, b in earlier):
            continue
        matches = list(re.finditer(re.escape(word), text, flags=re.IGNORECASE))
        if len(matches) != 1:
            matches = [m for m in matches if len(normalise(text[:m.start()], "zh")) == diff["ref_start"]]
        if len(matches) != 1:
            continue
        pos, end = matches[0].span()
        # An ASR mismatch can cover just one letter of a product name OR one character of a Chinese word
        # (e.g. polyphone '行' inside '行业'). Expand to the full word boundary so a comma NEVER splits a word!
        if word.isascii():
            while pos and text[pos - 1].isascii() and text[pos - 1].isalnum():
                pos -= 1
            while end < len(text) and text[end].isascii() and text[end].isalnum():
                end += 1
        else:
            try:
                import jieba  # type: ignore

                cursor = 0
                for tok in jieba.lcut(text, HMM=True):
                    t_end = cursor + len(tok)
                    if cursor <= pos < t_end:
                        pos = cursor
                    if cursor < end <= t_end:
                        end = t_end
                    cursor = t_end
            except Exception:
                pass
        word = text[pos:end]
        before, after = text[:pos].rstrip(), text[end:].lstrip()
        # Keep short clause openings connected. A repeated mid-clause error
        # can still be isolated, provided it occupies a complete word.
        if not word.isascii() and (len(word) == 1 or not before or not before[-1].isalnum()):
            continue
        left = "，" if before and before[-1].isalnum() else ""
        right = "，" if after and after[0].isalnum() else ""
        if left or right:
            return before + left + word + right + after
    return text


def _prompt_is_newer_than(voice: str, cached_wav: Path, instruct: str) -> bool:
    """Invalidate a cached zero-shot / instruct2 take if its reference prompt file was updated afterwards."""
    kind, _, name = str(voice).partition(":")
    if kind not in {"cv2", "cv2x"} or not name or not cached_wav.exists():
        return False
    try:
        cached_mtime = cached_wav.stat().st_mtime
    except OSError:
        return False
    prompt_dir = PROJECT / "engines/prompts"
    candidates = [prompt_dir / f"{name}.wav"]
    if kind == "cv2" and not instruct:
        candidates.append(prompt_dir / f"{name}.txt")
    for p in candidates:
        try:
            if p.exists() and p.stat().st_mtime > cached_mtime + 1.0:
                return True
        except OSError:
            continue
    return False


def _synth_cached(provider, text: str, lang: str, voice: str, speed: float, cache: cachemod.Cache,
                  instruct: str = "", asr_retry_max: int | None = None,
                  asr_retry_threshold: float | None = None, *, refresh: bool = False) -> Speech:
    eff_instruct, grounded_short = _effective_instruct(provider, text, lang, voice, instruct)
    profile = getattr(provider, "reference_profile", None) if lang == "zh" else None
    if profile:
        from ..qa.speaker import measure
    digest = _cache_digest(provider, text, lang, voice, speed, eff_instruct)
    prepare_text = getattr(provider, "prepare_text", None)
    align_text = prepare_text(text, lang) if prepare_text is not None else text
    if len(text_units(align_text, lang)) != len(text_units(text, lang)):
        align_text = text

    hit_digest = digest
    meta = None if refresh else cache.get_json(hit_digest)
    wav = cache.path(hit_digest, ".wav")
    if (not meta or not wav.exists()) and not refresh:
        stripped = text.strip()
        if stripped and stripped != text:
            alt_digest = _cache_digest(provider, stripped, lang, voice, speed, eff_instruct)
            alt_meta = cache.get_json(alt_digest)
            alt_wav = cache.path(alt_digest, ".wav")
            if alt_meta and alt_wav.exists():
                hit_digest, meta, wav = alt_digest, alt_meta, alt_wav

    if meta and wav.exists() and not _prompt_is_newer_than(voice, wav, eff_instruct):
        audio, _ = sf.read(wav, dtype="float32")
        if profile and measure(audio, profile)[0].get("flagged"):
            meta = None
    else:
        meta = None
    if meta:
        speech = Speech(
            audio,
            [Unit(**u) for u in meta["units"]],
            meta["exact"],
            meta["engine"],
            meta["notes"],
            from_cache=True,
        )
        if speech.exact or meta.get("align_rev") == _align_rev():
            return speech
        # Refresh the timestamps of an older take from its cached waveform.
        speech.notes = [n for n in speech.notes if not n.startswith("Whisper-aligned")]
        _align(speech, align_text, lang)
        _store(cache, hit_digest, speech, text=text, voice=voice, speed=speed, instruct=eff_instruct)
        return speech

    attempts, synthesis_s, quality_s, alignment_s = 0, 0.0, 0.0, 0.0
    timed_takes: list[Speech] = []
    check_letters = lang == "zh" and bool(initialism_spans(text_units(align_text, lang)))
    retries = DEFAULT_ASR_RETRY_MAX if asr_retry_max is None else asr_retry_max
    threshold = DEFAULT_ASR_RETRY_THRESHOLD if asr_retry_threshold is None else asr_retry_threshold

    def synth(inst: str, seed: int | None = None, spoken: str = text) -> Speech:
        nonlocal attempts, synthesis_s
        start = perf_counter()
        take = _call_provider_synth(provider, spoken, lang, voice, speed, instruct=inst, seed=seed)
        take.audio = _pcm16_round_trip(take.audio)
        synthesis_s += perf_counter() - start
        attempts += 1
        return take

    def align_once(take: Speech) -> None:
        nonlocal alignment_s
        if take.exact or any(take is timed for timed in timed_takes):
            return
        start = perf_counter()
        _align(take, align_text, lang)
        alignment_s += perf_counter() - start
        timed_takes.append(take)

    def assess(take: Speech, ref_f0: float | None) -> dict | None:
        nonlocal quality_s
        start = perf_counter()
        result = _assess_take(take.audio, text, lang, threshold, ref_f0)
        if profile and result is not None:
            stats, _ = measure(take.audio, profile)
            if stats:
                take.notes.append(f"CAMPPlus reference={stats['reference']:.4f}")
                mismatch, *scores = result["score"]
                result["score"] = (mismatch, stats["flagged"], *scores, -stats["reference"])
                result["needs_retry"] |= stats["flagged"]
        quality_s += perf_counter() - start
        if result is None:
            return None
        take.heard = result["heard"]
        if not check_letters:
            return result
        from ..subtitles.align import initialism_timing_issues

        issues = []
        if not result["phonetic_diffs"] and result["err"] <= threshold:
            align_once(take)
            issues = initialism_timing_issues(take.audio, take.units)
        mismatch_count, *other_scores = result["score"]
        result["score"] = (mismatch_count, len(issues), *other_scores)
        result["needs_retry"] = result["needs_retry"] or bool(issues)
        return result

    speech = synth(eff_instruct)
    if grounded_short:
        speech.notes.append("grounded short utterance via zero-shot prosody anchor")
    base_seed = getattr(provider, "seed", None)
    if (not speech.exact and base_seed is not None and retries > 0
            and os.environ.get("VAGENT_TTS_ASR_RETRY", "1").lower() not in {"0", "false", "no"}):
        ref_f0 = _reference_f0_hz(voice) if lang == "zh" else None
        first_eval = assess(speech, ref_f0)
        if first_eval is not None and first_eval["needs_retry"]:
            best_eval, best_seed, best_inst, best_speech = first_eval, int(base_seed), eff_instruct, speech
            candidates = [(int(base_seed) + offset, eff_instruct) for offset in range(1, retries + 1)]
            if eff_instruct and first_eval["pitch_drift"] > 0.0 and str(voice).startswith("cv2:"):
                candidates.insert(0, (int(base_seed), ""))
            previous_eval = first_eval
            alternate = text
            for alt_seed, alt_inst in candidates:
                cand = synth(alt_inst, alt_seed, alternate)
                if alternate != text:
                    cand.notes.append("retried with a phrase boundary around the repeated mispronunciation")
                cand_eval = assess(cand, ref_f0)
                if cand_eval is None:
                    break
                if (cand_eval["needs_retry"], cand_eval["score"]) < (best_eval["needs_retry"], best_eval["score"]):
                    best_eval, best_seed, best_inst, best_speech = cand_eval, alt_seed, alt_inst, cand
                if lang == "zh" and alternate == text:
                    alternate = _retry_pronunciation(text, previous_eval, cand_eval)
                previous_eval = cand_eval
                if not best_eval["needs_retry"]:
                    break
            # Long-sentence fluency recovery: if a long Chinese sentence (>=36 Han chars)
            # still triggers staccato fragmentation after seed retries, synthesize it in
            # two balanced natural clauses and stitch cleanly.
            if (
                lang == "zh"
                and best_eval["needs_retry"]
                and any("staccato_fragmentation" in r for r in best_eval.get("fast_screen_reasons", []))
            ):
                split = _split_zh_clause_for_fluency(text)
                if split is not None:
                    part_a, part_b, pause_s = split
                    take_a = synth(eff_instruct, int(base_seed), part_a)
                    take_b = synth(eff_instruct, int(base_seed), part_b)
                    stitched_audio = _trim_and_stitch_clauses(take_a.audio, take_b.audio, pause_s)
                    stitched = Speech(
                        stitched_audio, [], False,
                        engine=take_a.engine,
                        notes=[n for n in take_a.notes if n.startswith("zero_shot:")],
                    )
                    stitched_eval = assess(stitched, ref_f0)
                    if stitched_eval is not None and (
                        (stitched_eval["needs_retry"], stitched_eval["score"])
                        < (best_eval["needs_retry"], best_eval["score"])
                    ):
                        best_eval, best_speech = stitched_eval, stitched
                        best_speech.notes.append("clause-split recovery eliminated staccato drift")
            speech = best_speech
            if grounded_short and best_seed != int(base_seed):
                speech.notes.append("grounded short utterance via zero-shot prosody anchor")
            if best_seed != int(base_seed) or best_inst != eff_instruct:
                mode_tag = " zero-shot" if (eff_instruct and not best_inst) else ""
                speech.notes.append(
                    f"ASR auto-retry picked seed={best_seed}{mode_tag} "
                    f"(err {first_eval['err']:.0%} -> {best_eval['err']:.0%}, "
                    f"pdiff {len(first_eval['phonetic_diffs'])}->{len(best_eval['phonetic_diffs'])}, "
                    f"drift {first_eval['pitch_drift']:.2f}->{best_eval['pitch_drift']:.2f})"
                )
    align_once(speech)
    if check_letters:
        from ..subtitles.align import initialism_timing_issues

        speech.notes.extend(initialism_timing_issues(speech.audio, speech.units))
    speech.notes.append(
        f"TTS {attempts} take(s): synthesis={synthesis_s:.2f}s, checks={quality_s:.2f}s, alignment={alignment_s:.2f}s"
    )
    if not refresh:
        sf.write(wav, speech.audio, SR, subtype="PCM_16")
        _store(cache, digest, speech, text=text, voice=voice, speed=speed, instruct=eff_instruct)
    return speech


def _align_rev() -> int:
    from ..subtitles.align import ALIGN_REV

    return ALIGN_REV


def _align(speech: Speech, text: str, lang: str) -> None:
    from ..subtitles import align as alignmod

    units, matched = alignmod.align(speech.audio, text, lang)
    speech.units = units
    speech.notes.append(f"Whisper-aligned ({matched:.0%} of units matched)")


def _store(cache: cachemod.Cache, digest: str, speech: Speech, *,
           text: str | None = None, voice: str | None = None,
           speed: float | None = None, instruct: str | None = None) -> None:
    meta = {"units": [u.__dict__ for u in speech.units], "exact": speech.exact,
            "engine": speech.engine, "notes": speech.notes}
    if not speech.exact:
        meta["align_rev"] = _align_rev()
    if text is not None:
        meta["text"] = text
    if voice is not None:
        meta["voice"] = voice
    if speed is not None:
        meta["speed"] = round(float(speed), 3)
    if instruct:
        meta["instruct"] = instruct
    meta["cached_at"] = datetime.now().isoformat(timespec="seconds")
    cache.put_json(digest, meta)


def cache_stats(cache_root: str | Path) -> dict:
    """Summarize the global per-sentence TTS audio cache across languages and engines."""
    root = Path(cache_root) / "tts"
    summary: dict[str, dict] = {}
    total_files = 0
    total_bytes = 0
    if root.exists():
        for lang_dir in sorted(p for p in root.iterdir() if p.is_dir()):
            wavs = list(lang_dir.glob("*.wav"))
            jsons = list(lang_dir.glob("*.json"))
            nbytes = sum(p.stat().st_size for p in wavs if p.exists()) + sum(p.stat().st_size for p in jsons if p.exists())
            engines: dict[str, int] = {}
            for jp in jsons:
                try:
                    eng = str(json.loads(jp.read_text(encoding="utf-8")).get("engine") or "unknown")
                except (OSError, json.JSONDecodeError):
                    eng = "unknown"
                engines[eng] = engines.get(eng, 0) + 1
            summary[lang_dir.name] = {
                "sentences": len(wavs),
                "size_mb": round(nbytes / (1024 * 1024), 2),
                "engines": dict(sorted(engines.items(), key=lambda kv: (-kv[1], kv[0]))),
            }
            total_files += len(wavs)
            total_bytes += nbytes
    return {
        "cache_dir": str(root),
        "total_sentences": total_files,
        "total_size_mb": round(total_bytes / (1024 * 1024), 2),
        "by_lang": summary,
    }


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
    hits = 0
    started = perf_counter()
    for sentence in script.sentences:
        instruct = getattr(sentence, "instruct", "") or default_instruct
        speech = _synth_cached(provider, spoken_text(sentence.text, lang), lang, spec["voice"], speed, cache,
                               instruct=instruct)
        if speech.from_cache:
            hits += 1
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
    elapsed = perf_counter() - started
    log.event(
        "tts",
        f"{lang}: {len(sentences)} sentences, {len(audio) / SR:.1f}s at speed {speed} "
        f"(cache {hits}/{len(sentences)} hit in {elapsed:.2f}s)",
    )
    return audio, {"lang": lang, "voice": spec["voice"], "provider": spec["provider"], "speed": speed,
                   "duration": round(len(audio) / SR, 3), "sentences": sentences,
                   "tts_cache": {"hits": hits, "misses": len(sentences) - hits, "total": len(sentences),
                                 "elapsed_s": round(elapsed, 2)}}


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
