"""HyperFrames / HFKit Transparent Sky-Stage Engine (`engine: "hyperframes"`).

Brings ``grace/kit/hf-motion-kit.js`` (HTML5 + CSS Glassmorphism + GSAP Spring Physics +
Anticipation + Follow-Through + Match Cut / Whip Pan Blur / Morphing Container transitions)
directly into Vagent's main 1000x600 transparent sky-stage overlay — 11–15x faster via
parallel Metal GPU capture & lossless static-frame reuse.

Includes 8 flagship visual master templates harmonized with all 8 3D world themes:
  - ``data_dashboard``   : Dynamic KPI gauges + animated SVG trend curve (on-chain, cycles, rates, growth)
  - ``timeline_stepper`` : Horizontal animated milestone rail (event replays, roadmaps, history)
  - ``dossier_card``     : Intelligence/editorial folder pop-in card (people, labs, companies, institutions)
  - ``causal_flywheel``  : Dual-mode living orbital flywheel / cascading system funnel (business models, loops, risk chains)
  - ``checklist``        : Numbered progressive pillars
  - ``compare``          : High-contrast 2-column reality vs contrast
  - ``code_demo``        : Monospace terminal / code demonstration
  - ``news_highlight``   : Vox-style highlighter sweep signal card
  - ``quote``            : Centered high-impact closing takeaway
"""
from __future__ import annotations

import hashlib
import html
import json
import re
import subprocess
from pathlib import Path
from typing import Any

from .three_actor import resolve_node_bin

REPO_ROOT = Path(__file__).resolve().parent.parent
RENDER_HF_SKY_SCRIPT = REPO_ROOT / "three_robot" / "engine" / "render_hf_sky.mjs"
KIT_DIR = REPO_ROOT / "grace" / "kit"

HF_MASTER_TEMPLATES: tuple[str, ...] = (
    "data_dashboard",
    "timeline_stepper",
    "dossier_card",
    "causal_flywheel",
    "checklist",
    "compare",
    "code_demo",
    "news_highlight",
    "quote",
)

# Subtle world-theme glassmorphism harmonization for all 8 3D world themes
WORLD_THEME_HF_PALETTES: dict[str, dict[str, str]] = {
    "quantum_vault": {
        "shell_bg": "linear-gradient(145deg, rgba(8, 18, 42, 0.86) 0%, rgba(5, 11, 28, 0.82) 60%, rgba(11, 24, 52, 0.88) 100%)",
        "border": "rgba(96, 165, 250, 0.34)",
        "primary": "#38BDF8",
        "secondary": "#FFD166",
        "tertiary": "#34E8B8",
    },
    "rainy_metropolis": {
        "shell_bg": "linear-gradient(145deg, rgba(13, 18, 32, 0.86) 0%, rgba(8, 12, 24, 0.82) 60%, rgba(22, 26, 44, 0.88) 100%)",
        "border": "rgba(245, 158, 11, 0.34)",
        "primary": "#F59E0B",
        "secondary": "#38BDF8",
        "tertiary": "#FB7185",
    },
    "cloud_observatory": {
        "shell_bg": "linear-gradient(145deg, #071527ed, #193441e8)",
        "border": "#eaa84980", "primary": "#ffcf80", "secondary": "#72e3fe", "tertiary": "#ff9c78",
    },
    "morning_metropolis": {
        "shell_bg": "linear-gradient(145deg, rgba(10, 22, 42, 0.88) 0%, rgba(8, 16, 32, 0.85) 60%, rgba(16, 32, 56, 0.90) 100%)",
        "border": "rgba(125, 211, 252, 0.42)",
        "primary": "#38BDF8",
        "secondary": "#FCD34D",
        "tertiary": "#34E8B8",
    },
    "warm_atelier": {
        "shell_bg": "linear-gradient(145deg, rgba(30, 19, 15, 0.86) 0%, rgba(20, 12, 10, 0.82) 60%, rgba(38, 24, 18, 0.88) 100%)",
        "border": "rgba(251, 191, 36, 0.34)",
        "primary": "#FBBF24",
        "secondary": "#FB923C",
        "tertiary": "#34E8B8",
    },
    "midnight_forest": {
        "shell_bg": "linear-gradient(145deg, rgba(11, 20, 44, 0.84) 0%, rgba(7, 14, 32, 0.80) 58%, rgba(13, 25, 52, 0.86) 100%)",
        "border": "rgba(152, 198, 255, 0.28)",
        "primary": "#34E8B8",
        "secondary": "#FFD166",
        "tertiary": "#38BDF8",
    },
    "editorial_studio": {
        "shell_bg": "linear-gradient(145deg, rgba(18, 19, 24, 0.88) 0%, rgba(12, 13, 17, 0.86) 60%, rgba(26, 28, 34, 0.90) 100%)",
        "border": "rgba(244, 63, 94, 0.42)",
        "primary": "#F43F5E",
        "secondary": "#F8FAFC",
        "tertiary": "#FBBF24",
    },
    "macro_warroom": {
        "shell_bg": "linear-gradient(145deg, rgba(5, 20, 16, 0.88) 0%, rgba(3, 13, 10, 0.84) 60%, rgba(9, 30, 23, 0.90) 100%)",
        "border": "rgba(16, 185, 129, 0.40)",
        "primary": "#10B981",
        "secondary": "#F59E0B",
        "tertiary": "#38BDF8",
    },
    "zen_ink_pavilion": {
        "shell_bg": "linear-gradient(145deg, rgba(20, 28, 32, 0.86) 0%, rgba(14, 21, 25, 0.83) 60%, rgba(28, 38, 42, 0.88) 100%)",
        "border": "rgba(167, 215, 197, 0.36)",
        "primary": "#A7D7C5",
        "secondary": "#EBD9B4",
        "tertiary": "#CBD5E1",
    },
    "bio_horizon": {
        "shell_bg": "linear-gradient(145deg, rgba(9, 28, 38, 0.86) 0%, rgba(6, 20, 28, 0.82) 60%, rgba(14, 42, 54, 0.88) 100%)",
        "border": "rgba(94, 234, 212, 0.40)",
        "primary": "#5EEAD4",
        "secondary": "#E0F7FF",
        "tertiary": "#38BDF8",
    },
}

