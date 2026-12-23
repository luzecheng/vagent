"""Bilingual speaking direction for the VAgent ceramic presenter. Local, deterministic."""

from __future__ import annotations

from pathlib import Path
import re

from .prosody import Speech, tokens

VERSION = 1
# Intent, linguistic evidence, base gesture, optional accent from the motion library.
# Order matters: "the first step" should not start a numbered list.
RULES = [
    (
        "caution",
        r"风险|危险|悲伤|去世|痛苦|担心|害怕|失败|代价|警惕|失去|\b(?:danger|risk[sy]?|death|grief|pain|afraid|failure|worried|loss)\b",
        "think_ponder",
        None,
    ),
    ("welcome", r"欢迎|很高兴见到|\bwelcome\b|\bglad to see you\b", "open_world_palms", "pulse_breeze"),
    (
        "perspective",
        r"换个角度|换.{0,4}(?:角度|视角)|另一个角度|反过来想|\b(?:different (?:angle|perspective)|another way|change your perspective|look at it differently)\b",
        "compare_left_right",
        "pulse_glide",
    ),
    (
        "step",
        r"迈出|第一步|向前[走迈]|踏出|走进|跨出|\b(?:first step|step forward|step into|take a step)\b",
        "step_forward",
        "pulse_shuffle",
    ),
    (
        "breakthrough",
        r"突破|飞跃|跃迁|跨越|做到了|成功了|\b(?:breakthroughs?|leap|succeeded|we did it)\b",
        "frame_emphasize",
        "pulse_spring",
    ),
    (
        "discovery",
        r"新(?:的)?(?:可能|发现|机会|世界|风景)|突然发现|意想不到|恍然大悟|\b(?:discover(?:y|ed|ies)?|new (?:opportunities|possibilit\w+|world)|realize[ds]?)\b",
        "open_world_palms",
        "pulse_breeze",
    ),
    (
        "cause",
        r"因为|因此|所以|这意味着|结果是|导致|\b(?:because|therefore|as a result|this means|which leads to)\b",
        "conversational_right",
        None,
    ),
    (
        "takeaway",
        r"重要的|最重要|关键|核心|真正|本质|记住|值得|意义|成长|价值|\b(?:matters? most|important|remember|real point|essential|key|value)\b",
        "heart_sincere",
        None,
    ),
    (
        "transition",
        r"接下来|让我们|开始行动|继续探索|\b(?:let['’]s|moving on|keep exploring|get started)\b",
        "conversational_left",
        "pulse_groove",
    ),
]
QUESTION = re.compile(
    r"有没有想过|为什么|怎么知道|难道|是否|[?？]|\b(?:have you ever|why|how do we|what if|how (?:can|do|does|could)|would you|do you)\b",
    re.I,
)
NEGATION = re.compile(
    r"并非|并不|不曾|不代表|未能|不是|没有|没能|不要|别急|不能|不必|无法|从未|尚未|不会|未曾|不敢|阻止|\b(?:no|not|never|cannot|without|failed to|isn['’]t|doesn['’]t|won['’]t|don['’]t|can['’]t|didn['’]t)\b",
    re.I,
)
LEFT = re.compile(
    r"过去|以前|曾经|一方面|一边|原来|不仅|不是|从前|一个(?:人|孩子)?喜欢|\b(?:used to|in the past|on the one hand|not (?:only|just)|before)\b",
    re.I,
)
RIGHT = re.compile(
    r"未来|现在|另一方面|另一边|另一个|如今|而是|却|但是|相反|也意味着|\b(?:now|in the future|on the other hand|but|instead|today|whereas)\b",
    re.I,
)
NUMBER = re.compile(
    r"第([一二三123])(?:个|条|点|种|项|步|，|、|$)|\b(first|second|third)(?:ly)?\b", re.I
)
MANUAL = {
    "think": "think_ponder",
    "shrug": "think_ponder",
    "point": "sky_point_right",
    "look_up": "sky_point_left",
    "explain": "conversational_right",
    "heart": "heart_sincere",
    "stand": "rest",
    "wave": "greet",
    "nod": "frame_emphasize",
    "reflect": "think_ponder",
    "reach": "open_world_palms",
}
GESTURES = {
    "rest",
    "think_ponder",
    "open_world_palms",
    "step_forward",
    "frame_emphasize",
    "heart_sincere",
    "sky_point_left",
    "sky_point_right",
    "sky_sweep_arc",
    "look_back_check",
    "push_physics",
    "count_sequence",
    "compare_left_right",
    "conversational_right",
    "conversational_left",
    "greet",
}


