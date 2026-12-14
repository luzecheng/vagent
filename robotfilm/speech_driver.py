"""Audio-driven 3D storytelling planner for Vagent's Three.js talking robot actor.

Reads any episode's voiceover WAV + Whisper-aligned timeline (+ optional beats module)
and produces a deterministic 30fps ``speech_plan.json`` driving:
  - Real-time 7-band FFT mouth waveform & loudness breathing
  - Automatic vocal emphasis peaks (syllable micro-nods & hand beat impulses)
  - 6 expressive 3D storytelling archetypes mapped from shot pose/mood/position
  - Gaze targets (camera eye-contact <-> Manim sky stage check-ins)
  - Natural deterministic blink cadence aligned with gaze transitions
  - Unified physical stage track: calm integer-step human walks (walk-in + intermittent
    back-and-forth pacing + planted stand-and-talk beats) coupled 1:1 with a Steadicam
    ``cam_world_x`` that drives ``world.py`` parallax scrolling with zero foot sliding.
"""
from __future__ import annotations

import json
import math
import re
import wave
from pathlib import Path
from typing import Any

import numpy as np
from scipy.ndimage import gaussian_filter1d

ARCHETYPES = (
    "hook_direct",
    "empathy_shrug",
    "enumerate_123",
    "present_sky",
    "chest_sincere",
    "confident_closer",
)

LAYOUT_MODES = (
    "editorial",     # Mode A: Full-Screen Editorial (+ optional bottom-right circular PiP)
    "sky_stage",     # Mode B: Classic Sky Stage + 3D Host
    "ted_closeup",   # Mode C: TED Close-Up (waist-up push-in + bokeh + floating quote)
    "holo_split",    # Mode D: Over-the-Shoulder 3D Holographic Panel inside Three.js space
)

WORLD_LIGHTING_STATES = (
    "establish_cool",   # Deep-space cool establishing key + crisp low haze
    "tension_amber",    # Dramatic amber/coral conflict lighting + denser atmospheric fog
    "revelation_gold",  # Breakthrough gold-cyan energy + elevated volumetric glow
    "resolve_calm",     # Balanced soft blue-gold closing calm + light haze
)

_WORLD_LIGHTING_ALIASES: dict[str, str] = {
    "establish_cool": "establish_cool",
    "establish": "establish_cool",
    "cool": "establish_cool",
    "calm": "establish_cool",
    "intro": "establish_cool",
    "tension_amber": "tension_amber",
    "tension": "tension_amber",
    "amber": "tension_amber",
    "warning": "tension_amber",
    "alert": "tension_amber",
    "risk": "tension_amber",
    "revelation_gold": "revelation_gold",
    "revelation": "revelation_gold",
    "gold": "revelation_gold",
    "clarity": "revelation_gold",
    "climax": "revelation_gold",
    "solution": "revelation_gold",
    "resolve_calm": "resolve_calm",
    "resolve": "resolve_calm",
    "warm": "resolve_calm",
    "outro": "resolve_calm",
    "closing": "resolve_calm",
}

WORLD_CAMERA_RIGS = (
    "wide_establish",  # Broad establishing framing + gentle drift
    "orbit_drift",     # Subtle 3D orbital parallax arc revealing spatial depth
    "dolly_focus",     # Smooth forward push-in focusing on mechanism / host
    "low_hero",        # Subtle low-angle heroic framing for punchlines / closing
)

_WORLD_CAMERA_RIG_ALIASES: dict[str, str] = {
    "wide_establish": "wide_establish",
    "wide": "wide_establish",
    "establish": "wide_establish",
    "orbit_drift": "orbit_drift",
    "orbit": "orbit_drift",
    "drift": "orbit_drift",
    "arc": "orbit_drift",
    "dolly_focus": "dolly_focus",
    "dolly": "dolly_focus",
    "push": "dolly_focus",
    "focus": "dolly_focus",
    "low_hero": "low_hero",
    "low": "low_hero",
    "hero": "low_hero",
    "closing": "low_hero",
}

WORLD_STATE_DEFAULTS: dict[str, dict[str, float]] = {
    "establish_cool": {"atmosphere": 0.90, "depth_motion": 0.95},
    "tension_amber": {"atmosphere": 1.22, "depth_motion": 1.18},
    "revelation_gold": {"atmosphere": 1.05, "depth_motion": 1.12},
    "resolve_calm": {"atmosphere": 0.78, "depth_motion": 0.82},
}

WORLD_CAMERA_CURVES = (
    "ease_in_out",  # Smooth quintic ease-in-out transitions & camera travel
    "linear",       # Constant-velocity linear drift
    "sine",         # Gentle sinusoidal breathing & wave motion
)

_WORLD_CAMERA_CURVE_ALIASES: dict[str, str] = {
    "ease_in_out": "ease_in_out",
    "ease": "ease_in_out",
    "smooth": "ease_in_out",
    "smootherstep": "ease_in_out",
    "linear": "linear",
    "uniform": "linear",
    "constant": "linear",
    "sine": "sine",
    "breath": "sine",
    "breathing": "sine",
}

DEFAULT_WORLD_SPEC: dict[str, Any] = {
    "background_only": False,
    "show_actor": True,
    "depth": {
        "near_intensity": 1.0,
        "mid_intensity": 1.0,
        "far_intensity": 1.0,
        "fog_strength": 1.0,
        "rim_highlight": 1.0,
        "floor_reflection": 1.0,
        "shadow_lift": 0.08,
    },
    "camera": {
        "curve": "ease_in_out",
        "lock_framing": False,
        "motion_scale": 1.0,
        "breath_amp": 0.04,
        "transition_s": 1.35,
    },
    "lighting": {
        "transition_s": 1.35,
        "pillar_smooth_s": 1.2,
    },
}


def normalize_camera_curve(raw: Any) -> str | None:
    key = str(raw or "").strip().lower().replace("-", "_").replace(" ", "_")
    return _WORLD_CAMERA_CURVE_ALIASES.get(key)