# Dual-Engine Sky Stage Division:
#   - Manim (`manim_kit`): hard science, physics, cryptography, quantum computing, algorithms,
#     math curves, causal/game-theory mechanisms, and hand-drawn vector fable characters.
#   - HTML5 + GSAP (`hf_kit` / `render_hf_sky.mjs`): modern UI motion, financial data dashboards,
#     news/paper highlighter spotlights, code/terminal execution demos, social/product UI cards.
_MANIM_SPECIALTY_KEYWORDS = (
    "公式", "微积分", "几何", "抛物线", "指数曲线", "复利曲线", "冰山", "小鸟", "猫头鹰", "寓言",
    "滚雪球", "粒子", "筛子", "拓扑", "天平", "杠杆",
    "量子", "密码学", "公钥", "晶格", "窃听", "叠加", "纠缠", "干涉", "单向", "数学问题", "物理",
    "博弈", "纳什", "概率分布", "热力学", "熵增",
    "formula", "calculus", "geometry", "iceberg", "fable", "parable", "snowball", "particle",
    "quantum", "cryptography", "algorithm", "lattice", "eavesdrop", "superposition", "interference",
    "physics", "game theory", "trapdoor",
)
_HF_SPECIALTY_KEYWORDS = (
    "三个方面", "三点", "清单", "步骤", "对比", "不是", "而是", "声明", "新闻", "报道", "公告", "报告",
    "代码", "终端", "命令行", "测试", "产品", "数据", "指标", "方案", "提案", "架构", "系统", "工具",
    "财报", "营收", "利润率", "市盈率", "市值", "k线", "仪表盘", "看板", "折线", "趋势", "百分比", "链上",
    "时间轴", "路线图", "演进", "里程碑", "档案", "创始人", "传记", "机构", "飞轮", "闭环", "漏斗", "传导",
    "界面", "推特", "微博", "微信", "发布会", "截图",
    "checklist", "compare", "comparison", "statement", "report", "headline", "code", "terminal",
    "metric", "proposal", "steps", "earnings", "revenue", "dashboard", "timeline", "roadmap",
    "dossier", "profile", "flywheel", "funnel", "cascade", "tweet", "product ui",
)

_RE_METRIC_TOKEN = re.compile(
    r"(?:[$¥€£]\s*)?\d[\d,]*(?:\.\d+)?\s*(?:%|亿|万美元|万元|万|千|枚|个|倍|年|小时|天|月|billion|million|thousand|btc|usd|x|k|m|b)?",
    re.IGNORECASE,
)
_RE_TIME_TOKEN = re.compile(
    r"(?:20\d{2}年?(?:\d{1,2}月)?|\d{1,2}月\d{0,2}日?|过去\d+小时|过去几天|明年\d*月?|第一步|第二步|第三步|阶段[一二三123]|理论研究|代码实现|测试网络|phase\s*\d|step\s*\d|q[1-4]\s*20\d{2}|20\d{2}|last\s+\d+\s+hours?|testnet|mainnet)",
    re.IGNORECASE,
)
_KNOWN_ENTITIES = (
    "OpenAI", "Anthropic", "Binance", "币安", "OKX", "Apple", "苹果", "NVIDIA", "英伟达",
    "Google", "谷歌", "Tesla", "特斯拉", "Berkshire", "巴菲特", "乔布斯", "马斯克", "黄仁勋",
    "贝索斯", "王阳明", "庄子", "老子", "苏轼", "曾国藩", "美联储", "Bitcoin", "比特币基金会",
)


def recommend_sky_engine(text: str, *, explicit: str | None = None) -> str:
    """Choose ``hyperframes`` (~70% modern cards/lists/charts/timelines/dossiers) vs ``manim`` (~30% math/fables)."""
    norm = str(explicit or "").strip().lower()
    if norm in {"hyperframes", "hf", "html", "grace"}:
        return "hyperframes"
    if norm in {"manim", "py", "python"}:
        return "manim"

    low = str(text or "").lower()
    manim_hits = sum(1 for k in _MANIM_SPECIALTY_KEYWORDS if k in low)
    hf_hits = sum(1 for k in _HF_SPECIALTY_KEYWORDS if k in low)
    if manim_hits > hf_hits and manim_hits >= 2:
        return "manim"
    return "hyperframes"


def _group_acts(timeline: dict[str, Any], storyboard: dict[str, Any] | None, lang: str) -> list[dict[str, Any]]:
    """Group timeline shots into 3-6 clean conceptual acts for Morph / Whip / Match-Cut choreography."""
    sb_by_id = {int(s.get("id", i + 1)): s for i, s in enumerate((storyboard or {}).get("shots") or [])}
    acts: list[dict[str, Any]] = []
    for idx, sh in enumerate(timeline.get("shots") or []):
        sid = int(sh.get("id", idx + 1))
        src = sb_by_id.get(sid, sh)
        act_name = str(src.get("act") or sh.get("act") or f"Act {(idx // 3) + 1}")
        nar = str(src.get("narration_en" if lang == "en" else "narration") or sh.get("narration") or "").strip()
        diag = src.get(f"diagram_{lang}") or src.get("diagram") or sh.get(f"diagram_{lang}") or {}
        labels = [str(x).strip() for x in (diag.get("labels") or []) if str(x).strip()]
        hl_raw = src.get("highlight_en" if lang == "en" else "highlight") or sh.get("highlight") or []
        hl = str(hl_raw[0]) if isinstance(hl_raw, list) and hl_raw else (str(hl_raw) if isinstance(hl_raw, str) else "")
        quote = str(src.get("quote_en" if lang == "en" else "quote") or sh.get("quote") or "").strip()
        explicit_tmpl = str(
            src.get("hf_template")
            or sh.get("hf_template")
            or diag.get("template")
            or ""
        ).strip().lower()

        if not acts or acts[-1]["act"] != act_name:
            acts.append({
                "index": len(acts),
                "act": act_name,
                "start": float(sh.get("start", 0.0)),
                "end": float(sh.get("end", 0.0)),
                "kind": str(diag.get("kind") or "flow").lower(),
                "template": explicit_tmpl,
                "shots": [],
                "labels": [],
                "highlights": [],
                "quote": "",
            })
        cur = acts[-1]
        cur["end"] = max(cur["end"], float(sh.get("end", cur["end"])))
        cur["shots"].append({"id": sid, "start": float(sh.get("start", 0.0)), "end": float(sh.get("end", 0.0)), "narration": nar, "labels": labels, "highlight": hl})
        for lb in labels:
            if lb not in cur["labels"]:
                cur["labels"].append(lb)
        if hl and hl not in cur["highlights"]:
            cur["highlights"].append(hl)
        if quote:
            cur["quote"] = quote
        if explicit_tmpl and not cur["template"]:
            cur["template"] = explicit_tmpl
        if str(diag.get("kind") or "").lower() == "comparison_split":
            cur["kind"] = "comparison_split"
    return acts


def _extract_metrics(text: str) -> list[str]:
    primary: list[str] = []
    fallback: list[str] = []
    time_units = ("小时", "天", "月", "年", "hour", "hours", "day", "days")
    for m in _RE_METRIC_TOKEN.finditer(text):
        tok = m.group(0).strip()
        if not tok or not re.search(r"\d", tok):
            continue
        if re.fullmatch(r"\d", tok):
            continue
        low_tok = tok.lower()
        target = fallback if any(low_tok.endswith(u) for u in time_units) else primary
        if tok not in primary and tok not in fallback:
            target.append(tok)
    return primary + fallback


def _detect_entity_name(text: str, labels: list[str]) -> str | None:
    low = text.lower()
    for ent in _KNOWN_ENTITIES:
        if ent.lower() in low:
            return ent
    for lb in labels:
        for ent in _KNOWN_ENTITIES:
            if ent.lower() in lb.lower():
                return ent
    return None


