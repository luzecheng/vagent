"""Whisper round trip: transcribe narration back to text and compare with the script.

This is the automatic "listening" check: it catches skipped, garbled, or
misread words. It cannot judge how natural a voice sounds.
"""
from __future__ import annotations

from difflib import SequenceMatcher
from functools import lru_cache
import re

import numpy as np
from scipy.signal import resample_poly

PUNCT = re.compile(r"[\s，。？！、；：,.?!;:\"'“”‘’…\-—()（）《》〈〉【】「」『』]")


@lru_cache(maxsize=2)
def _model(size: str = "small"):
    from faster_whisper import WhisperModel

    return WhisperModel(size, device="cpu", compute_type="int8")


ASR_MODEL = "large-v3-turbo"  # accurate enough on short Chinese clips; "small" misheard too often


def transcribe(audio: np.ndarray, sr: int, lang: str, size: str = ASR_MODEL) -> str:
    if sr != 16000:
        audio = resample_poly(audio, 16000, sr).astype(np.float32)
    # No initial prompt: a prompt sentence can leak into short transcripts (seen: "普通话" appearing).
    segments, _ = _model(size).transcribe(audio, language=lang, beam_size=5, vad_filter=False,
                                          condition_on_previous_text=False)
    return "".join(s.text for s in segments).strip()


COMPARE_REV = 7  # bump when normalise / error_rate / phonetic check change
ZH_DIGITS = str.maketrans("0123456789", "零一二三四五六七八九")
# characters that sound the same: Whisper picks one of them at random, so they compare equal
ZH_HOMOPHONES = str.maketrans("她它祂地得", "他他他的的")
ZH_PHONETIC_HOMOPHONES = str.maketrans("她它祂", "他他他")
ZH_PARTICLES = frozenset("的地得")
ZH_HAN_CHAR = re.compile(r"[\u4e00-\u9fff]")


def normalise(text: str, lang: str, *, fold_particles: bool = True) -> str:
    text = PUNCT.sub("", text)
    if lang == "zh":
        try:
            import zhconv  # optional: traditional -> simplified

            text = zhconv.convert(text, "zh-cn")
        except ImportError:
            pass
        # digits and Chinese numerals compare equal digit for digit (Whisper writes "一九八二年" as "1982年")
        table = ZH_HOMOPHONES if fold_particles else ZH_PHONETIC_HOMOPHONES
        text = text.translate(ZH_DIGITS).translate(table)
    return text.lower()


EN_NUMBERS = dict(enumerate("zero one two three four five six seven eight nine ten eleven twelve".split()))


def _tokens(text: str, lang: str) -> list[str]:
    if lang == "zh":
        return list(normalise(text, lang))
    words = re.sub(r"[-‐–—]", " ", text.lower()).split()      # "first-order" is said as two words
    words = [w for w in (PUNCT.sub("", word) for word in words) if w]
    return [EN_NUMBERS.get(int(w), w) if w.isdigit() and int(w) in EN_NUMBERS else w for w in words]


def error_rate(reference: str, hypothesis: str, lang: str) -> float:
    """Character error rate (zh) / word error rate (en) via edit distance."""
    ref, hyp = _tokens(reference, lang), _tokens(hypothesis, lang)
    if not ref:
        return 0.0
    d = list(range(len(hyp) + 1))
    for i, r in enumerate(ref, 1):
        prev, d[0] = d[0], i
        for j, h in enumerate(hyp, 1):
            prev, d[j] = d[j], min(d[j] + 1, d[j - 1] + 1, prev + (r != h))
    return d[len(hyp)] / len(ref)


def mismatches(reference: str, hypothesis: str, lang: str) -> list[str]:
    ref, hyp = normalise(reference, lang), normalise(hypothesis, lang)
    out = []
    for tag, a, b, c, d in SequenceMatcher(None, ref, hyp).get_opcodes():
        if tag != "equal":
            out.append(f"{tag}: “{ref[a:b]}” → “{hyp[c:d]}”")
    return out


