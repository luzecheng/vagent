"""Full Autonomous 6-Act Director Orchestrator for Vagent (`vagent episode scaffold --auto`).

End-to-end autonomous pipeline from a raw Chinese script to bilingual studio-ready portrait
videos + viral derivatives:
  1. Bilingual spoken storyboard & 6-act narrative planning (optional structured LLM
     English transcreation, or direct alignment with a supplied ``--en-script``).
  2. Bilingual narration with cached takes, word timings and local listening checks
     (``story.render --stills``).
  3. Semantic 6-act ``manim_kit`` sky-stage code synthesis (``robot2/manim_sky_<lang>.py``)
     locked to exact Whisper timestamps with non-repeating motion builders and strict
     text-length bounds so nothing overflows the 1000x600 transparent sky panel.
  4. Automated ``--qa-frames`` preflight inspection + visual look-metrics + self-healing
     repair loop (``deterministic_manim_repair`` + optional ``llm_surgical_repair``).
  5. Content and presenter render (``--derivatives`` + optional
     ``--fast-hook``), ``publish_notes.md`` generation, and local delivery after validation.
"""
from __future__ import annotations

import ast
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from .. import config as configmod
from ..repair import FailureContext, deterministic_manim_repair, llm_surgical_repair
from .beats_ast import require_active_actor
from .scaffold import (
    DEFAULT_ACTOR,
    REAL_PIP_VOICES,
    _pack_paragraph_into_shots,
    _pick_diagram_zh,
    _pick_scene_and_pose,
    _safe_label,
    _split_sentences,
    estimate_duration_zh,
    extract_title_and_paragraphs,
    saved_actor,
    scaffold_episode,
)

REPO_ROOT = Path(__file__).resolve().parents[3]

_RE_NUM_PAIR_ZH = re.compile(
    r"([零一二三四五六七八九十百千万亿\d]+(?:\.\d+)?\s*(?:万元|万|千|百|亿|元|块|倍|%))"
)
_RE_NUM_PAIR_EN = re.compile(
    r"(\$?\d[\d,]*(?:\.\d+)?(?:\s*(?:k|m|b|x|%|yuan|dollars|hours|days|years|-yuan))?)",
    re.IGNORECASE,
)


class _EnglishShotDraft(BaseModel):
    id: int
    narration_en: str = Field(min_length=4)
    label_en: str = Field(min_length=2, max_length=28)


class _EnglishTranscreation(BaseModel):
    title_en: str = Field(min_length=3, max_length=60)
    cover_subtitle_en: str = Field(default="", max_length=90)
    shots: list[_EnglishShotDraft]


def _safe_en_label(text: str, fallback: str = "Key Point") -> str:
    """Build a schema-valid <=12-char English label containing zero digits (never triggers SVG001)."""
    words = re.findall(r"[A-Za-z]+", str(text or ""))
    stop = {"the", "a", "an", "to", "of", "in", "on", "for", "and", "or", "is", "are", "you", "your", "that", "this", "it", "its", "just", "when", "with"}
    picked = [w for w in words if w.lower() not in stop] or words
    out = ""
    for w in picked:
        cand = f"{out} {w}".strip() if out else w
        if len(cand) <= 12:
            out = cand
        elif not out:
            out = w[:12]
            break
        else:
            break
    return out or fallback[:12]
def _clean_short(text: str, *, lang: str, max_len: int) -> str:
    s = re.sub(r"\s+", " ", str(text or "")).strip()
    s = s.strip("，,。．.！!？?：:；;\"'“”‘’（）()【】[]—…-")
    if len(s) <= max_len:
        return s
    if lang == "en":
        cut = s[:max_len].rsplit(" ", 1)[0].strip()
        return cut or s[:max_len].rstrip()
    return s[:max_len].rstrip("，、,：:的了")


def _extract_clauses(text: str, lang: str) -> list[str]:
    if lang == "en":
        parts = re.split(r"[.!?;:—–]+|\s-\s|,\s+", text)
    else:
        parts = re.split(r"[。！？；：，、]+", text)
    out = [p.strip() for p in parts if p and len(p.strip()) >= (4 if lang == "en" else 2)]
    return out or ([text.strip()] if text.strip() else [])


def _transcreate_english_via_llm(
    title_zh: str,
    zh_shots: list[dict[str, Any]],
    cfg: dict[str, Any],
) -> dict[str, Any] | None:
    """Use Vagent's structured local CLI LLM to produce idiomatic spoken-rhythm English transcreation."""
    from ..llm.client import LLMError, structured

    system = (
        "You are an award-winning bilingual short-video script transcreator for YouTube Shorts and X. "
        "Transcreate the Chinese spoken narration into punchy, natural, idiomatic spoken English "
        "(NOT literal translation). Preserve every concrete number, metaphor, and emotional beat. "
        "Return one English shot per Chinese shot id with a concise 2-4 word visual label_en."
    )
    shots_payload = [{"id": s["id"], "narration_zh": s["narration"]} for s in zh_shots]
    user = (
        f"Chinese Title: {title_zh}\n"
        f"Shots JSON:\n{json.dumps(shots_payload, ensure_ascii=False, indent=2)}\n"
    )

    def _validate(res: _EnglishTranscreation) -> list[str]:
        if len(res.shots) != len(zh_shots):
            return [f"Expected {len(zh_shots)} shots, got {len(res.shots)}"]
        return []

    try:
        res = structured(_EnglishTranscreation, system, user, cfg, validate=_validate)
    except (LLMError, Exception):
        return None

    by_id = {s.id: s for s in res.shots}
    aligned = []
    for sh in zh_shots:
        item = by_id.get(sh["id"])
        if item is None:
            return None
        aligned.append({
            "id": sh["id"],
            "narration_en": item.narration_en.strip(),
            "label_en": _safe_en_label(item.label_en, f"Point {sh['id']}"),
        })
    return {
        "title_en": res.title_en.strip(),
        "cover_subtitle_en": res.cover_subtitle_en.strip(),
        "shots": aligned,
    }