def _classify_act_template(act: dict[str, Any], idx: int, total: int) -> str:
    explicit = str(act.get("template") or "").strip().lower()
    if explicit in HF_MASTER_TEMPLATES:
        return explicit

    joined = " ".join(s["narration"] for s in act["shots"])
    low = joined.lower()
    kind = str(act.get("kind") or "").lower()

    if idx == total - 1 and act["quote"]:
        return "quote"
    if kind == "comparison_split":
        return "compare"
    if kind in {"causal_loop", "flywheel", "funnel", "sieve", "three_step_loop"}:
        return "causal_flywheel"
    if kind in {"growth_curve", "dual_curve", "chart", "metric", "dashboard"}:
        return "data_dashboard"
    if kind in {"timeline", "roadmap", "progression"}:
        return "timeline_stepper"
    if kind in {"dossier", "profile", "biography"}:
        return "dossier_card"
    if idx == total - 1 and total >= 3:
        return "quote"

    if any(k in joined for k in ("并不是", "而不是", "不是", "not a ", "instead of")):
        return "compare"
    if any(k in joined for k in ("第一", "第二", "第三", "三个方面", "One:", "Two:", "Three:", "three core")):
        return "checklist"

    # 1. Causal Flywheel / System Funnel
    if any(
        k in low for k in (
            "飞轮", "闭环", "正反馈", "负反馈", "因果", "传导", "链条", "漏斗", "筛选", "过滤", "循环",
            "flywheel", "feedback loop", "closed loop", "funnel", "cascade", "transmission",
        )
    ):
        return "causal_flywheel"

    # 2. Dynamic Data Dashboard / Trend Chart (requires real numeric/metric evidence)
    metrics = _extract_metrics(joined)
    if len(metrics) >= 2 and any(
        k in low for k in (
            "%", "美元", "万", "亿", "增长", "增加", "飙升", "下降", "周期", "收益率", "曲线",
            "链上", "追踪", "累计", "比例", "占比", "数据", "指标", "price", "yield", "rate",
            "growth", "trend", "on-chain", "metric", "million", "billion", "tracked", "jumped",
        )
    ):
        return "data_dashboard"

    # 3. Timeline Stepper (chronological roadmap / evolution / milestones)
    time_hits = _RE_TIME_TOKEN.findall(joined)
    if len(time_hits) >= 2 and any(
        k in low for k in (
            "时间线", "路线图", "阶段", "演进", "历程", "走向", "历史", "节点", "里程碑",
            "timeline", "roadmap", "milestone", "phase", "history", "evolution", "from theory",
        )
    ):
        return "timeline_stepper"

    # 4. Person / Institution Dossier Card
    ent = _detect_entity_name(joined, act.get("labels") or [])
    if ent is not None and any(
        k in low for k in (
            "人物", "传记", "创始人", "档案", "背景", "发家", "代表作", "人物志", "机构", "实验室",
            "联合发表", "承诺投入", "资金支持", "biography", "founder", "profile", "dossier", "pledged",
        )
    ):
        return "dossier_card"

    if any(k in low for k in ("pytest", "代码", "命令", "terminal", "vagent")):
        return "code_demo"
    return "news_highlight"


def _clip_text(txt: str, max_len: int) -> str:
    txt = str(txt or "").strip()
    if len(txt) <= max_len:
        return txt
    return txt[: max(1, max_len - 1)].rstrip("，,。.;； ") + "…"


def _entity_monogram(name: str) -> str:
    clean = re.sub(r"[^A-Za-z0-9\u4e00-\u9fff]+", " ", str(name or "")).strip()
    if not clean:
        return "ID"
    if re.search(r"[\u4e00-\u9fff]", clean):
        chars = [c for c in clean if "\u4e00" <= c <= "\u9fff"]
        return "".join(chars[:2])
    parts = clean.split()
    if len(parts) >= 2:
        return (parts[0][0] + parts[1][0]).upper()
    return clean[:2].upper()


