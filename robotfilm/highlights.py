"""Choose complete spoken thoughts. All times returned here are on the exported movie clock."""

from __future__ import annotations

import re
import subprocess

import numpy as np

from vagent.tts.base import SR


def spoken_spans(timeline, voice=None):
    offset = float(timeline.get("voice_offset", 0))
    duration = float(timeline["duration"])
    parts = []
    for row in timeline.get("sentences", []):
        a, b = row["start_sample"], row["end_sample"]
        if voice is not None:
            active = np.flatnonzero(np.abs(voice[a:b]) > 0.008)
            if active.size:
                a, b = a + int(active[0]), a + int(active[-1]) + 1
        start, end = a / SR - offset, b / SR - offset
        if start < -0.005 or end > duration + 0.005:
            continue  # skip incomplete takes in partial exports
        line = row["text"].strip()
        if not line:
            continue
        if parts and not re.search(r'[。？！.!?…]["”」』]?$', parts[-1]["text"]):
            parts[-1]["text"] += (" " if timeline.get("lang") == "en" else "") + line
            parts[-1]["end"] = end
            parts[-1]["ids"].extend(row.get("shot_ids", []))
        else:
            parts.append(
                dict(
                    start=max(0, start), end=min(duration, end), text=line, ids=list(row.get("shot_ids", []))
                )
            )
    return parts


def _coherence(lines):
    first, last = lines[0], lines[-1]
    body = " ".join(lines)
    score = 0
    if re.search(
        r"^(另一个|第二个|但|而|这就|所以|它|既然他|当他们|The other|But |And |That |Those |It |If that person|Each has)",
        first,
        re.I,
    ):
        score -= 5
    if re.search(r"[?？]$", last):
        score -= 4
    if re.search(
        r"五年之|几年之|years later|frame of reference|psychologists call|变化的是|这就是|因此|所以|就更容易|as a result|that.s (why|the)|more likely",
        last,
        re.I,
    ):
        score += 3
    if re.search(r"一个人|第一个|第一场|一方面|\bone (person|hears|friend)|the first", body, re.I):
        paired = re.search(r"另一个|第二个|第二场|另一方面|the (other|second)", body, re.I)
        if paired:
            score += 4 if paired.start() < len(body) - len(last) else 1
        elif re.search(r"第一场|第一个|^一个人身边|\bone hears", body, re.I):
            score -= 5
    if re.search(r"如果|if |when ", first, re.I) and re.search(
        r"但如果|but if|among |如果|but when", " ".join(lines[1:]), re.I
    ):
        score += 4
    if re.match(r"^(当你|因为|一方面|第一场|在第一场|Start )", last, re.I):
        score -= 3
    return score


def select(timeline, min_s, max_s, score_text, voice=None):
    spans = spoken_spans(timeline, voice)
    duration = timeline["duration"]
    options = []
    for i, first in enumerate(spans):
        prev = spans[i - 1]["end"] if i else 0
        start = first["start"] - min(0.16, max(0, (first["start"] - prev) * 0.45))
        for j in range(i, len(spans)):
            nxt = spans[j + 1]["start"] if j + 1 < len(spans) else duration
            tail = spans[j]["end"]
            end = tail + min(0.26, max(0, (nxt - tail) * 0.48))
            length = end - start
            if length > max_s:
                break
            if (i and first["start"] - prev < 0.10) or (j + 1 < len(spans) and nxt - tail < 0.15):
                continue
            group = spans[i : j + 1]
            lines = [s["text"] for s in group]
            score = (
                _coherence(lines)
                + score_text(lines[0])
                + 0.55 * score_text(lines[-1])
                + (1 if j == len(spans) - 1 else 0)
                - abs(length - (min_s + max_s) / 2) * 0.16
            )
            options.append(
                (
                    length >= min_s,
                    score,
                    dict(
                        start=round(start, 3),
                        end=round(end, 3),
                        duration=round(length, 3),
                        score=round(score, 2),
                        hook_line=max(lines, key=score_text),
                        full_text=(" " if timeline.get("lang") == "en" else "").join(lines),
                        shot_ids=list(dict.fromkeys(k for s in group for k in s["ids"])),
                        speech_end=round(tail, 3),
                        next_speech=round(nxt, 3) if j + 1 < len(spans) else None,
                        boundary="waveform" if voice is not None else "take",
                    ),
                )
            )
    if not options:
        raise ValueError(
            "No complete spoken passage fits the highlight limit. Increase max_s or check alignment."
        )
    return max(options, key=lambda item: item[:2])[2]


def verify_tail(path, meta, voice=None, offset=0.0):
    """Decode the actual output, including AAC padding, and check it against the measured guard interval."""
    pcm = subprocess.check_output(
        ["ffmpeg", "-v", "error", "-i", str(path), "-vn", "-ar", "8000", "-ac", "1", "-f", "f32le", "-"]
    )
    audio = np.frombuffer(pcm, dtype="<f4")
    end = meta["start"] + len(audio) / 8000
    if not len(audio) or abs(end - meta["end"]) > 0.06:
        raise ValueError(f"Highlight audio duration mismatch in {path}")
    if end < meta.get("speech_end", 0) - 0.01 or (meta.get("next_speech") and end >= meta["next_speech"]):
        raise ValueError(f"Unsafe highlight audio boundary in {path}")
    matched = {}
    if voice is not None and meta.get("boundary") == "waveform":
        # Re-locate the AAC mix on the original narration, independent of the requested edit times.
        from scipy.signal import correlate, resample_poly

        ref = resample_poly(voice, 8000, SR)
        if len(ref) < len(audio):
            raise ValueError("Reference too short for highlight")
        position = int(np.argmax(correlate(ref, audio, mode="valid")))
        similarity = float(np.corrcoef(ref[position : position + len(audio)], audio)[0, 1])
        actual = position / 8000 - offset
        actual_end = actual + len(audio) / 8000
        if (
            not np.isfinite(similarity)
            or similarity < 0.4
            or abs(actual - meta["start"]) > 0.05
            or actual_end < meta["speech_end"] - 0.01
            or (meta.get("next_speech") and actual_end >= meta["next_speech"])
        ):
            raise ValueError(f"Highlight does not match the approved narration at {meta['start']}s")
        matched = dict(
            matched_start=round(actual, 3), matched_end=round(actual_end, 3), correlation=round(similarity, 4)
        )
    tail = audio[-8000:]
    return dict(
        **matched,
        decoded_end=round(end, 3),
        tail_dbfs=round(float(10 * np.log10(1e-12 + np.mean(tail[-400:] ** 2))), 1),
        last_second_dbfs=round(float(10 * np.log10(1e-12 + np.mean(tail**2))), 1),
    )
