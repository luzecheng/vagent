"""VLM Aesthetic Critic & Targeted Auto-Repair Engine for Vagent `--qa-frames` Preflight.

Evaluates rendered QA contact sheets (`qa_grid_<lang>.png`) + key act/transition frames
across 5 hard Art-Director metrics (0–100, pass threshold 85):
  1. hook_punch          — First 2-second visual impact & focal salience
  2. typography_hygiene  — Word wrapping, orphan prevention, margins, contrast (kills broken EN/ZH wraps)
  3. visual_entropy      — Consecutive frame visual delta & anti-4s-dead-screen check
  4. layer_harmony       — 3-layer separation (Sky Diagram / 3D Host / Captions)
  5. metaphor_fidelity   — Semantic isomorphism of visuals vs narration (not generic labels)

Supports live multimodal VLM backends (Gemini Vision, OpenAI Vision, local Ollama Vision,
offline reviewed JSON) fused with a grounded deterministic CV + typography + semantics
evaluator so every `--qa-frames` run gets reliable Art-Director scoring even offline.
Acts or metrics below 85 produce exact targeted suggestions and optional `--auto-repair`.
"""
from __future__ import annotations

import base64
import json
import math
import os
import re
import shutil
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

AESTHETIC_PASS_THRESHOLD = 85

AESTHETIC_METRICS: tuple[str, ...] = (
    "hook_punch",
    "typography_hygiene",
    "visual_entropy",
    "layer_harmony",
    "metaphor_fidelity",
)

METRIC_LABELS_ZH: dict[str, str] = {
    "hook_punch": "Hook Punch（前2秒视觉冲击力）",
    "typography_hygiene": "Typography Hygiene（排版/断词/对比度）",
    "visual_entropy": "Visual Entropy（画面变化度/防死寂）",
    "layer_harmony": "Layer Harmony（三层视觉优先级）",
    "metaphor_fidelity": "Metaphor Fidelity（图解语义同构度）",
}

_RE_BROKEN_HYPHEN = re.compile(r"[A-Za-z]{2,}-\s*\n?\s*[A-Za-z]{2,}")
_RE_EN_WORD = re.compile(r"[A-Za-z]+(?:['’-][A-Za-z]+)?")
_RE_FACT_DATE = re.compile(r"(?:20\d{2}年\d{1,2}月|\d{1,2}月\d{1,2}日|明年\d{1,2}月|\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{1,4}\b)", re.I)
_RE_CONTRAST = re.compile(r"并不是|而非|而不是|但|其实|相反|vs\.?|not\s+a|instead\s+of|however", re.I)


def _clamp_score(val: float) -> int:
    return int(round(max(0.0, min(100.0, float(val)))))


def _load_rgb(path: Path, max_w: int = 540) -> np.ndarray | None:
    if not path or not path.is_file():
        return None
    try:
        im = Image.open(path).convert("RGB")
        if im.width > max_w:
            nh = max(1, int(round(im.height * (max_w / im.width))))
            im = im.resize((max_w, nh), Image.Resampling.BILINEAR)
        return np.asarray(im, dtype=np.float32) / 255.0
    except OSError:
        return None


def _luminance(rgb: np.ndarray) -> np.ndarray:
    return 0.2126 * rgb[..., 0] + 0.7152 * rgb[..., 1] + 0.0722 * rgb[..., 2]


def _edge_energy(lum: np.ndarray) -> float:
    gx = np.abs(np.diff(lum, axis=1))
    gy = np.abs(np.diff(lum, axis=0))
    return float(0.5 * (np.mean(gx) + np.mean(gy)))


def _detect_orphan_wrap(text_s: str, max_chars_per_line: int = 16) -> tuple[bool, str | None]:
    """Detect awkward 1-char CJK orphan wraps or 1-short-word English wraps / broken hyphenation."""
    s = (text_s or "").strip()
    if not s:
        return False, None
    if _RE_BROKEN_HYPHEN.search(s):
        return True, f"检测到疑似英文断词连字符：'{s[:32]}'"
    lines = [ln.strip() for ln in s.splitlines() if ln.strip()]
    if len(lines) >= 2:
        last = lines[-1]
        if any("\u4e00" <= ch <= "\u9fff" for ch in last) and len(re.sub(r"[，。！？、,.!?\s]", "", last)) == 1:
            return True, f"末行出现中文单字孤行：'{last}'"
        if not any("\u4e00" <= ch <= "\u9fff" for ch in last) and len(last.split()) == 1 and len(last) <= 6:
            return True, f"末行出现英文单词孤行：'{last}'"
    # Check single-line overflow prone to orphan wrap at headline scale
    clean_cjk = re.sub(r"[\s·•\-—,:：]", "", s)
    if any("\u4e00" <= ch <= "\u9fff" for ch in clean_cjk):
        if max_chars_per_line < len(clean_cjk) <= max_chars_per_line + 2:
            return True, f"标题/副标题长度({len(clean_cjk)}字)刚好超出单行上限({max_chars_per_line}字)，易产生1-2字孤行：'{s}'"
    else:
        words = s.split()
        if len(words) >= 4 and len(s) > max_chars_per_line * 2 and len(words[-1]) <= 4:
            return True, f"英文标题尾词过短易成孤行：'{words[-1]}' in '{s}'"
    return False, None


