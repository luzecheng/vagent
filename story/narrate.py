"""Narration for a storyboard: synthesize sentence by sentence (vagent's TTS cache and voice settings), then
time every shot, subtitle and quote from the real audio.

A sentence may run across two shots (e.g. "...会崩溃，" / "结果判断错了。"): it is spoken as one sentence, and the
shot boundary inside it is placed at the time the voice reaches that character (from the per-character
timings Whisper alignment gives each cached sentence).

lang "zh" reads each shot's `narration` / `quote`; lang "en" reads `narration_en` / `quote_en` (the English
version: same shots and scenes, its own voice and timing).  Timing units are Han characters (zh) or words (en).
"""
from __future__ import annotations

import hashlib
import re
from time import perf_counter

import numpy as np
import soundfile as sf

from vagent import cache as cachemod
from vagent.audio.narration import _synth_cached
from vagent.script.parse import spoken_text
from vagent.tts import get_provider
from vagent.tts.base import EN_WORD, HAN, SR, Speech, proportional_timings, text_units

from . import scenes

LEAD_IN = 1.6      # seconds of walking before the first word
TAIL = 1.8         # after the last word (plus the last shot's `hold`), before the end
VISUAL_LEAD = 0.25 # a shot starts this long before its first word, so the picture leads the voice
SENTENCE_END = {"zh": re.compile(r"[。！？!?；;：:…]+[”’」』）)]*\n?|\n"),
                "en": re.compile(r"[.!?…]+[\"'”’)]*(?=\s|$)")}   # an English colon or semicolon is a pause
CLAUSE = {"zh": re.compile(r"[，、,；;：:。！？!?…]+[”’」』）)]*"),
          "en": re.compile(r"[,;:.!?…—]+[\"'”’)]*(?=\s|$)")}
STRIP = "，、,；;：:。…"
DRAFT_RATE = {"zh": 4.3, "en": 2.6}   # Han characters / words per second, for draft timing
FIELDS = {"zh": ("narration", "quote"), "en": ("narration_en", "quote_en")}


def _units_in(text: str, lang: str) -> int:
    """How many timing units the voice says for this text.

    Chinese narration may contain Latin words and acronyms.  ``spoken_text``
    expands acronyms such as ``CLI`` to ``C L I`` before TTS, so counting only
    Han characters shifts every later subtitle boundary to the left.
    """
    return len(text_units(spoken_text(text, lang), lang))


def sentence_spans(text: str, lang: str = "zh") -> list[tuple[int, int]]:
    spans, start = [], 0
    for m in SENTENCE_END[lang].finditer(text):
        spans.append((start, m.end()))
        start = m.end()
    if text[start:].strip():
        spans.append((start, len(text)))
    return spans


def _pause(sentence: str, pauses: dict, paragraph: bool) -> float:
    if paragraph:
        return pauses["paragraph"]
    end = sentence.rstrip("”’」』）) ")[-1:]
    if end in "？?！!":
        return pauses["question"]
    if end in "：:":
        return pauses["colon"]
    return pauses["sentence"]


def check_script(storyboard: dict, script_text: str) -> None:
    """The narration must be the script, word for word and in order: shots only split it, never edit it.
    Lines that are only a 【heading】 or a Markdown `# heading` are for the reader and are not spoken, and
    Markdown **bold** marks are formatting."""
    flat = lambda s: re.sub(r"\s+", "", s)
    script_text = re.sub(r"^[ \t]*(【[^】\n]*】|#+[ \t].*)[ \t]*$", "", script_text, flags=re.M)
    script_text = script_text.replace("**", "").replace("`", "")
    said, wrote = flat("".join(s["narration"] for s in storyboard["shots"])), flat(script_text)
    if said == wrote:
        return
    at = next((i for i, (x, y) in enumerate(zip(said, wrote)) if x != y), min(len(said), len(wrote)))
    raise ValueError(f"storyboard narration differs from the script at character {at}: "
                     f"storyboard '…{said[max(0, at - 8):at + 12]}…' vs script '…{wrote[max(0, at - 8):at + 12]}…'")