def build_world_spec(
    world_theme: str,
    beats_mod: Any = None,
    *,
    background_only: bool | None = None,
    world_spec_override: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build normalized, parameter-driven ``world_spec`` dict controlling actor visibility, depth, lighting & camera."""
    raw_beats_spec = None
    if beats_mod is not None:
        raw_beats_spec = getattr(beats_mod, "THREE3D_WORLD_SPEC", None)
        if raw_beats_spec is None:
            raw_beats_spec = getattr(beats_mod, "WORLD_SPEC", None)

    merged_raw: dict[str, Any] = {}
    if isinstance(raw_beats_spec, dict):
        merged_raw.update(raw_beats_spec)
    if isinstance(world_spec_override, dict):
        for k, v in world_spec_override.items():
            if isinstance(v, dict) and isinstance(merged_raw.get(k), dict):
                sub = dict(merged_raw[k])
                sub.update(v)
                merged_raw[k] = sub
            else:
                merged_raw[k] = v

    # Resolve foreground actor decoupling (`background_only` / `show_actor`)
    if background_only is not None:
        bg_only = bool(background_only)
    elif "background_only" in merged_raw and merged_raw["background_only"] is not None:
        bg_only = bool(merged_raw["background_only"])
    elif "show_actor" in merged_raw and merged_raw["show_actor"] is not None:
        bg_only = not bool(merged_raw["show_actor"])
    elif beats_mod is not None and getattr(beats_mod, "THREE3D_BACKGROUND_ONLY", None) is not None:
        bg_only = bool(getattr(beats_mod, "THREE3D_BACKGROUND_ONLY"))
    elif beats_mod is not None and getattr(beats_mod, "THREE3D_SHOW_ACTOR", None) is not None:
        bg_only = not bool(getattr(beats_mod, "THREE3D_SHOW_ACTOR"))
    else:
        bg_only = False

    depth_in = merged_raw.get("depth") if isinstance(merged_raw.get("depth"), dict) else {}
    d_def = DEFAULT_WORLD_SPEC["depth"]
    depth = {
        "near_intensity": round(_clamp_float(depth_in.get("near_intensity"), 0.0, 2.0, d_def["near_intensity"]), 3),
        "mid_intensity": round(_clamp_float(depth_in.get("mid_intensity"), 0.0, 2.0, d_def["mid_intensity"]), 3),
        "far_intensity": round(_clamp_float(depth_in.get("far_intensity"), 0.0, 2.0, d_def["far_intensity"]), 3),
        "fog_strength": round(_clamp_float(depth_in.get("fog_strength"), 0.2, 2.0, d_def["fog_strength"]), 3),
        "rim_highlight": round(_clamp_float(depth_in.get("rim_highlight"), 0.0, 2.0, d_def["rim_highlight"]), 3),
        "floor_reflection": round(_clamp_float(depth_in.get("floor_reflection"), 0.0, 2.0, d_def["floor_reflection"]), 3),
        "shadow_lift": round(_clamp_float(depth_in.get("shadow_lift"), 0.0, 0.28, d_def["shadow_lift"]), 3),
    }

    cam_in = merged_raw.get("camera") if isinstance(merged_raw.get("camera"), dict) else {}
    c_def = DEFAULT_WORLD_SPEC["camera"]
    curve = normalize_camera_curve(cam_in.get("curve")) or c_def["curve"]
    lock_framing = (
        bool(cam_in["lock_framing"])
        if ("lock_framing" in cam_in and cam_in["lock_framing"] is not None)
        else bg_only
    )
    camera = {
        "curve": curve,
        "lock_framing": lock_framing,
        "motion_scale": round(_clamp_float(cam_in.get("motion_scale"), 0.0, 1.8, c_def["motion_scale"]), 3),
        "breath_amp": round(_clamp_float(cam_in.get("breath_amp"), 0.0, 0.25, c_def["breath_amp"]), 3),
        "transition_s": round(_clamp_float(cam_in.get("transition_s"), 0.2, 3.0, c_def["transition_s"]), 3),
    }

    light_in = merged_raw.get("lighting") if isinstance(merged_raw.get("lighting"), dict) else {}
    l_def = DEFAULT_WORLD_SPEC["lighting"]
    lighting = {
        "transition_s": round(_clamp_float(light_in.get("transition_s"), 0.2, 3.0, l_def["transition_s"]), 3),
        "pillar_smooth_s": round(_clamp_float(light_in.get("pillar_smooth_s"), 0.2, 3.0, l_def["pillar_smooth_s"]), 3),
    }

    spec: dict[str, Any] = {
        "theme": world_theme,
        "background_only": bg_only,
        "show_actor": not bg_only,
        "depth": depth,
        "camera": camera,
        "lighting": lighting,
    }
    raw_city_mode = merged_raw.get("city_mode")
    if raw_city_mode is None and beats_mod is not None:
        raw_city_mode = getattr(beats_mod, "THREE3D_CITY_MODE", None)
    if raw_city_mode:
        spec["city_mode"] = str(raw_city_mode).strip().lower()
    for extra_k in ("city_photo_manifest", "city_glb_manifest"):
        if merged_raw.get(extra_k):
            spec[extra_k] = str(merged_raw[extra_k])
    return spec

_RE_WORLD_TENSION_CUES = re.compile(
    r"(?:万一|撬开|摧毁|风险|危机|破译|威胁|担心|漏洞|攻破|失效|脆弱|担忧|冲击|"
    r"\b(?:threat|risk|destroy|break|crisis|worry|worried|vulnerable|attack|compromise|crack|fail)\b)",
    re.I,
)
_RE_WORLD_REVELATION_CUES = re.compile(
    r"(?:逃生舱|后量子|双锁|安全锁|椭圆曲线|数字签名|方案|升级|聪明|通道|防御|保护|机制|突破|关键在于|"
    r"\b(?:solution|escape|post[- ]quantum|upgrade|protect|defense|clever|channel|mechanism|lock|dual|breakthrough)\b)",
    re.I,
)


def normalize_lighting_state(raw: Any) -> str | None:
    key = str(raw or "").strip().lower().replace("-", "_").replace(" ", "_")
    return _WORLD_LIGHTING_ALIASES.get(key)


def normalize_camera_rig(raw: Any) -> str | None:
    key = str(raw or "").strip().lower().replace("-", "_").replace(" ", "_")
    return _WORLD_CAMERA_RIG_ALIASES.get(key)


def _clamp_float(val: Any, lo: float, hi: float, default: float) -> float:
    try:
        v = float(val)
        if not math.isfinite(v):
            return default
        return max(lo, min(hi, v))
    except (TypeError, ValueError):
        return default

_LAYOUT_MODE_ALIASES: dict[str, str] = {
    "editorial": "editorial",
    "mode_a": "editorial",
    "full_screen": "editorial",
    "fullscreen": "editorial",
    "sky_stage": "sky_stage",
    "mode_b": "sky_stage",
    "stage": "sky_stage",
    "ted_closeup": "ted_closeup",
    "mode_c": "ted_closeup",
    "closeup": "ted_closeup",
    "ted": "ted_closeup",
    "holo_split": "holo_split",
    "mode_d": "holo_split",
    "split": "holo_split",
    "over_the_shoulder": "holo_split",
    "ots": "holo_split",
    "holo": "holo_split",
}


def normalize_layout_mode(raw: Any) -> str | None:
    key = str(raw or "").strip().lower().replace("-", "_").replace(" ", "_")
    return _LAYOUT_MODE_ALIASES.get(key)


_GENERIC_ACT_TITLES = frozenset({
    "开场引入", "现象剖析", "机制拆解", "反差转折", "深层逻辑",
    "核心观点", "升华收尾", "总结收尾", "行动建议", "引言", "结尾",
    "opening", "hook", "intro", "introduction", "conclusion", "outro",
})
_ZH_DANGLING_TAIL = frozenset("一个更的了在是和而但很最就把将对从为到向并却被让给")
_RE_ZH_LEAD_FILLER = re.compile(
    r"^(?:但如果你把|如果你把|但如果你|如果你|但如果|但是|然而|其实|而且|因此|所以|因为|那么|当然|也就是说|换句话说|不过|但是如果|当你把|当你)"
)
_RE_EN_LEAD_FILLER = re.compile(r"^(?:but|and|so|yet|however|actually|still|in fact)\s+", re.I)


def _has_cjk(s: str) -> bool:
    return bool(re.search(r"[\u4e00-\u9fff]", s or ""))


def _trim_en_phrase(phrase: str, max_chars: int = 34) -> str:
    clean = re.sub(r"\s+", " ", (phrase or "").strip(" ,.;:!?\"'—–-"))
    clean = _RE_EN_LEAD_FILLER.sub("", clean).strip()
    if not clean:
        return ""
    if len(clean) <= max_chars:
        return clean[0].upper() + clean[1:]
    words = clean.split()
    out: list[str] = []
    cur = 0
    for w in words:
        nxt = cur + len(w) + (1 if out else 0)
        if nxt > max_chars and out:
            break
        out.append(w)
        cur = nxt
    res = " ".join(out).rstrip(",;:-")
    return (res[0].upper() + res[1:]) if res else ""


def _trim_zh_phrase(phrase: str, max_chars: int = 16) -> str:
    clean = (phrase or "").strip(" ，,；;：:。！？!?\"'“”")
    stripped = _RE_ZH_LEAD_FILLER.sub("", clean).strip(" ，,")
    if len(stripped) >= 4:
        clean = stripped
    if len(clean) <= max_chars:
        return clean
    cut = clean[:max_chars]
    while len(cut) > 4 and cut[-1] in _ZH_DANGLING_TAIL:
        cut = cut[:-1]
    return cut


def _extract_clause_labels(nar: str, *, is_en: bool) -> list[str]:
    """Derive 1-2 clean, complete semantic labels directly from narration clauses."""
    text_s = (nar or "").strip()
    if not text_s:
        return []
    if is_en:
        raw_parts = [p.strip() for p in re.split(r"[,;—–]|\s+(?:when|but|while|instead of|rather than|because|yet)\s+", text_s, flags=re.I) if p.strip()]
        out: list[str] = []
        for p in raw_parts:
            lbl = _trim_en_phrase(p, max_chars=34)
            if lbl and not _has_cjk(lbl) and lbl not in out:
                out.append(lbl)
            if len(out) == 2:
                break
        if not out:
            fallback = _trim_en_phrase(text_s, max_chars=34)
            if fallback and not _has_cjk(fallback):
                out.append(fallback)
        return out

    clauses = [c.strip() for c in re.split(r"[，,；;：:。！？!?]", text_s) if c.strip()]
    out_zh: list[str] = []
    for c in clauses:
        lbl = _trim_zh_phrase(c, max_chars=16)
        if len(lbl) >= 2 and lbl not in out_zh:
            out_zh.append(lbl)
        if len(out_zh) == 2:
            break
    if not out_zh:
        lbl = _trim_zh_phrase(text_s, max_chars=16)
        if lbl:
            out_zh.append(lbl)
    return out_zh


def _is_truncated_zh_label(lbl: str, nar: str) -> bool:
    s = (lbl or "").strip()
    if not s:
        return True
    if s[-1] in _ZH_DANGLING_TAIL:
        return True
    if len(s) >= 9:
        for clause in re.split(r"[，,；;：:。！？!?]", nar or ""):
            c = clause.strip()
            if c.startswith(s) and len(c) > len(s):
                return True
    return False


_EN_STOP_LABELS = frozenset({
    "but", "and", "or", "so", "yet", "when", "while", "if", "the", "this", "that", "it", "for", "with",
})


def _is_weak_en_label(lbl: str) -> bool:
    s = (lbl or "").strip(" ,.;:!?\"'—–-")
    if not s or _has_cjk(s):
        return True
    if s.lower() in _EN_STOP_LABELS:
        return True
    return len(s) < 5


def _extract_holo_card(shot: dict[str, Any], beat: dict[str, Any], idx: int) -> dict[str, Any]:
    """Build structured content for Mode D (3D spatial holographic panel) strictly from shot data."""
    nar = str(shot.get("narration") or shot.get("text") or shot.get("line") or "").strip()
    is_en = bool(re.search(r"[A-Za-z]{3,}", nar)) and not _has_cjk(nar)
    custom = beat.get("holo_card") if isinstance(beat, dict) else None
    if isinstance(custom, dict) and ("zh" in custom or "en" in custom) and not (custom.get("title") or custom.get("left_label")):
        lang_key = "en" if is_en else "zh"
        custom = custom.get(lang_key) or (None if is_en else custom.get("zh")) or custom.get("en")
    if isinstance(custom, dict) and (custom.get("title") or custom.get("left_label")):
        card = dict(custom)
        if not (is_en and (_has_cjk(str(card.get("title") or "")) or _has_cjk(str(card.get("left_label") or "")))):
            card.setdefault("side", 1 if (idx % 2 == 0) else -1)
            card.setdefault("accent", "#34E8B8")
            card.setdefault("kind", "compare" if card.get("right_label") else "insight")
            return card

    # Strictly honor target language: English cards MUST NEVER fall back to Chinese diagram_zh labels.
    diag = (shot.get("diagram_en") if is_en else shot.get("diagram_zh")) or {}
    raw_labels = [str(x).strip() for x in (diag.get("labels") or []) if str(x).strip()]
    if is_en:
        labels = [x for x in raw_labels if not _is_weak_en_label(x)]
        if len(labels) < 2:
            derived = _extract_clause_labels(nar, is_en=True)
            if len(derived) >= len(labels):
                labels = derived
    else:
        if not raw_labels or any(_is_truncated_zh_label(x, nar) for x in raw_labels):
            labels = _extract_clause_labels(nar, is_en=False) or raw_labels
        else:
            labels = raw_labels

    # Still borrow structural diagram kind (e.g. comparison_split) if diagram_en omitted it
    kind_source = diag or shot.get("diagram_zh") or shot.get("diagram_en") or {}
    dkind = str(kind_source.get("kind") or "").strip().lower()
    mood = str(beat.get("mood") or "calm").strip().lower() if isinstance(beat, dict) else "calm"

    accent_map = {
        "tension": "#FF5A6E",
        "warm": "#FFD166",
        "clarity": "#34E8B8",
        "calm": "#38BDF8",
    }
    accent = accent_map.get(mood, "#34E8B8")

    if dkind == "comparison_split" or _RE_COMPARE_AB.search(nar):
        kind = "compare"
        kicker = "CONTRAST · KEY BOUNDARY" if is_en else "关键对比 · 边界厘清"
    elif any(k in nar for k in ("202", "12月", "1月", "明年", "阶段", "步骤", "计划", "目标", "January", "December", "roadmap", "step")):
        kind = "timeline"
        kicker = "TIMELINE · PROGRESSION" if is_en else "时间线 · 演进路径"
    else:
        kind = "insight"
        kicker = "MECHANISM · LIVE 3D" if is_en else "核心机制 · 空间拆解"

    left_label = labels[0] if len(labels) >= 1 else (_trim_en_phrase(nar, 30) if is_en else _trim_zh_phrase(nar, 16))
    right_label = labels[1] if len(labels) >= 2 else ""
    raw_act = str(shot.get("act") or "").strip()
    title = "" if (raw_act in _GENERIC_ACT_TITLES or raw_act.lower() in _GENERIC_ACT_TITLES) else raw_act
    if is_en and _has_cjk(title):
        title = ""
    if not title:
        title = f"{left_label}  ↔  {right_label}" if (kind == "compare" and right_label) else left_label

    highlights = shot.get("highlight_en") if is_en else shot.get("highlight")
    if isinstance(highlights, list) and highlights:
        badge = str(highlights[0]).strip()
    elif isinstance(highlights, str) and highlights.strip():
        badge = highlights.strip()
    else:
        badge = right_label or left_label
    if is_en and _has_cjk(badge):
        badge = right_label or left_label

    body = nar if len(nar) <= (92 if is_en else 44) else (nar[: (89 if is_en else 42)].rstrip("，,、 ") + "…")
    return {
        "kind": kind,
        "kicker": kicker,
        "title": title,
        "left_label": left_label,
        "right_label": right_label,
        "badge": badge,
        "body": body,
        "accent": accent,
        "side": 1 if (idx % 2 == 0) else -1,
    }


def _extract_editorial_card(shot: dict[str, Any], beat: dict[str, Any], title: str) -> dict[str, Any]:
    """Build structured content for Mode A (Full-Screen Editorial impact frame)."""
    custom = beat.get("editorial_card") if isinstance(beat, dict) else None
    if isinstance(custom, dict) and custom.get("headline"):
        return dict(custom)
    nar = str(shot.get("narration") or shot.get("text") or shot.get("line") or "").strip()
    is_en = bool(re.search(r"[A-Za-z]{3,}", nar)) and not bool(re.search(r"[\u4e00-\u9fff]", nar))
    highlights = shot.get("highlight_en") if is_en else shot.get("highlight")
    hl = ""
    if isinstance(highlights, list) and highlights:
        hl = str(highlights[0]).strip()
    elif isinstance(highlights, str):
        hl = highlights.strip()
    kicker = "BREAKING SIGNAL" if is_en else "核心聚焦 · 关键信号"
    headline = title if (title and (not is_en or not re.search(r"[\u4e00-\u9fff]", title))) else (hl or nar[:24])
    return {
        "kicker": kicker,
        "headline": headline,
        "highlight": hl,
        "subline": nar,
        "accent": "#FFD166",
    }


_RE_MECHANISM_SKY = re.compile(
    r"(?:量子叠加|量子纠缠|干涉|密钥分发|窃听|单向函数|正向计算|反向求解|晶格|加密算法|协议升级|资产迁移|公式|曲线|波动|波函数|"
    r"\bsuperposition\b|\bentanglement\b|\binterference\b|\bkey distribution\b|\beavesdrop\b|\bone-way\b|\blattice\b|\btrapdoor\b|\bwave\b)",
    re.I,
)


def plan_layout_modes(
    plan_shots: list[dict[str, Any]],
    shots_raw: list[dict[str, Any]],
    beats_list: list[dict[str, Any]],
    *,
    has_sky_overlay: bool,
    multi_layout: bool,
    fast_hook: bool,
    cover_title: str = "",
) -> list[dict[str, Any]]:
    """Assign each shot one of the 4 director layout modes and return merged ``layout_segments``."""
    n = len(plan_shots)
    auto_holo_cap = max(1, min(3, int(round(n * 0.20)))) if has_sky_overlay else max(2, int(round(n * 0.30)))
    auto_holo_used = 0
    prev_was_auto_holo = False
    for idx, ps in enumerate(plan_shots):
        raw = shots_raw[idx] if idx < len(shots_raw) else {}
        beat = beats_list[idx] if idx < len(beats_list) else {}
        explicit_mode = normalize_layout_mode(beat.get("layout_mode") or raw.get("layout_mode"))
        pip_mode = str(beat.get("pip_mode") or "corner_circle").strip().lower()
        if pip_mode not in {"corner_circle", "hidden"}:
            pip_mode = "corner_circle"

        is_auto_holo = False
        if explicit_mode:
            mode = explicit_mode
        elif not multi_layout:
            mode = "ted_closeup" if ps.get("framing") in {"medium", "closeup"} else "sky_stage"
        else:
            dur = float(ps["end"]) - float(ps["start"])
            nar = str(raw.get("narration") or raw.get("text") or raw.get("line") or "")
            diag = raw.get("diagram_zh") or raw.get("diagram_en") or {}
            dkind = str(diag.get("kind") or "").strip().lower()
            has_quote = bool(str(raw.get("quote") or "").strip())
            is_mechanism_shot = bool(has_sky_overlay and _RE_MECHANISM_SKY.search(nar))

            # Mode A (Full-Screen Editorial): fast-hook opener or explicit evidence/broll shot
            if (idx == 0 and fast_hook) or beat.get("editorial_asset") or beat.get("evidence_card"):
                mode = "editorial"
            # Mode C (TED Close-Up): closing soul quote or explicit medium/closeup climax
            elif ps.get("framing") in {"medium", "closeup"} or (idx == n - 1 and dur >= 2.2) or (
                has_quote and idx >= max(1, n - 2)
            ):
                mode = "ted_closeup"
            # Mode D (Over-the-Shoulder 3D HoloPanel): selective contrast accent (never hijacks
            # bespoke animated science/algorithm mechanism acts, capped <=20%, non-consecutive).
            elif (
                idx >= 1
                and idx < n - 1
                and dur >= 2.6
                and not is_mechanism_shot
                and not prev_was_auto_holo
                and auto_holo_used < auto_holo_cap
                and (
                    dkind == "comparison_split"
                    or _RE_COMPARE_AB.search(nar)
                    or (dkind == "flow" and idx in (2, 3) and any(k in nar for k in ("202", "12月", "1月", "明年", "计划", "January", "December")))
                )
            ):
                mode = "holo_split"
                is_auto_holo = True
                auto_holo_used += 1
            else:
                mode = "sky_stage"
        prev_was_auto_holo = is_auto_holo

        ps["layout_mode"] = mode
        ps["pip_mode"] = pip_mode
        # Keep framing coherent with director mode while respecting explicit overrides
        if mode == "ted_closeup" and ps.get("framing") == "stage":
            ps["framing"] = "medium"
        if mode == "holo_split":
            ps["holo_card"] = _extract_holo_card(raw, beat, idx)
            if ps.get("move") == "auto":
                ps["move"] = "stand"
        if mode == "editorial":
            ps["editorial_card"] = _extract_editorial_card(raw, beat, cover_title)
            if beat.get("editorial_asset"):
                ps["editorial_asset"] = str(beat["editorial_asset"])
            if beat.get("editorial_overlay"):
                ps["editorial_overlay"] = str(beat["editorial_overlay"])
            if beat.get("transition_out"):
                ps["transition_out"] = str(beat["transition_out"])
            if beat.get("transition_dur") is not None:
                ps["transition_dur"] = float(beat["transition_dur"])
        if mode == "ted_closeup":
            q_txt = str(raw.get("quote") or "").strip()
            if q_txt:
                ps["floating_quote"] = q_txt

    # Merge contiguous shots sharing the same layout_mode into clean director segments
    segments: list[dict[str, Any]] = []
    for ps in plan_shots:
        mode = ps["layout_mode"]
        if (
            segments
            and segments[-1]["mode"] == mode
            and segments[-1].get("editorial_asset") == ps.get("editorial_asset")
            and segments[-1].get("editorial_overlay") == ps.get("editorial_overlay")
        ):
            segments[-1]["end"] = round(float(ps["end"]), 4)
            segments[-1]["shot_ids"].append(ps["id"])
        else:
            seg: dict[str, Any] = {
                "mode": mode,
                "start": round(float(ps["start"]), 4),
                "end": round(float(ps["end"]), 4),
                "shot_ids": [ps["id"]],
                "pip_mode": ps.get("pip_mode", "corner_circle"),
            }
            if ps.get("editorial_asset"):
                seg["editorial_asset"] = ps["editorial_asset"]
            if ps.get("editorial_overlay"):
                seg["editorial_overlay"] = ps["editorial_overlay"]
            if ps.get("transition_out"):
                seg["transition_out"] = ps["transition_out"]
            if ps.get("transition_dur") is not None:
                seg["transition_dur"] = ps["transition_dur"]
            segments.append(seg)
    return segments


def _derive_default_world_state(
    idx: int,
    n_shots: int,
    plan_shot: dict[str, Any],
    raw_shot: dict[str, Any],
    beat: dict[str, Any],
    *,
    has_sky_overlay: bool,
) -> dict[str, Any]:
    """Deterministically derive a coherent lighting/camera/depth state for one shot."""
    layout_mode = str(plan_shot.get("layout_mode") or "sky_stage")
    framing = str(plan_shot.get("framing") or "stage")
    archetype = str(plan_shot.get("archetype") or "")
    beat_mood = str(beat.get("mood") or "").strip().lower()
    text = " ".join(
        str(raw_shot.get(k) or "")
        for k in ("act", "narration", "narration_en", "text", "line", "quote")
    )

    # 1. Lighting state arc: establish -> tension / revelation -> resolve
    if idx == 0 and beat_mood != "tension":
        lighting = "establish_cool"
    elif idx == n_shots - 1 and n_shots >= 2 and beat_mood != "tension":
        lighting = "resolve_calm"
    elif beat_mood == "tension" or archetype == "empathy_shrug" or _RE_WORLD_TENSION_CUES.search(text):
        lighting = "tension_amber"
    elif beat_mood == "clarity" or _RE_WORLD_REVELATION_CUES.search(text):
        lighting = "revelation_gold"
    elif beat_mood == "warm" or archetype == "chest_sincere":
        lighting = "resolve_calm"
    else:
        frac = idx / max(1, n_shots - 1)
        if frac < 0.28:
            lighting = "establish_cool"
        elif frac < 0.78:
            lighting = "revelation_gold"
        else:
            lighting = "resolve_calm"

    # 2. Camera rig arc matching framing & layout safety
    if layout_mode == "editorial":
        camera_rig = "wide_establish"
    elif idx == n_shots - 1 and n_shots >= 2:
        camera_rig = "low_hero"
    elif idx == 0:
        camera_rig = "wide_establish"
    elif framing in {"medium", "closeup"} or layout_mode == "ted_closeup":
        camera_rig = "dolly_focus"
    elif lighting == "tension_amber":
        camera_rig = "dolly_focus"
    else:
        camera_rig = "orbit_drift" if (idx % 2 == 1) else "dolly_focus"

    camera_rig = plan_shot.get("suggested_camera", camera_rig)
    # 3. Atmosphere, depth motion & sky-zone legibility protection
    base = WORLD_STATE_DEFAULTS[lighting]
    if layout_mode == "editorial":
        sky_safe_dim = 0.0
    elif has_sky_overlay and layout_mode in {"sky_stage", "ted_closeup"}:
        sky_safe_dim = 0.72
    else:
        sky_safe_dim = 0.25

    return {
        "lighting_state": lighting,
        "camera_rig": camera_rig,
        "atmosphere": base["atmosphere"],
        "depth_motion": base["depth_motion"],
        "sky_safe_dim": sky_safe_dim,
        "transition_s": 0.0 if idx == 0 else 0.85,
    }


def _lookup_episode_world_override(
    world_overrides: Any,
    sid: int,
    idx: int,
) -> Any:
    if isinstance(world_overrides, dict):
        if sid in world_overrides:
            return world_overrides[sid]
        if str(sid) in world_overrides:
            return world_overrides[str(sid)]
    elif isinstance(world_overrides, (list, tuple)) and idx < len(world_overrides):
        return world_overrides[idx]
    return None


def _merge_world_override(base: dict[str, Any], raw: Any) -> tuple[dict[str, Any], bool]:
    """Apply an explicit string or dict world-state override onto *base*; return (merged, explicit_transition)."""
    out = dict(base)
    explicit_transition = False
    if raw is None:
        return out, explicit_transition
    if isinstance(raw, str):
        norm_light = normalize_lighting_state(raw)
        if norm_light is not None:
            out["lighting_state"] = norm_light
            d = WORLD_STATE_DEFAULTS[norm_light]
            out["atmosphere"] = d["atmosphere"]
            out["depth_motion"] = d["depth_motion"]
        return out, explicit_transition
    if not isinstance(raw, dict):
        return out, explicit_transition

    if raw.get("lighting_state") is not None or raw.get("lighting") is not None:
        norm_light = normalize_lighting_state(raw.get("lighting_state") or raw.get("lighting"))
        if norm_light is not None:
            out["lighting_state"] = norm_light
            d = WORLD_STATE_DEFAULTS[norm_light]
            if raw.get("atmosphere") is None:
                out["atmosphere"] = d["atmosphere"]
            if raw.get("depth_motion") is None:
                out["depth_motion"] = d["depth_motion"]
    if raw.get("camera_rig") is not None or raw.get("camera") is not None:
        norm_cam = normalize_camera_rig(raw.get("camera_rig") or raw.get("camera"))
        if norm_cam is not None:
            out["camera_rig"] = norm_cam
    if raw.get("atmosphere") is not None:
        out["atmosphere"] = _clamp_float(raw["atmosphere"], 0.2, 1.6, out["atmosphere"])
    if raw.get("depth_motion") is not None:
        out["depth_motion"] = _clamp_float(raw["depth_motion"], 0.4, 1.6, out["depth_motion"])
    if raw.get("sky_safe_dim") is not None:
        out["sky_safe_dim"] = _clamp_float(raw["sky_safe_dim"], 0.0, 1.0, out["sky_safe_dim"])
    trans_raw = raw.get("transition_s") if raw.get("transition_s") is not None else raw.get("world_transition_s")
    if trans_raw is not None:
        out["transition_s"] = _clamp_float(trans_raw, 0.0, 2.5, out["transition_s"])
        explicit_transition = True
    return out, explicit_transition


def build_world_timeline(
    plan_shots: list[dict[str, Any]],
    shots_raw: list[dict[str, Any]],
    beats_list: list[dict[str, Any]],
    *,
    duration: float,
    beats_mod: Any = None,
    has_sky_overlay: bool = True,
    default_transition_s: float = 1.35,
) -> list[dict[str, Any]]:
    """Build contiguous structured 3D background world-state timeline & annotate each shot.

    Priority per shot:
      1. Explicit per-beat ``world_state`` dict/str or flat beat keys (``lighting_state``, ``camera_rig``, ...)
      2. Episode-level ``THREE3D_WORLD_STATES`` / ``WORLD_STATES`` in ``beats.py``
      3. Deterministic narrative/layout-aware defaults (zero config needed for existing episodes)
    """
    n_shots = max(1, len(plan_shots))
    ep_overrides = None
    if beats_mod is not None:
        ep_overrides = getattr(beats_mod, "THREE3D_WORLD_STATES", None)
        if ep_overrides is None:
            ep_overrides = getattr(beats_mod, "WORLD_STATES", None)

    raw_segments: list[dict[str, Any]] = []
    for idx, ps in enumerate(plan_shots):
        raw = shots_raw[idx] if idx < len(shots_raw) else {}
        beat = beats_list[idx] if idx < len(beats_list) else {}
        sid = int(ps.get("id", idx + 1))

        state = _derive_default_world_state(
            idx, n_shots, ps, raw, beat, has_sky_overlay=has_sky_overlay
        )
        ep_ov = _lookup_episode_world_override(ep_overrides, sid, idx)
        state, exp_tr_ep = _merge_world_override(state, ep_ov)
        state, exp_tr_ws = _merge_world_override(state, beat.get("world_state"))
        flat_keys = {
            k: beat[k]
            for k in (
                "lighting_state",
                "camera_rig",
                "atmosphere",
                "depth_motion",
                "sky_safe_dim",
                "world_transition_s",
            )
            if k in beat and beat[k] is not None
        }
        state, exp_tr_flat = _merge_world_override(state, flat_keys if flat_keys else None)
        explicit_tr = exp_tr_ep or exp_tr_ws or exp_tr_flat

        st = max(0.0, float(ps.get("start", 0.0)))
        en = max(st, float(ps.get("end", duration)))
        seg_dur = max(0.05, en - st)
        if idx == 0 and not explicit_tr:
            tr_s = 0.0
        else:
            raw_tr = state["transition_s"] if explicit_tr else float(default_transition_s)
            tr_s = _clamp_float(
                raw_tr,
                0.0 if idx == 0 else 0.2,
                min(3.0, max(0.2, seg_dur * 0.65)),
                float(default_transition_s),
            )

        clean_state = {
            "lighting_state": state["lighting_state"],
            "camera_rig": state["camera_rig"],
            "atmosphere": round(float(state["atmosphere"]), 3),
            "depth_motion": round(float(state["depth_motion"]), 3),
            "sky_safe_dim": round(float(state["sky_safe_dim"]), 3),
            "transition_s": round(float(tr_s), 3),
        }
        ps["world_state"] = dict(clean_state)
        raw_segments.append({
            "start": round(st, 4),
            "end": round(en, 4),
            "shot_ids": [sid],
            **clean_state,
        })

    if not raw_segments:
        d = WORLD_STATE_DEFAULTS["establish_cool"]
        return [{
            "start": 0.0,
            "end": round(float(duration), 4),
            "shot_ids": [1],
            "lighting_state": "establish_cool",
            "camera_rig": "wide_establish",
            "atmosphere": d["atmosphere"],
            "depth_motion": d["depth_motion"],
            "sky_safe_dim": 0.72 if has_sky_overlay else 0.25,
            "transition_s": 0.0,
        }]

    # Enforce strict temporal contiguity [0.0 .. duration] with zero gaps/overlaps
    raw_segments[0]["start"] = 0.0
    for i in range(1, len(raw_segments)):
        prev_end = raw_segments[i - 1]["end"]
        cur_start = raw_segments[i]["start"]
        if abs(cur_start - prev_end) > 1e-4:
            raw_segments[i]["start"] = prev_end
        if raw_segments[i]["end"] < raw_segments[i]["start"]:
            raw_segments[i]["end"] = raw_segments[i]["start"]
    dur_r = round(float(duration), 4)
    if raw_segments[-1]["end"] < dur_r:
        raw_segments[-1]["end"] = dur_r
    elif raw_segments[-1]["end"] > dur_r and dur_r > raw_segments[-1]["start"]:
        raw_segments[-1]["end"] = dur_r

    # Merge contiguous segments that share identical visual state
    merged: list[dict[str, Any]] = []
    state_keys = ("lighting_state", "camera_rig", "atmosphere", "depth_motion", "sky_safe_dim")
    for seg in raw_segments:
        if merged and all(merged[-1][k] == seg[k] for k in state_keys):
            merged[-1]["end"] = seg["end"]
            merged[-1]["shot_ids"].extend(seg["shot_ids"])
        else:
            merged.append(seg)
    return merged


def apply_hero_broll_to_layout_segments(
    layout_segments: list[dict[str, Any]],
    hero_slots: list[dict[str, Any]] | None,
) -> list[dict[str, Any]]:
    """Inject prepared 4s GenAI Hero B-Roll slots into Mode A editorial segments cleanly."""
    if not hero_slots:
        return list(layout_segments or [])
    out = [dict(seg) for seg in (layout_segments or [])]
    for slot in hero_slots:
        t0 = round(float(slot.get("start", 0.0)), 4)
        t1 = round(float(slot.get("end", t0 + 4.0)), 4)
        new_seg: dict[str, Any] = {
            "mode": "editorial",
            "start": t0,
            "end": t1,
            "shot_ids": [int(slot.get("shot_id", 1))],
            "pip_mode": str(slot.get("pip_mode") or "hidden"),
            "editorial_asset": str(slot["editorial_asset"]),
            "transition_out": str(slot.get("transition_out") or "zoom_out"),
            "transition_dur": float(slot.get("transition_dur", 0.45)),
        }
        if slot.get("editorial_overlay"):
            new_seg["editorial_overlay"] = str(slot["editorial_overlay"])
        # Trim or replace overlapping opening/climax segment boundaries cleanly
        updated: list[dict[str, Any]] = []
        inserted = False
        for seg in out:
            s0, s1 = float(seg.get("start", 0.0)), float(seg.get("end", 0.0))
            if s1 <= t0 + 1e-3 or s0 >= t1 - 1e-3:
                if not inserted and s0 >= t1 - 1e-3:
                    updated.append(new_seg)
                    inserted = True
                updated.append(seg)
            else:
                if s0 < t0 - 0.05:
                    left = dict(seg)
                    left["end"] = t0
                    updated.append(left)
                if not inserted:
                    updated.append(new_seg)
                    inserted = True
                if s1 > t1 + 0.05:
                    right = dict(seg)
                    right["start"] = t1
                    updated.append(right)
        if not inserted:
            updated.append(new_seg)
        out = updated
    return out

BAND_EDGES = (
    (120, 320),
    (320, 620),
    (620, 1050),
    (1050, 1700),
    (1700, 2600),
    (2600, 4000),
    (4000, 6800),
)

# Physical calibration: 1.72m robot occupies 19.8% of portrait height (34% landscape)
ROBOT_HEIGHT_M = 1.72
PORTRAIT_H_FRAC = 0.198
LANDSCAPE_H_FRAC = 0.34
STEP_LENGTH_M = 0.52       # Calm, natural human half-stride (~0.52m per step)
CALM_STEP_SEC = 0.68       # Unhurried human walk cadence (~1.47 steps/s, ~0.76 m/s)


def pixels_per_meter(width: int, height: int) -> float:
    h_frac = PORTRAIT_H_FRAC if height > width else LANDSCAPE_H_FRAC
    return (float(height) * h_frac) / ROBOT_HEIGHT_M


def _smoothstep(e0: float, e1: float, x: float) -> float:
    t = max(0.0, min(1.0, (x - e0) / max(1e-6, e1 - e0)))
    return t * t * (3.0 - 2.0 * t)


def _smootherstep(e0: float, e1: float, x: float) -> float:
    t = max(0.0, min(1.0, (x - e0) / max(1e-6, e1 - e0)))
    return t * t * t * (t * (t * 6.0 - 15.0) + 10.0)


def _read_mono_wav(wav_path: Path) -> tuple[np.ndarray, int]:
    with wave.open(str(wav_path), "rb") as w:
        sr = int(w.getframerate())
        nch = int(w.getnchannels())
        sw = int(w.getsampwidth())
        raw = w.readframes(w.getnframes())
    if sw == 2:
        arr = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    elif sw == 4:
        arr = np.frombuffer(raw, dtype=np.int32).astype(np.float32) / 2147483648.0
    else:
        arr = np.frombuffer(raw, dtype=np.uint8).astype(np.float32) / 128.0 - 1.0
    if nch > 1:
        arr = arr.reshape(-1, nch).mean(axis=1)
    return arr, sr


def extract_acoustic_frames(
    wav_path: Path | None,
    duration: float,
    fps: int = 30,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Return (frames, emphasis_peaks) at ``fps`` frames per second."""
    n_frames = max(1, int(math.ceil(max(0.1, float(duration)) * fps)))
    if wav_path is None or not Path(wav_path).is_file():
        empty_frames = [
            {
                "t": round(i / fps, 4),
                "rms": 0.0,
                "mouth": 0.0,
                "speaking": 0.0,
                "onset": 0.0,
                "bands": [0.0] * len(BAND_EDGES),
            }
            for i in range(n_frames)
        ]
        return empty_frames, []

    mono, sr = _read_mono_wav(Path(wav_path))
    if len(mono) == 0:
        return extract_acoustic_frames(None, duration, fps=fps)

    hop = sr / float(fps)
    win_len = max(256, int(sr * 0.048))
    hann = np.hanning(win_len)
    freqs = np.fft.rfftfreq(win_len, d=1.0 / sr)
    band_masks = [(freqs >= lo) & (freqs < hi) for lo, hi in BAND_EDGES]

    rms_raw = np.zeros(n_frames, dtype=np.float32)
    bands_raw = np.zeros((n_frames, len(BAND_EDGES)), dtype=np.float32)

    for i in range(n_frames):
        center = int((i + 0.5) * hop)
        start = max(0, center - win_len // 2)
        seg = mono[start : start + win_len]
        if len(seg) < win_len:
            seg = np.pad(seg, (0, win_len - len(seg)))
        rms_raw[i] = float(np.sqrt(np.mean(seg * seg)))
        spec = np.abs(np.fft.rfft(seg * hann))
        for b, mask in enumerate(band_masks):
            bands_raw[i, b] = float(np.sqrt(np.mean(spec[mask] ** 2))) if mask.any() else 0.0

    rms_scale = max(float(np.percentile(rms_raw, 96)), 1e-4)
    rms_norm = np.clip(rms_raw / rms_scale, 0.0, 1.25)
    mouth_open = np.clip(gaussian_filter1d(rms_norm, sigma=0.75) ** 0.72, 0.0, 1.0)
    speaking = np.clip(gaussian_filter1d((rms_norm > 0.14).astype(np.float32), sigma=1.4), 0.0, 1.0)

    rms_smooth = gaussian_filter1d(rms_norm, sigma=1.1)
    onset = np.maximum(0.0, np.diff(rms_smooth, prepend=rms_smooth[0]))
    onset = gaussian_filter1d(np.clip(onset * 3.8, 0.0, 1.0), sigma=0.9)

    bands_norm = np.zeros_like(bands_raw)
    for b in range(bands_raw.shape[1]):
        sc = max(float(np.percentile(bands_raw[:, b], 96)), 1e-4)
        bands_norm[:, b] = np.clip(gaussian_filter1d(bands_raw[:, b] / sc, sigma=0.65) ** 0.75, 0.0, 1.0)

    energy_score = 0.65 * rms_smooth + 0.35 * onset
    peaks: list[dict[str, Any]] = []
    min_gap = int(round(1.35 * fps))
    last_i = -min_gap
    for i in range(2, n_frames - 2):
        if i - last_i < min_gap:
            continue
        v = float(energy_score[i])
        if (
            v >= 0.48
            and speaking[i] >= 0.45
            and v >= float(energy_score[i - 1])
            and v >= float(energy_score[i + 1])
        ):
            peaks.append({
                "t": round(i / fps, 3),
                "strength": round(min(1.0, v / 0.92), 3),
            })
            last_i = i

    frames = [
        {
            "t": round(i / fps, 4),
            "rms": round(float(rms_norm[i]), 3),
            "mouth": round(float(mouth_open[i]), 3),
            "speaking": round(float(speaking[i]), 3),
            "onset": round(float(onset[i]), 3),
            "bands": [round(float(v), 3) for v in bands_norm[i]],
        }
        for i in range(n_frames)
    ]
    return frames, peaks


def _classify_shot_archetype(
    idx: int,
    total_shots: int,
    shot: dict[str, Any],
    beat: dict[str, Any],
    has_sky_overlay: bool,
) -> tuple[str, str, str]:
    """Return (archetype, mood, gaze_mode) for one shot."""
    explicit = str(beat.get("three3d_style") or "").strip().lower()
    pose = str(beat.get("pose") or "").strip().lower()
    actions = beat.get("actions") or []
    if not pose and isinstance(actions, (list, tuple)) and actions:
        first_act = actions[0]
        if isinstance(first_act, dict):
            pose = str(first_act.get("pose") or "").strip().lower()

    beat_mood = str(beat.get("mood") or "").strip().lower()
    text = f"{shot.get('text') or ''} {shot.get('narration') or ''} {shot.get('line') or ''}".lower()

    if explicit in ARCHETYPES:
        archetype = explicit
    elif idx == total_shots - 1:
        archetype = "confident_closer"
    elif idx == 0:
        archetype = "hook_direct"
    elif pose in {"shrug", "cross_arms", "shake_head", "think", "crouch"} or beat_mood == "tension" or "?" in text or "？" in text:
        archetype = "empathy_shrug"
    elif pose in {"heart", "breathe", "reflect", "bow"}:
        archetype = "chest_sincere"
    elif pose in {"look_up", "point", "celebrate", "wave", "clap", "jump"}:
        archetype = "present_sky" if has_sky_overlay else "hook_direct"
    elif pose in {"explain", "read"} or any(tok in text for tok in ("first", "second", "third", "step", "1.", "2.", "3.", "首先", "其次", "最后", "第一", "第二", "第三")):
        archetype = "enumerate_123"
    elif has_sky_overlay:
        cycle = ("present_sky", "enumerate_123", "hook_direct", "chest_sincere")
        archetype = cycle[idx % len(cycle)]
    else:
        cycle = ("hook_direct", "enumerate_123", "empathy_shrug", "chest_sincere")
        archetype = cycle[idx % len(cycle)]

    if archetype == "empathy_shrug":
        mood = "empathy"
    elif archetype in {"confident_closer", "chest_sincere"} or beat_mood == "warm":
        mood = "happy"
    elif pose in {"think", "reflect", "read"}:
        mood = "think"
    else:
        mood = "engaged"

    if archetype == "present_sky" and has_sky_overlay:
        gaze = "sky_checkin"
    elif archetype == "empathy_shrug":
        gaze = "camera_tilt"
    else:
        gaze = "camera"

    return archetype, mood, gaze


def _compute_blink_times(duration: float, shot_starts: list[float]) -> list[float]:
    blinks: list[float] = []
    t = 1.45
    step_idx = 0
    while t < duration - 0.25:
        blinks.append(round(t, 3))
        t += 2.85 + ((step_idx * 37) % 10) * 0.14
        step_idx += 1

    for st in shot_starts[1:]:
        cand = round(max(0.3, st - 0.12), 3)
        if cand < duration - 0.25 and all(abs(cand - b) > 0.85 for b in blinks):
            blinks.append(cand)
    return sorted(blinks)


SEMANTIC_CUE_KINDS = (
    "compare_ab",
    "think_temple",
    "sky_guide",
    "count_steps",
    "heart_sincere",
)

_RE_COMPARE_AB = re.compile(
    r"(\bvs\.?\b|\bversus\b|\binstead of\b|\brather than\b|\bcompare\b|\bbetter than\b|"
    r"flat\s+cutout|还是|而不是|不是.+而是|相比|对比|一边.+一边|一面.+一面|\d+\s*[万千百亿%元块]?\s*(?:vs|对|比|还是)\s*\d+)",
    re.IGNORECASE,
)
_RE_THINK_TEMPLE = re.compile(
    r"(问自己|想一想|仔细想|思考|试想|为什么|难道|有没有想过|一个问题|你会发现|"
    r"\bask yourself\b|\bwhy\s+settle\b|\bimagine\b|\bthink about\b|\bwonder\b|\bquestion\b)",
    re.IGNORECASE,
)
_RE_SKY_GUIDE = re.compile(
    r"(你看|看看|画面|图表|数据|曲线|结构|上方|动画|模型|演示|看板|榜单|"
    r"\blook at\b|\bsee how\b|\bchart\b|\bgraph\b|\bdiagram\b|\blive 3d\b|\breal-time\b|\btalking narrator\b|\bscreen\b|\bvisual\b)",
    re.IGNORECASE,
)
_RE_COUNT_STEPS = re.compile(
    r"(第一|第二|第三|第四|首先|其次|最后|步骤|三点|两点|三条|"
    r"\bfirst\b|\bsecond\b|\bthird\b|\bstep\s*[1-4]\b|\b1\.|\b2\.|\b3\.)",
    re.IGNORECASE,
)
_RE_HEART_SINCERE = re.compile(
    r"(其实|真诚|实用|排场|本质|真正|核心|记住|关键是|说到底|真心|"
    r"\bhonestly\b|\bpractical\b|\bmatters\b|\bcore\b|\bheart\b|\btruth\b|\bremember\b|\bauthenti)",
    re.IGNORECASE,
)


def extract_semantic_cues(
    shots_raw: list[dict[str, Any]],
    duration: float,
    *,
    has_sky_overlay: bool = True,
    cover_end: float = 1.55,
    walk_segments: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Extract time-stamped semantic gesture & gaze anchors from subtitles + visual keyframes.

    Kinds:
      - ``compare_ab``: left hand holds low (option A) -> right hand raises higher (option B)
      - ``think_temple``: right index finger taps temple + curious head tilt + asymmetric brow
      - ``sky_guide``: look up at Manim sky animation -> return eye contact -> friendly nod
      - ``count_steps``: rhythmic open-hand enumeration beats
      - ``heart_sincere``: left hand over glowing heart core + warm open right hand
    """
    cues: list[dict[str, Any]] = []
    min_start = max(0.25, float(cover_end) * 0.72)
    walks = list(walk_segments or [])

    def _overlaps(t0: float, t1: float, pad: float = 0.25) -> bool:
        return any(not (t1 + pad <= c["t_start"] or t0 - pad >= c["t_end"]) for c in cues)

    def _clamp_around_walks(t0: float, t1: float, max_end: float) -> tuple[float, float] | None:
        """If a semantic cue falls inside a walk segment, nudge it cleanly right after the robot plants its feet."""
        for seg in walks:
            wt0 = float(seg["t0"]) - 0.25
            wt1 = float(seg["t1"]) + 0.28
            if t0 < wt1 and t1 > wt0:
                t0 = max(t0, wt1)
                t1 = min(max_end, max(t1, t0 + 1.55))
        if t1 - t0 < 0.85:
            return None
        return t0, t1

    # 1. Subtitle-level fine-grained semantic matching (highest precision!)
    for idx, sh in enumerate(shots_raw):
        sh_end = min(float(duration) - 0.15, float(sh.get("end", duration)))
        subs = sh.get("subs") or []
        if not subs:
            txt = str(sh.get("narration") or sh.get("text") or sh.get("line") or "").strip()
            if txt:
                subs = [{"start": float(sh.get("start", 0.0)), "end": float(sh.get("end", 0.0)), "text": txt}]
        for sub in subs:
            text = str(sub.get("text") or "").strip()
            if not text:
                continue
            t0 = max(min_start, float(sub.get("start", 0.0)))
            t1 = min(sh_end, float(sub.get("end", t0 + 1.5)))
            if t1 - t0 < 0.75:
                t1 = min(sh_end, t0 + 1.45)
            clamped = _clamp_around_walks(t0, t1, sh_end)
            if clamped is None:
                continue
            t0, t1 = clamped
            if t1 <= t0 + 0.5 or _overlaps(t0, t1, pad=0.18):
                continue

            kind: str | None = None
            strength = 0.92
            if _RE_COMPARE_AB.search(text):
                kind = "compare_ab"
                t1 = min(sh_end, max(t1, t0 + 2.1))
            elif _RE_THINK_TEMPLE.search(text) or ("?" in text or "？" in text):
                kind = "think_temple"
                t1 = min(sh_end, max(t1, t0 + 1.6))
            elif has_sky_overlay and _RE_SKY_GUIDE.search(text):
                kind = "sky_guide"
                t1 = min(sh_end, max(t1, t0 + 2.2))
            elif _RE_COUNT_STEPS.search(text):
                kind = "count_steps"
            elif _RE_HEART_SINCERE.search(text):
                kind = "heart_sincere"
                strength = 0.85

            if kind:
                cues.append({
                    "t_start": round(t0, 3),
                    "t_end": round(t1, 3),
                    "kind": kind,
                    "side": -1 if (idx % 2 == 0) else 1,
                    "strength": strength,
                    "trigger": text[:48],
                })

    # 2. Automatic visual-keyframe sky gaze check-ins when a new sky panel / act appears
    if has_sky_overlay and shots_raw:
        last_sky_t = -10.0
        for idx, sh in enumerate(shots_raw):
            st = float(sh.get("start", 0.0))
            en = min(float(duration) - 0.25, float(sh.get("end", st + 2.0)))
            has_diag = bool(sh.get("diagram_zh") or sh.get("diagram_en") or idx == 0)
            if not has_diag:
                continue
            cand_t0 = max(float(cover_end) + 0.35, st + 0.45) if idx == 0 else st + 0.55
            cand_t1 = min(en, cand_t0 + 2.35)
            clamped = _clamp_around_walks(cand_t0, cand_t1, en)
            if clamped is None:
                continue
            cand_t0, cand_t1 = clamped
            if cand_t1 - cand_t0 < 1.35:
                continue
            if cand_t0 - last_sky_t < 6.5:
                continue
            if not _overlaps(cand_t0, cand_t1, pad=0.45):
                cues.append({
                    "t_start": round(cand_t0, 3),
                    "t_end": round(cand_t1, 3),
                    "kind": "sky_guide",
                    "side": -1 if (idx % 2 == 0) else 1,
                    "strength": 0.90,
                    "trigger": f"sky_keyframe_shot_{sh.get('id', idx + 1)}",
                })
                last_sky_t = cand_t0

    cues.sort(key=lambda c: c["t_start"])
    return cues


def build_stage_track(
    plan_shots: list[dict[str, Any]],
    duration: float,
    fps: int,
    *,
    walk_in_enabled: bool,
    pace_enabled: bool,
    cover_end: float,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[float]]:
    """Build deterministic always-forward walk segments + Steadicam-tracked 30fps stage track.

    Key cinema guarantees:
      1. Always walks forward along the midnight road (``dir = +1``, never walking backward!)
         so passing streetlamps, mountains, and pines create a continuous journey sensation.
      2. Every walk segment has an EXACT integer number of steps (2 or 3 calm steps at ~0.72 m/s),
         so every stop plants both boots cleanly on the road before smoothly pivoting to face camera.
      3. Exports ``stop_marks`` (the exact world X coordinates where the robot stops to speak) so
         ``stage_world.js`` automatically places streetlamps cleanly to the side of every stop mark.
    """
    segments: list[dict[str, Any]] = []
    cur_x = 0.0
    stop_marks_set: set[float] = {0.0}

    # Segment 0: Calm 3-step forward walk-in from left (~1.56m over ~2.15s)
    if walk_in_enabled and plan_shots and plan_shots[0].get("framing") != "closeup":
        steps_in = 3
        dist_in = steps_in * STEP_LENGTH_M  # 1.56m
        dur_in = max(2.05, min(2.45, steps_in * CALM_STEP_SEC + 0.15))
        start_x = -dist_in
        segments.append({
            "kind": "walk_in",
            "t0": 0.0,
            "t1": round(dur_in, 4),
            "x0": round(start_x, 4),
            "x1": 0.0,
            "steps": steps_in,
            "dir": 1,
        })
        cur_x = 0.0

    # Always-forward journey rhythm across body shots:
    # - Shot 0 (after walk-in): stands calmly planted to deliver the opening hook.
    # - Middle shots: walks 2-3 calm steps FORWARD (+X) to the next road mark, stops & turns to audience!
    # - Final shot: stands planted for the warm closing manifesto.
    n_shots = len(plan_shots)
    for idx, s in enumerate(plan_shots):
        if not pace_enabled or s.get("framing") in {"closeup", "medium"}:
            continue
        move_pref = str(s.get("move") or "auto").lower()
        st = float(s["start"])
        en = float(s["end"])
        shot_dur = en - st

        if move_pref == "stand":
            continue
        if move_pref == "auto":
            if idx == 0 or idx == n_shots - 1:
                continue
            if n_shots > 5 and (idx % 3 == 0):
                continue

        if shot_dur < 2.6:
            continue

        # Always advance forward (+1) along the midnight road unless explicitly forced left in beats.py
        d = -1 if move_pref == "left" else 1
        steps = 3 if shot_dur >= 4.2 else 2
        target_x = cur_x + d * steps * STEP_LENGTH_M

        walk_dur = round(steps * (CALM_STEP_SEC + 0.06), 4)
        t0 = round(st + 0.28, 4)
        t1 = round(min(en - 0.55, t0 + walk_dur), 4)
        if t1 - t0 < steps * 0.58:
            steps = 2
            target_x = cur_x + d * steps * STEP_LENGTH_M
            t1 = round(min(en - 0.45, t0 + steps * (CALM_STEP_SEC + 0.04)), 4)

        if t1 > t0 + 1.0:
            segments.append({
                "kind": "pace",
                "t0": t0,
                "t1": t1,
                "x0": round(cur_x, 4),
                "x1": round(target_x, 4),
                "steps": steps,
                "dir": d,
            })
            cur_x = target_x
            stop_marks_set.add(round(cur_x, 4))

    stop_marks = sorted(stop_marks_set)

    # Sample 30fps robot_world_x, step_phase, walk_blend, travel_dir, in_entrance
    n_frames = max(1, int(math.ceil(max(0.1, duration) * fps)))
    dt = 1.0 / float(fps)

    robot_xs = np.zeros(n_frames, dtype=np.float64)
    step_phases = np.zeros(n_frames, dtype=np.float64)
    walk_blends = np.zeros(n_frames, dtype=np.float64)
    profile_weights = np.zeros(n_frames, dtype=np.float64)
    travel_dirs = np.ones(n_frames, dtype=np.float64)
    in_entrances = np.zeros(n_frames, dtype=np.float64)

    for i in range(n_frames):
        t = i * dt
        # Resolve active or most recent segment
        x_val = segments[0]["x0"] if (segments and segments[0]["kind"] == "walk_in") else 0.0
        phase_val = 0.0
        blend_val = 0.0
        prof_val = 0.0
        dir_val = 1.0
        ent_val = 0.0

        for seg in segments:
            t0, t1 = seg["t0"], seg["t1"]
            is_ent = seg["kind"] == "walk_in"
            # Extra ~0.35s smooth turn-out AFTER feet plant so the robot turns cleanly to face the audience!
            turn_out_end = t1 + 0.36
            turn_in_start = t0 if is_ent else max(0.0, t0 - 0.32)

            if t < turn_in_start:
                break
            elif t < t0:
                # Smoothly pivot from front-facing to clean side profile just before stepping off
                x_val = seg["x0"]
                dir_val = float(seg["dir"])
                prof_val = _smoothstep(turn_in_start, t0, t)
                break
            elif t <= t1:
                u = (t - t0) / max(1e-6, t1 - t0)
                u_pos = 0.35 * _smootherstep(0.0, 1.0, u) + 0.65 * _smoothstep(0.0, 1.0, u)
                x_val = seg["x0"] + (seg["x1"] - seg["x0"]) * u_pos
                phase_val = u_pos * float(seg["steps"])
                ramp_in = 1.0 if is_ent else _smoothstep(0.0, 0.14, u)
                ramp_out = 1.0 - _smoothstep(0.84, 1.0, u)
                blend_val = ramp_in * ramp_out
                # Stay in clean natural side profile throughout the walk (no awkward neck-twist!)
                prof_val = 1.0
                dir_val = float(seg["dir"])
                if is_ent:
                    ent_val = 1.0
                break
            elif t <= turn_out_end:
                # Feet are planted at x1; smoothly turn whole body from side profile to face the viewer!
                x_val = seg["x1"]
                dir_val = float(seg["dir"])
                prof_val = 1.0 - _smoothstep(t1, turn_out_end, t)
                if is_ent:
                    ent_val = prof_val
                break
            else:
                x_val = seg["x1"]
                dir_val = float(seg["dir"])

        robot_xs[i] = x_val
        step_phases[i] = phase_val
        walk_blends[i] = blend_val
        profile_weights[i] = prof_val
        travel_dirs[i] = dir_val
        in_entrances[i] = ent_val

    # Stage Cameraman Steadicam tracking (`cam_world_x`):
    # - Stays locked at 0.0 during walk-in so the robot visibly walks INTO the frame from the left!
    # - After walk-in, follows `robot_world_x` with a smooth critically-damped 2nd-order spring
    #   (feels like a real stage camera operator panning gently behind the speaker!).
    cam_xs = np.zeros(n_frames, dtype=np.float64)
    cam_x = 0.0
    cam_v = 0.0
    walk_in_end = segments[0]["t1"] if (segments and segments[0]["kind"] == "walk_in") else 0.0
    omega = 2.8  # gentle Steadicam follow natural frequency (rad/s)
    for i in range(n_frames):
        t = i * dt
        if t < walk_in_end:
            target = 0.0
        else:
            target = float(robot_xs[i])
        # Critically damped spring integration: a = omega^2*(target - x) - 2*omega*v
        acc = (omega * omega) * (target - cam_x) - 2.0 * omega * cam_v
        cam_v += acc * dt
        cam_x += cam_v * dt
        cam_xs[i] = cam_x

    track = [
        {
            "rx": round(float(robot_xs[i]), 4),
            "cx": round(float(cam_xs[i]), 4),
            "phase": round(float(step_phases[i]), 4),
            "walk": round(float(walk_blends[i]), 4),
            "prof": round(float(profile_weights[i]), 4),
            "dir": int(travel_dirs[i]),
            "ent": round(float(in_entrances[i]), 4),
        }
        for i in range(n_frames)
    ]
    return segments, track, stop_marks


def resolve_episode_world_theme(
    timeline: dict[str, Any],
    beats_mod: Any = None,
    episode_folder: Path | None = None,
) -> str:
    """Resolve the active 3D world theme in strict priority order:

    1. Explicit ``THREE3D_WORLD_THEME`` / ``WORLD_THEME`` in ``beats.py`` (when not ``auto``)
    2. Persisted ``orchestration_plan_<lang>.json`` from ``vagent route``
    3. Automatic topic-based classification from the episode's script / timeline narration
    """
    from vagent.orchestrator import normalize_world_theme, select_world_theme

    # 1. Explicit manual override in beats.py
    if beats_mod is not None:
        raw_theme = getattr(beats_mod, "THREE3D_WORLD_THEME", None) or getattr(beats_mod, "WORLD_THEME", None)
        if raw_theme and str(raw_theme).strip().lower() not in {"", "auto", "none"}:
            norm = normalize_world_theme(raw_theme)
            if norm is not None:
                return norm
            raw_clean = str(raw_theme).strip().lower().replace("-", "_").replace(" ", "_")
            if raw_clean in {"lakeside_golden", "lakeside_cobalt", "midnight_road_real", "real_plate"} or raw_clean.endswith("_real"):
                return raw_clean

    # 2. Orchestration plan generated by `vagent route`
    if episode_folder is not None:
        lang = str(timeline.get("lang") or "zh")
        review_dir = Path(episode_folder) / "robot2" / "review"
        for cand_name in (f"orchestration_plan_{lang}.json", "orchestration_plan_zh.json", "orchestration_plan_en.json"):
            p = review_dir / cand_name
            if p.is_file():
                try:
                    data = json.loads(p.read_text(encoding="utf-8"))
                    ep_theme = (data.get("episode") or {}).get("world_theme")
                    norm = normalize_world_theme(ep_theme)
                    if norm is not None:
                        return norm
                except (OSError, json.JSONDecodeError):
                    pass

    # 3. Topic-based auto detection from timeline text
    parts: list[str] = []
    cov = timeline.get("cover") or {}
    if cov.get("title"):
        parts.append(str(cov["title"]))
    if timeline.get("title"):
        parts.append(str(timeline["title"]))
    for s in timeline.get("shots") or []:
        for k in ("narration", "narration_en", "text", "line"):
            if s.get(k):
                parts.append(str(s[k]))
    theme, _, _ = select_world_theme("\n".join(parts))
    return theme


def build_speech_plan(
    wav_path: Path | None,
    timeline: dict[str, Any],
    beats_mod: Any = None,
    *,
    fps: int = 30,
    width: int = 1080,
    height: int = 1920,
    ground_y_ratio: float = 0.70,
    has_sky_overlay: bool = True,
    cover_end: float = 1.55,
    clip_start: float = 0.0,
    episode_folder: Path | None = None,
    fast_hook: bool = False,
    background_only: bool | None = None,
    world_spec: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a complete deterministic 3D storytelling plan JSON dict for Three.js."""
    duration = float(timeline.get("duration") or 0.0)
    shots_raw = list(timeline.get("shots") or [])
    if duration <= 0.0 and shots_raw:
        duration = max(float(s.get("end", 0.0)) for s in shots_raw)
    duration = max(0.5, duration)

    beats_raw = getattr(beats_mod, "BEATS", None) if beats_mod is not None else None
    frames, peaks = extract_acoustic_frames(wav_path, duration, fps=fps)

    default_framing = str(getattr(beats_mod, "THREE3D_FRAMING", "") or "").strip().lower()
    if default_framing not in {"stage", "medium", "closeup"}:
        default_framing = "stage" if has_sky_overlay else "closeup"

    world_theme = resolve_episode_world_theme(timeline, beats_mod, episode_folder)
    resolved_world_spec = build_world_spec(
        world_theme,
        beats_mod,
        background_only=background_only,
        world_spec_override=world_spec,
    )
    bg_only_on = bool(resolved_world_spec["background_only"])
    lock_framing_on = bool(resolved_world_spec["camera"]["lock_framing"])

    fast_hook_on = bool(fast_hook or getattr(beats_mod, "FAST_HOOK", False))
    # Keep robot calmly grounded on static real-world plates & quantum vault (no off-road lateral walking!)
    stationary_world_on = (
        world_theme in {"quantum_vault", "midnight_road_real", "real_plate"}
        or world_theme.endswith("_real")
    )
    walk_in_enabled = (
        (not fast_hook_on)
        and (not bg_only_on)
        and (not stationary_world_on)
        and bool(getattr(beats_mod, "THREE3D_WALK_IN", default_framing == "stage"))
        and clip_start <= 0.05
    )
    pace_enabled = (
        (not bg_only_on)
        and (not stationary_world_on)
        and bool(getattr(beats_mod, "THREE3D_PACE", default_framing == "stage"))
    )
    auto_closeups = (
        (not bg_only_on)
        and (not lock_framing_on)
        and bool(getattr(beats_mod, "THREE3D_CLOSEUPS", default_framing == "stage"))
    )
    multi_layout = bool(getattr(beats_mod, "THREE3D_LAYOUT_MODES", getattr(beats_mod, "MULTI_LAYOUT", False)))
    # Also auto-enable multi-layout if any shot explicitly specifies `layout_mode`
    if isinstance(beats_raw, dict) and any(
        isinstance(b, dict) and b.get("layout_mode") for b in beats_raw.values()
    ):
        multi_layout = True
    elif isinstance(beats_raw, (list, tuple)) and any(
        isinstance(b, dict) and b.get("layout_mode") for b in beats_raw
    ):
        multi_layout = True

    glb_raw = getattr(beats_mod, "THREE3D_GLB_MODEL", None) if beats_mod is not None else None
    glb_model: str | None = None
    if glb_raw:
        gp = Path(str(glb_raw)).expanduser()
        if not gp.is_absolute() and episode_folder is not None:
            gp = (Path(episode_folder) / gp).resolve()
        else:
            gp = gp.resolve()
        glb_model = str(gp)

    plan_shots: list[dict[str, Any]] = []
    shot_starts: list[float] = []
    beats_list: list[dict[str, Any]] = []
    n_shots = max(1, len(shots_raw))
    explicit_framings: list[bool] = []
    semantic = bool(getattr(beats_mod, "THREE3D_SEMANTIC_DIRECTION", False))
    if semantic:
        from vagent.episode.semantics import direction, scene_cues, shot_text
        cues = scene_cues(shots_raw) if has_sky_overlay else [None] * len(shots_raw)
    for idx, s in enumerate(shots_raw):
        st = float(s.get("start", 0.0))
        en = float(s.get("end", duration))
        sid = int(s.get("id", idx + 1))
        if isinstance(beats_raw, dict):
            beat = beats_raw.get(sid) or beats_raw.get(str(sid)) or {}
        elif isinstance(beats_raw, (list, tuple)) and idx < len(beats_raw):
            beat = beats_raw[idx] if isinstance(beats_raw[idx], dict) else {}
        else:
            beat = {}
        camera = None
        if semantic:
            defaults = direction(shot_text(s), cues[idx], opening=idx == 0, closing=idx == n_shots - 1)
            camera = defaults.pop("camera_rig", None)
            if has_sky_overlay and any(cues) and idx < n_shots - 1:
                defaults.setdefault("layout_mode", "sky_stage")
            if (beat.get("layout_mode") or s.get("layout_mode") or beat.get("three3d_framing")
                    or beat.get("editorial_asset") or beat.get("evidence_card") or lock_framing_on):
                defaults = {}
                camera = None
            beat = {**defaults, **beat}
        beats_list.append(beat)
        archetype, mood, gaze = _classify_shot_archetype(idx, n_shots, s, beat, has_sky_overlay)
        raw_framing = str(beat.get("three3d_framing") or "").strip().lower()
        has_explicit = raw_framing in {"stage", "medium", "closeup"}
        framing = raw_framing if has_explicit else default_framing
        explicit_framings.append(has_explicit)
        move_pref = str(beat.get("three3d_move") or "auto").strip().lower()
        plan_shots.append({
            "id": sid,
            "start": round(st, 4),
            "end": round(en, 4),
            "archetype": archetype,
            "mood": mood,
            "gaze": gaze,
            "framing": framing,
            "move": move_pref,
            "has_quote": bool(str(s.get("quote") or "").strip()),
            "hand_side": -1 if (idx % 2 == 0) else 1,
        })
        if camera:
            plan_shots[-1]["suggested_camera"] = camera
        shot_starts.append(st)

    # P5 TED-talk framing micro-variation: smoothly push into waist-up `medium` on 1-2 stationary
    # gold-quote / climax shots (never while walking, never on opening hook) when enabled.
    if auto_closeups and default_framing == "stage" and len(plan_shots) >= 4:
        # 1. Closing manifesto beat -> warm medium push-in
        last_idx = len(plan_shots) - 1
        last_shot = plan_shots[last_idx]
        if (
            not explicit_framings[last_idx]
            and (last_shot["end"] - last_shot["start"]) >= 2.2
            and last_shot["move"] in {"auto", "stand"}
        ):
            last_shot["framing"] = "medium"
            last_shot["move"] = "stand"
        # 2. One middle climax beat (prefer explicit quote or chest_sincere in the middle third)
        mid_candidates = [
            i for i in range(2, len(plan_shots) - 1)
            if not explicit_framings[i]
            and plan_shots[i]["move"] in {"auto", "stand"}
            and (plan_shots[i]["end"] - plan_shots[i]["start"]) >= 3.0
            and (plan_shots[i]["has_quote"] or plan_shots[i]["archetype"] == "chest_sincere")
        ]
        if mid_candidates:
            pick = mid_candidates[len(mid_candidates) // 2]
            plan_shots[pick]["framing"] = "medium"
            plan_shots[pick]["move"] = "stand"

    for ps in plan_shots:
        ps.pop("has_quote", None)

    if not plan_shots:
        plan_shots.append({
            "id": 1,
            "start": 0.0,
            "end": round(duration, 4),
            "archetype": "hook_direct",
            "mood": "engaged",
            "gaze": "camera",
            "framing": default_framing,
            "move": "stand",
            "hand_side": -1,
        })

    cover_title = str((timeline.get("cover") or {}).get("title") or timeline.get("title") or "").strip()
    layout_segments = plan_layout_modes(
        plan_shots,
        shots_raw,
        beats_list,
        has_sky_overlay=bool(has_sky_overlay),
        multi_layout=multi_layout,
        fast_hook=fast_hook_on,
        cover_title=cover_title,
    )
    world_timeline = build_world_timeline(
        plan_shots,
        shots_raw,
        beats_list,
        duration=duration,
        beats_mod=beats_mod,
        has_sky_overlay=bool(has_sky_overlay),
        default_transition_s=float(resolved_world_spec["lighting"]["transition_s"]),
    )

    rel_cover_end = (0.78 if fast_hook_on else max(0.0, float(cover_end) - float(clip_start)))
    segments, stage_track, stop_marks = build_stage_track(
        plan_shots,
        duration,
        fps,
        walk_in_enabled=walk_in_enabled,
        pace_enabled=pace_enabled,
        cover_end=rel_cover_end,
    )
    semantic_cues = extract_semantic_cues(
        shots_raw,
        duration,
        has_sky_overlay=bool(has_sky_overlay),
        cover_end=0.28 if fast_hook_on else rel_cover_end,
        walk_segments=segments,
    )
    if getattr(beats_mod, "THREE3D_CINEMATIC", True):
        from .cinematography import direct_shots
        direct_shots(plan_shots, shots_raw, beats_list, segments, semantic_cues, peaks,
                     locked=lock_framing_on or not resolved_world_spec["camera"]["motion_scale"]
                     or not getattr(beats_mod, "THREE3D_AUTO_CAMERA", True))
    blinks = _compute_blink_times(duration, shot_starts)

    out_plan: dict[str, Any] = {
        "version": 6,
        "reserve_caption_space": semantic and has_sky_overlay,
        "fps": int(fps),
        "width": int(width),
        "height": int(height),
        "px_per_meter": round(pixels_per_meter(width, height), 4),
        "duration": round(duration, 4),
        "n_frames": len(frames),
        "ground_y_ratio": round(float(ground_y_ratio), 4),
        "has_sky_overlay": bool(has_sky_overlay),
        "cover_end": round(rel_cover_end, 4),
        "fast_hook": bool(fast_hook_on),
        "default_framing": default_framing,
        "world_theme": world_theme,
        "cinematic": bool(getattr(beats_mod, "THREE3D_CINEMATIC", True)),
        "world_spec": resolved_world_spec,
        "world_timeline": world_timeline,
        "multi_layout_enabled": bool(multi_layout),
        "layout_segments": layout_segments,
        "walk_in_enabled": bool(walk_in_enabled),
        "pace_enabled": bool(pace_enabled),
        "walk_segments": segments,
        "stop_marks": stop_marks,
        "stage_track": stage_track,
        "semantic_cues": semantic_cues,
        "blinks": blinks,
        "emphasis_peaks": peaks,
        "shots": plan_shots,
        "frames": frames,
    }
    if glb_model:
        out_plan["glb_model"] = glb_model
    return out_plan


def write_speech_plan(plan: dict[str, Any], out_path: Path) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
    return out_path