def _align_supplied_en_script(
    en_script_text: str,
    zh_shots: list[dict[str, Any]],
) -> dict[str, Any]:
    """Align a user-supplied English script cleanly 1:1 onto the scaffolded Chinese shots."""
    en_title, en_paras = extract_title_and_paragraphs(en_script_text)
    if not en_paras:
        raise ValueError("提供的英文文稿为空")

    # Split into sentences and distribute evenly across len(zh_shots) buckets without dropping a single word
    en_sents: list[str] = []
    for para in en_paras:
        parts = [p.strip() for p in re.split(r"(?<=[.!?])(?:\s+|$)", para) if p.strip()]
        en_sents.extend(parts or [para])

    n_shots = len(zh_shots)
    buckets: list[list[str]] = [[] for _ in range(n_shots)]
    if len(en_paras) == n_shots:
        buckets = [[line] for line in en_paras]
    elif len(en_sents) >= n_shots:
        # Proportional distribution by Chinese shot character weight
        zh_weights = [max(1, len(s["narration"])) for s in zh_shots]
        total_w = float(sum(zh_weights))
        cum = 0.0
        sent_idx = 0
        for i, w in enumerate(zh_weights):
            cum += w
            target_end = len(en_sents) if i == n_shots - 1 else max(
                sent_idx + 1,
                min(len(en_sents) - (n_shots - 1 - i), int(round((cum / total_w) * len(en_sents)))),
            )
            buckets[i] = en_sents[sent_idx:target_end]
            sent_idx = target_end
    else:
        # Do not silently repeat the last line to fill missing shots.
        raise ValueError(f"英文稿只有 {len(en_sents)} 句，请按 {n_shots} 个分镜分段")

    aligned = []
    for i, sh in enumerate(zh_shots):
        txt = " ".join(buckets[i]).strip()
        if not txt:
            raise ValueError(f"第 {i+1} 个英文分镜缺少台词")
        clauses = _extract_clauses(txt, "en")
        aligned.append({
            "id": sh["id"],
            "narration_en": txt,
            "label_en": _safe_en_label(clauses[0] if clauses else txt, f"Point {i + 1}"),
        })
    return {
        "title_en": en_title or "Key Insight",
        "cover_subtitle_en": "",
        "shots": aligned,
        "raw_script_en": en_script_text.strip() + "\n",
    }


def _extract_two_numbers(text: str, lang: str) -> tuple[str, str] | None:
    rx = _RE_NUM_PAIR_EN if lang == "en" else _RE_NUM_PAIR_ZH
    found: list[str] = []
    for m in rx.finditer(text):
        tok = m.group(1).strip()
        if tok and tok not in found:
            found.append(tok)
        if len(found) == 2:
            return found[0], found[1]
    return None


def plan_six_acts(
    timeline: dict[str, Any],
    *,
    lang: str = "zh",
    title: str = "",
) -> list[dict[str, Any]]:
    """Partition an episode timeline into up to 6 dramatic acts and assign distinct manim_kit builders."""
    shots = list(timeline.get("shots") or [])
    duration = float(timeline.get("duration") or 0.0)
    if not shots:
        return []
    if duration <= 0.0:
        duration = max(float(s.get("end", 0.0)) for s in shots)

    from .semantics import demonstration_acts
    demonstrations = demonstration_acts(shots, lang, title)
    if demonstrations:
        return demonstrations

    n = len(shots)
    n_acts = min(6, max(2, n if n <= 4 else (5 if n <= 8 else 6)))

    # Balanced contiguous shot partitioning into n_acts
    groups: list[list[dict[str, Any]]] = []
    for a in range(n_acts):
        i0 = (a * n) // n_acts
        i1 = ((a + 1) * n) // n_acts
        if i1 > i0:
            groups.append(shots[i0:i1])

    # Semantic builder assignment (non-repeating across acts!)
    used_builders: set[str] = set()
    acts: list[dict[str, Any]] = []
    total_acts = len(groups)

    for idx, grp in enumerate(groups):
        t_start = float(grp[0].get("start", 0.0))
        t_end = float(grp[-1].get("end", duration))
        texts: list[str] = []
        for sh in grp:
            subs = sh.get("subs") or []
            if subs:
                texts.extend(str(sub.get("text") or "").strip() for sub in subs)
            else:
                txt = str(sh.get("narration") or sh.get("text") or "").strip()
                if txt:
                    texts.append(txt)
        blob = (" " if lang == "en" else "").join(t for t in texts if t).strip()
        clauses = _extract_clauses(blob, lang)
        nums = _extract_two_numbers(blob, lang)

        # Pick best semantic builder for each dramatic beat without repeating!
        if idx == total_acts - 1:
            builder = "spotlight_quote"
        elif idx == 0:
            builder = "cursor_correction"
        elif nums is not None and "compare_gauges" not in used_builders:
            builder = "compare_gauges"
        elif any(k in blob.lower() for k in ("虚荣", "攀比", "眼光", "背后", "水面", "昂贵", "vanity", "appearances", "real cost", "beneath", "hidden")) and "iceberg_reveal" not in used_builders:
            builder = "iceberg_reveal"
        elif any(k in blob.lower() for k in ("循环", "反过来", "反馈", "spiral", "loop", "reinforce", "feedback")) and "three_step_loop" not in used_builders:
            builder = "three_step_loop"
        elif any(k in blob.lower() for k in ("标准", "需求", "对比", "平衡", "standard", "utility", "enough", "balance", "compare", "instead")) and "balance_fulcrum" not in used_builders:
            builder = "balance_fulcrum"
        elif any(k in blob.lower() for k in ("原则", "问自己", "减少", "投入", "学习", "rule", "ask yourself", "cut", "pragmat", "focus", "step")) and "checklist_cards" not in used_builders:
            builder = "checklist_cards"
        else:
            builder = "direct_vs_detour" if re.search(r"弯路|捷径|detour|shortcut", blob, re.I) else "phrase"
        minimum = {"balance_fulcrum": 2, "three_step_loop": 3, "checklist_cards": 3, "iceberg_reveal": 2}
        if len(clauses) < minimum.get(builder, 0):
            builder = "phrase"
        used_builders.add(builder)

        if builder == "phrase":
            from .semantics import focus_terms
            lines = [(sub["start"], sub["text"]) for shot in grp for sub in shot.get("subs", [])]
            lines = lines or [(t_start, blob)]
            acts.append(dict(index=idx + 1, builder=builder, t_start=t_start, t_end=t_end,
                             lang=lang, title=title, lines=lines, turn=None, terms=focus_terms(lines, lang)))
            continue

        acts.append({
            "index": idx + 1,
            "builder": builder,
            "t_start": round(t_start, 3),
            "t_end": round(t_end, 3),
            "text": blob,
            "clauses": clauses,
            "nums": nums,
            "title": title,
            "lang": lang,
        })

    return acts