def _draft_speech(text: str, lang: str) -> Speech:
    """Silent stand-in for a sentence, timed by its length: lets the storyboard be previewed before TTS."""
    n = max(1, _units_in(text, lang))
    duration = n / DRAFT_RATE[lang] + 0.1
    return Speech(np.zeros(int(duration * SR), np.float32), proportional_timings(text, lang, 0.05, duration - 0.05),
                  False, engine="draft")


def shot_texts(shots: list[dict], lang: str = "zh") -> list[str]:
    """Each shot's narration as it is joined into the full text.  A narration that ends with a line break (a title
    line with no full stop) keeps it, and the line break ends the sentence there."""
    joiner = "" if lang == "zh" else " "
    field = FIELDS[lang][0]
    out = []
    for i, s in enumerate(shots):
        t = s[field].strip()
        if s[field].rstrip(" \t").endswith("\n"):
            t += "\n"
        out.append(t + (joiner if i + 1 < len(shots) else ""))
    return out


LISTEN_MEASUREMENTS_REV = 1  # bump when the ASR inference or F0 measurement changes
WAIT_LIMIT = 0.6   # seconds of extra silence after a shot that start to sound like the voice stalled


def waits(timeline: dict, limit: float = WAIT_LIMIT) -> list[dict]:
    """Shots after which the voice falls silent, beyond the normal pause, while their picture finishes (the line is
    shorter than the scene's action).  A shot held on purpose (`hold`) is not counted."""
    return [{"id": t["id"], "narration": t["narration"], "scene": t["scene"], "wait_s": t["wait_s"]}
            for t in timeline["shots"][:-1] if t.get("wait_s", 0) > limit + float(t.get("hold", 0))]


def has_lang(storyboard: dict, lang: str) -> bool:
    return all(s.get(FIELDS[lang][0], "").strip() for s in storyboard["shots"])


def narration_layout(shots: list[dict], lang: str) -> tuple[str, list[tuple[int, int]]]:
    texts = shot_texts(shots, lang)
    bounds, pos = [], 0
    for text in texts:
        bounds.append((pos, pos + len(text)))
        pos += len(text)
    return "".join(texts), bounds


def sentence_shots(full: str, bounds: list[tuple[int, int]], shots: list[dict], a: int, b: int) -> list[int]:
    return [
        shot["id"]
        for shot, (start, end) in zip(shots, bounds)
        if max(a, start) < min(b, end) and full[max(a, start):min(b, end)].strip()
    ]