def _render_act_html(
    act: dict[str, Any],
    tmpl: str,
    lang: str,
    idx: int,
    palette: dict[str, str],
) -> tuple[str, dict[str, Any]]:
    aid = f"hf-act-{idx}"
    is_en = lang == "en"
    shots = act["shots"]
    joined = " ".join(s["narration"] for s in shots)
    kicker = act["act"] if (not is_en or not any("\u4e00" <= c <= "\u9fff" for c in act["act"])) else f"ACT 0{idx + 1}"
    p_pri = palette["primary"]
    p_sec = palette["secondary"]
    p_ter = palette["tertiary"]

    # -------------------------------------------------------------------------
    # NEW MASTER TEMPLATE 1: Dynamic Data Dashboard & SVG Trend Chart
    # -------------------------------------------------------------------------
    if tmpl == "data_dashboard":
        accent = p_pri
        metrics = _extract_metrics(joined)
        labels = list(act.get("labels") or [])
        kpis: list[tuple[str, str, int, str]] = []
        bar_cols = [p_pri, p_sec, p_ter]
        fill_pcts = [78, 92, 66]
        for k_idx in range(3):
            if k_idx < len(metrics):
                val = metrics[k_idx]
                lbl = labels[k_idx] if k_idx < len(labels) else (f"METRIC 0{k_idx + 1}" if is_en else f"实测指标 0{k_idx + 1}")
                kpis.append((lbl, val, fill_pcts[k_idx], bar_cols[k_idx]))
            elif k_idx < len(labels):
                kpis.append((f"SIGNAL 0{k_idx + 1}" if is_en else f"关键维度 0{k_idx + 1}", labels[k_idx], fill_pcts[k_idx], bar_cols[k_idx]))
        if not kpis:
            kpis.append(("KEY SIGNAL" if is_en else "核心数据", _clip_text(act["highlights"][0] if act["highlights"] else kicker, 14), 84, p_pri))
        cols = len(kpis)
        kpi_html = "".join(
            f'<div class="hf-dash-kpi {aid}-item">'
            f'  <div class="hf-dash-label">{html.escape(_clip_text(lbl, 18 if is_en else 10))}</div>'
            f'  <div class="hf-dash-val" style="color:{col};">{html.escape(_clip_text(val, 14))}</div>'
            f'  <div class="hf-dash-bar-track"><div class="hf-dash-bar-fill {aid}-bar" style="width:{pct}%;background:linear-gradient(90deg,{col},{p_sec});"></div></div>'
            f'</div>'
            for lbl, val, pct, col in kpis
        )

        # Grounded directional trend polyline (rising vs dipping vs surge based on narration cues)
        is_down = any(k in joined.lower() for k in ("下降", "暴跌", "回落", "缩水", "萎缩", "drop", "decline", "fall"))
        if is_down:
            pts_str = "30,34 185,46 340,68 515,96 675,112 810,124"
            area_pts = f"{pts_str} 810,146 30,146"
            end_xy = (810, 124)
            trend_badge = "DOWNWARD SHIFT" if is_en else "趋势下行信号"
        else:
            pts_str = "30,126 185,112 340,94 515,62 675,40 810,24"
            area_pts = f"{pts_str} 810,146 30,146"
            end_xy = (810, 24)
            trend_badge = "LIVE TRAJECTORY" if is_en else "动态趋势监测"

        title = _clip_text(act["highlights"][0] if act["highlights"] else (labels[0] if labels else ("Live Data & Trend" if is_en else "动态数据仪表盘")), 28 if is_en else 18)
        lead_note = _clip_text(shots[0]["narration"] if shots else "", 72 if is_en else 36)
        body = (
            f'<div id="{aid}" class="hf-sky-act">'
            f'  <div>'
            f'    <div style="display:flex;align-items:center;justify-content:space-between;">'
            f'      <div class="hf-sky-kicker" style="color:{accent};border-color:{accent};background:rgba(56,189,248,0.14);"><span class="hf-sky-dot"></span>{html.escape(kicker)}</div>'
            f'      <span style="font-family:JetBrains Mono,monospace;font-size:15px;font-weight:700;color:{p_sec};letter-spacing:0.08em;">{trend_badge}</span>'
            f'    </div>'
            f'    <div class="hf-sky-title">{html.escape(title)}</div>'
            f'    <div class="hf-dash-grid" style="grid-template-columns:repeat({cols},1fr);">{kpi_html}</div>'
            f'  </div>'
            f'  <div class="hf-dash-chart-box {aid}-item">'
            f'    <svg viewBox="0 0 840 156" style="width:100%;height:142px;overflow:visible;">'
            f'      <defs>'
            f'        <linearGradient id="{aid}-area" x1="0" y1="0" x2="0" y2="1">'
            f'          <stop offset="0%" stop-color="{accent}" stop-opacity="0.34" />'
            f'          <stop offset="100%" stop-color="{accent}" stop-opacity="0.0" />'
            f'        </linearGradient>'
            f'      </defs>'
            f'      <line x1="20" y1="36" x2="820" y2="36" stroke="rgba(164,204,255,0.10)" stroke-dasharray="5 5" />'
            f'      <line x1="20" y1="88" x2="820" y2="88" stroke="rgba(164,204,255,0.10)" stroke-dasharray="5 5" />'
            f'      <line x1="20" y1="140" x2="820" y2="140" stroke="rgba(164,204,255,0.18)" />'
            f'      <polygon points="{area_pts}" fill="url(#{aid}-area)" />'
            f'      <polyline class="{aid}-draw" points="{pts_str}" fill="none" stroke="{accent}" stroke-width="4.5" stroke-linecap="round" stroke-linejoin="round" />'
            f'      <circle cx="{end_xy[0]}" cy="{end_xy[1]}" r="8" fill="{p_sec}" stroke="#ffffff" stroke-width="2.5" />'
            f'    </svg>'
            f'    <div style="font-size:17px;color:#b8cbe8;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">{html.escape(lead_note)}</div>'
            f'  </div>'
            f'</div>'
        )
        return body, {"id": aid, "template": tmpl, "accent": accent, "start": act["start"], "end": act["end"], "width": 936, "height": 536, "radius": 28}

    # -------------------------------------------------------------------------
    # NEW MASTER TEMPLATE 2: Timeline Stepper (时间轴演进母版)
    # -------------------------------------------------------------------------
    if tmpl == "timeline_stepper":
        accent = p_sec
        time_tokens = _RE_TIME_TOKEN.findall(joined)
        steps_src = shots[:4] if len(shots) >= 2 else []
        milestones: list[tuple[str, str, str, str]] = []
        step_cols = [p_pri, p_sec, p_ter, "#F472B6"]
        if len(steps_src) >= 2:
            for si, sh in enumerate(steps_src[:3]):
                m_own = _RE_TIME_TOKEN.search(sh["narration"])
                tag = m_own.group(0).strip() if m_own else (time_tokens[si] if si < len(time_tokens) else f"STEP 0{si + 1}")
                head = (sh["labels"][0] if sh["labels"] else sh["highlight"]) or _clip_text(sh["narration"], 18 if is_en else 10)
                desc = _clip_text(sh["narration"], 48 if is_en else 24)
                milestones.append((tag, head, desc, step_cols[si % len(step_cols)]))
        else:
            raw_labels = act.get("labels") or time_tokens or [kicker]
            for si, lb in enumerate(raw_labels[:3]):
                tag = time_tokens[si] if si < len(time_tokens) else f"PHASE 0{si + 1}"
                desc = _clip_text(joined, 44 if is_en else 22) if si == 0 else ("Next milestone" if is_en else "演进关键节点")
                milestones.append((tag, lb, desc, step_cols[si % len(step_cols)]))
        while len(milestones) < 3:
            si = len(milestones)
            milestones.append((f"STAGE 0{si + 1}", f"Phase {si + 1}" if is_en else f"阶段 0{si + 1}", _clip_text(joined, 38 if is_en else 18), step_cols[si % len(step_cols)]))

        n_steps = len(milestones)
        node_xs = [int(140 + (560 * i) / max(1, n_steps - 1)) for i in range(n_steps)]
        nodes_svg = "".join(
            f'<circle cx="{nx}" cy="28" r="14" fill="rgba(10,18,36,0.95)" stroke="{m[3]}" stroke-width="3.5" />'
            f'<circle cx="{nx}" cy="28" r="5.5" fill="{m[3]}" />'
            for nx, m in zip(node_xs, milestones)
        )
        cards_html = "".join(
            f'<div class="hf-tl-card {aid}-item" style="border-top:3px solid {col};">'
            f'  <div class="hf-tl-step-tag" style="color:{col};">{html.escape(_clip_text(tag, 16))}</div>'
            f'  <div style="font-size:23px;font-weight:900;color:#fff;line-height:1.25;">{html.escape(_clip_text(head, 20 if is_en else 11))}</div>'
            f'  <div style="font-size:17px;color:#b8cbe8;line-height:1.45;margin-top:2px;">{html.escape(desc)}</div>'
            f'</div>'
            for tag, head, desc, col in milestones
        )
        title = "Evolution Roadmap" if is_en else "关键演进时间轴"
        body = (
            f'<div id="{aid}" class="hf-sky-act">'
            f'  <div>'
            f'    <div class="hf-sky-kicker" style="color:{accent};border-color:{accent};background:rgba(255,209,102,0.14);"><span class="hf-sky-dot"></span>{html.escape(kicker)}</div>'
            f'    <div class="hf-sky-title">{html.escape(title)}</div>'
            f'  </div>'
            f'  <div class="hf-tl-wrap">'
            f'    <svg class="hf-tl-rail-svg" viewBox="0 0 840 56">'
            f'      <line x1="{node_xs[0]}" y1="28" x2="{node_xs[-1]}" y2="28" stroke="rgba(164,204,255,0.22)" stroke-width="4" stroke-linecap="round" />'
            f'      <line class="{aid}-draw" x1="{node_xs[0]}" y1="28" x2="{node_xs[-1]}" y2="28" stroke="{accent}" stroke-width="4.5" stroke-linecap="round" />'
            f'      {nodes_svg}'
            f'    </svg>'
            f'    <div class="hf-tl-cards" style="grid-template-columns:repeat({n_steps},1fr);">{cards_html}</div>'
            f'  </div>'
            f'</div>'
        )
        return body, {"id": aid, "template": tmpl, "accent": accent, "start": act["start"], "end": act["end"], "width": 934, "height": 524, "radius": 28}

    # -------------------------------------------------------------------------
    # NEW MASTER TEMPLATE 3: Person / Entity Dossier Card (人物/机构档案卡)
    # -------------------------------------------------------------------------
    if tmpl == "dossier_card":
        accent = p_pri
        entity = _detect_entity_name(joined, act.get("labels") or []) or (act["labels"][0] if act.get("labels") else kicker)
        monogram = _entity_monogram(entity)
        role_tag = (act["labels"][1] if len(act.get("labels") or []) >= 2 else ("KEY SUBJECT" if is_en else "核心观察对象"))
        stamp_txt = "VERIFIED FILE" if is_en else "核心档案"
        fields = [
            ("PROFILE" if is_en else "核心定位", _clip_text(shots[0]["narration"] if shots else joined, 64 if is_en else 32), p_pri),
            ("KEY ACTION" if is_en else "关键动作", _clip_text(shots[1]["narration"] if len(shots) > 1 else (act["highlights"][0] if act["highlights"] else joined), 64 if is_en else 32), p_sec),
            ("SIGNAL" if is_en else "事实注记", _clip_text(shots[-1]["narration"] if len(shots) > 2 else (", ".join(act["labels"][:3]) or kicker), 64 if is_en else 32), p_ter),
        ]
        fields_html = "".join(
            f'<div class="hf-dossier-field {aid}-item" style="color:{col};">'
            f'  <div style="font-family:JetBrains Mono,monospace;font-size:14px;font-weight:800;letter-spacing:0.08em;color:{col};">{label}</div>'
            f'  <div style="font-size:19px;font-weight:700;color:#f1f6ff;line-height:1.42;margin-top:4px;">{html.escape(val)}</div>'
            f'</div>'
            for label, val, col in fields
        )
        body = (
            f'<div id="{aid}" class="hf-sky-act">'
            f'  <div class="hf-dossier-top">'
            f'    <div class="hf-dossier-tab" style="color:{accent};background:rgba(56,189,248,0.14);border:1px solid {accent};">'
            f'      <span class="hf-sky-dot"></span>{"CASE FILE // DOSSIER" if is_en else "档案卡 // ENTITY DOSSIER"}'
            f'    </div>'
            f'    <div style="font-family:JetBrains Mono,monospace;font-size:15px;color:#9bb3d6;letter-spacing:0.06em;">{html.escape(kicker)}</div>'
            f'  </div>'
            f'  <div class="hf-dossier-body">'
            f'    <div class="hf-dossier-profile {aid}-item">'
            f'      <div class="hf-dossier-avatar" style="background:linear-gradient(135deg,{p_pri},{p_sec});">{html.escape(monogram)}</div>'
            f'      <div style="font-size:30px;font-weight:900;color:#ffffff;line-height:1.15;">{html.escape(_clip_text(entity, 18))}</div>'
            f'      <div style="font-size:16px;font-weight:700;color:#b8cbe8;">{html.escape(_clip_text(role_tag, 22))}</div>'
            f'      <div class="hf-dossier-stamp {aid}-stamp" style="color:{p_sec};">{stamp_txt}</div>'
            f'    </div>'
            f'    <div class="hf-dossier-fields">{fields_html}</div>'
            f'  </div>'
            f'</div>'
        )
        return body, {"id": aid, "template": tmpl, "accent": accent, "start": act["start"], "end": act["end"], "width": 928, "height": 526, "radius": 26}

    # -------------------------------------------------------------------------
    # NEW MASTER TEMPLATE 4: Causal Flywheel / System Funnel (因果飞轮 / 系统漏斗)
    # -------------------------------------------------------------------------
    if tmpl == "causal_flywheel":
        accent = p_ter
        is_funnel = any(k in joined.lower() for k in ("漏斗", "筛选", "过滤", "传导", "链条", "层层", "funnel", "filter", "cascade", "transmission"))
        step_cols = [p_pri, p_sec, p_ter]
        nodes_data: list[tuple[str, str, str]] = []
        for ni in range(3):
            if ni < len(shots):
                sh = shots[ni]
                head = (sh["labels"][0] if sh["labels"] else sh["highlight"]) or _clip_text(sh["narration"], 18 if is_en else 10)
                desc = _clip_text(sh["narration"], 46 if is_en else 22)
            elif ni < len(act.get("labels") or []):
                head = act["labels"][ni]
                desc = _clip_text(joined, 42 if is_en else 20)
            else:
                head = f"Stage 0{ni + 1}" if is_en else f"环节 0{ni + 1}"
                desc = _clip_text(joined, 42 if is_en else 20)
            nodes_data.append((head, desc, step_cols[ni]))

        if is_funnel:
            widths = [96, 78, 60]
            tiers_html = []
            for ti, ((head, desc, col), w_pct) in enumerate(zip(nodes_data, widths)):
                tiers_html.append(
                    f'<div class="hf-funnel-tier {aid}-item" style="width:{w_pct}%;background:linear-gradient(90deg,rgba(255,255,255,0.07),rgba(255,255,255,0.03));border-left:5px solid {col};">'
                    f'  <div style="display:flex;align-items:center;gap:14px;min-width:0;">'
                    f'    <span style="font-family:JetBrains Mono,monospace;font-size:18px;font-weight:900;color:{col};">0{ti + 1}</span>'
                    f'    <div style="min-width:0;">'
                    f'      <div style="font-size:23px;font-weight:900;color:#fff;">{html.escape(_clip_text(head, 20 if is_en else 12))}</div>'
                    f'      <div style="font-size:17px;color:#c0d2ec;margin-top:2px;">{html.escape(desc)}</div>'
                    f'    </div>'
                    f'  </div>'
                    f'</div>'
                )
                if ti < 2:
                    tiers_html.append(f'<div class="hf-funnel-arrow" style="color:{col};">▼</div>')
            title = "System Cascade & Filter" if is_en else "系统漏斗与风险传导"
            body = (
                f'<div id="{aid}" class="hf-sky-act">'
                f'  <div>'
                f'    <div class="hf-sky-kicker" style="color:{accent};border-color:{accent};background:rgba(52,232,184,0.14);"><span class="hf-sky-dot"></span>{html.escape(kicker)}</div>'
                f'    <div class="hf-sky-title">{html.escape(title)}</div>'
                f'  </div>'
                f'  <div class="hf-funnel-stack">{"".join(tiers_html)}</div>'
                f'</div>'
            )
        else:
            rows_html = "".join(
                f'<div class="hf-sky-row {aid}-item" style="padding:13px 18px;border-left:4px solid {col};">'
                f'  <div class="hf-sky-num" style="color:{col};background:rgba(255,255,255,0.07);border:1px solid {col};">0{ni + 1}</div>'
                f'  <div style="min-width:0;flex:1;">'
                f'    <div style="font-size:22px;font-weight:800;color:#fff;">{html.escape(_clip_text(head, 20 if is_en else 12))}</div>'
                f'    <div style="font-size:17px;color:#b8cbe8;margin-top:2px;">{html.escape(desc)}</div>'
                f'  </div>'
                f'</div>'
                for ni, (head, desc, col) in enumerate(nodes_data)
            )
            title = "Self-Reinforcing Flywheel" if is_en else "因果飞轮与认知闭环"
            core_lbl = "LOOP" if is_en else "闭环"
            body = (
                f'<div id="{aid}" class="hf-sky-act">'
                f'  <div>'
                f'    <div class="hf-sky-kicker" style="color:{accent};border-color:{accent};background:rgba(52,232,184,0.14);"><span class="hf-sky-dot"></span>{html.escape(kicker)}</div>'
                f'    <div class="hf-sky-title">{html.escape(title)}</div>'
                f'  </div>'
                f'  <div class="hf-flywheel-grid">'
                f'    <div class="hf-flywheel-stage {aid}-item">'
                f'      <svg viewBox="0 0 300 300" style="width:288px;height:288px;overflow:visible;">'
                f'        <g class="{aid}-fw-ring" style="transform-origin:150px 150px;">'
                f'          <circle cx="150" cy="150" r="118" fill="none" stroke="rgba(164,204,255,0.16)" stroke-width="2" stroke-dasharray="6 8" />'
                f'        </g>'
                f'        <path class="{aid}-draw" d="M 176 48 A 104 104 0 0 1 246 184" fill="none" stroke="{p_pri}" stroke-width="5" stroke-linecap="round" />'
                f'        <path class="{aid}-draw" d="M 222 224 A 104 104 0 0 1 68 214" fill="none" stroke="{p_sec}" stroke-width="5" stroke-linecap="round" />'
                f'        <path class="{aid}-draw" d="M 52 174 A 104 104 0 0 1 130 48" fill="none" stroke="{p_ter}" stroke-width="5" stroke-linecap="round" />'
                f'        <circle cx="150" cy="46" r="22" fill="rgba(10,18,36,0.95)" stroke="{p_pri}" stroke-width="3" />'
                f'        <text x="150" y="53" text-anchor="middle" fill="{p_pri}" font-size="18" font-weight="900" font-family="JetBrains Mono,monospace">01</text>'
                f'        <circle cx="238" cy="204" r="22" fill="rgba(10,18,36,0.95)" stroke="{p_sec}" stroke-width="3" />'
                f'        <text x="238" y="211" text-anchor="middle" fill="{p_sec}" font-size="18" font-weight="900" font-family="JetBrains Mono,monospace">02</text>'
                f'        <circle cx="62" cy="204" r="22" fill="rgba(10,18,36,0.95)" stroke="{p_ter}" stroke-width="3" />'
                f'        <text x="62" y="211" text-anchor="middle" fill="{p_ter}" font-size="18" font-weight="900" font-family="JetBrains Mono,monospace">03</text>'
                f'        <circle cx="150" cy="150" r="36" fill="rgba(255,255,255,0.06)" stroke="rgba(255,255,255,0.22)" stroke-width="1.5" />'
                f'        <text x="150" y="157" text-anchor="middle" fill="#ffffff" font-size="20" font-weight="900">{core_lbl}</text>'
                f'      </svg>'
                f'    </div>'
                f'    <div class="hf-sky-list" style="margin-top:0;">{rows_html}</div>'
                f'  </div>'
                f'</div>'
            )
        return body, {"id": aid, "template": tmpl, "accent": accent, "start": act["start"], "end": act["end"], "width": 934, "height": 530, "radius": 28}

    # -------------------------------------------------------------------------
    # EXISTING TEMPLATES (checklist, compare, code_demo, quote, news_highlight)
    # -------------------------------------------------------------------------
    if tmpl == "checklist":
        accent = p_ter
        items_src = [s for s in shots if len(s["narration"]) > 10][:3] or shots[:3]
        rows_html = []
        row_colors = [(p_sec, "rgba(255,209,102,0.16)"), (p_pri, "rgba(56,189,248,0.16)"), (p_ter, "rgba(52,232,184,0.16)")]
        for ri, sh in enumerate(items_src):
            col, bg = row_colors[ri % len(row_colors)]
            head = (sh["labels"][0] if sh["labels"] else sh["highlight"]) or sh["narration"][:14]
            detail = _clip_text(sh["narration"], 62 if is_en else 32)
            rows_html.append(
                f'<div class="hf-sky-row {aid}-item" data-at="{sh["start"]:.3f}">'
                f'  <div class="hf-sky-num" style="color:{col};background:{bg};border:1px solid {col};">0{ri + 1}</div>'
                f'  <div style="min-width:0;flex:1;">'
                f'    <div style="font-size:24px;font-weight:800;color:#fff;">{html.escape(head)}</div>'
                f'    <div style="font-size:18px;color:#b8cbe8;margin-top:3px;">{html.escape(detail)}</div>'
                f'  </div>'
                f'</div>'
            )
        title = "Three Core Pillars" if is_en else "核心拆解要点"
        body = (
            f'<div id="{aid}" class="hf-sky-act">'
            f'  <div>'
            f'    <div class="hf-sky-kicker" style="color:{accent};border-color:{accent};background:rgba(52,232,184,0.14);"><span class="hf-sky-dot"></span>{html.escape(kicker)}</div>'
            f'    <div class="hf-sky-title">{html.escape(title)}</div>'
            f'    <div class="hf-sky-list">{"".join(rows_html)}</div>'
            f'  </div>'
            f'</div>'
        )
        return body, {"id": aid, "template": tmpl, "accent": accent, "start": act["start"], "end": act["end"], "width": 932, "height": 532, "radius": 28}

    if tmpl == "compare":
        accent = "#FF5A6E"
        l_lbl = act["labels"][0] if len(act["labels"]) >= 1 else ("Reality" if is_en else "核心事实")
        r_lbl = act["labels"][1] if len(act["labels"]) >= 2 else ("Misconception" if is_en else "常见误解")
        sub_l = _clip_text(shots[0]["narration"] if shots else "", 56 if is_en else 28)
        sub_r = _clip_text(shots[-1]["narration"] if len(shots) > 1 else "", 56 if is_en else 28)
        title = f"{l_lbl}  vs  {r_lbl}"
        body = (
            f'<div id="{aid}" class="hf-sky-act">'
            f'  <div>'
            f'    <div class="hf-sky-kicker" style="color:{p_sec};"><span class="hf-sky-dot"></span>{html.escape(kicker)}</div>'
            f'    <div class="hf-sky-title">{html.escape(title)}</div>'
            f'  </div>'
            f'  <div class="hf-sky-compare">'
            f'    <div class="hf-sky-pane {aid}-item" style="background:rgba(52,232,184,0.13);border:1.5px solid rgba(52,232,184,0.68);">'
            f'      <div style="font-size:17px;font-weight:800;color:#34E8B8;letter-spacing:0.06em;">01 · {"REALITY" if is_en else "事实边界"}</div>'
            f'      <div style="font-size:32px;font-weight:900;color:#fff;">{html.escape(l_lbl)}</div>'
            f'      <div style="font-size:18px;color:#cde4dd;">{html.escape(sub_l)}</div>'
            f'    </div>'
            f'    <div class="hf-sky-pane {aid}-item" style="background:rgba(255,90,110,0.13);border:1.5px solid rgba(255,90,110,0.68);">'
            f'      <div style="font-size:17px;font-weight:800;color:#FF5A6E;letter-spacing:0.06em;">02 · {"CONTRAST" if is_en else "对比区分"}</div>'
            f'      <div style="font-size:32px;font-weight:900;color:#fff;">{html.escape(r_lbl)}</div>'
            f'      <div style="font-size:18px;color:#f3ccd2;">{html.escape(sub_r)}</div>'
            f'    </div>'
            f'  </div>'
            f'</div>'
        )
        return body, {"id": aid, "template": tmpl, "accent": accent, "start": act["start"], "end": act["end"], "width": 916, "height": 506, "radius": 32}

    if tmpl == "code_demo":
        accent = p_pri
        lines = [f"$ {_clip_text(s['narration'], 64)}" for s in shots[:4]] or [f"$ {kicker}"]
        body = (
            f'<div id="{aid}" class="hf-sky-act">'
            f'  <div>'
            f'    <div class="hf-sky-kicker" style="color:{accent};border-color:{accent};background:rgba(56,189,248,0.14);"><span class="hf-sky-dot"></span>{html.escape(kicker)}</div>'
            f'    <div class="hf-sky-title">{"Live System Demo" if is_en else "系统运行与代码演示"}</div>'
            f'    <pre class="hf-sky-code {aid}-item">{html.escape(chr(10).join(lines))}</pre>'
            f'  </div>'
            f'</div>'
        )
        return body, {"id": aid, "template": tmpl, "accent": accent, "start": act["start"], "end": act["end"], "width": 920, "height": 506, "radius": 26}

    if tmpl == "quote":
        accent = p_sec
        q = act["quote"] or (shots[-1]["narration"] if shots else "")
        body = (
            f'<div id="{aid}" class="hf-sky-act" style="justify-content:center;align-items:center;text-align:center;">'
            f'  <div class="hf-sky-kicker" style="align-self:center;color:{accent};border-color:{accent};"><span class="hf-sky-dot"></span>{"CORE TAKEAWAY" if is_en else "核心洞察 · 金句收束"}</div>'
            f'  <div class="{aid}-item" style="font-size:38px;font-weight:900;line-height:1.38;color:#fff;margin-top:26px;max-width:780px;text-shadow:0 6px 28px rgba(255,209,102,0.28);">'
            f'    {html.escape(q)}'
            f'  </div>'
            f'  <div class="{aid}-item" style="width:160px;height:5px;border-radius:99px;background:linear-gradient(90deg,{p_sec},{p_ter});margin-top:28px;"></div>'
            f'</div>'
        )
        return body, {"id": aid, "template": tmpl, "accent": accent, "start": act["start"], "end": act["end"], "width": 890, "height": 470, "radius": 36}

    # Default: Vox-style News Highlight / Editorial Signal Card
    accent = p_pri
    hl = (act["highlights"][0] if act["highlights"] else (act["labels"][0] if act["labels"] else kicker))
    lead = shots[0]["narration"] if shots else ""
    chips = act["labels"][:3]
    chips_html = "".join(
        f'<span class="{aid}-item" style="padding:8px 18px;border-radius:12px;background:rgba(56,189,248,0.14);border:1px solid {accent};font-size:19px;font-weight:700;color:#dff3ff;">{html.escape(c)}</span>'
        for c in chips
    )
    body = (
        f'<div id="{aid}" class="hf-sky-act">'
        f'  <div>'
        f'    <div class="hf-sky-kicker" style="color:{accent};border-color:{accent};background:rgba(56,189,248,0.14);"><span class="hf-sky-dot"></span>{html.escape(kicker)}</div>'
        f'    <div class="hf-sky-title" style="margin-top:16px;">'
        f'      <span class="hf-sky-highlight-wrap" style="color:#081022;"><span class="hf-sky-highlight-bar {aid}-hl"></span>{html.escape(hl)}</span>'
        f'    </div>'
        f'    <div class="{aid}-item" style="font-size:24px;line-height:1.5;color:#dbe7fb;margin-top:20px;">{html.escape(lead)}</div>'
        f'  </div>'
        f'  <div style="display:flex;gap:12px;flex-wrap:wrap;margin-top:14px;">{chips_html}</div>'
        f'</div>'
    )
    return body, {"id": aid, "template": tmpl, "accent": accent, "start": act["start"], "end": act["end"], "width": 918, "height": 512, "radius": 28}