def _emit_act_code(act: dict[str, Any], *, is_first: bool, is_last: bool, panel_in_t: float) -> list[str]:
    """Emit compile-safe, zero-overflow Manim code lines for one act using manim_kit builders."""
    idx = act["index"]
    builder = act["builder"]
    if "lines" in act:
        return [f"        play_demonstration(self, {act!r})"]
    lang = act["lang"]
    clauses = act["clauses"] or [act["title"] or ("核心要点" if lang == "zh" else "Key Insight")]
    blob = act["text"]
    nums = act["nums"]
    t0 = max(panel_in_t + 0.15, act["t_start"] + 0.12) if is_first else max(panel_in_t + 0.2, act["t_start"] + 0.08)
    if is_first and panel_in_t == 0.0:
        t0 = 0.0
    t_end = act["t_end"]
    dur = max(2.2, t_end - t0)
    t_mid = t0 + dur * 0.34
    out_before = max(t0 + 1.2, t_end - 0.10)

    def c(i: int, fallback: str, max_zh: int = 12, max_en: int = 26) -> str:
        raw = clauses[i] if i < len(clauses) else fallback
        return _clean_short(raw, lang=lang, max_len=max_en if lang == "en" else max_zh) or fallback

    lines = [f"        # Act {idx} ({t0:.2f}s - {t_end:.2f}s): {builder}"]
    var = f"act_{idx}"

    if builder == "cursor_correction":
        kicker = _clean_short(act["title"] or ("核心洞察" if lang == "zh" else "CORE INSIGHT"), lang=lang, max_len=24 if lang == "en" else 12)
        wrong = c(0, kicker, max_zh=12, max_en=24)
        right = c(1, kicker, max_zh=12, max_en=26)
        cursor_lbl = "本质" if lang == "zh" else "TRUTH"
        sub_note = c(2, c(1, right, 16, 36), max_zh=18, max_en=42)
        lines += [
            f"        {var} = build_cursor_correction(",
            f"            card_tag={kicker!r},",
            f"            wrong_text={wrong!r},",
            f"            right_text={right!r},",
            f"            cursor_label={cursor_lbl!r},",
            f"            sub_note={sub_note!r},",
            "            accent_color=C_GOLD, error_color=C_RED, confirm_color=C_MINT,",
            "        )",
            f"        self.sync_to({t0:.2f})",
            f"        self.go(FadeIn({var}['static'], shift=UP * 0.14), run_time=0.55)",
            f"        self.add({var}['dynamic'])",
            f"        self.sync_to({t_mid:.2f})",
            f"        self.go({var}['progress'].animate(rate_func=linear).set_value(1.0), run_time={min(3.4, max(1.6, dur * 0.36)):.2f})",
        ]
    elif builder == "compare_gauges":
        n1, n2 = nums
        l_tag, r_tag = "A", "B"
        l_note = c(0, n1, max_zh=10, max_en=22)
        r_note = c(1, n2, max_zh=10, max_en=22)
        lines += [
            f"        {var} = build_compare_gauges(",
            f"            left_tag={l_tag!r}, left_ratio=0.42,",
            f"            left_title={_clean_short(n1, lang=lang, max_len=14 if lang=='en' else 9)!r}, left_note={l_note!r},",
            f"            right_tag={r_tag!r}, right_ratio=0.95,",
            f"            right_title={_clean_short(n2, lang=lang, max_len=14 if lang=='en' else 9)!r}, right_note={r_note!r},",
            "            center_symbol='vs', left_color=C_MINT, right_color=C_RED, center_color=C_GOLD,",
            "        )",
            f"        self.sync_to({t0:.2f})",
            f"        self.go(FadeIn({var}['left']['box'], {var}['left']['tag'], {var}['left']['track'], {var}['left']['title'], {var}['left']['note'], shift=UP * 0.14), run_time=0.55)",
            f"        self.go(GrowFromEdge({var}['left']['bar'], LEFT), run_time=0.65)",
            f"        self.sync_to({t_mid:.2f})",
            f"        self.go(FadeIn({var}['right']['box'], {var}['right']['tag'], {var}['right']['track'], {var}['right']['title'], {var}['right']['note'], shift=UP * 0.14), run_time=0.55)",
            f"        self.go(GrowFromEdge({var}['right']['bar'], LEFT), FadeIn({var}['ring'], {var}['symbol']), run_time=0.75)",
        ]
    elif builder == "iceberg_reveal":
        surf_lbl = c(0, "表面排场" if lang == "zh" else "Surface Image", max_zh=9, max_en=18)
        surf_sub = "表面" if lang == "zh" else "VISIBLE"
        wl = "背后" if lang == "zh" else "BELOW"
        layers = [(c(i, "", max_zh=11, max_en=22), color)
                  for i, color in enumerate(("#FF7373", "#FFD166", "#38BDF8"), 1) if i < len(clauses)]
        lines += [
            f"        {var} = build_iceberg_reveal(",
            f"            surface_label={surf_lbl!r},",
            f"            surface_sub={surf_sub!r},",
            f"            waterline_label={wl!r},",
            f"            layers={layers!r},",
            "        )",
            f"        self.sync_to({t0:.2f})",
            f"        self.go(FadeIn({var}['static'], shift=UP * 0.14), run_time=0.55)",
            f"        self.add({var}['dynamic'])",
            f"        self.sync_to({t_mid:.2f})",
            f"        self.go({var}['reveal'].animate(rate_func=linear).set_value(1.0), run_time={min(3.2, max(1.5, dur * 0.38)):.2f})",
        ]
    elif builder == "balance_fulcrum":
        left_lbl = c(0, "真实需求" if lang == "zh" else "Real Needs", max_zh=8, max_en=16)
        right_lbl = c(1, "他人眼光" if lang == "zh" else "Others' Eyes", max_zh=8, max_en=16)
        base_lbl = c(2, act["title"], max_zh=14, max_en=28)
        lines += [
            f"        {var} = build_balance_fulcrum(",
            f"            left_label={left_lbl!r},",
            f"            right_label={right_lbl!r},",
            f"            base_label={base_lbl!r},",
            "            left_color=C_MINT, right_color=C_RED, initial_tilt=-0.65,",
            "        )",
            f"        self.sync_to({t0:.2f})",
            f"        self.go(FadeIn({var}['static'], shift=UP * 0.14), run_time=0.55)",
            f"        self.add({var}['dynamic'])",
            f"        self.sync_to({t_mid:.2f})",
            f"        self.go({var}['tilt'].animate(rate_func=linear).set_value(0.55), run_time={min(2.6, max(1.3, dur * 0.35)):.2f})",
        ]
    elif builder == "three_step_loop":
        l_title = _clean_short(act["title"], lang=lang, max_len=24)
        s1 = c(0, "维持排场" if lang == "zh" else "Keep Appearances", max_zh=8, max_en=16)
        s2 = c(1, "拼命赚钱" if lang == "zh" else "Trade More Time", max_zh=8, max_en=16)
        s3 = c(2, "失去生活" if lang == "zh" else "Lose Real Joy", max_zh=8, max_en=16)
        lines += [
            f"        {var} = build_three_step_loop(",
            f"            title={l_title!r},",
            f"            steps=({s1!r}, {s2!r}, {s3!r}),",
            "            y_title=1.35, y_nodes=-0.10,",
            "        )",
            f"        self.sync_to({t0:.2f})",
            f"        self.go(FadeIn({var}['title'], shift=UP * 0.12), run_time=0.45)",
            f"        for _ni, _nd in enumerate({var}['nodes']):",
            "            self.go(FadeIn(_nd, shift=UP * 0.12), run_time=0.42)",
            f"            if _ni < len({var}['arrows']):",
            f"                self.go(Create({var}['arrows'][_ni]), run_time=0.32)",
        ]
    elif builder == "direct_vs_detour":
        st_l = "你" if lang == "zh" else "You"
        en_l = "目标" if lang == "zh" else "Goal"
        dir_l = c(0, "直达" if lang == "zh" else "Direct", max_zh=10, max_en=18)
        det_l = c(1, "绕远" if lang == "zh" else "Detour", max_zh=10, max_en=18)
        lines += [
            f"        {var} = build_direct_vs_detour(",
            f"            start_label={st_l!r}, end_label={en_l!r},",
            f"            direct_label={dir_l!r}, detour_label={det_l!r},",
            "        )",
            f"        self.sync_to({t0:.2f})",
            f"        self.go(FadeIn({var}['static'], shift=UP * 0.14), run_time=0.55)",
            f"        self.add({var}['dynamic'])",
            f"        self.sync_to({t_mid:.2f})",
            f"        self.go({var}['progress'].animate(rate_func=linear).set_value(1.0), run_time={min(2.8, max(1.4, dur * 0.36)):.2f})",
        ]
    elif builder == "checklist_cards":
        r1_b = c(0, "先问自己" if lang == "zh" else "Ask Yourself First", max_zh=16, max_en=30)
        r2_b = c(1, "把钱花在改善生活" if lang == "zh" else "Spend on Real Value", max_zh=16, max_en=30)
        r3_b = c(2, "把时间留给热爱" if lang == "zh" else "Invest in What You Love", max_zh=16, max_en=30)
        h1, h2, h3 = ("原则一", "原则二", "原则三") if lang == "zh" else ("RULE 01", "RULE 02", "RULE 03")
        lines += [
            f"        {var} = build_checklist_cards([",
            f"            ({h1!r}, {r1_b!r}, '', C_MINT),",
            f"            ({h2!r}, {r2_b!r}, '', C_GOLD),",
            f"            ({h3!r}, {r3_b!r}, '', '#58C8FF'),",
            "        ])",
            f"        self.sync_to({t0:.2f})",
            f"        for _card in {var}['cards']:",
            "            self.go(FadeIn(_card, shift=UP * 0.14), run_time=0.48)",
        ]
    else:  # spotlight_quote (Closing Manifesto)
        kicker = "核心金句" if lang == "zh" else "CORE TAKEAWAY"
        q_clauses = clauses[-2:] if len(clauses) >= 2 else [act["title"] or blob]
        q_lines = [
            _clean_short(q, lang=lang, max_len=32 if lang == "en" else 16)
            for q in q_clauses
            if q.strip()
        ] or [_clean_short(act["title"] or "实用主义", lang=lang, max_len=28 if lang == "en" else 14)]
        sub_note = _clean_short(act["title"], lang=lang, max_len=36 if lang == "en" else 16)
        lines += [
            f"        {var} = build_spotlight_quote(",
            f"            kicker={kicker!r},",
            f"            quote_lines={q_lines!r},",
            f"            highlight_idx={len(q_lines) - 1},",
            "            accent_color=C_GOLD,",
            f"            sub_note={sub_note!r},",
            "        )",
            f"        self.sync_to({t0:.2f})",
            f"        self.go({var}['enter'](), run_time=1.25)",
        ]

    if not is_last:
        lines.append(f"        self.fade_out_act({var}['all'], before_t={out_before:.2f}, run_time=0.40)")
    else:
        lines.append("        self.sync_to(self.DURATION)")
    lines.append("")
    return lines