def narrate(storyboard: dict, config: dict, log=print, draft: bool = False,
            lang: str = "zh", alignment_out: list | None = None, *,
            reuse: dict[int, Speech] | None = None) -> tuple[np.ndarray, dict]:
    """Assemble narration and timing from synthesized or previously approved sentence takes."""
    shots = storyboard["shots"]
    field, quote_field = FIELDS[lang]
    full, bounds = narration_layout(shots, lang)
    shot_of = lambda c: next(i for i, (a, b) in enumerate(bounds) if a <= c < b)

    spec = config["tts"][lang]
    speed = float(spec.get("speed", 1.0))
    instruct = str(spec.get("instruct", "") or "")
    provider = None if draft else get_provider(spec, config["paths"]["models"])
    cache = cachemod.Cache(config["paths"]["cache"], f"tts/{lang}")
    spoken_sentences = []                   # (script text, audio) per sentence, for the listening check
    alignment = []                          # auditable timing quality for CosyVoice/other inexact engines
    pauses = config["tts"]["pause_s"]
    waited = {}                             # shot index -> silence added after it for its picture to finish

    pieces = [np.zeros(int(LEAD_IN * SR), np.float32)]
    cursor = LEAD_IN
    sample_cursor = len(pieces[0])
    sentence_takes = []
    char_time = {}                          # character index in `full` -> time its sound starts
    spans = sentence_spans(full, lang)
    cache_hits = 0
    reused_takes = 0
    tts_started = perf_counter()
    for n, (a, b) in enumerate(spans):
        text = full[a:b].strip()
        speech = None if reuse is None else reuse.get(n + 1)
        source_tag = "reuse"
        if draft:
            speech = _draft_speech(text, lang)
            source_tag = "draft"
        elif speech is None:
            t_sent = perf_counter()
            speech = _synth_cached(provider, spoken_text(text, lang), lang, spec["voice"], speed, cache,
                                   instruct=instruct, refresh=reuse is not None)
            if speech.from_cache:
                cache_hits += 1
                source_tag = "cache"
            else:
                source_tag = f"synth {perf_counter() - t_sent:.1f}s"
        else:
            reused_takes += 1
        if not draft:
            spoken_sentences.append((text, speech.audio))
            sentence_takes.append({
                "id": n + 1,
                "text": text,
                "shot_ids": sentence_shots(full, bounds, shots, a, b),
                "start_sample": sample_cursor,
                "end_sample": sample_cursor + len(speech.audio),
                "units": [u.__dict__ for u in speech.units],
                "exact": speech.exact,
                "engine": speech.engine,
                "notes": list(speech.notes),
            })
        rhythm = []
        if lang == "zh" and not draft:
            from vagent.subtitles.align import initialism_timing_issues

            rhythm = initialism_timing_issues(speech.audio, speech.units)
        alignment.append({"sentence": n + 1, "exact": speech.exact, "engine": speech.engine,
                          "notes": list(speech.notes), "heard": speech.heard, "rhythm": rhythm})
        units = speech.units
        for c in range(a, b):
            k = _units_in(full[a:c], lang) if c > a else 0
            u = units[min(k, len(units) - 1)]
            char_time[c] = cursor + (u.start if k < len(units) else u.end)
        char_time[b] = cursor + (units[-1].end if units else speech.duration)
        pieces.append(speech.audio)
        sample_cursor += len(speech.audio)
        cursor += speech.duration
        if not draft:
            log(f"tts  {n + 1}/{len(spans)}  {speech.duration:4.1f}s  [{source_tag}]  {text}")
        if n + 1 < len(spans):
            i_now, i_next = shot_of(b - 1), shot_of(b)
            new_act = i_next != i_now and shots[i_next].get("act") != shots[i_now].get("act")
            gap = _pause(text, pauses, new_act)
            if i_next != i_now:             # a shot ends here: give its action the time it needs
                begun = LEAD_IN if i_now == 0 else char_time[bounds[i_now][0]] - VISUAL_LEAD
                need = scenes.get(shots[i_now]["scene"]).MIN_S + float(shots[i_now].get("hold", 0))
                natural = gap
                gap = max(gap, begun + need + VISUAL_LEAD - cursor)
                waited[i_now] = gap - natural
            pieces.append(np.zeros(int(gap * SR), np.float32))
            sample_cursor += len(pieces[-1])
            cursor += gap
    last = shots[-1]
    end_pad = float(last.get("hold", 0)) + TAIL
    pieces.append(np.zeros(int(end_pad * SR), np.float32))
    audio = np.concatenate(pieces)
    duration = len(audio) / SR

    timeline = []
    for i, s in enumerate(shots):
        a, b = bounds[i]
        start = 0.0 if i == 0 else char_time[a] - VISUAL_LEAD
        timeline.append({**s, "start": round(start, 3), "voice_end": round(char_time[b], 3),
                         "wait_s": round(waited.get(i, 0.0), 2)})
    for i, t in enumerate(timeline):
        t["end"] = timeline[i + 1]["start"] if i + 1 < len(timeline) else round(duration, 3)
        a, b = bounds[i]
        t["narration"], t["quote"] = shots[i][field], shots[i].get(quote_field)   # this language's words
        t["highlight"] = list(shots[i].get("highlight" + ("_en" if lang == "en" else ""), []))
        t["subs"] = _subtitles(full, a, b, char_time, t["end"] if i + 1 == len(timeline) else None, lang)
        if t["quote"]:
            t["quote_at"] = _quote_time(full, a, b, t["quote"], char_time, t)
    subs = [sub for t in timeline for sub in t["subs"]]
    for this, after in zip(subs, subs[1:]):   # one line on screen at a time, also across shots
        this["end"] = round(min(this["end"], after["start"] - 0.05), 3)
    tts_elapsed = perf_counter() - tts_started
    if not draft:
        misses = len(spans) - cache_hits - reused_takes
        log(
            f"tts cache {lang}: {cache_hits}/{len(spans)} hit, {misses} synth"
            + (f", {reused_takes} reused" if reused_takes else "")
            + f" ({tts_elapsed:.2f}s)  [{spec.get('provider', 'unknown')}:{spec.get('voice', '')}]"
        )
    if alignment_out is not None:
        alignment_out.extend(alignment)
    tts_meta = {
        "provider": spec.get("provider") or ("draft" if draft else ""),
        "model": spec.get("model"),
        "voice": spec.get("voice"),
        "speed": speed,
        "mode": "draft" if draft else (config["tts"].get("zh_mode", "config") if lang == "zh" else "config"),
    }
    tts_cache_meta = {
        "hits": cache_hits,
        "reused": reused_takes,
        "misses": max(0, len(spans) - cache_hits - reused_takes),
        "total": len(spans),
        "elapsed_s": round(tts_elapsed, 2),
    }
    return audio, {"duration": round(duration, 3), "shots": timeline, "draft": draft, "lang": lang,
                   "scenery": bool(storyboard.get("scenery")), "sentences": sentence_takes,
                   "tts_engine": tts_meta, "tts_cache": tts_cache_meta, "_spoken": spoken_sentences}


