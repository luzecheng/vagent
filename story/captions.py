"""Shared caption boundaries for timed text and on-screen line breaks."""

import re

_LINK = re.compile(
    r"\b(?:every|each|the|a|an|of|for|to|with|from|in|on|at|your|our|their|my|its|"
    r"these|this|that|and|but|or|not|can|could|will|would|should|is|are|was|were|"
    r"as well|rather than|instead of|such as|more than|a lot of|\d+)\s*$",
    re.I,
)
_PAIR = re.compile(
    r"\b(?:social capital|social comparison|artificial intelligence|positive feedback|"
    r"group norms|role model|each other|one another|find out|give up|take in|"
    r"high school|first time|five kilometers|as well as|rather than|instead of|"
    r"for example|such as|how to|a lot of|in fact|of course|at all)\b",
    re.I,
)


def split_cost(s, index):
    """Prefer a clause boundary. Keep common English chunks intact in either renderer."""
    if any(m.start() < index < m.end() for m in _PAIR.finditer(s)):
        return 12
    if _LINK.search(s[:index].rstrip()):
        return 8
    if s[:index].rstrip().endswith((",", ";", ":", ".", "!", "?")):
        return -1
    if re.match(r"(?:and|but|when|while|because|if|or|that|who|how|why)\b", s[index:].lstrip(), re.I):
        return -0.6
    return 0


def readable(subs, lang):
    """Merge a flash within its own shot, or borrow a few frames from a long adjacent caption."""
    limit = 21 if lang == "zh" else 46
    i = 0
    while i < len(subs):
        cur = subs[i]
        missing = round(1.01 - (cur["end"] - cur["start"]), 3)
        if missing <= 0:
            i += 1
            continue
        candidates = []
        for k in [i, i - 1]:
            if 0 <= k < len(subs) - 1:
                a, b = subs[k : k + 2]
                if b["start"] - a["end"] > 0.35 or a.get("speaker") != b.get("speaker"):
                    continue
                if lang == "en" and b["text"][:1].isupper() and not a["text"].endswith(("?", "!")):
                    continue
                line = a["text"] + " " + b["text"]
                if len(line) <= limit and b["end"] - a["start"] <= 5.6:
                    candidates.append((len(line), k, line))
        if candidates:
            _, k, line = min(candidates)
            subs[k : k + 2] = [dict(subs[k], text=line, end=subs[k + 1]["end"])]
            i = k
            continue
        if missing < 0.36:
            for j in [i + 1, i - 1]:
                if not 0 <= j < len(subs):
                    continue
                donor = subs[j]
                if donor["end"] - donor["start"] < 1.02 + missing:
                    continue
                a, b = (cur, donor) if j > i else (donor, cur)
                if b["start"] - a["end"] > 0.35 or a.get("speaker") != b.get("speaker"):
                    continue
                delta = missing if j > i else -missing
                a["end"] = round(a["end"] + delta, 3)
                b["start"] = round(b["start"] + delta, 3)
                break
        i += 1
    return subs


def cover_labels(timeline, lang):
    """Keep the subject and episode index visible below a concise concrete question."""
    cover = timeline.get("cover") or {}
    subject = cover.get("title", "")
    number = cover.get("episode")
    title = cover.get("question", "")
    if not title and number:
        first = (timeline.get("shots") or [{}])[0].get("narration", "")
        for line in (first, cover.get("subtitle", "")):
            match = re.match(r"^([^。！？.!?]+[?？])", line)
            if match and len(match[1]) <= (27 if lang == "zh" else 66):
                title = match[1]
                break
    if not number and not title:
        return cover
    prefix = (f"第 {number} 集" if lang == "zh" else f"EP {number}") if number else ""
    label = " · ".join(x for x in (prefix, subject) if x)
    if not title or title == subject:
        return {**cover, "kicker": cover.get("kicker") or prefix}
    return {**cover, "title": title, "subtitle": label, "question": title}


def write_srt(timeline, path):
    """Sidecar times must include the same lead-in trim as the finished movie."""

    def stamp(seconds):
        ms = max(0, round(seconds * 1000))
        return f"{ms//3600000:02d}:{ms//60000%60:02d}:{ms//1000%60:02d},{ms%1000:03d}"

    cues = [s for shot in timeline["shots"] for s in shot.get("subs", []) if s["end"] > s["start"]]
    if cues:
        path.write_text(
            "".join(
                f"{i}\n{stamp(s['start'])} --> {stamp(s['end'])}\n{s['text']}\n\n"
                for i, s in enumerate(cues, 1)
            ),
            encoding="utf-8",
        )