def build_hf_sky_html(
    timeline: dict[str, Any],
    storyboard: dict[str, Any] | None,
    lang: str,
    *,
    width: int = 1000,
    height: int = 600,
    transition_style: str = "hybrid",
    world_theme: str = "midnight_forest",
) -> str:
    """Generate a self-contained transparent 1000x600 HTML5 + GSAP + HFKit sky-stage scene.

    Uses physical spring curves (``HFKit.PHYSICS``), anticipation launches, follow-through
    staggers, animated SVG paths/bars/stamps, and cycles modern editorial transitions across acts:
      - ``morphContainerTransition`` (Keynote Magic Move container morph)
      - ``whipPanBlurTransition`` (directional high-velocity blur whip)
      - ``matchCutTransition`` (momentum-matched anchor handoff)
    """
    palette = WORLD_THEME_HF_PALETTES.get(str(world_theme or "").strip().lower(), WORLD_THEME_HF_PALETTES["midnight_forest"])
    acts = _group_acts(timeline, storyboard, lang)
    duration = float(timeline.get("duration") or (acts[-1]["end"] if acts else 10.0))

    act_divs: list[str] = []
    act_meta: list[dict[str, Any]] = []
    for idx, act in enumerate(acts):
        tmpl = _classify_act_template(act, idx, len(acts))
        div_html, meta = _render_act_html(act, tmpl, lang, idx, palette)
        act_divs.append(div_html)
        act_meta.append(meta)

    meta_json = json.dumps(act_meta, ensure_ascii=False)
    shell_bg = palette["shell_bg"]
    shell_border = palette["border"]
    return f"""<!doctype html>
<html lang="{lang}">
<head>
  <meta charset="utf-8" />
  <title>Vagent HyperFrames Sky Stage ({lang})</title>
  <link rel="stylesheet" href="/kit/hf-motion-kit.css" />
  <style>
    html, body {{
      width: {width}px;
      height: {height}px;
      margin: 0;
      padding: 0;
      overflow: hidden;
      background: transparent !important;
    }}
    .hf-sky-shell {{
      background: {shell_bg};
      border-color: {shell_border};
    }}
  </style>
  <script src="/kit/gsap.min.js"></script>
  <script src="/kit/hf-motion-kit.js"></script>
</head>
<body>
  <div class="hf-sky-root">
    <div id="hf-shell" class="hf-sky-shell">
      <div id="hf-sheen" class="hf-sky-sheen"></div>
      {"".join(act_divs)}
    </div>
  </div>
  <script>
    (function () {{
      const acts = {meta_json};
      const totalDur = {duration:.3f};
      const transitionStyle = {json.dumps(transition_style)};
      const tl = gsap.timeline({{ paused: true }});

      // Continuous subtle glass sheen sweep every ~4.5s (zero-freeze living motion)
      for (let st = 2.0; st < totalDur; st += 4.6) {{
        tl.fromTo("#hf-sheen", {{ x: 0 }}, {{ x: 1480, duration: 1.5, ease: "power1.inOut", immediateRender: false }}, st);
      }}

      // Shell physical entrance after opening cover clears (~1.4s)
      const firstStart = acts.length ? Math.max(0.2, Math.min(1.45, acts[0].start + 1.35)) : 1.4;
      window.HFKit.enterWithAnticipation(tl, "#hf-shell", {{ fromY: 42, anticipation: 12, duration: 0.68, ease: window.HFKit.PHYSICS.springPop }}, firstStart);

      const cycleTransitions = ["morph", "whip", "match"];
      acts.forEach(function (act, idx) {{
        const sel = "#" + act.id;
        const itemSel = "." + act.id + "-item";
        const hlSel = "." + act.id + "-hl";
        const barSel = "." + act.id + "-bar";
        const drawSel = "." + act.id + "-draw";
        const stampSel = "." + act.id + "-stamp";
        const fwRingSel = "." + act.id + "-fw-ring";
        const tEnter = idx === 0 ? firstStart + 0.14 : Math.max(firstStart + 0.5, act.start);

        if (idx === 0) {{
          tl.fromTo(sel, {{ opacity: 0, y: 18 }}, {{ opacity: 1, y: 0, duration: 0.45, ease: window.HFKit.PHYSICS.springSnappy }}, tEnter);
        }} else {{
          const prevSel = "#" + acts[idx - 1].id;
          const tMode = transitionStyle === "hybrid" ? cycleTransitions[(idx - 1) % cycleTransitions.length] : transitionStyle;
          const tTrans = Math.max(firstStart + 0.4, tEnter - 0.36);

          if (tMode === "whip") {{
            tl.to("#hf-shell", {{ width: act.width, height: act.height, borderRadius: act.radius, borderColor: act.accent + "66", duration: 0.52, ease: window.HFKit.PHYSICS.springSilky }}, tTrans);
            window.HFKit.whipPanBlurTransition(tl, prevSel, sel, {{ direction: idx % 2 === 0 ? "left" : "right", distance: 260, duration: 0.48 }}, tTrans);
          }} else if (tMode === "match") {{
            tl.to("#hf-shell", {{ width: act.width, height: act.height, borderRadius: act.radius, borderColor: act.accent + "66", duration: 0.54, ease: window.HFKit.PHYSICS.springSilky }}, tTrans);
            window.HFKit.matchCutTransition(tl, prevSel, sel, {{ scaleKick: 1.14, duration: 0.50 }}, tTrans);
          }} else {{
            window.HFKit.morphContainerTransition(tl, {{
              container: "#hf-shell",
              fromContent: prevSel,
              toContent: sel,
              width: act.width,
              height: act.height,
              borderRadius: act.radius,
              borderColor: act.accent + "66",
              duration: 0.62,
            }}, tTrans);
          }}
        }}

        // Follow-through spring stagger on child cards/items
        const itemNodes = document.querySelectorAll(itemSel);
        if (itemNodes.length) {{
          window.HFKit.followThroughStagger(tl, Array.from(itemNodes), {{ stagger: 0.14, duration: 0.56, fromY: 26, ease: window.HFKit.PHYSICS.springPop }}, tEnter + 0.16);
        }}
        if (document.querySelector(hlSel)) {{
          window.HFKit.highlighterSweep(tl, hlSel, tEnter + 0.22, 0.56);
        }}
        // KPI bar spring fill
        const barNodes = document.querySelectorAll(barSel);
        if (barNodes.length) {{
          tl.fromTo(Array.from(barNodes), {{ scaleX: 0 }}, {{ scaleX: 1, duration: 0.72, stagger: 0.12, ease: window.HFKit.PHYSICS.springSilky }}, tEnter + 0.30);
        }}
        // SVG path draw-on (trend curve, timeline rail, flywheel cycle arcs)
        const drawNodes = document.querySelectorAll(drawSel);
        drawNodes.forEach(function (node, di) {{
          const len = typeof node.getTotalLength === "function" ? Math.ceil(node.getTotalLength()) : 600;
          gsap.set(node, {{ strokeDasharray: len, strokeDashoffset: len }});
          tl.to(node, {{ strokeDashoffset: 0, duration: 0.85, ease: "power2.out" }}, tEnter + 0.28 + di * 0.16);
        }});
        // Dossier verification stamp physical impact
        if (document.querySelector(stampSel)) {{
          tl.fromTo(stampSel, {{ opacity: 0, scale: 1.9, rotation: -18 }}, {{ opacity: 0.94, scale: 1.0, rotation: -5, duration: 0.38, ease: "back.out(1.8)" }}, tEnter + 0.55);
        }}
        // Flywheel living slow orbital halo rotation
        if (document.querySelector(fwRingSel)) {{
          const actDur = Math.max(2.0, (act.end || totalDur) - tEnter);
          tl.to(fwRingSel, {{ rotation: 90, duration: actDur, ease: "none" }}, tEnter);
        }}
      }});

      window.__timeline = tl;
      window.__seek = function (t) {{
        tl.time(Math.max(0, Math.min(totalDur, Number(t) || 0)), false);
        return true;
      }};
      window.__seek(0);
      window.__ready = true;
    }})();
  </script>
</body>
</html>
"""


