"""Shared narration cues for the sky scene and the 3D host."""

from __future__ import annotations

import re


def shot_text(shot):
    return shot.get("narration") or " ".join(s["text"] for s in shot.get("subs", ())) or shot.get("text", "")


def scene_cues(shots):
    """Identify demonstrations by their setup and payoff, anchored to actual shot boundaries."""
    texts = [shot_text(shot).lower() for shot in shots]
    cues = [None] * len(shots)

    def span(start, turn, kind, *, lookahead=4):
        for i, text in enumerate(texts):
            if not re.search(start, text):
                continue
            for j in range(i, min(len(shots), i + lookahead)):
                if not re.search(turn, texts[j]):
                    continue
                if not any(cues[i : j + 1]):
                    for k in range(i, j + 1):
                        cues[k] = kind
                break

    span(r"五公里|5\s*(?:公里|km)|five[- ]kilomet", r"马拉松|marathon", "pace")
    span(r"第一场聚会|at one table", r"第二场聚会|at the other", "gatherings")
    span(r"森林|\bforest\b", r"带路|走过|向导|有路|guide|trails?|knows the way", "paths")
    span(
        r"正反馈|positive feedback|成就感.{0,10}又|feels good.{0,20}want",
        r"行动|学习|强化|action|learning|reinforc",
        "feedback",
    )
    span(
        r"合作伙伴|工程师|partners?|engineers?",
        r"合作资源|人际关系网络|社会资本|social capital|resources",
        "network",
    )
    span(
        r"第一个|(?<!另)一个人|一方面|第一种|一边|the first |one person|one hears|on one hand",
        r"另一个|第二个|另一方面|第二种|另一边|the second |the other |on the other hand",
        "contrast",
        lookahead=3,
    )
    return cues


def focus_terms(lines, lang):
    """Use words actually spoken, with their subtitle onset, for timed emphasis."""
    concepts = re.compile(
        r"社会比较|群体规范|观察学习|正反馈|人生目标|参照物|评价标准|新车|大房子|新技术|新产品|认同|"
        r"知识|能力|成就感?|成长空间|可能性|焦虑|学习|事业|财富|成长|探索成本|实践|观察|行为|结果|"
        r"开发软件|解决问题|弯路|经验|好奇|兴趣|人工智能|工具|机会|产品|行动|资源|环境|差距|聚会|"
        r"(?i:\b(?:two people|(?:twenty[- ]four|24) hours|house prices|new technology|"
        r"business opportunities|social capital|role model|social comparison|positive feedback|"
        r"group norms|artificial intelligence|information|knowledge|vacations|shopping|attention|"
        r"cars?|homes?|houses?|skills?|products?|goals?|standards?|interests?|learning|"
        r"action|resources|practice|experience|comparison|confidence|achievements?|opportunities)\b)"
    )
    if lang == "zh":
        import jieba.posseg as pos

        def terms(text):
            return [w for w, tag in pos.cut(text) if tag.startswith("n") and 2 <= len(w) <= 6]

    else:

        def terms(text):
            return [word for word in re.findall(r"\b[a-zA-Z]{6,}(?:-[a-zA-Z]+)*\b", text)
                    if word.lower() not in {"picture", "imagine", "because", "people", "something",
                                            "another", "through", "without", "before", "twenty"}]

    anchors = []
    nouns = []
    for when, text in lines:
        for word in concepts.findall(text):
            if word not in [item[1] for item in anchors]:
                anchors.append((when, word))
        if not anchors:
            nouns.extend((when, word) for word in terms(text))
    if not anchors:
        anchors = nouns
    if len(anchors) > 3:
        anchors = [anchors[0], anchors[len(anchors) // 2], anchors[-1]]
    return anchors


def demonstration_acts(shots, lang, title):
    """Keep a contiguous example together; locate its turning point in the spoken subtitles."""
    cues = scene_cues(shots)
    if not any(cues):
        return []
    turns = {
        "pace": "马拉松|marathon",
        "paths": "另一个|the other|companion",
        "feedback": "继续|更加|又|keep learning|again|action",
        "network": "资源|社会资本|resources|social capital",
        "gatherings": "第二场|at the other",
        "contrast": "另一个|第二个|另一方面|第二种|另一边|the second |the other |on the other hand",
    }
    acts = []
    for shot, cue in zip(shots, cues):
        kind = cue or "phrase"
        start = float(shot["start"])
        end = float(shot["end"])
        if acts and kind == acts[-1]["builder"] and (cue or end - acts[-1]["t_start"] < 10):
            act = acts[-1]
            act["t_end"] = end
        else:
            act = dict(
                index=len(acts) + 1,
                builder=kind,
                t_start=start,
                t_end=end,
                lang=lang,
                title=title,
                lines=[],
                turn=None,
            )
            acts.append(act)
        subs = shot.get("subs") or [{"text": shot_text(shot), "start": start}]
        for sub in subs:
            text = sub["text"].strip()
            if text:
                act["lines"].append((sub["start"], text))
            if cue and act["turn"] is None and re.search(turns[cue], text, re.I):
                act["turn"] = sub["start"]
    for act in acts:
        if act["builder"] == "contrast":
            turn = act["turn"]
            sides = (
                [[line for line in act["lines"] if (line[0] >= turn) == right] for right in (False, True)]
                if turn is not None
                else []
            )
            if not sides or not all(sides):
                act["builder"] = "phrase"
            else:
                act["sides"] = [focus_terms(side, lang) or side[:1] for side in sides]
        if act["builder"] == "gatherings":
            act["terms"] = [
                (when, term)
                for when, text in act["lines"]
                for term in re.findall(
                    r"新车|大房子|新技术|新产品|\b(?:car|house|skill|product)\b", text, re.I
                )
            ]
        elif act["builder"] == "phrase":
            act["terms"] = focus_terms(act["lines"], lang)
    return acts


def direction(text, cue, *, opening, closing):
    """Return low-priority defaults. Authored beats override each property."""
    if cue:
        return dict(
            three3d_style="present_sky",
            three3d_move="stand",
            three3d_framing="stage",
            layout_mode="sky_stage",
            camera_rig="wide_establish",
        )
    if closing:
        return dict(three3d_style="confident_closer", three3d_move="stand", camera_rig="dolly_focus")
    if "？" in text or "?" in text:
        return dict(three3d_style="empathy_shrug", three3d_move="stand", camera_rig="dolly_focus")
    if opening:
        return dict(three3d_style="hook_direct", camera_rig="wide_establish")
    if re.search(r"换句话说|这就是|这意味着|原来|this is|that means|turns out", text, re.I):
        return dict(three3d_style="chest_sincere", three3d_move="stand", camera_rig="dolly_focus")
    if re.search(r"想象|假设|比如|走进|开始|imagine|picture|for example|begins?", text, re.I):
        return dict(three3d_style="present_sky", three3d_move="right", camera_rig="orbit_drift")
    return {}