def generate_manim_sky_script(
    folder: Path,
    timeline: dict[str, Any],
    *,
    lang: str = "zh",
    title: str = "",
    frameless: bool = True,
    content_first: bool = False,
) -> dict[str, Any]:
    """Generate a compile-verified, Whisper-synced 6-act ``robot2/manim_sky_<lang>.py`` using manim_kit."""
    folder = Path(folder).resolve()
    duration = max(4.0, float(timeline.get("duration") or 0.0))
    acts = plan_six_acts(timeline, lang=lang, title=title)
    if content_first and len(acts) == 1 and acts[0]["builder"] == "spotlight_quote":
        # A one-shot lesson has no separate closing act. Use the question
        # or the timed narration to avoid repeating the cover title.
        question = title.strip().rstrip("？?")
        choices = re.split(r"[,，]?还是|,?\s+or\s+", question, flags=re.I)
        if title.strip().endswith(("？", "?")) and len(choices) == 2 and all(s.strip() for s in choices):
            acts[0].update(builder="balance_fulcrum", clauses=choices, title="")
        else:
            from .semantics import focus_terms

            lines = [(sub["start"], sub["text"]) for shot in timeline["shots"] for sub in shot.get("subs", [])]
            lines = lines or [(0.0, acts[0]["text"])]
            acts[0].update(builder="phrase", title="", lines=lines, terms=focus_terms(lines, lang), turn=None)
    panel_in_t = 0.0 if content_first else (5.95 if frameless else 1.55)
    panel_style = "frameless" if frameless else "soft"

    header = [
        f'"""Auto-directed 6-Act Manim Sky Stage ({lang}, {duration:.2f}s) built with manim_kit."""',
        "from __future__ import annotations",
        "",
        "import sys",
        "from pathlib import Path",
        "",
        "ROOT = Path(__file__).resolve().parents[3]",
        "if str(ROOT) not in sys.path:",
        "    sys.path.insert(0, str(ROOT))",
        "",
        "from manim import Create, FadeIn, GrowFromEdge, LEFT, UP, linear",
        "from robotfilm.semantic_sky import play_demonstration",
        "from robotfilm.manim_kit import (",
        "    C_GOLD,",
        "    C_MINT,",
        "    C_RED,",
        "    SkyStageScene,",
        "    configure_sky_stage,",
        "    build_balance_fulcrum,",
        "    build_checklist_cards,",
        "    build_compare_gauges,",
        "    build_cursor_correction,",
        "    build_direct_vs_detour,",
        "    build_iceberg_reveal,",
        "    build_spotlight_quote,",
        "    build_three_step_loop,",
        ")",
        "",
        "",
        "configure_sky_stage()",
        "class SkyExplainFull(SkyStageScene):",
        f"    DURATION = {duration + 0.10:.2f}",
        "",
        "    def construct(self) -> None:",
        f'        self.fade_in_panel(at={panel_in_t:.2f}, run_time=0.45, style="{panel_style}", ambient_dust=False)',
        "",
    ]

    body: list[str] = []
    for i, act in enumerate(acts):
        body.extend(
            _emit_act_code(
                act,
                is_first=(i == 0),
                is_last=(i == len(acts) - 1),
                panel_in_t=panel_in_t,
            )
        )

    body.append("        self.sync_to(self.DURATION)")
    source = "\n".join(header + body)
    ast.parse(source)  # Guaranteed syntactically valid Python before writing!

    out_path = folder / "robot2" / f"manim_sky_{lang}.py"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(source, encoding="utf-8")
    return {
        "path": str(out_path),
        "lang": lang,
        "acts": [{"index": a["index"], "builder": a["builder"], "t_start": a["t_start"], "t_end": a["t_end"]} for a in acts],
    }


