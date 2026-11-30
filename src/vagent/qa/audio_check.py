"""Per-sentence Whisper round trip and acoustic F0 prosody check on a finished narration track."""
from __future__ import annotations

import numpy as np

from ..script.parse import spoken_text
from ..tts.base import SR
from .asr import error_rate, mismatches, phonetic_error_rate, phonetic_mismatches, transcribe

FLAG = {"zh": 0.15, "en": 0.2}
TAIL_LIFT_MAX = 1.24       # tail F0 / baseline F0 (~+3.7 semitones): catches upward "floating" endings
MEDIAN_SHIFT_MAX = 1.22    # whole-clip median F0 / speaker reference F0
MEDIAN_SHIFT_MIN = 0.78    # creaky / collapsed pitch below speaker reference F0


def measure_f0_stats(audio: np.ndarray, sr: int = SR, fmin: float = 70.0, fmax: float = 360.0) -> dict | None:
    """Fast pure-NumPy autocorrelation F0 tracker for voiced speech frames."""
    if audio is None or len(audio) < int(0.08 * sr):
        return None
    if audio.ndim > 1:
        audio = audio.mean(axis=1)
    win = int(0.04 * sr)
    hop = int(0.01 * sr)
    lo = max(1, int(sr / fmax))
    hi = int(sr / fmin)
    if hi >= win:
        return None
    f0s: list[float] = []
    for i in range(0, len(audio) - win + 1, hop):
        frame = audio[i:i + win].astype(np.float64, copy=False)
        rms = float(np.sqrt(np.mean(frame * frame)))
        if rms < 0.015:
            continue
        frame = frame - float(np.mean(frame))
        energy = float(np.dot(frame, frame))
        if energy <= 1e-10:
            continue
        ac = np.correlate(frame, frame, mode="full")[win - 1:]
        peak = lo + int(np.argmax(ac[lo:hi]))
        if ac[peak] / energy > 0.45:
            f0s.append(sr / peak)
    if len(f0s) < 6:
        return None
    arr = np.asarray(f0s, dtype=np.float64)
    tail_n = max(3, len(arr) // 4)
    return {
        "frames": int(len(arr)),
        "median_hz": round(float(np.median(arr)), 1),
        "p90_hz": round(float(np.percentile(arr, 90)), 1),
        "tail_median_hz": round(float(np.median(arr[-tail_n:])), 1),
    }


def pitch_drift_report(audio: np.ndarray, sr: int = SR, ref_f0_hz: float | None = None) -> dict:
    """Detect upward-floating tails or unnatural whole-sentence pitch shifts."""
    return pitch_drift_from_stats(measure_f0_stats(audio, sr=sr), ref_f0_hz)


def pitch_drift_from_stats(stats: dict | None, ref_f0_hz: float | None) -> dict:
    if stats is None:
        return {"drift_score": 0.0, "reason": "", "stats": None}
    med = stats["median_hz"]
    tail = stats["tail_median_hz"]
    baseline = float(ref_f0_hz) if ref_f0_hz and ref_f0_hz > 0 else med
    tail_lift = tail / max(1.0, min(med, baseline))
    med_shift = (med / baseline) if ref_f0_hz and ref_f0_hz > 0 else 1.0
    reasons: list[str] = []
    drift = 0.0
    if tail_lift > TAIL_LIFT_MAX:
        drift += tail_lift - TAIL_LIFT_MAX
        reasons.append(f"tail_lift={tail_lift:.2f}x ({tail:.0f}Hz vs {baseline:.0f}Hz)")
    if med_shift > MEDIAN_SHIFT_MAX:
        drift += med_shift - MEDIAN_SHIFT_MAX
        reasons.append(f"high_pitch={med_shift:.2f}x ({med:.0f}Hz vs {baseline:.0f}Hz)")
    elif med_shift < MEDIAN_SHIFT_MIN:
        drift += MEDIAN_SHIFT_MIN - med_shift
        reasons.append(f"low_pitch={med_shift:.2f}x ({med:.0f}Hz vs {baseline:.0f}Hz)")
    return {
        "drift_score": round(drift, 4),
        "tail_lift_ratio": round(tail_lift, 3),
        "median_shift_ratio": round(med_shift, 3),
        "reason": "; ".join(reasons),
        "stats": stats,
    }


def check(audio: np.ndarray, timeline: dict, lang: str, ref_f0_hz: float | None = None) -> dict:
    rows, flagged = [], []
    # Estimate track-wide speaker baseline F0 when no explicit reference F0 is provided.
    if ref_f0_hz is None and lang == "zh":
        whole = measure_f0_stats(audio, SR)
        if whole:
            ref_f0_hz = whole["median_hz"]
    for sentence in timeline["sentences"]:
        a, b = int(sentence["clip_start"] * SR), int(sentence["clip_end"] * SR)
        clip = audio[a:b]
        heard = transcribe(clip, SR, lang)
        meant = spoken_text(sentence["text"], lang)  # compare with what the voice was asked to say
        rate = phonetic_error_rate(meant, heard, lang) if lang == "zh" else error_rate(meant, heard, lang)
        p_diffs = phonetic_mismatches(meant, heard, lang) if lang == "zh" else []
        pitch = pitch_drift_report(clip, SR, ref_f0_hz=ref_f0_hz) if lang == "zh" else {"drift_score": 0.0, "reason": ""}
        row = {
            "id": sentence["id"],
            "text": sentence["text"],
            "heard": heard,
            "error_rate": round(rate, 3),
            "phonetic_diffs": p_diffs,
            "pitch_drift": pitch["drift_score"],
            "pitch_reason": pitch["reason"],
        }
        rows.append(row)
        if rate > FLAG[lang] or p_diffs or pitch["drift_score"] > 0.0:
            diff_summary = [f"{d['ref']}[{d['ref_py']}]→{d['hyp']}[{d['hyp_py']}]" for d in p_diffs[:4]]
            if not diff_summary:
                diff_summary = mismatches(meant, heard, lang)[:4]
            if pitch["reason"]:
                diff_summary.append(f"pitch: {pitch['reason']}")
            flagged.append({**row, "diff": diff_summary})
    total = sum(len(r["text"]) for r in rows) or 1
    weighted = sum(r["error_rate"] * len(r["text"]) for r in rows) / total
    return {"lang": lang, "overall_error_rate": round(weighted, 3), "flagged": flagged, "sentences": rows}


def markdown(result: dict) -> str:
    name = "音节错误率" if result["lang"] == "zh" else "word error rate"
    lines = [f"## {result['lang']} 回听检查", "", f"- 整体{name}：{result['overall_error_rate']:.1%}",
             f"- 需要试听确认的句子：{len(result['flagged'])} 句", ""]
    for row in result["flagged"]:
        detail = f"（{'; '.join(row.get('diff', []))}）" if row.get("diff") else ""
        lines.append(f"- 第 {row['id']} 句（{row['error_rate']:.0%}）：原文“{row['text']}” / 听到“{row['heard']}”{detail}")
    if result["flagged"]:
        lines += ["", "注意：Whisper 自己也会写错同音字或标点，被标出的句子不一定真的读错，请试听确认。"]
    return "\n".join(lines) + "\n"