def _clauses(tl, beats, offset, hook, limit):
    rows = []
    for num, shot in enumerate(tl.get("shots") or [], 1):
        sid = shot.get("id", num)
        beat = beats.get(sid, beats.get(str(sid), {})) or {}
        if not isinstance(beat, dict):
            beat = {}
        narration = str(shot.get("narration") or shot.get("text") or shot.get("line") or "")
        diagram = shot.get("diagram_en" if tl.get("lang") == "en" else "diagram_zh") or {}
        # Generic flow diagrams often carry truncated subtitle fragments.
        labels = (
            (diagram.get("labels") or [])
            if isinstance(diagram, dict) and diagram.get("motif") != "generic"
            else []
        )
        cursor = 0
        for sub in shot.get("subs") or [shot]:
            text = str(sub.get("text") or narration).strip()
            # Subtitles normally omit punctuation. Restore the sentence ending
            # from the script so that questions still have an explicit cue.
            at = narration.find(text, cursor)
            if at >= 0:
                cursor = at + len(text)
                if narration[cursor : cursor + 1] in ("？", "?", "！", "!"):
                    text += narration[cursor]
            start = max(hook, float(sub.get("start", shot.get("start", 0))) - offset)
            end = min(limit, float(sub.get("end", shot.get("end", limit + offset))) - offset)
            if text and end - start >= 0.12:
                rows.append(
                    dict(
                        start=round(start, 3),
                        end=round(end, 3),
                        text=text,
                        shot=sid,
                        beat=beat,
                        mood=str(beat.get("mood") or shot.get("mood") or ""),
                        origin=float(shot.get("start", 0)) - offset,
                        labels=[
                            label
                            for label in labels
                            if isinstance(label, str) and len(label) > 1 and len(tokens(label)) <= 6
                        ],
                        scene=shot.get("scene", ""),
                    )
                )
    rows.sort(key=lambda r: r["start"])
    for row, nxt in zip(rows, rows[1:]):
        row["end"] = min(row["end"], nxt["start"])
    return [r for r in rows if r["end"] - r["start"] >= 0.12]


def _intent(row, previous, following, legacy):
    text = row["text"]
    if m := QUESTION.search(text):
        return "question", "think_ponder", m.group(), None
    if m := re.search(r"一个喜欢(.+?)另?一个喜欢(.+)", text):
        return "contrast", "compare_left_right", m.group(2), None
    if m := LEFT.search(text):
        if other := RIGHT.search(text, m.end()):
            return "contrast", "compare_left_right", other.group(), None
        if RIGHT.search(following):
            return "contrast_a", "compare_left_right", m.group(), None
    if (m := RIGHT.search(text)) and LEFT.search(previous):
        return "contrast_b", "compare_left_right", m.group(), None
    # Parallel clauses often span two separate subtitle cards.
    if text.startswith("一个喜欢") and following.startswith("一个喜欢"):
        return "contrast_a", "compare_left_right", text[4:], None
    if text.startswith("一个喜欢") and previous.startswith("一个喜欢"):
        return "contrast_b", "compare_left_right", text[4:], None
    for intent, pattern, gesture, accent in RULES:
        m = re.search(pattern, text, re.I)
        if not m:
            continue
        lead = text[: m.start()]
        if (
            not re.search(r"[。！？.!?]|但是|然而|后来|终于|\b(?:but|finally|eventually)\b", lead, re.I)
            and previous
            and re.search(
                r"(?:没有|无法|不能|并非|不会|没能|未能|未曾|\bnot|\bnever|\bwithout)\s*$",
                previous,
                re.I,
            )
        ):
            lead = previous
        if accent and NEGATION.search(lead):
            return "restraint", "think_ponder", m.group(), None
        return intent, gesture, m.group(), accent
    if m := NUMBER.search(text):
        return "enumerate", "count_sequence", m.group(), None
    for label in row["labels"]:
        if label.lower() in text.lower():
            return "illustrate", "sky_point_right", label, None
    if row["scene"] == "question" and not following:
        return "question", "think_ponder", "", None
    if legacy in (
        "sky_sweep_arc",
        "look_back_check",
        "push_physics",
        "open_world_palms",
        "sky_point_right",
        "count_sequence",
        "compare_left_right",
        "frame_emphasize",
    ):
        # Generic English infinitives and ordinal substrings are not meaningful gestures.
        if legacy == "compare_left_right" and not re.search(
            r"从|而是|相比|对比|\b(?:versus|from|compared)\b", text, re.I
        ):
            legacy = "conversational_right"
        if legacy == "count_sequence" and not re.search(
            r"生成|后来|\b(?:then|next|finally)\b", text, re.I
        ):
            legacy = "conversational_right"
        if legacy == "sky_point_right" and not re.search(
            r"城市|创造|想象|上空|看看|抬头|\b(?:sky|imagine|create|look up)\b", text, re.I
        ):
            legacy = "conversational_right"
        if not legacy.startswith("conversational"):
            return "illustrate", legacy, "", None
    return "explain", "conversational_right", "", None


