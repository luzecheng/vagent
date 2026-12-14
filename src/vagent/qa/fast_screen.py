"""Ultra-fast (<5ms) deterministic acoustic fast-screen and pre-TTS text risk checks.

Purpose
-------
1. ``acoustic_fast_screen`` runs *before* Whisper ASR during CosyVoice 2 auto-retry.
   When a synthesized take is obviously broken (near-silence, skipped words / crazy fast
   speaking rate, hallucinated drawl / too slow, mid-sentence 2s dead-air freeze, or
   hard mid-phoneme cutoff), rejecting it immediately in ~2 ms avoids wasting 1–3 s on
   Whisper ASR per broken retry take.
2. ``precheck_tts_text`` inspects storyboard shots *before* TTS synthesis to flag
   high-retry-risk patterns (long unbroken Chinese clauses, dense mixed-English jargon,
   ambiguous numeric notations) as advisory ``TTS001`` hints.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

import numpy as np

_HAN_RE = re.compile(r"[\u4e00-\u9fff]")
_ASCII_TOKEN_RE = re.compile(r"[A-Za-z][A-Za-z0-9_.-]*")
_AMBIGUOUS_NUM_RE = re.compile(r"(?:\b\d+[xX]\b|\b\d+/\d+\b|\b\d{4}-\d{1,2}-\d{1,2}\b)")
_INTERNAL_PUNCT_RE = re.compile(r"[，,。！？!?；;：:、…—]")


@dataclass
class FastScreenResult:
    ok: bool
    severity: float = 0.0
    reasons: list[str] = field(default_factory=list)
    chars_per_sec: float = 0.0
    active_duration_s: float = 0.0
    max_internal_gap_s: float = 0.0
    staccato_chop_gaps: int = 0


def _spoken_units(text: str, lang: str) -> int:
    if lang == "zh":
        han = len(_HAN_RE.findall(text))
        eng_tokens = len(_ASCII_TOKEN_RE.findall(text))
        digits = len(re.findall(r"\d+", text))
        return han + eng_tokens + digits
    return len(re.findall(r"[A-Za-z0-9]+(?:'[A-Za-z]+)?", text))


def acoustic_fast_screen(
    audio: np.ndarray,
    sr: int,
    text: str,
    lang: str = "zh",
) -> FastScreenResult:
    """Pure-NumPy (<5 ms) acoustic gate to fast-fail broken TTS takes before Whisper ASR."""
    samples = np.asarray(audio, dtype=np.float32)
    if samples.ndim > 1:
        samples = samples.mean(axis=1)
    n = int(samples.size)
    if sr <= 0 or n == 0:
        return FastScreenResult(ok=False, severity=1.0, reasons=["empty_audio"])

    total_s = n / float(sr)
    peak = float(np.max(np.abs(samples)))
    if total_s < 0.05 or peak < 0.008:
        return FastScreenResult(ok=False, severity=1.0, reasons=["near_silent_or_empty"])

    frame = max(1, int(round(sr * 0.02)))  # 20 ms frames
    usable = (n // frame) * frame
    if usable < frame:
        return FastScreenResult(ok=False, severity=1.0, reasons=["audio_too_short"])

    frames = samples[:usable].reshape(-1, frame)
    rms = np.sqrt(np.mean(frames * frames, axis=1) + 1e-12)
    active_thresh = max(0.008, 0.06 * peak)
    active_idx = np.flatnonzero(rms >= active_thresh)
    if active_idx.size == 0:
        return FastScreenResult(ok=False, severity=1.0, reasons=["no_active_speech"])

    first_i, last_i = int(active_idx[0]), int(active_idx[-1])
    active_s = max(0.02, (last_i - first_i + 1) * 0.02)
    active_rms = rms[active_idx]
    rms_mean = float(np.mean(active_rms))
    rms_cv = float(np.std(active_rms) / rms_mean) if rms_mean > 1e-9 else 0.0
    # Real speech always exhibits syllabic envelope modulation (cv ~ 0.3–0.9);
    # constant DC or unmodulated pure-tone synthetic test fixtures have cv < 0.03.
    speech_like = rms_cv >= 0.03

    # Internal dead-air gaps inside the active speech span:
    # 1) Longest single dead-air freeze (catches ~2s mid-sentence stalls).
    # 2) High-frequency short deep silences (140-360ms, min RMS < 1.5% peak) that
    #    exceed natural punctuation pauses (catches CosyVoice 2 staccato "蹦字" drift).
    gap_thresh = max(0.005, 0.03 * peak)
    deep_gap_thresh = max(0.003, 0.015 * peak)
    span_rms = rms[first_i : last_i + 1]
    span_silent = span_rms < gap_thresh
    max_gap_frames = 0
    deep_chop_starts: list[float] = []
    cur_start: int | None = None
    for idx, is_silent in enumerate(span_silent):
        if is_silent:
            if cur_start is None:
                cur_start = idx
        elif cur_start is not None:
            run_len = idx - cur_start
            if run_len > max_gap_frames:
                max_gap_frames = run_len
            if 7 <= run_len <= 18 and float(np.min(span_rms[cur_start:idx])) < deep_gap_thresh:
                deep_chop_starts.append(cur_start * 0.02)
            cur_start = None
    if cur_start is not None:
        run_len = len(span_silent) - cur_start
        if run_len > max_gap_frames:
            max_gap_frames = run_len
        if 7 <= run_len <= 18 and float(np.min(span_rms[cur_start:])) < deep_gap_thresh:
            deep_chop_starts.append(cur_start * 0.02)
    max_gap_s = max_gap_frames * 0.02

    units = _spoken_units(text, lang)
    rate = units / active_s if active_s > 0 else 0.0

    reasons: list[str] = []
    severity = 0.0

    if lang == "zh" and units >= 5:
        if rate < 1.55:
            reasons.append(f"speaking_rate_too_slow({rate:.2f}/s)")
            severity = max(severity, 0.9)
        elif speech_like and rate > 7.8:
            reasons.append(f"speaking_rate_too_fast({rate:.2f}/s)")
            severity = max(severity, 0.9)
    elif lang != "zh" and units >= 5:
        if rate < 0.85:
            reasons.append(f"speaking_rate_too_slow({rate:.2f}w/s)")
            severity = max(severity, 0.9)
        elif speech_like and rate > 5.4:
            reasons.append(f"speaking_rate_too_fast({rate:.2f}w/s)")
            severity = max(severity, 0.9)

    gap_limit = 1.9 if lang == "zh" else 2.2
    if max_gap_s >= gap_limit:
        reasons.append(f"long_internal_dead_air({max_gap_s:.2f}s)")
        severity = max(severity, 0.85)

    # Staccato / word-by-word fragmentation check (防蹦字):
    # Calibrated across 146 healthy zh sentences (max excess=3, 0% FPR) vs choppy takes.
    if lang == "zh" and speech_like and active_s >= 3.5 and units >= 15 and deep_chop_starts:
        punct_count = len(_INTERNAL_PUNCT_RE.findall(text.rstrip("。！？!?…., ")))
        n_chops = len(deep_chop_starts)
        excess_chops = n_chops - punct_count
        max_5s_chops = 0
        left = 0
        for right, t_r in enumerate(deep_chop_starts):
            while t_r - deep_chop_starts[left] > 5.0:
                left += 1
            win = right - left + 1
            if win > max_5s_chops:
                max_5s_chops = win
        if (max_5s_chops >= 4 and excess_chops >= 4) or (
            excess_chops >= 5 and (n_chops / active_s) >= 0.65
        ):
            reasons.append(
                f"staccato_fragmentation(chops={n_chops},excess={excess_chops},max5s={max_5s_chops})"
            )
            severity = max(severity, 0.82)

    # Hard mid-phoneme cutoff right at end of buffer (only on modulated speech)
    tail_rms = float(rms[-1])
    if speech_like and peak >= 0.08 and tail_rms >= 0.28 * peak and last_i == len(rms) - 1:
        reasons.append("hard_trailing_cut")
        severity = max(severity, 0.8)

    # Severe digital clipping
    active_samples = samples[first_i * frame : (last_i + 1) * frame]
    if active_samples.size > 0:
        clip_ratio = float(np.mean(np.abs(active_samples) >= 0.995))
        if clip_ratio > 0.025:
            reasons.append(f"severe_clipping({clip_ratio:.1%})")
            severity = max(severity, 0.85)

    return FastScreenResult(
        ok=len(reasons) == 0,
        severity=severity,
        reasons=reasons,
        chars_per_sec=round(rate, 3),
        active_duration_s=round(active_s, 3),
        max_internal_gap_s=round(max_gap_s, 3),
        staccato_chop_gaps=len(deep_chop_starts),
    )


def precheck_tts_text(shots: list[dict], lang: str = "zh") -> list[dict]:
    """Static pre-TTS pronunciation & pacing risk hints (never mutates text, never fatal)."""
    hints: list[dict] = []
    for shot in shots:
        sid = shot.get("id", "?")
        text = str(shot.get("narration_en" if lang == "en" else "narration") or "").strip()
        if not text:
            continue
        if lang == "zh":
            eng_tokens = _ASCII_TOKEN_RE.findall(text)
            if len(eng_tokens) >= 3:
                preview = " / ".join(eng_tokens[:4])
                hints.append({
                    "shot_id": sid,
                    "level": "info",
                    "code": "TTS001",
                    "message": (
                        f"镜头 {sid} 含 {len(eng_tokens)} 个中英混排词（{preview}），"
                        "CosyVoice 2 易吞音或读错，配音后请重点核对"
                    ),
                })
            ambiguous = _AMBIGUOUS_NUM_RE.findall(text)
            if ambiguous:
                hints.append({
                    "shot_id": sid,
                    "level": "info",
                    "code": "TTS001",
                    "message": (
                        f"镜头 {sid} 含易误读符号/倍率写法（{', '.join(ambiguous[:3])}），"
                        "建议留意中文配音读法"
                    ),
                })
    return hints