def _parse_beats_flags(beats_path: Path) -> dict[str, Any]:
    """Read safe static feature flags from robot2/beats.py without executing arbitrary code."""
    if not beats_path.is_file():
        return {}
    src = beats_path.read_text(encoding="utf-8", errors="ignore")
    flags: dict[str, Any] = {
        "has_hero_broll": "HERO_BROLL" in src and not re.search(r"HERO_BROLL\s*=\s*(?:None|\[\])", src),
        "has_evidence_cards": "EVIDENCE_CARDS" in src and not re.search(r"EVIDENCE_CARDS\s*=\s*(?:None|\{\})", src),
        "has_hf_sky": bool(re.search(r'["\']engine["\']\s*:\s*["\']hyperframes["\']', src)),
        "has_manim_sky": bool(re.search(r"MANIM_SKY_OVERLAY\s*=\s*\{", src)),
        "has_holo_split": "holo_split" in src,
        "has_ted_closeup": "ted_closeup" in src,
        "fast_hook": bool(re.search(r"FAST_HOOK\s*=\s*True", src)),
        "layout_modes": bool(re.search(r"THREE3D_LAYOUT_MODES\s*=\s*True", src)),
        "kinetic_captions": bool(re.search(r"KINETIC_CAPTIONS\s*=\s*True", src)),
        "room_tone": bool(re.search(r"ROOM_TONE\s*=\s*(?:True|['\"][a-z_]+['\"])", src)),
    }
    m_theme = re.search(r'THREE3D_WORLD_THEME\s*=\s*["\']([a-z_]+)["\']', src)
    flags["world_theme"] = m_theme.group(1) if m_theme else "auto"
    m_hl = re.search(r'["\']headline["\']\s*:\s*["\']([^"\']+)["\']', src)
    if m_hl:
        flags["hero_headline"] = m_hl.group(1)
    m_sub = re.search(r'["\']subtitle["\']\s*:\s*["\']([^"\']+)["\']', src)
    if m_sub:
        flags["hero_subtitle"] = m_sub.group(1)
    return flags


