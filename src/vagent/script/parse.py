"""Clean a raw script, split it into spoken sentences, and estimate duration."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import re

import yaml

from ..config import PROJECT

HAN = re.compile(r"[一-鿿]")
WORD = re.compile(r"[A-Za-z0-9][A-Za-z0-9'’\-.%$]*")
END = "。！？；!?;"
CONTINUES = ("，", "、", ",", "——", "—", "--")   # a line ending in one of these runs on into the next line
QUOTES = {"“": "", "”": "", "‘": "", "’": "", '"': "", "「": "", "」": "", "『": "", "』": ""}
ZH_SYMBOLS = re.compile(r"\s*([+＋=＝])\s*")   # Chinese voices skip or garble these, so they are read as words
ZH_SYMBOL_WORDS = {"+": "加", "＋": "加", "=": "等于", "＝": "等于"}
TERM_PATTERNS = {
    "/model": r"(?<![A-Za-z0-9_./-])/model(?![A-Za-z0-9_/-])",
    "Vagent": r"(?<![A-Za-z0-9_])Vagent(?![A-Za-z0-9_])",
}
ZH_ACRONYM = re.compile(r"(?<![A-Za-z])[A-Z]{2,5}(?![A-Za-z])")  # read as one word ("AI" -> "爱") unless spaced
ZH_YEAR = re.compile(r"(?<!\d)(\d{4})\s*年")  # a year is said digit by digit, not as a cardinal number
ZH_DIGITS = dict(zip("0123456789", "零一二三四五六七八九"))
# 3.2 is 三点二, not "三 二"; 1.2.3 is not a decimal.  Spaces between it and the Chinese around it are swallowed
# like around a whole number: "跌到 7.3 万" is read "跌到七点三万", with no pause.
ZH_DECIMAL = re.compile(r"(?:(?<=[\u4e00-\u9fff，、：；])\s+)?(?<![\d.])(?P<num>\d+\.\d+)(?![\d.])"
                        r"(?:\s*(?=[\u4e00-\u9fff]))?")
# A whole number (1,000 too), optionally a percentage.  Not when it belongs to a name, time or range: next to a
# Latin letter, a colon or a hyphen, or after an English word and a space (GPT-4, M1, iPhone 15, 9:30,
# 2020-2021).  Spaces between it and the Chinese around it are swallowed: "打卡 30 天" is read "打卡三十天".
ZH_INT = re.compile(r"(?:(?<=[\u4e00-\u9fff，、：；])\s+)?(?<![\dA-Za-z.:\-])(?<![A-Za-z]\s)"
                    r"(\d{1,3}(?:,\d{3})+|\d+)(?![\d,]*\d)(?![A-Za-z:\-])(?!\.\d)"
                    r"(\s*(?=[\u4e00-\u9fff]))?")
ZH_PERCENT = re.compile(r"(?:(?<=[\u4e00-\u9fff，、：；])\s+)?(?<![\dA-Za-z.:\-])(\d+(?:\.\d+)?)\s*[%％]")   # 12.05% is 百分之十二点零五
ZH_LIANG_BEFORE = set("个次天本件人只条张名位种遍周倍岁斤块元台家所颗份百千万亿")  # 2 + measure word or 百千万亿 is 两, not 二
THOUSANDS_COMMA = re.compile(r"(?<=\d),(?=\d{3}(?!\d))")   # the comma in 25,000 (not in "25, then")
ZH_DASH = re.compile(r"\s*(?:——|—|--)\s*")   # a dash is a pause, not a syllable (a hyphen as in 2020-2021 stays)
# Version-controlled polyphone pronunciation guards (shared across machines), overlaid by
# this machine's personal respellings in SPOKEN_FILE (git-ignored; personal rules win).
POLYPHONES_FILE = PROJECT / "config/zh_polyphones.yaml"
SPOKEN_FILE = PROJECT / "config/zh_spoken.yaml"
_spoken_cache: dict = {}


@dataclass
class Sentence:
    id: int
    text: str                 # display text (what subtitles show)
    paragraph: int            # 0-based paragraph index
    ends_paragraph: bool = False
    kind: str = "statement"   # statement | question | lead (ends with a colon)
    instruct: str = ""        # optional speech/emotion instruction (e.g. "用兴奋激动的语气说")

    @property
    def pause_kind(self) -> str:
        if self.ends_paragraph:
            return "paragraph"
        return {"question": "question", "lead": "colon"}.get(self.kind, "sentence")


@dataclass
class Script:
    raw: str
    sentences: list[Sentence] = field(default_factory=list)

    @property
    def text(self) -> str:
        return "".join(s.text for s in self.sentences)


def clean(raw: str) -> str:
    """Normalise whitespace and punctuation without changing wording."""
    text = raw.replace("\r\n", "\n").replace("　", " ")
    text = re.sub(r"^\s*#+\s*", "", text, flags=re.M)          # markdown headings
    text = re.sub(r"^\s*[-*>]\s+", "", text, flags=re.M)        # list / quote markers
    text = re.sub(r"[*_`]{1,3}", "", text)                      # emphasis markers
    text = text.replace("...", "…")
    if HAN.search(text):
        text = re.sub(r"(?<!\d),(?!\d)", "，", text)  # keep 1,000 intact
    text = re.sub(r"[ \t]+", " ", text)
    return text.strip()


def split_clauses(text: str, max_chars: int = 24, min_chars: int = 7) -> list[str]:
    """Split a long Chinese sentence into clause units at commas/semicolons/colons.

    In short-form video pacing, single shots/sentences exceeding 20-25 characters cause
    visual dragging (> 6-10s per shot) and cluttered subtitles. Splitting long sentences
    at natural punctuation marks creates punchy 2.5s-4s shots and clean 1-line subtitles.
    """
    if len(text) <= max_chars or not HAN.search(text):
        return [text]
    parts = re.split(r"([，,；;：:])", text)
    clauses = []
    for i in range(0, len(parts), 2):
        chunk = parts[i]
        punc = parts[i + 1] if i + 1 < len(parts) else ""
        if chunk + punc:
            clauses.append(chunk + punc)
    if len(clauses) <= 1:
        return [text]
    merged = []
    curr = ""
    for c in clauses:
        if not curr:
            curr = c
        elif len(curr) < min_chars or len(curr) + len(c) <= max_chars:
            curr += c
        else:
            merged.append(curr)
            curr = c
    if curr:
        if merged and len(curr) < min_chars:
            merged[-1] += curr
        else:
            merged.append(curr)
    return merged


def split(raw: str, split_long_clauses: bool = True, max_clause_chars: int = 24) -> Script:
    """One sentence per terminal punctuation mark; blank lines are paragraph breaks.

    A line break ends a sentence too, unless the line ends in a comma or a dash: then the sentence continues on the
    next line and is voiced in one take (voicing the clause alone gives it a final, cut-off cadence).
    Long Chinese sentences exceeding max_clause_chars are split at natural comma boundaries.
    """
    text = clean(raw)
    script = Script(raw=raw)
    paragraphs = [p for p in re.split(r"\n\s*\n", text) if p.strip()]
    single_lines = len(paragraphs) == 1
    if single_lines:
        # One sentence per line is common in scripts; treat each line as its own paragraph-less unit.
        paragraphs = [text]
    sid = 0
    p_instruct = ""
    for p_index, paragraph in enumerate(paragraphs):
        units: list[str] = []
        lines = [line.strip() for line in paragraph.split("\n") if line.strip()]
        joined: list[str] = []
        for line in lines:
            if joined and joined[-1].endswith(CONTINUES):
                joined[-1] += (" " if joined[-1].endswith(",") else "") + line
            else:
                joined.append(line)
        for line in joined:
            parts = re.findall(rf"[^{END}]+[{END}]+|[^{END}]+$", line)
            units.extend(part.strip() for part in parts if part.strip())

        # Extract instruct tags and split long clauses
        final_units: list[tuple[str, str]] = []
        current_inst = p_instruct
        for u in units:
            m = re.match(r"^\s*\[(?:instruct|emotion):\s*([^\]]+)\]\s*(.*)$", u, re.DOTALL)
            if m:
                inst = m.group(1).strip()
                rem = m.group(2).strip()
                if not rem:
                    current_inst = inst
                    continue
                text_to_process = rem
                clause_inst = inst
            else:
                text_to_process = u
                clause_inst = current_inst

            if split_long_clauses and len(text_to_process) > max_clause_chars and HAN.search(text_to_process):
                for piece in split_clauses(text_to_process, max_chars=max_clause_chars):
                    final_units.append((piece, clause_inst))
            else:
                final_units.append((text_to_process, clause_inst))

        for u_index, (unit, inst) in enumerate(final_units):
            sid += 1
            kind = "question" if unit.endswith(("？", "?")) else "lead" if unit.endswith(("：", ":")) else "statement"
            script.sentences.append(Sentence(sid, unit, p_index, kind=kind,
                                             ends_paragraph=(not single_lines and u_index == len(final_units) - 1),
                                             instruct=inst))
    return script


def _load_rule_yaml(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if not isinstance(data, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in data.items()):
        raise ValueError(f"{path.name}: every line must be `phrase: what to say` (both text)")
    return data


def _zh_rules() -> list[tuple[str, str]]:
    """Merged rules from POLYPHONES_FILE + SPOKEN_FILE (personal rules win), longest phrase first."""
    poly_path = Path(POLYPHONES_FILE)
    spoken_path = Path(SPOKEN_FILE)
    key = (
        poly_path,
        poly_path.stat().st_mtime_ns if poly_path.exists() else None,
        spoken_path,
        spoken_path.stat().st_mtime_ns if spoken_path.exists() else None,
    )
    if _spoken_cache.get("key") != key:
        merged = _load_rule_yaml(poly_path)
        merged.update(_load_rule_yaml(spoken_path))
        _spoken_cache.update(key=key, rules=sorted(merged.items(), key=lambda kv: -len(kv[0])))
    return _spoken_cache["rules"]


def _respell(text: str, rules: list[tuple[str, str]]) -> str:
    """Apply the rules in one left-to-right pass, longest match first, so a replacement is never rewritten."""
    if not rules:
        return text
    pattern = re.compile("|".join(TERM_PATTERNS.get(key, re.escape(key)) for key, _ in rules))
    lookup = dict(rules)

    def replace(match):
        value = lookup[match[0]]
        if match[0] == "Vagent" and value == "V agent，":
            following = text[match.end():].lstrip()
            if not following or following[0] in "，,。.!！?？:：;；、":
                return value[:-1]
        return value

    return pattern.sub(replace, text)


def _zh_cardinal(digits: str) -> str:
    """30 -> 三十, 20000 -> 两万, 007 -> 零零七 (a leading zero: said digit by digit)."""
    import cn2an

    if len(digits) > 1 and digits.startswith("0"):
        return "".join(ZH_DIGITS[d] for d in digits)
    words = cn2an.an2cn(digits)
    return "两" + words[1:] if len(words) > 1 and words[0] == "二" and words[1] in "千万亿" else words


def _zh_decimal(number: str) -> str:
    whole, _, frac = number.partition(".")
    return _zh_cardinal(whole) + ("点" + "".join(ZH_DIGITS[d] for d in frac) if frac else "")


def _zh_number(m: re.Match) -> str:
    """A whole number as Chinese numerals; 2 before a measure word is 两 (2个 -> 两个, but 第2次 -> 第二次)."""
    digits = m.group(1).replace(",", "")
    following = m.string[m.end():m.end() + 1]
    if digits == "2" and following in ZH_LIANG_BEFORE and m.string[max(0, m.start() - 1):m.start()] != "第":
        return "两"
    return _zh_cardinal(digits)


def spoken_text(text: str, lang: str) -> str:
    """Text handed to TTS: quotes removed (they are not pronounced); in Chinese, this machine's respellings
    (SPOKEN_FILE) applied, + and = spelled out, dashes read as a pause, capital-letter acronyms spelled letter
    by letter, years and the digits after a decimal point read one by one, other whole numbers and percentages
    as Chinese numerals (the voice misread digits on its own: "30 天" as "三xi天"). Numbers are read before the
    respellings, so a rule like "8年: 八年" cannot break "2018年". Subtitles keep the author's text."""
    text = re.sub(r"^\s*\[(?:instruct|emotion):\s*[^\]]+\]\s*", "", text).strip()
    if lang == "en":
        text = re.sub(TERM_PATTERNS["/model"], "slash model", text)
        text = re.sub(TERM_PATTERNS["Vagent"], "V agent", text)
    for mark, repl in QUOTES.items():
        text = text.replace(mark, repl)
    text = THOUSANDS_COMMA.sub("", text)   # "25,000" -> "25000": the English voice paused at the comma
    if lang == "zh":
        text = ZH_YEAR.sub(lambda m: "".join(ZH_DIGITS[d] for d in m.group(1)) + "年", text)
        text = ZH_PERCENT.sub(lambda m: "百分之" + _zh_decimal(m.group(1)), text)
        text = ZH_DECIMAL.sub(lambda m: _zh_decimal(m.group("num")), text)
        text = ZH_INT.sub(_zh_number, text)
        text = _respell(text, _zh_rules())
        text = ZH_SYMBOLS.sub(lambda m: ZH_SYMBOL_WORDS[m.group(1)], text)
        text = ZH_DASH.sub("，", text)
        text = ZH_ACRONYM.sub(lambda m: " ".join(m.group()), text)
    return text


def units(text: str) -> tuple[int, int]:
    """(Han characters, Latin/number words) — the two quantities speaking rate depends on."""
    return len(HAN.findall(text)), len(WORD.findall(text))


def estimate_seconds(script: Script, lang: str, config: dict) -> float:
    rate = config["tts"]["rate"]
    pauses = config["tts"]["pause_s"]
    total = 0.0
    for sentence in script.sentences:
        han, words = units(sentence.text)
        if lang == "zh":
            total += han / rate["zh_chars_per_s"] + words / rate["en_words_per_s"]
        else:
            total += (words or han) / rate["en_words_per_s"]
        total += pauses[sentence.pause_kind]
    return round(total, 1)
