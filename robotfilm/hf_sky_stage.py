"""HyperFrames / HFKit Transparent Sky-Stage Engine (`engine: "hyperframes"`).

Brings ``grace/kit/hf-motion-kit.js`` (HTML5 + CSS Glassmorphism + GSAP Spring Physics +
Anticipation + Follow-Through + Match Cut / Whip Pan Blur / Morphing Container transitions)
directly into Vagent's main 1000x600 transparent sky-stage overlay — ~5x faster than Manim
for modern infographics, checklists, comparisons, news highlights, metric charts, and code demos.
"""
from __future__ import annotations

import hashlib
import html
import json
import subprocess
from pathlib import Path
from typing import Any

from .three_actor import resolve_node_bin

REPO_ROOT = Path(__file__).resolve().parent.parent
RENDER_HF_SKY_SCRIPT = REPO_ROOT / "three_robot" / "engine" / "render_hf_sky.mjs"
KIT_DIR = REPO_ROOT / "grace" / "kit"

# Keywords favoring HyperFrames (modern UI/cards/lists/charts/news/code) vs Manim (math/geometry/fables)
_MANIM_SPECIALTY_KEYWORDS = (
    "公式", "微积分", "几何", "抛物线", "指数曲线", "复利曲线", "冰山", "小鸟", "猫头鹰", "寓言",
    "滚雪球", "粒子", "筛子", "拓扑", "天平", "杠杆",
    "formula", "calculus", "geometry", "iceberg", "fable", "parable", "snowball", "particle",
)
_HF_SPECIALTY_KEYWORDS = (
    "三个方面", "三点", "清单", "步骤", "对比", "不是", "而是", "声明", "新闻", "报告", "代码", "终端",
    "测试", "产品", "数据", "指标", "方案", "提案", "架构", "系统", "工具",
    "checklist", "compare", "comparison", "statement", "report", "code", "terminal", "metric", "proposal", "steps",
)


def recommend_sky_engine(text: str, *, explicit: str | None = None) -> str:
    """Choose ``hyperframes`` (~70% modern cards/lists/comparisons/code) vs ``manim`` (~30% math/fables)."""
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

        if not acts or acts[-1]["act"] != act_name:
            acts.append({
                "index": len(acts),
                "act": act_name,
                "start": float(sh.get("start", 0.0)),
                "end": float(sh.get("end", 0.0)),
                "kind": str(diag.get("kind") or "flow").lower(),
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
        if str(diag.get("kind") or "").lower() == "comparison_split":
            cur["kind"] = "comparison_split"
    return acts


def _classify_act_template(act: dict[str, Any], idx: int, total: int) -> str:
    joined = " ".join(s["narration"] for s in act["shots"])
    if idx == total - 1 and (act["quote"] or total >= 3):
        return "quote"
    if act["kind"] == "comparison_split" or any(k in joined for k in ("并不是", "而不是", "不是", "not a ", "instead of")):
        return "compare"
    if any(k in joined for k in ("第一", "第二", "第三", "三个方面", "One:", "Two:", "Three:", "three core")):
        return "checklist"
    if any(k in joined for k in ("pytest", "代码", "命令", "terminal", "code", "vagent")):
        return "code_demo"
    return "news_highlight"


def _render_act_html(act: dict[str, Any], tmpl: str, lang: str, idx: int) -> tuple[str, dict[str, Any]]:
    aid = f"hf-act-{idx}"
    is_en = lang == "en"
    shots = act["shots"]
    kicker = act["act"] if (not is_en or not any("\u4e00" <= c <= "\u9fff" for c in act["act"])) else f"ACT 0{idx + 1}"
    accent = "#FFD166"

    if tmpl == "checklist":
        accent = "#34E8B8"
        items_src = [s for s in shots if len(s["narration"]) > 10][:3] or shots[:3]
        rows_html = []
        row_colors = [("#FFD166", "rgba(255,209,102,0.16)"), ("#38BDF8", "rgba(56,189,248,0.16)"), ("#34E8B8", "rgba(52,232,184,0.16)")]
        for ri, sh in enumerate(items_src):
            col, bg = row_colors[ri % len(row_colors)]
            head = (sh["labels"][0] if sh["labels"] else sh["highlight"]) or sh["narration"][:14]
            detail = sh["narration"]
            if len(detail) > (62 if is_en else 32):
                detail = detail[: (59 if is_en else 30)].rstrip("，, ") + "…"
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
        sub_l = shots[0]["narration"][: (56 if is_en else 28)] if shots else ""
        sub_r = shots[-1]["narration"][: (56 if is_en else 28)] if len(shots) > 1 else ""
        title = f"{l_lbl}  vs  {r_lbl}"
        body = (
            f'<div id="{aid}" class="hf-sky-act">'
            f'  <div>'
            f'    <div class="hf-sky-kicker" style="color:#FFD166;"><span class="hf-sky-dot"></span>{html.escape(kicker)}</div>'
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

    if tmpl == "quote":
        accent = "#FFD166"
        q = act["quote"] or (shots[-1]["narration"] if shots else "")
        body = (
            f'<div id="{aid}" class="hf-sky-act" style="justify-content:center;align-items:center;text-align:center;">'
            f'  <div class="hf-sky-kicker" style="align-self:center;"><span class="hf-sky-dot"></span>{"CORE TAKEAWAY" if is_en else "核心洞察 · 金句收束"}</div>'
            f'  <div class="{aid}-item" style="font-size:38px;font-weight:900;line-height:1.38;color:#fff;margin-top:26px;max-width:780px;text-shadow:0 6px 28px rgba(255,209,102,0.28);">'
            f'    {html.escape(q)}'
            f'  </div>'
            f'  <div class="{aid}-item" style="width:160px;height:5px;border-radius:99px;background:linear-gradient(90deg,#FFD166,#34E8B8);margin-top:28px;"></div>'
            f'</div>'
        )
        return body, {"id": aid, "template": tmpl, "accent": accent, "start": act["start"], "end": act["end"], "width": 890, "height": 470, "radius": 36}

    # Default: Vox-style News Highlight / Editorial Signal Card
    accent = "#38BDF8"
    hl = (act["highlights"][0] if act["highlights"] else (act["labels"][0] if act["labels"] else kicker))
    lead = shots[0]["narration"] if shots else ""
    chips = act["labels"][:3]
    chips_html = "".join(
        f'<span class="{aid}-item" style="padding:8px 18px;border-radius:12px;background:rgba(56,189,248,0.14);border:1px solid rgba(56,189,248,0.5);font-size:19px;font-weight:700;color:#dff3ff;">{html.escape(c)}</span>'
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
) -> str:
    """Generate a self-contained transparent 1000x600 HTML5 + GSAP + HFKit sky-stage scene.

    Uses physical spring curves (``HFKit.PHYSICS``), anticipation launches, follow-through
    staggers, and cycles modern editorial transitions across acts:
      - ``morphContainerTransition`` (Keynote Magic Move container morph)
      - ``whipPanBlurTransition`` (directional high-velocity blur whip)
      - ``matchCutTransition`` (momentum-matched anchor handoff)
    """
    acts = _group_acts(timeline, storyboard, lang)
    duration = float(timeline.get("duration") or (acts[-1]["end"] if acts else 10.0))

    act_divs: list[str] = []
    act_meta: list[dict[str, Any]] = []
    for idx, act in enumerate(acts):
        tmpl = _classify_act_template(act, idx, len(acts))
        div_html, meta = _render_act_html(act, tmpl, lang, idx)
        act_divs.append(div_html)
        act_meta.append(meta)

    meta_json = json.dumps(act_meta, ensure_ascii=False)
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