def _accent(move, stats, start, end, weight):
    peak = stats["accent"]
    # The fragment reaches its meaningful pose at the selected syllable.
    lead, tail = (0.54, 0.55) if move == "pulse_spring" else (0.62, 0.69)
    a = max(start, peak - lead)
    b = min(end, peak + tail)
    for left, right in stats.get("pauses", ()):
        if peak <= left:
            b = min(b, left + 0.14)
        elif peak >= right:
            a = max(a, right - 0.14)
        else:
            return None
    if min(peak - a, b - peak) < 0.215 or b - a < 0.72:
        return None
    return dict(pose=move, start=round(a, 3), peak=peak, end=round(b, 3), weight=round(weight, 3))


def direct(tl, beats, voice: Path | None, legacy, *, clip_start, hook_duration, total_duration):
    """Decorate meaningful, time-bounded speaking gestures while protecting authored action slots."""
    rows = _clauses(tl, beats, clip_start, hook_duration, total_duration)
    if not rows:
        return legacy
    speech = Speech(tl, voice, clip_start, total_duration)
    cues = []
    last_motion = -100.0
    last_use = {}
    step = 0
    last_side = "left"
    for i, row in enumerate(rows):
        text = row["text"]
        start, end = row["start"], row["end"]
        beat = row["beat"]
        mood = row["mood"]
        before = rows[i - 1]["text"] if i and start - rows[i - 1]["end"] < 0.8 else ""
        after = rows[i + 1]["text"] if i + 1 < len(rows) and rows[i + 1]["start"] - end < 0.8 else ""
        base = next(
            (c["gesture"] for c in legacy if c["start"] <= start + 0.01 < c["end"]),
            "conversational_right",
        )
        intent, gesture, keyword, move = _intent(row, before, after, base)
        stats = speech.measure(start, end, text, keyword)
        peak = stats["accent"]
        duration = end - start
        # Distinguish actual pauses from a punctuation mark printed on screen.
        if stats["voiced"]:
            start = max(start, stats["speech_start"] - 0.16)
            end = min(end, stats["speech_end"] + 0.19)
            peak = stats["accent"] = round(min(end - 0.04, max(start + 0.04, peak)), 3)
        energy = stats["energy"] if stats["energy"] is not None else 0.65
        rising = stats["pitch_ratio"] > 1.14
        fast = stats["tempo"] > (6.1 if re.search(r"[\u4e00-\u9fff]", text) else 3.9)
        quiet = (
            intent in {"caution", "restraint"}
            or mood in {"tension", "somber", "serious", "sad"}
            or energy < 0.30
        )
        if stats["voiced"] == 0:
            tone = "silent"
        elif intent == "question":
            tone = "question"
        elif quiet:
            tone = "restrained"
        elif "!" in text or "！" in text or rising or energy > 0.91:
            tone = "animated"
        else:
            tone = "warm" if mood == "warm" else "steady"
        strength = min(1.0, 0.56 + 0.36 * energy + 0.07 * rising + 0.05 * (tone == "animated"))
        if quiet:
            strength *= 0.68
        if fast:
            strength *= 0.84
        if duration < 0.86:
            strength *= 0.68
        if intent == "explain" or gesture.startswith("conversational"):
            last_side = "left" if last_side == "right" else "right"
            gesture = "conversational_" + last_side
        if intent == "question" and cues and cues[-1]["gesture"] == "think_ponder":
            gesture = "open_world_palms"
            strength *= 0.75
        if (
            cues
            and gesture == cues[-1]["gesture"]
            and gesture not in {"count_sequence", "compare_left_right"}
        ):
            if intent == "illustrate" and gesture == "frame_emphasize":
                gesture = "conversational_right"
            elif gesture in ("heart_sincere", "frame_emphasize"):
                gesture = "frame_emphasize" if gesture == "heart_sincere" else "heart_sincere"
            elif gesture in ("sky_point_right", "open_world_palms"):
                gesture = "sky_point_left"
            # Quietly vary emphasis without changing the meaning of a repeated term.
            strength *= 0.88
        if stats["voiced"] == 0:
            gesture = "rest"
            move = None
        if gesture == "count_sequence":
            order = NUMBER.search(text)
            if order:
                digit = (order[1] or order[2]).lower()
                step = next(
                    j
                    for j, vals in enumerate(
                        (("一", "1", "first"), ("二", "2", "second"), ("三", "3", "third"))
                    )
                    if digit in vals
                )
            elif cues and cues[-1]["gesture"] == "count_sequence":
                step = (step + 1) % 3
            else:
                step = 0
        else:
            step = 0

        # Explicit acting takes priority. Plain scaffold poses are suggestions.
        forced = beat.get("gesture")
        if (
            not forced
            and isinstance(beat.get("pose"), str)
            and beat["pose"] not in ("stand", "explain", "wave", "heart", "shrug")
        ):
            forced = MANUAL.get(beat["pose"])
        if beat.get("actions"):
            cursor = row["origin"]
            for action in beat["actions"]:
                if not isinstance(action, dict):
                    continue
                stop = cursor + float(action.get("duration", 0))
                if cursor <= peak < stop and isinstance(action.get("pose"), str):
                    forced = MANUAL.get(action["pose"], forced)
                    break
                cursor = stop
        if forced is not None and (not isinstance(forced, str) or forced not in GESTURES):
            raise ValueError(f"Unknown presenter gesture {forced!r} in shot {row['shot']}")
        manual = bool(forced or beat.get("actions") or str(beat.get("pose", "")).startswith("pulse_"))
        if forced:
            gesture = forced
            intent = "manual"
        if not forced and beat.get("auto_motion") is False:
            manual = True
            gesture = MANUAL.get(beat.get("pose") if isinstance(beat.get("pose"), str) else "", base)
            intent = "manual"
        cue = dict(
            shot=row["shot"],
            text=text,
            start=round(start, 3),
            end=round(end, 3),
            gesture=gesture,
            step=step,
            intent=intent,
            keyword=keyword,
            tone=tone,
            strength=round(strength, 3),
            **stats,
        )
        if manual:
            cue["manual"] = True
        noisy = stats["voiced"] is not None and stats["voiced"] < 0.23
        if (
            move
            and not manual
            and not quiet
            and not fast
            and not noisy
            and duration >= 1.3
            and peak - last_motion >= 3.6
            and peak - last_use.get(move, -100.0) >= 9
            and (move != "pulse_spring" or (duration >= 1.65 and energy >= 0.47))
        ):
            weight = {
                "pulse_spring": 0.46,
                "pulse_glide": 0.41,
                "pulse_shuffle": 0.44,
                "pulse_breeze": 0.33,
                "pulse_groove": 0.22,
            }[move]
            motion = _accent(move, stats, start, end, weight * strength)
            if motion:
                cue["motion"] = motion
                last_motion = peak
                last_use[move] = peak
        # Preserve a continuous physical demonstration across adjacent subtitle cards.
        if (
            cues
            and gesture in {"sky_sweep_arc", "look_back_check", "push_physics"}
            and not manual
            and not cues[-1].get("manual")
            and cues[-1]["shot"] == row["shot"]
            and cues[-1]["gesture"] == gesture
            and start - cues[-1]["end"] <= 0.32
            and not quiet
            and stats["voiced"] != 0
        ):
            previous = cues.pop()
            line = previous["text"] + " " + text
            merged = speech.measure(previous["start"], end, line, "")
            cue.update(start=previous["start"], text=line, **merged)
        cues.append(cue)
    return cues