def _zh_phonetic_units(text: str) -> list[tuple[str, str]]:
    """Expand numbers/percents consistently and return [(char, base_pinyin), ...] for Chinese."""
    from ..script.parse import spoken_text

    # Normalize digits/percents on BOTH reference and hypothesis so "10%" == "百分之十" and "30年" == "三十年".
    # Keep 地/得 intact so pypinyin resolves content-word readings (e.g. 地规 -> di gui, 地球 -> di qiu).
    expanded = normalise(spoken_text(text, "zh"), "zh", fold_particles=False)
    if not expanded:
        return []
    try:
        from pypinyin import Style, lazy_pinyin
    except ImportError:
        return [(ch, ch) for ch in expanded]
    # Run lazy_pinyin over contiguous Han spans so phrase-level polyphones (e.g. 银行 -> yin hang) resolve accurately.
    units: list[tuple[str, str]] = []
    for seg in re.findall(r"[\u4e00-\u9fff]+|[^\u4e00-\u9fff]+", expanded):
        if ZH_HAN_CHAR.match(seg[0]):
            pys = lazy_pinyin(seg, style=Style.NORMAL)
            if len(pys) == len(seg):
                units.extend(zip(seg, pys))
            else:
                for ch in seg:
                    units.append((ch, lazy_pinyin(ch, style=Style.NORMAL)[0]))
        else:
            for ch in seg:
                units.append((ch, ch))
    return units


def _zh_particle_equiv(ref_unit: tuple[str, str], hyp_unit: tuple[str, str]) -> bool:
    """Whisper freely swaps structural particles 的/地/得; allow de/di equivalence when both chars are particles."""
    rc, rp = ref_unit
    hc, hp = hyp_unit
    return rc in ZH_PARTICLES and hc in ZH_PARTICLES and rp in ("de", "di") and hp in ("de", "di")


def phonetic_mismatches(reference: str, hypothesis: str, lang: str) -> list[dict]:
    """Syllable-level phonetic mismatches for Chinese (catches polyphone errors like 单[dan] → 善[shan]
    while ignoring harmless homophones like 单利[dan li] vs 单例[dan li] or 递归[di gui] vs 地规[di gui])."""
    if lang != "zh":
        return []
    ref_u = _zh_phonetic_units(reference)
    hyp_u = _zh_phonetic_units(hypothesis)
    if not ref_u:
        return []
    ref_py = [py for _, py in ref_u]
    hyp_py = [py for _, py in hyp_u]
    diffs: list[dict] = []
    for tag, a, b, c, d in SequenceMatcher(None, ref_py, hyp_py).get_opcodes():
        if tag == "equal":
            continue
        if (tag == "replace" and (b - a) == (d - c)
                and all(ru[1] == hu[1] or _zh_particle_equiv(ru, hu)
                        for ru, hu in zip(ref_u[a:b], hyp_u[c:d]))):
            continue
        diffs.append({
            "op": tag,
            "ref": "".join(ch for ch, _ in ref_u[a:b]),
            "ref_py": " ".join(ref_py[a:b]),
            "ref_start": a,
            "ref_end": b,
            "hyp": "".join(ch for ch, _ in hyp_u[c:d]),
            "hyp_py": " ".join(hyp_py[c:d]),
        })
    return diffs


def phonetic_error_rate(reference: str, hypothesis: str, lang: str) -> float:
    """Syllable edit-distance error rate for Chinese; falls back to error_rate for other languages."""
    if lang != "zh":
        return error_rate(reference, hypothesis, lang)
    ref_u = _zh_phonetic_units(reference)
    hyp_u = _zh_phonetic_units(hypothesis)
    if not ref_u:
        return 0.0
    d = list(range(len(hyp_u) + 1))
    for i, r in enumerate(ref_u, 1):
        prev, d[0] = d[0], i
        for j, h in enumerate(hyp_u, 1):
            same = (r[1] == h[1]) or _zh_particle_equiv(r, h)
            prev, d[j] = d[j], min(d[j] + 1, d[j - 1] + 1, prev + (not same))
    return d[len(hyp_u)] / len(ref_u)
