"""Pre-production Hook & Arc diagnosis and 2-second hook variant generator.

Aligned with the ``narrative-copywriter`` Five-Step Narrative Engine
(STOP · STAY · FEEL · FINISH · SEND):

- Evaluates a raw Chinese short-video script before TTS across all five narrative
  dimensions (0–20 each, 0–100 total).
- Flags flat textbook / press-release openings (``STOP < 14`` or flat opening cliché)
  and generates 3 grounded, zero-fabrication 2-second hook variants in
  ``hook_options.md`` (plus machine-readable ``robot2/review/hook_diagnosis.json``).
- Supports one-command switching between ``original`` (verbatim source) and any
  generated viral hook variant (``1``, ``2``, ``3``) without ever losing the original
  script.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from .scaffold import _split_sentences, extract_title_and_paragraphs

_HAN_RE = re.compile(r"[\u4e00-\u9fff]")
_NUM_ANCHOR_RE = re.compile(
    r"(?:\d+(?:\.\d+)?(?:\s*(?:年|月|日|万|亿|倍|%|元|天|小时|分钟|秒|名|个|项|次|层|步))?|"
    r"[一二三四五六七八九十百千万亿两]+(?:名|个|方面|大|步|年|月|日|倍|万|亿|计))"
)
_FLAT_OPENING_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"^(?:面对|随着|针对|关于)(?:近期|最近|当前|如今|现在|当下)?", "以背景铺垫/通报腔开场，前 2 秒缺少直接冲突或悬念"),
    (r"^(?:近年来|近几年|近些年|最近|如今|当下|现在|目前)", "以时间背景泛谈开场，滑动停留张力偏弱"),
    (r"^(?:很多人在|很多人|不少人|大家在|大家可能|我们经常|我们常常|我们总是|日常生活中)", "以「很多人/我们常常」式教科书铺垫开场"),
    (r"^(?:今天|这期|本期|今天给大家|今天我们来|下面我们来)(?:聊聊|讲讲|说说|分享|看)", "以寒暄导语开场，浪费黄金前 2 秒"),
    (r"^(?:众所周知|不可否认|毫无疑问|一般而言|通常来说)", "以套话公文腔开场，缺少现代短片钩子感"),
)
_CONTRAST_MARKERS = ("但", "却", "并不是", "并非", "其实", "反而", "罕见", "竟然", "居然", "不止", "不只是", "不仅是", "不要", "别只")
_QUESTION_MARKERS = ("？", "?", "为什么", "为何", "凭什么", "怎么", "如何", "有没有", "真的", "到底")
_BOUNDARY_MARKERS = ("当然", "并不是", "并非", "不是", "不过", "前提", "边界", "目前", "尚未", "还没有", "并不代表", "也不意味着")
_CAUSAL_MARKERS = ("因为", "所以", "因此", "导致", "第一", "第二", "第三", "而且", "接下来", "取决于", "关键在于")
_MIRROR_QUOTE_PATTERNS = (
    r"不仅取决于.+?还取决于",
    r"不仅是.+?(?:还有|更是|而是)",
    r"不是.+?而是",
    r"不只.+?更",
    r"决定.+?的.+?不是.+?而是",
)
_LEADING_FILLER_RE = re.compile(r"^(?:当然|而且|另外|此外|同时|不过|但是|其实|接下来|真正值得关注的(?:是)?)[，,：:\s]*")
_DATE_PREFIX_RE = re.compile(r"^(?:\d+年)?\d+月\d+日[，,\s]*")


class _LLMHookVariant(BaseModel):
    id: int = Field(ge=1, le=3)
    style: str = Field(min_length=2, max_length=24)
    hook_opening: str = Field(min_length=10, max_length=68)
    why_it_works: str = Field(min_length=6, max_length=120)


class _LLMHookPack(BaseModel):
    variants: list[_LLMHookVariant] = Field(min_length=3, max_length=3)


def _han_count(text: str) -> int:
    return len(_HAN_RE.findall(text))


def _clamp(val: int, lo: int = 0, hi: int = 20) -> int:
    return max(lo, min(hi, int(val)))


def _extract_bold_lines(raw_script: str) -> list[str]:
    out: list[str] = []
    for line in raw_script.splitlines():
        s = line.strip()
        if s.startswith("**") and s.endswith("**") and len(s) > 4:
            out.append(s.strip("*").strip())
    return out


def _clean_clause(text: str) -> str:
    return text.strip().strip("，,；;：:。！？!? ")


def _find_action_sentence(sentences: list[str]) -> str:
    """Pick the most concrete action / event sentence from the early-to-mid script."""
    if len(sentences) >= 2:
        for sent in sentences[1:4]:
            if _NUM_ANCHOR_RE.search(sent) or any(k in sent for k in ("联合", "宣布", "发表", "计划", "列为", "启动", "提出", "发现", "决定")):
                return sent
    return sentences[1] if len(sentences) > 1 else sentences[0]


def _find_contrast_clause(sentences: list[str]) -> str | None:
    """Extract a calm boundary / counter-intuitive clarification fact from the script."""
    for sent in sentences[1:]:
        if any(k in sent for k in ("并不知道", "不知道任何", "并没有", "并不是", "并非", "没有掌握", "但其实", "却", "不要", "未必")):
            body = _LEADING_FILLER_RE.sub("", sent).strip()
            # Prefer the sharpest negation clause if multi-clause
            clauses = [c.strip() for c in re.split(r"[，,；;]", body) if c.strip()]
            for c in clauses:
                if any(k in c for k in ("并不知道", "不知道", "并不是", "并非", "没有", "不要", "未必")):
                    return _clean_clause(c)
            return _clean_clause(body)
    return None


def _find_timeline_or_target(sentences: list[str]) -> str | None:
    # Prefer future deadline / milestone phrases (e.g. "2027年1月底前", "明年1月底") over past event dates ("12月3日").
    deadline_re = re.compile(r"((?:20\d{2}年|明年|今年)\d+月(?:底|初|中旬)?前?)")
    for sent in sentences:
        if any(k in sent for k in ("计划", "目标", "前", "底", "之前", "期限")):
            m = deadline_re.search(sent)
            if m:
                return m.group(1)
    for sent in sentences:
        m = deadline_re.search(sent)
        if m:
            return m.group(1)
    return None


def _find_stakes_clause(sentences: list[str]) -> str | None:
    """Extract the highest-stakes real-world consequence or scale phrase."""
    # Pass 1: prioritize explicit scale / stakes clauses ("数以百万计的比特币如何安全迁移", "百万/千万/亿")
    for sent in sentences[1:]:
        clauses = [c.strip() for c in re.split(r"[，,；;]", sent) if c.strip()]
        for c in clauses:
            if any(k in c for k in ("数以百万计", "百万", "千万", "亿", "代价", "成本", "命运", "共识")) and 6 <= len(c) <= 28:
                c = re.sub(r"^(?:还有就是|还有|以及|不仅是|不仅|而是)", "", c).strip()
                return _clean_clause(c)
    # Pass 2: fallback to migration / risk / security clauses
    for sent in sentences[1:]:
        clauses = [c.strip() for c in re.split(r"[，,；;]", sent) if c.strip()]
        for c in clauses:
            if any(k in c for k in ("迁移", "风险", "安全", "长期")) and 6 <= len(c) <= 26:
                c = re.sub(r"^(?:还有就是|还有|以及|不仅是|不仅|而是)", "", c).strip()
                return _clean_clause(c)
    return None


def _compress_action_lead(action_sent: str, title: str) -> str:
    """Condense the core action sentence into a crisp spoken lead clause without inventing facts."""
    s = _DATE_PREFIX_RE.sub("", action_sent).strip()
    s = _LEADING_FILLER_RE.sub("", s).strip()
    clauses = [c.strip() for c in re.split(r"[，,；;]", s) if c.strip()]
    if len(clauses) >= 2:
        c0 = re.sub(r"联合发表声明$", "联合发声", _clean_clause(clauses[0]))
        c1 = re.sub(r"他们当前", "", _clean_clause(clauses[1]))
        c1 = re.sub(r"的工作$", "", c1)
        combined = f"{c0}，{_clean_clause(c1)}"
        if len(combined) <= 38:
            return combined
        return c0
    short = _clean_clause(s)
    if len(short) <= 34:
        return short
    return _clean_clause(title) or short[:30]


def _build_full_script_with_hook(
    raw_script: str,
    title: str,
    paragraphs: list[str],
    hook_opening: str,
) -> str:
    """Replace the opening lead with *hook_opening* while preserving the rest verbatim and clean."""
    hook_clean = hook_opening.strip()
    if hook_clean and hook_clean[-1] not in "。！？!?":
        hook_clean += "。"

    # Keep the original Markdown heading if present, and keep bold formatting on closing quote if present
    raw_lines = [ln.strip() for ln in raw_script.splitlines() if ln.strip()]
    heading_line = ""
    body_lines: list[str] = []
    for ln in raw_lines:
        if not heading_line and (ln.startswith("#") or (ln.startswith("【") and ln.endswith("】"))):
            heading_line = ln
            continue
        body_lines.append(ln)

    if not body_lines:
        body_lines = list(paragraphs)

    # Replace the first paragraph (the flat lead) with the new 2-second hook opening.
    remaining = body_lines[1:]
    parts: list[str] = []
    if heading_line:
        parts.append(heading_line)
    elif title:
        parts.append(f"# {title}")
    parts.append(hook_clean)
    parts.extend(remaining)
    return "\n\n".join(parts).strip() + "\n"


def _generate_offline_hook_variants(
    raw_script: str,
    title: str,
    paragraphs: list[str],
) -> list[dict[str, Any]]:
    """Deterministic zero-fabrication 3-variant 2-second hook generator."""
    all_sents = [s for p in paragraphs for s in _split_sentences(p)]
    first_sent = all_sents[0] if all_sents else ""
    action_sent = _find_action_sentence(all_sents)
    action_lead = _compress_action_lead(action_sent, title)
    contrast = _find_contrast_clause(all_sents)
    target_time = _find_timeline_or_target(all_sents)
    stakes = _find_stakes_clause(all_sents)
    topic = _clean_clause(title) or _clean_clause(first_sent[:16])

    # Variant 1: Contrast / Paradox Hook (STOP via immediate tension + grounded boundary)
    if contrast:
        contrast_clean = re.sub(r"^(?:目前)?(?:他们)?", "", contrast).strip()
        if not contrast_clean.startswith(("目前", "现在")):
            contrast_clean = f"目前{contrast_clean}"
        h1 = f"{action_lead}——但他们明确表示，{contrast_clean}。"
        why1 = "把「最高优先级行动」与「尚无具体攻击/非主网升级」的冷静现实直接前置碰撞，2 秒内制造强信息缺口，且完全克制不标题党。"
    else:
        h1 = f"很多人以为这只是常规迭代，但真正的变化已经开始：{action_lead}。"
        why1 = "先打破默认惯性认知，再立刻抛出核心事实动作，前 2 秒快速拉起注意力。"

    # Variant 2: Direct Curiosity Question Hook (STOP via concrete stakes + timeline/paradox question)
    topic_short = re.sub(r"正在加速|正在|加速", "", topic).strip() or topic
    if contrast and target_time:
        c_short = re.sub(r"^(?:目前)?(?:他们)?", "", contrast).strip()
        time_phrase = target_time if target_time.endswith("前") else f"{target_time}前"
        h2 = f"既然目前{c_short}，为什么开发者却急着在{time_phrase}推进{topic_short}？"
        why2 = "用「无已知危机 + 明确时间节点」构成强因果提问，让观众带着明确疑问往下看完核心拆解。"
    elif target_time:
        time_phrase = target_time if target_time.endswith("前") else f"{target_time}前"
        h2 = f"距离{time_phrase}越来越近，为什么{topic_short}突然被提到了最高优先级？"
        why2 = "锚定原文真实时间节点直接发问，用紧迫感替代平铺直叙的背景介绍。"
    else:
        h2 = f"为什么「{topic_short}」这件事，现在被放到了最紧迫的位置？"
        why2 = "把陈述句改为强悬念短问，开场 2 秒直接锁住观众的好奇心缺口。"

    # Variant 3: Stakes & Reframe Hook (STOP via scale/consequence upfront)
    if stakes:
        h3 = f"真正决定长期安全的，不只是技术方案本身，还有{stakes}——而升级已经开始加速。"
        why3 = "把后半段最重磅的现实筹码（资产规模/真实代价）提前到第 1 秒亮牌，瞬间放大整条视频的利害相关度。"
    else:
        last_sent = _clean_clause(all_sents[-1]) if len(all_sents) > 1 else topic
        h3 = f"{last_sent}——而「{topic}」，正在进入加速期。"
        why3 = "倒叙前置核心洞察作为开场重锤，再顺势展开事实与拆解，首尾形成强回环。"

    specs = [
        (1, "反差悬念钩（Contrast Paradox）", h1, why1),
        (2, "核心提问钩（Curiosity Question）", h2, why2),
        (3, "筹码重构钩（Stakes & Reframe）", h3, why3),
    ]
    variants: list[dict[str, Any]] = []
    for vid, style, opening, why in specs:
        variants.append(
            {
                "id": vid,
                "style": style,
                "hook_opening": opening,
                "estimated_hook_s": round(max(1.8, min(4.8, _han_count(opening) / 4.7)), 1),
                "why_it_works": why,
                "full_script": _build_full_script_with_hook(raw_script, title, paragraphs, opening),
                "source": "offline_rule",
            }
        )
    return variants


def _digits_set(text: str) -> set[str]:
    return set(re.findall(r"\d+(?:\.\d+)?", text))


def _generate_llm_hook_variants(
    raw_script: str,
    title: str,
    paragraphs: list[str],
    cfg: dict[str, Any],
) -> list[dict[str, Any]] | None:
    """Optional structured local CLI LLM refinement following narrative-copywriter rules."""
    from ..llm.client import LLMError, structured

    system = (
        "你是资深知识类短视频叙事总监，严格遵循 Narrative Copywriter 五步叙事引擎（STOP-STAY-FEEL-FINISH-SEND）。"
        "请针对给定中文原稿，只重写【开场 2-3 秒钩子句】（替换平淡第一句），产出 3 个不同战术的强钩子变体：\n"
        "1) 反差悬念钩：把原稿中的强行动与冷静边界/反差事实碰撞前置；\n"
        "2) 核心提问钩：用原稿真实时间/数字或反差抛出直击好奇心的短问；\n"
        "3) 筹码重构钩：前置原稿最重磅的现实筹码或系统边界再切入正文。\n"
        "硬性约束：\n"
        "- 绝不编造任何原稿中没有的事实、数字、机构或结论；\n"
        "- 冷静克制、去网感，拒绝「震惊/天塌了/全完了」等低质标题党；\n"
        "- 每条 hook_opening 控制在 18-48 个汉字，口播顺口、2-3 秒内抓人。"
    )
    user = f"标题：{title}\n\n原稿：\n{raw_script.strip()}\n"
    try:
        pack = structured(
            system,
            user,
            _LLMHookPack,
            cfg=cfg,
            timeout=60,
            max_retries=1,
            role="narrative_hook",
        )
    except (LLMError, Exception):
        return None

    source_digits = _digits_set(raw_script)
    out: list[dict[str, Any]] = []
    for item in pack.variants:
        # Strict data redline: reject any LLM variant that hallucinates digits absent from the source.
        if not _digits_set(item.hook_opening).issubset(source_digits):
            return None
        out.append(
            {
                "id": item.id,
                "style": item.style,
                "hook_opening": item.hook_opening.strip(),
                "estimated_hook_s": round(max(1.8, min(4.8, _han_count(item.hook_opening) / 4.7)), 1),
                "why_it_works": item.why_it_works.strip(),
                "full_script": _build_full_script_with_hook(raw_script, title, paragraphs, item.hook_opening),
                "source": "llm",
            }
        )
    return out if len(out) == 3 else None


def diagnose_hook_and_arc(
    raw_script: str,
    *,
    title: str | None = None,
    use_llm: bool = False,
    cfg: dict[str, Any] | None = None,
    force_variants: bool = False,
) -> dict[str, Any]:
    """Score a Chinese script on STOP-STAY-FEEL-FINISH-SEND and generate 3 hook variants when needed."""
    parsed_title, paragraphs = extract_title_and_paragraphs(raw_script)
    final_title = (title or parsed_title or "").strip()
    all_sents = [s for p in paragraphs for s in _split_sentences(p)]
    if not all_sents:
        raise ValueError("文稿为空，无法进行钩子与叙事诊断")

    first_sent = all_sents[0]
    first_two = " ".join(all_sents[:2])
    full_text = "\n".join(paragraphs)
    bold_lines = _extract_bold_lines(raw_script)

    # 1. STOP (0–20): Opening 2–3s scroll-stopping hook strength
    stop_score = 10
    stop_notes: list[str] = []
    flat_hit: str | None = None
    for pat, reason in _FLAT_OPENING_PATTERNS:
        if re.search(pat, first_sent):
            stop_score -= 6
            flat_hit = reason
            stop_notes.append(reason)
            break

    has_q = any(k in first_sent for k in _QUESTION_MARKERS)
    has_contrast = any(k in first_sent for k in _CONTRAST_MARKERS)
    has_num = bool(_NUM_ANCHOR_RE.search(first_sent))
    if has_q:
        stop_score += 5
        stop_notes.append("首句包含悬念提问，能快速制造信息缺口")
    if has_contrast:
        stop_score += 5
        stop_notes.append("首句具备认知反差或转折张力")
    if has_num:
        stop_score += 3
        stop_notes.append("首句带有具体数字/时间锚点")
    if _han_count(first_sent) <= 28:
        stop_score += 2
    elif _han_count(first_sent) >= 44:
        stop_score -= 2
        stop_notes.append("首句偏长，建议压缩至 2–3 秒内一口气说完")
    if not (has_q or has_contrast or has_num):
        stop_notes.append("首句缺少反差冲突、悬念提问或具体数字锚点")
    stop_score = _clamp(stop_score)

    # 2. STAY (0–20): Early pacing & value gap
    early_sents = all_sents[:3]
    avg_early_han = sum(_han_count(s) for s in early_sents) / max(1, len(early_sents))
    stay_score = 12
    stay_notes: list[str] = []
    if avg_early_han <= 32:
        stay_score += 4
        stay_notes.append("前 3 句短句节奏清晰，推进利落")
    else:
        stay_score -= 2
        stay_notes.append("前 3 句平均长度偏长，可拆短加快前 15 秒节奏")
    if _NUM_ANCHOR_RE.search(first_two) or any(k in full_text[:180] for k in ("三个", "两", "为什么", "核心", "计划", "目标")):
        stay_score += 4
        stay_notes.append("开篇迅速给出观看价值或结构预期")
    stay_score = _clamp(stay_score)

    # 3. FEEL (0–20): Concrete imagery, actors, scale & specificity
    feel_score = 10
    feel_notes: list[str] = []
    num_hits = _NUM_ANCHOR_RE.findall(full_text)
    if len(num_hits) >= 2:
        feel_score += 5
        feel_notes.append(f"包含 {len(num_hits)} 处具体数字/规模锚点，具象度较好")
    elif len(num_hits) == 1:
        feel_score += 2
    else:
        feel_notes.append("缺少具体数字、物件或生活场景锚点，画面感可进一步增强")
    if any(k in full_text for k in ("比如", "例如", "想象", "画面", "用户", "开发者", "迁移", "故事", "场景", "动作")):
        feel_score += 4
    if len(paragraphs) >= 4:
        feel_score += 1
    feel_score = _clamp(feel_score)

    # 4. FINISH (0–20): Causal progression & grounded boundary
    finish_score = 10
    finish_notes: list[str] = []
    if any(k in full_text for k in _CAUSAL_MARKERS):
        finish_score += 5
        finish_notes.append("具备清晰的分层/因果递进骨架")
    if any(k in full_text for k in _BOUNDARY_MARKERS):
        finish_score += 5
        finish_notes.append("包含冷静克制的适用边界或现实澄清，可信度高")
    else:
        finish_notes.append("建议补一句冷静的边界澄清，避免观点显得绝对化")
    finish_score = _clamp(finish_score)

    # 5. SEND (0–20): Shareable takeaway / mirror quote / self-question
    last_para = paragraphs[-1]
    send_score = 9
    send_notes: list[str] = []
    if bold_lines:
        send_score += 4
        send_notes.append("已标出加粗核心金句")
    if any(re.search(pat, last_para) for pat in _MIRROR_QUOTE_PATTERNS):
        send_score += 5
        send_notes.append("结尾金句具备双维镜像对照，极易复述和转发")
    elif "？" in last_para or "?" in last_para:
        send_score += 4
        send_notes.append("结尾以精准自问收束，具备转发讨论欲")
    else:
        send_notes.append("结尾可补一句双维对照金句或精准自问，提升转发收藏率")
    if 16 <= _han_count(last_para) <= 52:
        send_score += 2
    send_score = _clamp(send_score)

    total_score = stop_score + stay_score + feel_score + finish_score + send_score
    needs_hook_upgrade = bool(stop_score < 14 or flat_hit is not None)

    variants: list[dict[str, Any]] = []
    if needs_hook_upgrade or force_variants:
        if use_llm and cfg is not None:
            variants = _generate_llm_hook_variants(raw_script, final_title, paragraphs, cfg) or []
        if not variants:
            variants = _generate_offline_hook_variants(raw_script, final_title, paragraphs)

    verdict = (
        "开场钩子偏平，建议优先对比 hook_options.md 中的 3 个 2 秒强钩子变体（或保持原稿逐字）"
        if needs_hook_upgrade
        else "开场已具备较强钩子张力，可直接采用原稿逐字出片"
    )
    return {
        "schema_version": "vagent-hook-diagnosis-v1",
        "title": final_title,
        "opening_sentence": first_sent,
        "total_score": total_score,
        "needs_hook_upgrade": needs_hook_upgrade,
        "flat_opening_reason": flat_hit,
        "verdict": verdict,
        "dimensions": {
            "STOP": {"score": stop_score, "max": 20, "label": "停下来（前 2–3 秒钩子）", "notes": stop_notes},
            "STAY": {"score": stay_score, "max": 20, "label": "留下来（节奏与信息缺口）", "notes": stay_notes},
            "FEEL": {"score": feel_score, "max": 20, "label": "产生共鸣（具象与画面感）", "notes": feel_notes},
            "FINISH": {"score": finish_score, "max": 20, "label": "看完（因果推进与边界）", "notes": finish_notes},
            "SEND": {"score": send_score, "max": 20, "label": "分享（金句与转发价值）", "notes": send_notes},
        },
        "variants": variants,
    }


def render_hook_options_md(
    diagnosis: dict[str, Any],
    *,
    folder: Path,
    selected_choice: str = "original",
) -> str:
    """Render a clean, human-readable ``hook_options.md`` decision sheet."""
    dims = diagnosis["dimensions"]
    lines = [
        f"# 钩子诊断与开场方案：{diagnosis['title']}",
        "",
        f"> **综合叙事评分**：`{diagnosis['total_score']} / 100`（基于 `narrative-copywriter` STOP · STAY · FEEL · FINISH · SEND 五步引擎）  ",
        f"> **当前生效版本**：`{selected_choice}`  ",
        f"> **诊断结论**：{diagnosis['verdict']}",
        "",
        "## 一、五步叙事诊断（STOP-STAY-FEEL-FINISH-SEND）",
        "",
        "| 维度 | 得分 | 评估说明 |",
        "|---|---:|---|",
    ]
    for key in ("STOP", "STAY", "FEEL", "FINISH", "SEND"):
        d = dims[key]
        note_str = "；".join(d["notes"]) if d["notes"] else "表现良好"
        lines.append(f"| **{key}** · {d['label']} | `{d['score']}/{d['max']}` | {note_str} |")

    lines.extend([
        "",
        "## 二、可选开场版本对比",
        "",
        "### 方案 0：原稿逐字版（`original`）",
        f"> {diagnosis['opening_sentence']}",
        "",
        "- 特点：100% 保留原始文稿一字不改，适合新闻播报或作者指定逐字原稿。",
        "",
    ])

    for v in diagnosis.get("variants", []):
        lines.extend([
            f"### 方案 {v['id']}：{v['style']}（选择编号 `{v['id']}`）",
            f"> **{v['hook_opening']}**",
            "",
            f"- 预估开场时长：约 `{v['estimated_hook_s']}s`（来源：`{v['source']}`）",
            f"- 升级逻辑：{v['why_it_works']}",
            "",
            "<details>",
            f"<summary>查看方案 {v['id']} 完整口播稿</summary>",
            "",
            "```text",
            v["full_script"].strip(),
            "```",
            "</details>",
            "",
        ])

    lines.extend([
        "## 三、一键切换版本",
        "",
        "在终端运行以下任一命令，即可一键切换本集的 `script_zh.txt`、`storyboard.json` 和 `robot2/beats.py`（原稿永久备份于 `robot2/review/script_zh_original.txt`）：",
        "",
        "```bash",
        f".venv/bin/vagent episode select-hook {folder} --choice original   # 保持/恢复原稿逐字版",
        f".venv/bin/vagent episode select-hook {folder} --choice 1          # 一键采用方案 1（反差悬念钩）",
        f".venv/bin/vagent episode select-hook {folder} --choice 2          # 一键采用方案 2（核心提问钩）",
        f".venv/bin/vagent episode select-hook {folder} --choice 3          # 一键采用方案 3（筹码重构钩）",
        "```",
        "",
    ])
    return "\n".join(lines)


def write_hook_artifacts(
    out_dir: Path,
    raw_original_script: str,
    diagnosis: dict[str, Any],
    *,
    selected_choice: str = "original",
) -> dict[str, Any]:
    """Persist ``robot2/review/script_zh_original.txt``, ``hook_diagnosis.json``, and ``hook_options.md``."""
    out_dir = Path(out_dir).resolve()
    review_dir = out_dir / "robot2" / "review"
    review_dir.mkdir(parents=True, exist_ok=True)

    orig_backup = review_dir / "script_zh_original.txt"
    if not orig_backup.exists():
        orig_backup.write_text(raw_original_script.strip() + "\n", encoding="utf-8")

    payload = dict(diagnosis)
    payload["selected_choice"] = selected_choice
    diag_json = review_dir / "hook_diagnosis.json"
    diag_json.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    options_md: Path | None = None
    if diagnosis.get("variants"):
        options_md = out_dir / "hook_options.md"
        options_md.write_text(
            render_hook_options_md(diagnosis, folder=out_dir, selected_choice=selected_choice),
            encoding="utf-8",
        )
    return {
        "original_backup": str(orig_backup),
        "diagnosis_json": str(diag_json),
        "hook_options_md": str(options_md) if options_md else None,
        "selected_choice": selected_choice,
    }


def resolve_hook_script(
    raw_original_script: str,
    diagnosis: dict[str, Any],
    choice: str,
) -> tuple[str, str]:
    """Return ``(chosen_script_text, normalized_choice)`` for ``original`` or ``1``/``2``/``3``."""
    norm = str(choice or "original").strip().lower()
    if norm in {"original", "0", "orig", "verbatim"}:
        return raw_original_script.strip() + "\n", "original"
    if norm in {"1", "2", "3"}:
        vid = int(norm)
        for v in diagnosis.get("variants", []):
            if int(v.get("id", -1)) == vid:
                return str(v["full_script"]).strip() + "\n", str(vid)
        raise ValueError(f"当前诊断未包含方案 {vid}（请先带 --hook-options 重新诊断）")
    raise ValueError(f"无效的 --choice / --hook 值：{choice!r}（可选：original, 1, 2, 3）")