def evaluate_deterministic_aesthetic(
    folder: Path,
    lang: str,
    frame_records: list[dict[str, Any]],
    *,
    preflight_report: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Compute grounded pixel + typography + semantic baseline scores across all 5 metrics (0–100)."""
    folder = Path(folder)
    tl_path = folder / ("timeline_en.json" if lang == "en" else "timeline.json")
    sb_path = folder / "storyboard.json"
    beats_path = folder / "robot2" / "beats.py"

    tl = json.loads(tl_path.read_text(encoding="utf-8")) if tl_path.is_file() else {}
    sb = json.loads(sb_path.read_text(encoding="utf-8")) if sb_path.is_file() else {}
    beats_flags = _parse_beats_flags(beats_path)
    shots = tl.get("shots") or sb.get("shots") or []
    preflight = preflight_report or {}

    loaded_frames: list[tuple[dict[str, Any], np.ndarray]] = []
    for rec in frame_records:
        arr = _load_rgb(Path(str(rec.get("path", ""))))
        if arr is not None:
            loaded_frames.append((rec, arr))

    issues: list[dict[str, Any]] = []
    suggestions: list[dict[str, Any]] = []
    act_scores: list[dict[str, Any]] = []

    # ── 1. Hook Punch (0–100) ──
    hook_score = 74.0
    if beats_flags.get("fast_hook"):
        hook_score += 8.0
    if beats_flags.get("has_hero_broll"):
        hook_score += 12.0
    if loaded_frames:
        _, f0 = loaded_frames[0]
        lum0 = _luminance(f0)
        dyn_range = float(np.percentile(lum0, 98) - np.percentile(lum0, 5))
        edge0 = _edge_energy(lum0)
        # Upper-middle focal energy (where hook title / hero visual lives)
        h0 = lum0.shape[0]
        focal_peak = float(np.percentile(lum0[int(h0 * 0.12):int(h0 * 0.62)], 97))
        if dyn_range >= 0.55 and focal_peak >= 0.58:
            hook_score += 6.0
        elif dyn_range < 0.30 or focal_peak < 0.32:
            hook_score -= 16.0
            issues.append({
                "metric": "hook_punch",
                "act": "opening",
                "severity": "high",
                "message": f"开场首帧对比度偏低(dyn={dyn_range:.2f}, focal={focal_peak:.2f})，前2秒缺乏视觉爆点。",
            })
            suggestions.append({
                "metric": "hook_punch",
                "action": "enable_fast_hook_or_hero_broll",
                "detail": "在 robot2/beats.py 开启 FAST_HOOK = True 并配置 4 秒 HERO_BROLL 开场英雄镜头 + 确定性大字。",
            })
        if edge0 < 0.008:
            hook_score -= 10.0
    else:
        hook_score -= 8.0
    if not beats_flags.get("fast_hook") and not beats_flags.get("has_hero_broll"):
        issues.append({
            "metric": "hook_punch",
            "act": "opening",
            "severity": "medium",
            "message": "未启用 FAST_HOOK 或 4 秒 HERO_BROLL 开场钩子，前2秒可能节奏偏慢。",
        })
        suggestions.append({
            "metric": "hook_punch",
            "action": "enable_fast_hook",
            "detail": "开启 FAST_HOOK = True（0.3s 极速入声）或接入 4 秒 HERO_BROLL 视觉爆破开场。",
        })
    hook_score_i = _clamp_score(hook_score)

    # ── 2. Typography Hygiene (0–100) ──
    typo_score = 92.0
    if beats_flags.get("kinetic_captions") or bool(tl.get("sentences")):
        typo_score += 4.0

    # Check cover title, hero headline/subtitle, and storyboard subtitles for orphan wraps / broken English words
    title_key = "cover_title_en" if lang == "en" else "cover_title"
    sub_key = "cover_subtitle_en" if lang == "en" else "cover_subtitle"
    cover_title = str(sb.get(title_key) or sb.get("title") or "")
    cover_sub = str(sb.get(sub_key) or "")
    for field_name, txt, max_c in (
        ("cover_title", cover_title, 12 if lang == "zh" else 22),
        ("cover_subtitle", cover_sub, 22 if lang == "zh" else 34),
        ("hero_headline", str(beats_flags.get("hero_headline") or ""), 11 if lang == "zh" else 20),
        ("hero_subtitle", str(beats_flags.get("hero_subtitle") or ""), 20 if lang == "zh" else 32),
    ):
        bad, reason = _detect_orphan_wrap(txt, max_chars_per_line=max_c)
        if bad and reason:
            typo_score -= 9.0
            issues.append({
                "metric": "typography_hygiene",
                "act": "typography",
                "severity": "medium",
                "message": f"[{field_name}] {reason}",
            })
            suggestions.append({
                "metric": "typography_hygiene",
                "action": f"tighten_{field_name}",
                "detail": f"精简 {field_name} 字数或显式换行，避免出现孤字/英文断词。",
            })

    # Inspect subtitle cues for English broken words or excessive single-cue length
    orphan_subs = 0
    for sh in shots:
        for sub in sh.get("subs") or []:
            stxt = str(sub.get("text") or "")
            if _RE_BROKEN_HYPHEN.search(stxt):
                orphan_subs += 1
            elif lang == "en" and len(stxt.split()) > 14:
                orphan_subs += 1
            elif lang == "zh" and len(stxt) > 26:
                orphan_subs += 1
    if orphan_subs:
        typo_score -= min(18.0, orphan_subs * 4.5)
        issues.append({
            "metric": "typography_hygiene",
            "act": "captions",
            "severity": "medium",
            "message": f"发现 {orphan_subs} 条字幕超长或含疑似英文断词，易导致多行拥挤。",
        })
        suggestions.append({
            "metric": "typography_hygiene",
            "action": "tighten_caption_wrap",
            "detail": "将超过 22 字(中)/12 词(英)的字幕拆分为短句，保持无底框静态清晰排版。",
        })

    # Pixel-level edge clipping & caption-band contrast check across rendered frames
    clip_hits = 0
    low_contrast_hits = 0
    for rec, arr in loaded_frames:
        lum = _luminance(arr)
        h, w = lum.shape
        # Check sharp bright text touching extreme left/right 2.5% edges (distinct from a uniform bright/cream backdrop)
        sub_band = lum[int(h * 0.72):int(h * 0.90), :]
        if sub_band.size > 0:
            bg_med = float(np.median(sub_band))
            edge_l = float(np.percentile(sub_band[:, :max(2, int(w * 0.025))], 98))
            edge_r = float(np.percentile(sub_band[:, -max(2, int(w * 0.025)):], 98))
            if (edge_l > 0.78 and (edge_l - bg_med) > 0.30) or (edge_r > 0.78 and (edge_r - bg_med) > 0.30):
                clip_hits += 1
            # Contrast check if bright subtitle pixels exist in band
            p99 = float(np.percentile(sub_band, 99.2))
            p25 = float(np.percentile(sub_band, 25))
            if p99 > 0.55 and bg_med < 0.70 and (p99 - p25) < 0.32:
                low_contrast_hits += 1
    if clip_hits:
        typo_score -= min(20.0, clip_hits * 7.0)
        issues.append({
            "metric": "typography_hygiene",
            "act": "captions",
            "severity": "high",
            "message": f"{clip_hits} 张关键帧字幕贴近左右边缘(<2.5%安全区)，存在裁切风险。",
        })
        suggestions.append({
            "metric": "typography_hygiene",
            "action": "narrow_subtitle_width",
            "detail": "在 robot2/beats.py 将 SUBTITLE_WIDTH 收紧至 0.80 以下确保左右留白安全。",
        })
    if low_contrast_hits:
        typo_score -= min(14.0, low_contrast_hits * 5.0)
        issues.append({
            "metric": "typography_hygiene",
            "act": "captions",
            "severity": "medium",
            "message": f"{low_contrast_hits} 张关键帧字幕区对比度偏低，建议增强磨砂胶囊或浮雕描边。",
        })

    for err in preflight.get("errors") or []:
        if err.get("code") in {"COVER_CLIP", "SUBTITLE_CLIP"}:
            typo_score -= 15.0
    typo_score_i = _clamp_score(typo_score)

    # ── 3. Visual Entropy (0–100, anti-4s-dead-screen) ──
    entropy_score = 84.0
    if beats_flags.get("layout_modes"):
        entropy_score += 6.0
    if beats_flags.get("has_holo_split") or beats_flags.get("has_evidence_cards"):
        entropy_score += 5.0
    if beats_flags.get("has_hf_sky") or beats_flags.get("has_manim_sky"):
        entropy_score += 4.0

    low_delta_pairs = 0
    deltas: list[float] = []
    for (rec_a, arr_a), (rec_b, arr_b) in zip(loaded_frames[:-1], loaded_frames[1:]):
        if arr_a.shape == arr_b.shape:
            mad = float(np.mean(np.abs(arr_a - arr_b)))
            deltas.append(mad)
            dt = abs(float(rec_b.get("time", 0.0)) - float(rec_a.get("time", 0.0)))
            if mad < 0.018 and dt >= 3.8:
                low_delta_pairs += 1
                issues.append({
                    "metric": "visual_entropy",
                    "act": f"{rec_a.get('label','')}->{rec_b.get('label','')}",
                    "severity": "high",
                    "message": f"连续 {dt:.1f}s 画面像素变化极低(MAD={mad:.3f})，疑似死寂画面风险。",
                })
    if low_delta_pairs:
        entropy_score -= min(28.0, low_delta_pairs * 12.0)
        suggestions.append({
            "metric": "visual_entropy",
            "action": "inject_layout_rhythm",
            "detail": "启用 THREE3D_LAYOUT_MODES = True，并在超过 4 秒的静止幕切换 holo_split / ted_closeup 或插入动效阶段。",
        })
    elif deltas and float(np.mean(deltas)) >= 0.07:
        entropy_score += 4.0
    entropy_score_i = _clamp_score(entropy_score)

    # ── 4. Layer Harmony (0–100: Sky / Host / Captions separation) ──
    harmony_score = 90.0
    if beats_flags.get("layout_modes") and beats_flags.get("has_hf_sky"):
        harmony_score += 4.0
    for err in preflight.get("errors") or []:
        if err.get("code") in {"SKY_DEGRADED", "SKY_LAYOUT"}:
            harmony_score -= 16.0
            issues.append({
                "metric": "layer_harmony",
                "act": "sky_stage",
                "severity": "high",
                "message": f"预检门禁告警 [{err.get('code')}]: {err.get('message')}",
            })
            suggestions.append({
                "metric": "layer_harmony",
                "action": "fix_sky_layer_bounds",
                "detail": "调整 SKY_OVERLAY 垂直位置 y ∈ [240, 310] 并确保 Mode A/D 期间自动隐藏 2D 天空舞台。",
            })
    # Check visual clarity between sky band (14%-47%), robot band (48%-74%), and caption band (75%-90%)
    cluttered_frames = 0
    for rec, arr in loaded_frames:
        lum = _luminance(arr)
        h = lum.shape[0]
        # Seam strip right between sky stage and robot head (46%-51%) should not be overcrowded bright clutter
        seam = lum[int(h * 0.46):int(h * 0.51), :]
        if seam.size > 0 and float(np.mean(seam > 0.75)) > 0.42:
            cluttered_frames += 1
    if cluttered_frames >= max(2, len(loaded_frames) // 2):
        harmony_score -= 10.0
        issues.append({
            "metric": "layer_harmony",
            "act": "stage_seam",
            "severity": "medium",
            "message": f"{cluttered_frames} 张帧在天空舞台与角色头部接缝区(46%-51%)高光拥挤，三层主次可更清晰。",
        })
        suggestions.append({
            "metric": "layer_harmony",
            "action": "adjust_sky_y_clearance",
            "detail": "将 SKY_OVERLAY 的 y 上移 20–30px 或降低背景亮度，拉开舞台图解与前景机器人的呼吸空间。",
        })
    harmony_score_i = _clamp_score(harmony_score)

    # ── 5. Metaphor Fidelity (0–100: semantic isomorphism vs generic labels) ──
    metaphor_score = 72.0
    if beats_flags.get("has_hf_sky") or beats_flags.get("has_manim_sky"):
        metaphor_score += 12.0
    if beats_flags.get("has_evidence_cards"):
        metaphor_score += 6.0
    if beats_flags.get("has_holo_split"):
        metaphor_score += 6.0
    if beats_flags.get("world_theme") and beats_flags.get("world_theme") != "auto":
        metaphor_score += 4.0

    # Check if script has strong factual dates or contrast turns that lack matching visual vehicles
    all_nar = "\n".join(str(sh.get("narration") or sh.get("text") or "") for sh in shots)
    has_dates = bool(_RE_FACT_DATE.search(all_nar))
    has_contrast = bool(_RE_CONTRAST.search(all_nar))
    generic_diag_count = sum(
        1 for sh in shots
        if isinstance(sh.get("diagram_zh" if lang == "zh" else "diagram_en"), dict)
        and str((sh.get("diagram_zh" if lang == "zh" else "diagram_en") or {}).get("motif") or "generic") == "generic"
    )
    if generic_diag_count == len(shots) and not (beats_flags.get("has_hf_sky") or beats_flags.get("has_manim_sky")):
        metaphor_score -= 18.0
        issues.append({
            "metric": "metaphor_fidelity",
            "act": "all",
            "severity": "high",
            "message": "全片所有镜头均停留在 generic 占位图解且无定制 HyperFrames/Manim 舞台，语义同构度不足。",
        })
        suggestions.append({
            "metric": "metaphor_fidelity",
            "action": "author_bespoke_sky_overlay",
            "detail": "为本集编写定制 SKY_OVERLAY (engine: 'hyperframes' 或 'manim')，用结构化图解替代通用标签。",
        })
    if has_dates and not beats_flags.get("has_evidence_cards"):
        metaphor_score -= 6.0
        suggestions.append({
            "metric": "metaphor_fidelity",
            "action": "add_vox_evidence_card",
            "detail": "文稿含明确日期/声明事实，建议为事实镜头挂载 EVIDENCE_CARDS (Vox 纸纹荧光笔证据卡)。",
        })
    if has_contrast and not beats_flags.get("has_holo_split"):
        metaphor_score -= 5.0
        suggestions.append({
            "metric": "metaphor_fidelity",
            "action": "add_holo_split_compare",
            "detail": "文稿含强转折/对比句，建议为该镜头设置 layout_mode='holo_split' + compare 3D 全息对比卡。",
        })
    metaphor_score_i = _clamp_score(metaphor_score)

    # ── Per-Frame / Per-Act Breakdown ──
    for idx, (rec, arr) in enumerate(loaded_frames):
        lum = _luminance(arr)
        dyn = float(np.percentile(lum, 98) - np.percentile(lum, 5))
        act_base = (hook_score_i if idx == 0 else harmony_score_i) * 0.45 + typography_score_weight(typo_score_i, entropy_score_i, metaphor_score_i)
        if dyn < 0.25:
            act_base -= 10.0
        act_sc = _clamp_score(act_base)
        act_scores.append({
            "slug": rec.get("slug", f"frame_{idx:02d}"),
            "label": rec.get("label", f"Frame {idx + 1}"),
            "time": rec.get("time", 0.0),
            "score": act_sc,
            "below_threshold": act_sc < AESTHETIC_PASS_THRESHOLD,
        })

    scores = {
        "hook_punch": hook_score_i,
        "typography_hygiene": typo_score_i,
        "visual_entropy": entropy_score_i,
        "layer_harmony": harmony_score_i,
        "metaphor_fidelity": metaphor_score_i,
    }
    overall = _clamp_score(sum(scores.values()) / len(scores))
    return {
        "backend": "deterministic_cv_hybrid",
        "overall_score": overall,
        "scores": scores,
        "acts": act_scores,
        "issues": issues,
        "suggestions": suggestions,
        "beats_flags": beats_flags,
        "mean_frame_delta": round(float(np.mean(deltas)), 4) if deltas else None,
    }


def typography_score_weight(typo: int, entropy: int, metaphor: int) -> float:
    return typo * 0.20 + entropy * 0.18 + metaphor * 0.17


# ─────────────────────────────────────────────────────────────────────────────
# Multimodal VLM Adapters (Gemini Vision / OpenAI Vision / Local Ollama / JSON)
# ─────────────────────────────────────────────────────────────────────────────

def _build_vlm_critic_prompt(lang: str, context_summary: dict[str, Any]) -> str:
    return (
        "You are a world-class Art Director & Short-Video Visual Critic reviewing a vertical 9:16 "
        "knowledge video QA contact sheet (qa_grid) and key transition frames.\n"
        "Score the visuals STRICTLY from 0 to 100 on 5 hard metrics:\n"
        "1. hook_punch: First 2-second scroll-stopping focal impact, contrast, visual excitement.\n"
        "2. typography_hygiene: Clean line breaks, zero broken English hyphenation, zero 1-char orphan wraps, safe margins, crisp contrast.\n"
        "3. visual_entropy: Meaningful frame-to-frame visual progression across acts (no 4-second dead static screens).\n"
        "4. layer_harmony: Clean 3-layer separation between Sky Diagram, 3D Host Character, and Bottom Captions (zero overlap/clutter).\n"
        "5. metaphor_fidelity: Visual metaphors genuinely mirror the narration's logic (e.g. Vox evidence card, 3-step roadmap, VS comparison) rather than generic labels.\n\n"
        f"Language: {lang}\n"
        f"Episode Context: {json.dumps(context_summary, ensure_ascii=False)}\n\n"
        "Return STRICT JSON ONLY (no markdown fences) with this exact schema:\n"
        '{"scores":{"hook_punch":0,"typography_hygiene":0,"visual_entropy":0,"layer_harmony":0,"metaphor_fidelity":0},'
        '"low_acts":[{"label":"...","score":0,"reason":"...","fix":"..."}],'
        '"issues":[{"metric":"...","severity":"high|medium","message":"..."}],'
        '"suggestions":[{"metric":"...","action":"...","detail":"..."}],'
        '"art_director_note":"concise 1-2 sentence overall aesthetic verdict"}'
    )


def _extract_json_obj(raw_text: str) -> dict[str, Any] | None:
    s = (raw_text or "").strip().replace("```json", "").replace("```", "").strip()
    try:
        val = json.loads(s)
        return val if isinstance(val, dict) else None
    except json.JSONDecodeError:
        a, b = s.find("{"), s.rfind("}")
        if a >= 0 and b > a:
            try:
                val = json.loads(s[a:b + 1])
                return val if isinstance(val, dict) else None
            except json.JSONDecodeError:
                return None
    return None


def _encode_image_b64(path: Path) -> str:
    return base64.b64encode(path.read_bytes()).decode("ascii")


class AestheticVLMAdapter:
    name: str = "base"

    def is_configured(self) -> bool:
        return False

    def critique_images(
        self,
        image_paths: list[Path],
        prompt: str,
    ) -> dict[str, Any] | None:
        raise NotImplementedError


class GeminiVisionCriticAdapter(AestheticVLMAdapter):
    """Google Gemini multimodal vision critic (`GEMINI_API_KEY` or `GOOGLE_API_KEY`)."""

    name = "gemini_vision"

    def __init__(self, api_key: str | None = None, model: str | None = None, timeout: int = 90) -> None:
        self.api_key = api_key or os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or ""
        self.model = model or os.environ.get("VAGENT_VLM_MODEL") or "gemini-2.5-flash"
        self.timeout = timeout

    def is_configured(self) -> bool:
        return bool(self.api_key)

    def build_payload(self, image_paths: list[Path], prompt: str) -> dict[str, Any]:
        parts: list[dict[str, Any]] = [{"text": prompt}]
        for p in image_paths[:4]:
            if p.is_file():
                parts.append({"inline_data": {"mime_type": "image/png", "data": _encode_image_b64(p)}})
        return {
            "contents": [{"parts": parts}],
            "generationConfig": {"temperature": 0.1, "responseMimeType": "application/json"},
        }

    def critique_images(self, image_paths: list[Path], prompt: str) -> dict[str, Any] | None:
        if not self.is_configured():
            return None
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent?key={self.api_key}"
        req = urllib.request.Request(
            url,
            data=json.dumps(self.build_payload(image_paths, prompt)).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            text = (
                data.get("candidates", [{}])[0]
                .get("content", {})
                .get("parts", [{}])[0]
                .get("text", "")
            )
            return _extract_json_obj(text)
        except (OSError, urllib.error.URLError, TimeoutError, json.JSONDecodeError, IndexError):
            return None


class OpenAIVisionCriticAdapter(AestheticVLMAdapter):
    """OpenAI-compatible multimodal vision critic (`OPENAI_API_KEY`)."""

    name = "openai_vision"

    def __init__(self, api_key: str | None = None, base_url: str | None = None, model: str | None = None, timeout: int = 90) -> None:
        self.api_key = api_key or os.environ.get("OPENAI_API_KEY") or ""
        self.base_url = (base_url or os.environ.get("OPENAI_BASE_URL") or "https://api.openai.com/v1").rstrip("/")
        self.model = model or os.environ.get("VAGENT_VLM_MODEL") or "gpt-4o-mini"
        self.timeout = timeout

    def is_configured(self) -> bool:
        return bool(self.api_key)

    def build_payload(self, image_paths: list[Path], prompt: str) -> dict[str, Any]:
        content: list[dict[str, Any]] = [{"type": "text", "text": prompt}]
        for p in image_paths[:4]:
            if p.is_file():
                content.append({
                    "type": "image_url",
                    "image_url": {"url": f"data:image/png;base64,{_encode_image_b64(p)}", "detail": "high"},
                })
        return {
            "model": self.model,
            "temperature": 0.1,
            "response_format": {"type": "json_object"},
            "messages": [{"role": "user", "content": content}],
        }

    def critique_images(self, image_paths: list[Path], prompt: str) -> dict[str, Any] | None:
        if not self.is_configured():
            return None
        req = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps(self.build_payload(image_paths, prompt)).encode("utf-8"),
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {self.api_key}"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            text = str(data.get("choices", [{}])[0].get("message", {}).get("content", ""))
            return _extract_json_obj(text)
        except (OSError, urllib.error.URLError, TimeoutError, json.JSONDecodeError, IndexError):
            return None


class OllamaAestheticAdapter(AestheticVLMAdapter):
    """Local Ollama multimodal vision critic (`http://127.0.0.1:11434/api/chat`)."""

    name = "ollama_vision"

    def __init__(self, model: str, endpoint: str = "http://127.0.0.1:11434", timeout: int = 120) -> None:
        self.model = model
        self.endpoint = endpoint.rstrip("/")
        self.timeout = timeout

    def is_configured(self) -> bool:
        return bool(self.model)

    def critique_images(self, image_paths: list[Path], prompt: str) -> dict[str, Any] | None:
        if not self.is_configured():
            return None
        imgs = [_encode_image_b64(p) for p in image_paths[:2] if p.is_file()]
        if not imgs:
            return None
        body = {
            "model": self.model,
            "stream": False,
            "options": {"temperature": 0.1},
            "messages": [{"role": "user", "content": prompt, "images": imgs}],
        }
        req = urllib.request.Request(
            f"{self.endpoint}/api/chat",
            data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                raw = json.loads(resp.read().decode("utf-8"))
            return _extract_json_obj(str(raw.get("message", {}).get("content", "")))
        except (OSError, urllib.error.URLError, TimeoutError, json.JSONDecodeError):
            return None


class JsonAestheticAdapter(AestheticVLMAdapter):
    """Offline reviewed VLM JSON adapter (for deterministic CI & human-reviewed VLM benchmarks)."""

    name = "json_vlm"

    def __init__(self, json_path: Path) -> None:
        self.json_path = Path(json_path)

    def is_configured(self) -> bool:
        return self.json_path.is_file()

    def critique_images(self, image_paths: list[Path], prompt: str) -> dict[str, Any] | None:
        if not self.is_configured():
            return None
        try:
            data = json.loads(self.json_path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else None
        except (OSError, json.JSONDecodeError):
            return None


def resolve_vlm_adapter(
    vlm_spec: str = "auto",
    *,
    vlm_json: Path | None = None,
) -> AestheticVLMAdapter | None:
    """Resolve the requested VLM backend cleanly; returns None when running pure offline CV baseline."""
    if vlm_json and Path(vlm_json).is_file():
        return JsonAestheticAdapter(Path(vlm_json))
    spec = (vlm_spec or "auto").strip().lower()
    if spec in {"off", "none", "offline", "deterministic"}:
        return None
    if spec.startswith("ollama:"):
        return OllamaAestheticAdapter(vlm_spec.split(":", 1)[1].strip())
    if spec == "gemini":
        ad = GeminiVisionCriticAdapter()
        return ad if ad.is_configured() else None
    if spec == "openai":
        ad = OpenAIVisionCriticAdapter()
        return ad if ad.is_configured() else None
    # Auto: try Gemini -> OpenAI -> None (graceful deterministic CV hybrid fallback)
    for cls in (GeminiVisionCriticAdapter, OpenAIVisionCriticAdapter):
        ad = cls()
        if ad.is_configured():
            return ad
    return None


# ─────────────────────────────────────────────────────────────────────────────
# Targeted Auto-Repair Engine (triggered when overall or any metric/act < 85)
# ─────────────────────────────────────────────────────────────────────────────

def apply_targeted_aesthetic_repairs(
    folder: Path,
    lang: str,
    report: dict[str, Any],
    *,
    threshold: int = AESTHETIC_PASS_THRESHOLD,
) -> list[dict[str, Any]]:
    """Apply safe, reversible targeted repairs to `robot2/beats.py` and `storyboard.json`
    for any aesthetic metric scoring below `threshold` (default 85)."""
    folder = Path(folder)
    scores = report.get("scores") or {}
    applied: list[dict[str, Any]] = []
    beats_path = folder / "robot2" / "beats.py"
    sb_path = folder / "storyboard.json"

    def _backup_once(p: Path) -> None:
        bak = p.with_suffix(p.suffix + ".pre_aesthetic_repair.bak")
        if p.is_file() and not bak.is_file():
            shutil.copy2(p, bak)

    if beats_path.is_file():
        src = beats_path.read_text(encoding="utf-8")
        new_src = src

        def _ensure_flag(code: str, name: str, value_literal: str, reason: str) -> str:
            pat = re.compile(rf"^{name}\s*=\s*.*$", re.M)
            if pat.search(code):
                updated = pat.sub(f"{name} = {value_literal}", code, count=1)
            else:
                updated = code.rstrip() + f"\n{name} = {value_literal}\n"
            if updated != code:
                applied.append({"file": str(beats_path), "setting": name, "value": value_literal, "reason": reason})
            return updated

        if scores.get("hook_punch", 100) < threshold:
            new_src = _ensure_flag(new_src, "FAST_HOOK", "True", "hook_punch < 85: enable 0.3s fast-hook scroll arrest")

        if scores.get("typography_hygiene", 100) < threshold:
            new_src = _ensure_flag(new_src, "SUBTITLE_PANEL", "False", "typography_hygiene < 85: keep clean borderless static subtitles")
            new_src = _ensure_flag(new_src, "KINETIC_CAPTIONS", "False", "typography_hygiene < 85: keep clean static subtitles without kinetic pop")
            if any("安全区" in str(it.get("message", "")) or "裁切" in str(it.get("message", "")) for it in report.get("issues", [])):
                new_src = _ensure_flag(new_src, "SUBTITLE_WIDTH", "0.78", "typography_hygiene < 85: tighten subtitle width inside safe zone")

        if scores.get("visual_entropy", 100) < threshold:
            new_src = _ensure_flag(new_src, "THREE3D_LAYOUT_MODES", "True", "visual_entropy < 85: enable 4-mode director layout switching")
            if "quantum_vault" not in new_src:
                new_src = _ensure_flag(new_src, "THREE3D_PACE", "True", "visual_entropy < 85: enable forward pacing to break static holds")

        if scores.get("layer_harmony", 100) < threshold:
            new_src = _ensure_flag(new_src, "SUBTITLE_Y", "0.845", "layer_harmony < 85: optimize lower caption clearance")

        if scores.get("metaphor_fidelity", 100) < threshold:
            # Resolve topic-adaptive 3D world skin automatically
            try:
                from vagent.orchestrator import select_world_theme

                script_p = folder / ("script_en.txt" if lang == "en" else "script_zh.txt")
                txt = script_p.read_text(encoding="utf-8") if script_p.is_file() else ""
                theme, _label, _reason = select_world_theme(txt)
                new_src = _ensure_flag(
                    new_src,
                    "THREE3D_WORLD_THEME",
                    repr(theme),
                    f"metaphor_fidelity < 85: lock topic-adaptive 3D world theme '{theme}'",
                )
            except Exception:
                pass

        if new_src != src:
            _backup_once(beats_path)
            beats_path.write_text(new_src, encoding="utf-8")

    # Targeted Typography Hygiene repair on storyboard.json (fix broken English hyphenation in subtitles/titles)
    if sb_path.is_file() and scores.get("typography_hygiene", 100) < threshold:
        try:
            sb = json.loads(sb_path.read_text(encoding="utf-8"))
            changed = False
            for k in ("cover_title", "cover_title_en", "cover_subtitle", "cover_subtitle_en"):
                val = sb.get(k)
                if isinstance(val, str) and _RE_BROKEN_HYPHEN.search(val):
                    fixed = re.sub(r"([A-Za-z]{2,})-\s*\n?\s*([A-Za-z]{2,})", r"\1\2", val)
                    if fixed != val:
                        sb[k] = fixed
                        changed = True
                        applied.append({"file": str(sb_path), "setting": k, "value": fixed, "reason": "removed broken English hyphenation"})
            if changed:
                _backup_once(sb_path)
                sb_path.write_text(json.dumps(sb, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        except (OSError, json.JSONDecodeError):
            pass

    return applied


# ─────────────────────────────────────────────────────────────────────────────
# Main Entrypoint: Evaluate + Fuse VLM + Optional Auto-Repair + Write Reports
# ─────────────────────────────────────────────────────────────────────────────

def run_aesthetic_critic(
    folder: Path,
    lang: str,
    *,
    grid_path: Path | None = None,
    frame_records: list[dict[str, Any]] | None = None,
    preflight_report: dict[str, Any] | None = None,
    vlm: str = "auto",
    vlm_json: Path | None = None,
    threshold: int = AESTHETIC_PASS_THRESHOLD,
    auto_repair: bool = False,
) -> dict[str, Any]:
    """Run the 5-metric VLM Aesthetic Critic on `--qa-frames` output (or extracted MP4 frames)."""
    folder = Path(folder)
    review_dir = folder / "robot2" / "review"
    review_dir.mkdir(parents=True, exist_ok=True)

    frames = list(frame_records or [])
    if not frames:
        qa_dir = review_dir / f"qa_frames_{lang}"
        if qa_dir.is_dir():
            for idx, p in enumerate(sorted(qa_dir.glob("*.png"))):
                frames.append({"slug": p.stem, "label": p.stem, "time": float(idx * 5.0), "path": str(p)})
    resolved_grid = grid_path or (review_dir / f"qa_grid_{lang}.png")

    # 1. Grounded deterministic pixel + typography + semantic baseline
    base = evaluate_deterministic_aesthetic(
        folder,
        lang,
        frames,
        preflight_report=preflight_report,
    )

    # 2. Optional multimodal VLM review (fused with deterministic baseline so scores stay grounded)
    adapter = resolve_vlm_adapter(vlm, vlm_json=vlm_json)
    vlm_raw: dict[str, Any] | None = None
    backend = base["backend"]
    art_note = ""

    if adapter is not None:
        imgs_to_send: list[Path] = []
        if resolved_grid.is_file():
            imgs_to_send.append(resolved_grid)
        # Include opening frame + mid transition frame for sharp high-res inspection
        if frames:
            p_first = Path(str(frames[0]["path"]))
            if p_first.is_file():
                imgs_to_send.append(p_first)
            if len(frames) >= 3:
                p_mid = Path(str(frames[len(frames) // 2]["path"]))
                if p_mid.is_file():
                    imgs_to_send.append(p_mid)
        ctx = {
            "title": folder.name,
            "lang": lang,
            "frame_count": len(frames),
            "beats_flags": base["beats_flags"],
            "deterministic_baseline": base["scores"],
        }
        vlm_raw = adapter.critique_images(imgs_to_send, _build_vlm_critic_prompt(lang, ctx))
        if vlm_raw and isinstance(vlm_raw.get("scores"), dict):
            backend = f"{adapter.name}+cv_hybrid"
            vlm_scores = vlm_raw["scores"]
            fused_scores: dict[str, int] = {}
            for m in AESTHETIC_METRICS:
                if m in vlm_scores and isinstance(vlm_scores[m], (int, float)):
                    # Blend 65% VLM aesthetic judgment + 35% pixel/deterministic measurement
                    fused_scores[m] = _clamp_score(0.65 * float(vlm_scores[m]) + 0.35 * float(base["scores"][m]))
                else:
                    fused_scores[m] = base["scores"][m]
            base["scores"] = fused_scores
            base["overall_score"] = _clamp_score(sum(fused_scores.values()) / len(fused_scores))
            for item in vlm_raw.get("issues") or []:
                if isinstance(item, dict) and item.get("message"):
                    base["issues"].append(item)
            for sug in vlm_raw.get("suggestions") or []:
                if isinstance(sug, dict) and sug.get("detail"):
                    base["suggestions"].append(sug)
            art_note = str(vlm_raw.get("art_director_note") or "").strip()

    low_metrics = [
        {"metric": m, "label": METRIC_LABELS_ZH[m], "score": base["scores"][m]}
        for m in AESTHETIC_METRICS
        if base["scores"][m] < threshold
    ]
    low_acts = [a for a in base["acts"] if a["score"] < threshold]
    passed = base["overall_score"] >= threshold and not low_metrics

    if not art_note:
        if passed:
            art_note = (
                f"综合审美评分 {base['overall_score']}/100（全 5 项均 ≥ {threshold}），"
                "视觉冲击力、排版卫生、画面节奏、三层层次与隐喻同构均达到顶流成片标准。"
            )
        else:
            weak_names = "、".join(item["metric"] for item in low_metrics) or "局部幕次"
            art_note = (
                f"综合审美评分 {base['overall_score']}/100，以下维度低于 {threshold} 分线：{weak_names}，"
                "已生成精确修复建议。"
            )

    report: dict[str, Any] = {
        "lang": lang,
        "backend": backend,
        "threshold": int(threshold),
        "passed": passed,
        "overall_score": base["overall_score"],
        "scores": base["scores"],
        "low_metrics": low_metrics,
        "acts": base["acts"],
        "low_acts": low_acts,
        "issues": base["issues"],
        "suggestions": base["suggestions"],
        "art_director_note": art_note,
        "grid": str(resolved_grid) if resolved_grid.is_file() else None,
        "frame_count": len(frames),
        "mean_frame_delta": base["mean_frame_delta"],
        "repairs_applied": [],
    }

    # 3. Optional Targeted Auto-Repair when below threshold
    if auto_repair and not passed:
        repairs = apply_targeted_aesthetic_repairs(folder, lang, report, threshold=threshold)
        report["repairs_applied"] = repairs
        if repairs:
            # Re-evaluate post-repair static/typography/metaphor posture immediately
            post = evaluate_deterministic_aesthetic(folder, lang, frames, preflight_report=preflight_report)
            report["post_repair_scores"] = post["scores"]
            report["post_repair_overall"] = post["overall_score"]

    # Persist machine-readable JSON + Art Director Markdown report
    json_out = review_dir / f"aesthetic_critic_{lang}.json"
    md_out = review_dir / f"aesthetic_critic_{lang}.md"
    report["json_path"] = str(json_out)
    report["md_path"] = str(md_out)
    json_out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    md_out.write_text(format_aesthetic_markdown(report), encoding="utf-8")
    return report


def format_aesthetic_markdown(report: dict[str, Any]) -> str:
    """Format a crisp Art Director Markdown scorecard."""
    status = "✅ PASS (达标)" if report.get("passed") else "⚠️ NEEDS POLISH (触发定向修复建议)"
    lines = [
        f"# VLM Aesthetic Critic 审片报告 ({report.get('lang', 'zh')})",
        "",
        f"> **综合评分**：`{report['overall_score']} / 100`（阈值 `{report['threshold']}`） | **结论**：{status}  ",
        f"> **审片引擎**：`{report['backend']}` | **样本帧数**：`{report['frame_count']}`",
        "",
        f"**艺术总监总评**：{report['art_director_note']}",
        "",
        "## 一、五维硬指标评分",
        "",
        "| 维度 | 得分 | 状态 |",
        "|---|---:|---|",
    ]
    th = int(report.get("threshold", AESTHETIC_PASS_THRESHOLD))
    for m in AESTHETIC_METRICS:
        sc = int(report["scores"][m])
        st = "✅ 达标" if sc >= th else f"🔴 低于 {th}"
        lines.append(f"| **{METRIC_LABELS_ZH[m]}** | `{sc}/100` | {st} |")

    if report.get("issues"):
        lines.extend(["", "## 二、检出视觉瑕疵", ""])
        for it in report["issues"]:
            icon = "🔴" if it.get("severity") == "high" else "🟡"
            lines.append(f"- {icon} **[{it.get('metric')}]** {it.get('message')}")

    if report.get("suggestions"):
        lines.extend(["", "## 三、精确修改建议", ""])
        for sug in report["suggestions"]:
            lines.append(f"- **[{sug.get('metric')} → `{sug.get('action')}`]** {sug.get('detail')}")

    if report.get("repairs_applied"):
        lines.extend(["", "## 四、已自动执行的定向修复", ""])
        for rep in report["repairs_applied"]:
            lines.append(f"- `{rep['setting']} = {rep['value']}`（{rep['reason']}）")
        if report.get("post_repair_overall") is not None:
            lines.append(f"\n> 定向修复后静态预期总分：`{report['post_repair_overall']} / 100`")

    lines.append("")
    return "\n".join(lines)