def _kit_fingerprint() -> str:
    h = hashlib.sha256()
    for p in (
        KIT_DIR / "hf-motion-kit.js",
        KIT_DIR / "hf-motion-kit.css",
        KIT_DIR / "lottie.min.js",
        RENDER_HF_SKY_SCRIPT,
    ):
        if p.is_file():
            h.update(p.read_bytes())
    return h.hexdigest()[:12]


def render_hf_sky_overlay(
    *,
    html_path: Path,
    cache_dir: Path,
    duration: float,
    fps: int = 30,
    width: int = 1000,
    height: int = 600,
) -> Path:
    """Render an HTML5 + HFKit sky-stage scene into a cached alpha-transparent ``.mov``."""
    html_path = Path(html_path).resolve()
    if not html_path.is_file():
        raise FileNotFoundError(f"HyperFrames sky HTML not found: {html_path}")

    key_h = hashlib.sha256()
    key_h.update(_kit_fingerprint().encode("utf-8"))
    key_h.update(f"{width}x{height}@{fps}:{duration:.2f}".encode("utf-8"))
    key_h.update(html_path.read_bytes())
    digest = key_h.hexdigest()[:12]

    cache_dir = Path(cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)
    out_mov = cache_dir / f"HFSky_{html_path.stem}_{digest}_fps{fps}.mov"
    if out_mov.is_file() and out_mov.stat().st_size > 1024:
        return out_mov

    cmd = [
        resolve_node_bin(),
        str(RENDER_HF_SKY_SCRIPT),
        "--html", str(html_path),
        "--out-mov", str(out_mov),
        "--duration", f"{max(0.5, float(duration)):.3f}",
        "--fps", str(int(fps)),
        "--width", str(int(width)),
        "--height", str(int(height)),
    ]
    subprocess.run(cmd, check=True)
    if not out_mov.is_file():
        raise RuntimeError(f"HyperFrames sky renderer did not create {out_mov}")
    return out_mov