def ensure_real_pip_content(folder: Path, timeline: dict[str, Any], lang: str) -> None:
    """Supply the manual workflow with a timed stage, preserving custom artwork."""
    folder = Path(folder)
    script = folder / "robot2" / f"manim_sky_{lang}.py"
    stamp = folder / "build" / f"real_pip_content_{lang}.sha256"
    timeline_hash = hashlib.sha256(b"real-pip-v2" + json.dumps(timeline, sort_keys=True, default=str).encode()).hexdigest()
    if script.exists():
        # Only update unedited scripts created by this helper when narration timing changes.
        stamp_parts = stamp.read_text().split() if stamp.is_file() else []
        if (len(stamp_parts) != 2 or stamp_parts[0] != hashlib.sha256(script.read_bytes()).hexdigest()
                or stamp_parts[1] == timeline_hash):
            return
    title = timeline.get("title") or (timeline.get("cover") or {}).get("title") or ""
    generate_manim_sky_script(folder, timeline, lang=lang, title=title, content_first=True)
    stamp.parent.mkdir(exist_ok=True)
    stamp.write_text(f"{hashlib.sha256(script.read_bytes()).hexdigest()} {timeline_hash}\n")


def _run_python_module(module: str, args: list[str], *, env_extra: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ)
    if env_extra:
        env.update(env_extra)
    return subprocess.run(
        [sys.executable, "-m", module, *args],
        cwd=str(REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def run_qa_self_heal(
    folder: Path,
    lang: str,
    *,
    actor: str = DEFAULT_ACTOR,
    max_attempts: int = 2,
    use_llm_repair: bool = False,
) -> dict[str, Any]:
    """Run ``--qa-frames`` preflight + look-metrics check and auto-repair Manim compile/overflow errors."""
    folder = Path(folder).resolve()
    script_path = folder / "robot2" / f"manim_sky_{lang}.py"
    report_path = folder / "robot2" / "review" / f"qa_preflight_{lang}.json"
    cfg = configmod.load()
    repairs: list[str] = []

    for attempt in range(1, max_attempts + 1):
        res = _run_python_module(
            "robotfilm.robot_story",
            [str(folder), "--lang", lang, "--actor", actor, "--qa-frames", "--qa-fps", "2", "--no-strict-qa"],
            env_extra={"VAGENT_SKIP_ANTIGRAVITY": "1"},
        )
        qa_data: dict[str, Any] = {}
        if report_path.is_file():
            try:
                qa_data = json.loads(report_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                qa_data = {}

        errors = list(qa_data.get("errors") or [])
        recovery = report_path.with_name(f"sky_recovery_{lang}.json")
        if script_path.is_file() and not recovery.is_file():
            errors.append({"code": "SKY_UNVERIFIED", "message": "缺少动画预检记录"})
        elif recovery.is_file() and json.loads(recovery.read_text(encoding="utf-8")).get("degraded") is not False:
            errors.append({"code": "SKY_DEGRADED", "message": "动画降级，需修复原始分镜"})
        if res.returncode == 0 and qa_data.get("ok", False) and not errors:
            return {
                "ok": True,
                "attempts": attempt,
                "repairs": repairs,
                "errors": [],
                "warnings": qa_data.get("warnings") or [],
                "report_path": str(report_path),
            }

        # Classify failure for bounded self-healing
        err_blob = "\n".join(f"[{e.get('code')}] {e.get('message')}" for e in errors) + "\n" + res.stderr[-1200:]
        is_overflow = any(
            str(e.get("code") or "").upper() in {"EDGE_CLIP", "LAYOUT_OVERFLOW", "OVERLAP"}
            or "clip" in str(e.get("message") or "").lower()
            for e in errors
        )
        ctx = FailureContext(
            tool_name="manim_sky",
            error_kind="layout_overflow" if is_overflow else "runtime_error",
            error_message=err_blob[:600],
            stderr_tail=res.stderr[-1800:],
            script_path=script_path if script_path.is_file() else None,
            attempt=attempt,
        )
        outcome = deterministic_manim_repair(ctx)
        if not outcome.applied and use_llm_repair and script_path.is_file():
            outcome = llm_surgical_repair(ctx, cfg)
        if outcome.applied:
            repairs.append(f"attempt {attempt} ({outcome.method}): {outcome.summary}")
            continue
        return {
            "ok": False,
            "attempts": attempt,
            "repairs": repairs,
            "errors": errors or [{"code": "QA_FAIL", "message": res.stderr[-300:] or res.stdout[-300:]}],
            "warnings": qa_data.get("warnings") or [],
            "report_path": str(report_path) if report_path.is_file() else None,
        }

    return {
        "ok": False,
        "attempts": max_attempts,
        "repairs": repairs,
        "errors": [{"code": "QA_MAX_ATTEMPTS", "message": "exceeded self-heal retry budget"}],
        "warnings": [],
        "report_path": str(report_path) if report_path.is_file() else None,
    }


def write_publish_notes(
    folder: Path,
    *,
    title_zh: str,
    title_en: str,
    derivatives: dict[str, dict[str, Any]],
) -> Path:
    from ..delivery import write_generated_notes
    lines = [
        f"# 发布参考：{title_zh}",
        "",
        "## 中文版（视频号 / 小红书 / 抖音）",
        f"- 推荐标题：{title_zh}",
        "- 推荐话题：#认知升级 #实用主义 #自我成长 #独立思考 #AI动画",
    ]
    if "zh" in derivatives and derivatives["zh"].get("hook_line"):
        lines.append(f"- 15–25s 爆款引流切片钩子：{derivatives['zh']['hook_line']}")
    lines += [
        "",
        "## English Version (YouTube Shorts / X)",
        f"- Title: {title_en or title_zh}",
        "- Hashtags: #Mindset #Pragmatism #PersonalGrowth #3DAnimation",
    ]
    if "en" in derivatives and derivatives["en"].get("hook_line"):
        lines.append(f"- Highlight Hook: {derivatives['en']['hook_line']}")
    lines.append("")
    return write_generated_notes(folder, "\n".join(lines), source="robot")


def run_autonomous_director(
    script_text: str,
    out_dir: Path,
    *,
    title: str | None = None,
    en_script_text: str | None = None,
    langs: tuple[str, ...] = ("zh", "en"),
    tts: str = "final",
    actor: str = DEFAULT_ACTOR,
    fast_hook: bool = True,
    archive: bool = False,
    keep_audio: bool = True,
    use_llm: bool = True,
    overwrite: bool = False,
    max_chars_per_shot: int = 58,
    series_item: dict | None = None,
) -> dict[str, Any]:
    """Run the full 5-stage Autonomous Director workflow from raw script to finished bilingual MP4s."""
    t0 = time.perf_counter()
    out_dir = Path(out_dir)
    if out_dir.is_symlink():
        raise ValueError(f"需要实际的单集项目目录 {out_dir}")
    out_dir = out_dir.resolve()
    require_active_actor(actor)
    if series_item and (out_dir / "storyboard.json").is_file():
        # Validate the archived stage before updating the storyboard or starting TTS.
        saved_actor(out_dir)
    cfg = configmod.load()

    is_real_pip = actor == "real_pip"
    if is_real_pip:
        fast_hook = False

    # Stage 1: Scaffold storyboard and stage settings.
    print(f"[Director 1/5] Scaffolding storyboard & beats in {out_dir}...", flush=True)
    sb_path = out_dir / "storyboard.json"
    if not (series_item and sb_path.is_file()):
        scaf = scaffold_episode(
            script_text, out_dir, title=title, actor=actor, with_beats=True,
            max_chars_per_shot=max_chars_per_shot, overwrite=overwrite,
        )
        sb_path = Path(scaf["storyboard_path"])
    sb = json.loads(sb_path.read_text(encoding="utf-8"))
    if series_item:
        if is_real_pip and sb.get("presenter_voice") in (None, "personal_clone"):
            # Resumed queues can predate the language-specific voice setting.
            sb["presenter_voice"] = REAL_PIP_VOICES.copy()
        sb["episode_number"] = series_item["number"]
        sb["cover_subtitle"] = series_item["subtitle"]
        sb_path.write_text(json.dumps(sb, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    title_zh = sb["title"]
    title_en = sb.get("title_en", title_zh)

    # Attach idiomatic spoken English transcreation when `en` is requested
    active_langs = list(langs)
    if "en" in active_langs and not (series_item and all(s.get("narration_en") for s in sb["shots"])):
        en_pack = None
        if en_script_text:
            en_pack = _align_supplied_en_script(en_script_text, sb["shots"])
        elif use_llm:
            print("[Director 1/5] Transcreating natural spoken English via local structured LLM...", flush=True)
            en_pack = _transcreate_english_via_llm(title_zh, sb["shots"], cfg)

        if en_pack:
            title_en = en_pack["title_en"]
            sb["title_en"] = title_en
            sb["cover_title_en"] = title_en
            if en_pack.get("cover_subtitle_en"):
                sb["cover_subtitle_en"] = en_pack["cover_subtitle_en"]
            by_id = {s["id"]: s for s in en_pack["shots"]}
            for sh in sb["shots"]:
                en_sh = by_id.get(sh["id"])
                if en_sh:
                    sh["narration_en"] = en_sh["narration_en"]
                    sh["diagram_en"] = {
                        "kind": (sh.get("diagram_zh") or {}).get("kind", "flow"),
                        "motif": "generic",
                        "labels": [en_sh["label_en"]],
                        "icons": [],
                    }
            en_script_path = out_dir / "script_en.txt"
            en_raw = en_pack.get("raw_script_en") or (
                f"# {title_en}\n\n" + "\n\n".join(s["narration_en"] for s in en_pack["shots"]) + "\n"
            )
            en_script_path.write_text(en_raw, encoding="utf-8")
            try:
                sb["script_en"] = str(en_script_path.relative_to(configmod.PROJECT))
            except ValueError:
                sb["script_en"] = str(en_script_path)
            sb_path.write_text(json.dumps(sb, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        else:
            if active_langs == ["en"]:
                raise RuntimeError("英文转写不可用，请检查本地转写服务或提供英文稿")
            print("[Director 1/5] English transcreation unavailable offline; continuing with zh only.", flush=True)
            active_langs = [l for l in active_langs if l != "en"]

    # Ensure beats.py enables optional FAST_HOOK and bespoke 6-act MANIM_SKY_OVERLAY
    beats_path = out_dir / "robot2" / "beats.py"
    if beats_path.is_file() and not is_real_pip:
        b_txt = beats_path.read_text(encoding="utf-8")
        is_cycles = str(actor).lower() == "cycles_lakeside"
        sky_fps = 20 if is_cycles else 30
        sky_y = 265 if is_cycles else 385
        sky_h = 560 if is_cycles else 600
        sky_x, sky_w = 40, 1000
        overlay_entries = []
        for lg in (("zh", "en") if series_item else active_langs):
            overlay_entries.append(
                f'    "{lg}": {{"script": "robot2/manim_sky_{lg}.py", "scene": "SkyExplainFull", '
                f'"fps": {sky_fps}, "x": {sky_x}, "y": {sky_y}, "width": {sky_w}, "height": {sky_h}, "alpha": 1.0}},'
            )
        overlay_block = (
            f"THREE3D_PACE = {not is_cycles}\n"
            f"FAST_HOOK = {bool(fast_hook)}\n"
            "MANIM_AUTO = False\n"
            f"MANIM_DIAGRAM_FPS = {sky_fps}\n"
            "MANIM_SKY_OVERLAY = {\n"
            + "\n".join(overlay_entries)
            + "\n}"
        )
        if "MANIM_SKY_OVERLAY" not in b_txt:
            anchor = f"THREE3D_PACE = {not is_cycles}"
            if anchor in b_txt:
                b_txt = b_txt.replace(anchor, overlay_block, 1)
            elif "THREE3D_PACE = True" in b_txt:
                b_txt = b_txt.replace("THREE3D_PACE = True", overlay_block, 1)
            else:
                b_txt = b_txt + "\n" + overlay_block + "\n"
            beats_path.write_text(b_txt, encoding="utf-8")

    # Stage 2: TTS synthesis + Whisper timing alignment
    lang_flag = "all" if set(active_langs) == {"zh", "en"} else active_langs[0]
    print(f"[Director 2/5] Running TTS & Whisper alignment (lang={lang_flag}, tts={tts})...", flush=True)
    tts_res = _run_python_module("story.render", [str(out_dir), "--stills", "--lang", lang_flag, "--tts", tts])
    if tts_res.returncode != 0:
        raise RuntimeError(f"TTS stage failed ({tts_res.returncode}):\n{tts_res.stderr[-1200:] or tts_res.stdout[-1200:]}")
    if "zh" in active_langs:
        from . import voice_review
        voice_review.check(out_dir)

    # Stage 3: Semantic 6-Act manim_kit bilingual sky script synthesis
    manim_plans: dict[str, Any] = {}
    for lg in active_langs:
        tl_path = out_dir / ("timeline.json" if lg == "zh" else f"timeline_{lg}.json")
        tl_data = json.loads(tl_path.read_text(encoding="utf-8"))
        print(f"[Director 3/5] Generating semantic 6-act manim_kit sky script ({lg})...", flush=True)
        manim_plans[lg] = generate_manim_sky_script(
            out_dir,
            tl_data,
            lang=lg,
            title=title_zh if lg == "zh" else title_en,
            frameless=(str(actor).lower() in {"cycles_lakeside", "real_pip"}),
            content_first=is_real_pip,
        )

    # Stage 4: Automated --qa-frames visual self-check & self-healing loop
    qa_results: dict[str, Any] = {}
    for lg in active_langs:
        print(f"[Director 4/5] Running --qa-frames preflight & self-heal ({lg})...", flush=True)
        qa_results[lg] = run_qa_self_heal(out_dir, lg, actor=actor, max_attempts=2, use_llm_repair=use_llm)
        print(
            f"  QA ({lg}): {'PASS' if qa_results[lg]['ok'] else 'WARN'} "
            f"(attempts={qa_results[lg]['attempts']}, repairs={len(qa_results[lg]['repairs'])})",
            flush=True,
        )

    for lg, result in qa_results.items():
        if not result["ok"]:
            raise RuntimeError(f"{lg} 画面预检失败，详见 {result.get('report_path')}，{result['errors']}")

    # Stage 5: render, derivatives and a separate publishable copy.
    print(f"[Director 5/5] Rendering {actor} videos + derivatives (lang={lang_flag})...", flush=True)
    render_args = [
        str(out_dir),
        "--lang", lang_flag,
        "--actor", actor,
        *([] if is_real_pip else ["--render-mode", "fast3d"]),
        "--derivatives",
    ]
    if fast_hook:
        render_args.append("--fast-hook")
    else:
        render_args.append("--no-fast-hook")

    rend = _run_python_module("robotfilm.robot_story", render_args, env_extra={"VAGENT_SKIP_ANTIGRAVITY": "1"})
    if rend.returncode != 0:
        raise RuntimeError(f"{actor} render failed ({rend.returncode}):\n{rend.stderr[-1500:] or rend.stdout[-1500:]}")

    deriv_summaries: dict[str, dict[str, Any]] = {}
    for lg in active_langs:
        meta_p = out_dir / "robot2" / "derivatives" / f"highlight_meta_{lg}.json"
        if meta_p.is_file():
            try:
                deriv_summaries[lg] = json.loads(meta_p.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                pass

    if series_item:
        for other in {"zh", "en"} - set(active_langs):
            for parent in (out_dir / "robot2", out_dir):
                path = parent / "derivatives" / f"highlight_meta_{other}.json"
                if path.exists():
                    deriv_summaries[other] = json.loads(path.read_text())
                    break
    pub_path = write_publish_notes(out_dir, title_zh=title_zh, title_en=title_en, derivatives=deriv_summaries)

    movies: dict[str, Path] = {}
    for lg in active_langs:
        tag = "" if lg == "zh" else f"_{lg}"
        movie = out_dir / "robot2" / f"robot2{tag}_portrait.mp4"
        if not movie.is_file() or not movie.stat().st_size:
            raise RuntimeError(f"未找到本次渲染的成片 {movie}")
        movies[lg] = movie

    evolution = {}
    video_reviews: dict[str, dict[str, Any]] = {}
    # The parent review loop must rewatch a repaired render before it can be released.
    final_render = tts == "final" and os.environ.get("VAGENT_REVIEW_RENDER_ONLY") != "1"
    complete = final_render and set(active_langs) == set(langs)
    if complete and series_item is None:
        from ..qa.review_evidence import review_options
        from ..qa.video_review import ensure_video_review

        provider = review_options()["provider"]
        for lg, movie in movies.items():
            print(f"[Director 5.5] Checking full-MP4 review ({lg}, provider={provider})...", flush=True)
            vrep = ensure_video_review(
                out_dir, movie, lg,
                allow_model=use_llm,
                auto_fix=use_llm,
                agent_fix=use_llm and os.environ.get("VAGENT_VIDEO_REVIEW_AGENT_FIX") == "1",
                **review_options(),
            )
            video_reviews[lg] = {
                "status": vrep["status"],
                "ok": vrep["ok"],
                "provider": vrep["provider"],
                "rounds": len(vrep["rounds"]),
                "consecutive_clean_passes": vrep["consecutive_clean_passes"],
                "total_repairs": vrep.get("total_repairs", 0),
                "md_path": vrep["md_path"],
            }

    if final_render:
        from ..studio.production import observe

        for lg, movie in movies.items():
            summary = observe(out_dir, movie, lg, allow_model=use_llm)
            if summary:
                evolution[lg] = summary

    # Series delivery waits for all languages in the queue.
    deliveries = []
    final_dir = out_dir
    if series_item is None and complete:
        from ..delivery import archived_location, finalize

        deliveries = finalize(out_dir, movies=movies)
        final_dir = archived_location(out_dir)

    final_outputs = [
        str(final_dir / p.relative_to(out_dir)) if final_dir != out_dir else str(p)
        for p in movies.values()
    ]
    final_pub = (
        final_dir / pub_path.relative_to(out_dir) if final_dir != out_dir else pub_path
    )

    return {
        "folder": str(final_dir),
        "title_zh": title_zh,
        "title_en": title_en,
        "langs": active_langs,
        "fast_hook": bool(fast_hook),
        "manim_plans": manim_plans,
        "qa": qa_results,
        "video_review": video_reviews,
        "evolution": evolution,
        "outputs": final_outputs,
        "deliveries": [str(p) for p in deliveries],
        "derivatives": deriv_summaries,
        "publish_notes": str(final_pub),
        "archived": bool(deliveries),
        "elapsed_s": round(time.perf_counter() - t0, 2),
    }