def listen(spoken: list, lang: str = "zh", threshold: float = 0.12, *, alignment: list | None = None, cache=None) -> list[dict]:
    """Whisper + acoustic F0 round trip per sentence: catches misread polyphones, skipped words, and pitch float."""
    from vagent.qa.asr import ASR_MODEL, COMPARE_REV, error_rate, phonetic_error_rate, phonetic_mismatches, transcribe
    from vagent.qa.audio_check import measure_f0_stats, pitch_drift_from_stats

    measurements = []
    reused = 0
    for i, (text, audio) in enumerate(spoken):
        review = alignment[i] if alignment and i < len(alignment) else {}
        # Version the measurements together with our ASR and F0 analysis.
        # Text comparisons, rhythm and the episode-wide pitch baseline are always re-evaluated.
        digest = cachemod.key(LISTEN_MEASUREMENTS_REV, ASR_MODEL, COMPARE_REV, SR, lang,
                              hashlib.sha256(np.asarray(audio, dtype="<f4").tobytes()).hexdigest())
        entry = cache.get_json(digest) if cache is not None else None
        if entry is None:
            heard = review.get("heard")
            if heard is None:
                heard = transcribe(audio, SR, lang)
            stats = measure_f0_stats(audio, SR) if lang == "zh" else None
            entry = {"heard": heard, "f0": stats}
        else:
            reused += 1
        measurements.append((digest, entry, review.get("rhythm", [])))
    if cache is not None:
        print(f"listening measurements reused {lang}: {reused}/{len(spoken)}", flush=True)
    meds = [entry["f0"]["median_hz"] for _, entry, _ in measurements if entry["f0"]]
    ref_f0 = float(np.median(meds)) if meds else None

    flagged = []
    for (text, _), (digest, entry, rhythm) in zip(spoken, measurements):
        heard = entry["heard"]
        meant = spoken_text(text, lang)
        rate = phonetic_error_rate(meant, heard, lang) if lang == "zh" else error_rate(meant, heard, lang)
        p_diffs = phonetic_mismatches(meant, heard, lang) if lang == "zh" else []
        pitch = pitch_drift_from_stats(entry["f0"], ref_f0) if lang == "zh" else {"drift_score": 0.0, "reason": ""}
        if rate > threshold or p_diffs or pitch["drift_score"] > 0.0 or rhythm:
            item = {"text": text, "heard": heard, "error": round(rate, 2)}
            if p_diffs:
                item["phonetic"] = [f"{d['ref']}[{d['ref_py']}]→{d['hyp']}[{d['hyp_py']}]" for d in p_diffs[:4]]
            if pitch["reason"]:
                item["pitch"] = pitch["reason"]
            if rhythm:
                item["rhythm"] = rhythm
            flagged.append(item)
        elif cache is not None and not cache.path(digest, ".json").exists():
            cache.put_json(digest, entry)
    return flagged


def _subtitles(full, a, b, char_time, last_end, lang="zh"):
    """Clause-sized subtitles for one shot's narration, each shown until the next begins."""
    chunks, start = [], a
    shortest = 5 if lang == "zh" else 14       # shorter clauses ride along with the next one
    for m in CLAUSE[lang].finditer(full, a, b):
        if m.end() > start:
            chunks.append((start, m.end()))
            start = m.end()
    if full[start:b].strip():                  # not just the space that joins English shots
        chunks.append((start, b))
    merged = []
    for c in chunks:
        if merged and len(full[merged[-1][0]:merged[-1][1]].strip(STRIP + " ")) < shortest:
            merged[-1] = (merged[-1][0], c[1])
        else:
            merged.append(c)
    if lang == "en":                        # long English clauses are shown in parts, split between words
        merged = [piece for c in merged for piece in _split_long(full, *c)]
    elif lang == "zh":
        merged = [piece for c in merged for piece in _split_long_zh(full, *c)]
    subs = []
    for j, (c0, c1) in enumerate(merged):
        text = full[c0:c1].strip().rstrip(STRIP)
        if lang == "zh":
            text = re.sub(r"[，、,；;]", " ", text)
        else:
            text = text.rstrip(".,;:")          # keep ? and ! at the end, drop the quiet marks
        end = char_time[c1] + 0.25
        if j + 1 < len(merged):                # ends just before the next one appears (0.1 s ahead of its words)
            end = char_time[merged[j + 1][0]] - 0.15
        elif last_end is not None:
            end = last_end              # the last line stays on screen to the final frame
        subs.append({"text": text, "start": round(char_time[c0] - 0.1, 3), "end": round(end, 3)})
    return subs


MAX_EN = 44   # characters per English subtitle before it is split (two short rows on the portrait frame)
MAX_ZH = 18   # characters per Chinese subtitle before splitting at natural pauses


def _split_long_zh(full: str, c0: int, c1: int) -> list[tuple[int, int]]:
    """Split [c0, c1) at comma, pause or mid-point if longer than MAX_ZH characters."""
    chunk = full[c0:c1].strip(STRIP + " ")
    if len(chunk) <= MAX_ZH:
        return [(c0, c1)]
    mid = (c0 + c1) // 2
    puncs = [k for k in range(c0 + 4, c1 - 4) if full[k] in "，,；;、 "]
    if puncs:
        k = min(puncs, key=lambda k: abs(k - mid))
        return _split_long_zh(full, c0, k + 1) + _split_long_zh(full, k + 1, c1)
    return [(c0, c1)]


def _split_long(full: str, c0: int, c1: int) -> list[tuple[int, int]]:
    """Split [c0, c1) at the space nearest its middle until every piece is at most MAX_EN characters."""
    if c1 - c0 <= MAX_EN or " " not in full[c0:c1].strip():
        return [(c0, c1)]
    mid = (c0 + c1) // 2
    spaces = [k for k in range(c0 + 1, c1 - 1) if full[k] == " "]
    k = min(spaces, key=lambda k: abs(k - mid))
    return _split_long(full, c0, k + 1) + _split_long(full, k + 1, c1)


def _quote_time(full, a, b, quote, char_time, shot):
    """When the gold quote appears: as the voice starts saying it, else in the shot's second half."""
    norm = lambda s: re.sub(r"[\s，、,。．.！!？?：:；;“”\"'’]", "", s).lower()
    target, flat, index = norm(quote), [], []
    for c in range(a, b):
        if norm(full[c]):
            flat.append(full[c])
            index.append(c)
    found = "".join(flat).find(target)
    if found >= 0:
        return round(char_time[index[found]] - 0.1, 3)
    return round((shot["start"] + shot["voice_end"]) / 2, 3)


def save(audio: np.ndarray, path) -> None:
    sf.write(path, audio, SR)
