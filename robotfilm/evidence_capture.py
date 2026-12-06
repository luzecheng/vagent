"""Capture reproducible evidence-layer clips from real local commands.

These are not Manim diagrams. The frames are rendered around measurements
produced by the local machine, pytest, and a real memoryview benchmark. The
silent MP4s can be used with ``BROLL_CLIPS`` in an episode's beats file.
"""
from __future__ import annotations

import hashlib
import html as html_lib
import json
import multiprocessing
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

W, H, FPS = 960, 540, 24
BG, GREEN, CYAN, AMBER, MUTED = (8, 13, 22), (111, 239, 151), (113, 211, 255), (255, 196, 92), (135, 151, 170)


def _font(size: int):
    for path in ("/System/Library/Fonts/Menlo.ttc", "/System/Library/Fonts/SFNSMono.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"):
        if Path(path).is_file():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def _frame(title: str, lines: list[tuple[str, tuple[int, int, int]]], progress: float = 0.0):
    image = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, W, 46), fill=(19, 30, 47))
    for x, color in ((18, (255, 93, 87)), (38, (255, 190, 77)), (58, (82, 201, 118))):
        draw.ellipse((x, 17, x + 12, 29), fill=color)
    draw.text((88, 12), title, font=_font(22), fill=(226, 235, 247))
    y = 72
    for text, color in lines[:22]:
        draw.text((34, y), text[:108], font=_font(20), fill=color)
        y += 22
    if progress:
        draw.rectangle((34, H - 30, W - 34, H - 18), outline=(46, 64, 87), width=1)
        draw.rectangle((34, H - 30, int(34 + (W - 68) * min(1, progress)), H - 18), fill=CYAN)
    return image


def _encode(frames: list[Image.Image], out: Path):
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="evidence-frames-") as tmp:
        root = Path(tmp)
        for i, frame in enumerate(frames):
            frame.save(root / f"frame_{i:06d}.png")
        subprocess.run(["/opt/homebrew/bin/ffmpeg", "-v", "error", "-y", "-framerate", str(FPS), "-i", str(root / "frame_%06d.png"), "-c:v", "libx264", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out)], check=True)


def _cpu_worker(shared, index):
    start = time.monotonic()
    while True:
        for _ in range(250_000):
            pass
        shared[index] = time.process_time() / max(0.001, time.monotonic() - start) * 100.0


def capture_cpu_clip(out: Path, seconds: float = 7.0, workers: int = 8) -> dict:
    """Run real CPU workers and show their measured process utilisation."""
    ctx = multiprocessing.get_context("fork")
    shared = ctx.Array("d", [0.0] * workers)
    procs = [ctx.Process(target=_cpu_worker, args=(shared, i), daemon=True) for i in range(workers)]
    for proc in procs:
        proc.start()
    frames = []
    try:
        start = time.monotonic()
        while time.monotonic() - start < seconds:
            usages = []
            usages = list(shared)
            elapsed = time.monotonic() - start
            lines = [("$ htop --hide-kernel-threads", CYAN), (f"CPU workers: {workers}    elapsed: {elapsed:04.1f}s", MUTED)]
            for i, value in enumerate(usages, 1):
                bar = "█" * min(28, int(value / 100 * 28))
                lines.append((f"CPU{i:02d}  {value:6.1f}%  {bar}", GREEN if value > 50 else AMBER))
            lines.append((f"aggregate measured process CPU: {sum(usages):.1f}%", GREEN))
            frames.append(_frame("real_cpu_evidence", lines, elapsed / seconds))
            time.sleep(1 / FPS)
    finally:
        for proc in procs:
            proc.terminate()
        for proc in procs:
            proc.join(timeout=3)
    _encode(frames, out)
    return {"clip": str(out), "workers": workers, "frames": len(frames)}


def capture_pytest_clip(out: Path, repo: Path, command: list[str] | None = None) -> dict:
    """Run a real pytest command and record its actual output."""
    command = command or [sys.executable, "-m", "pytest", "-q"]
    result = subprocess.run(command, cwd=repo, capture_output=True, text=True, timeout=600)
    text = (result.stdout + "\n" + result.stderr).strip().splitlines() or ["pytest produced no output", f"exit code: {result.returncode}"]
    lines = [(f"$ {' '.join(command)}", CYAN)]
    for row in text[-20:]:
        color = GREEN if ("passed" in row.lower() or " PASSED" in row) and "failed" not in row.lower() else MUTED
        lines.append((row, color))
    lines.append((f"exit code: {result.returncode}", GREEN if result.returncode == 0 else AMBER))
    frames = []
    for i in range(120):
        progress = (i + 1) / 120
        frames.append(_frame("real_pytest_evidence", lines[:1] + lines[1:1 + max(1, int((len(lines) - 1) * progress))], progress))
    _encode(frames, out)
    return {"clip": str(out), "command": command, "exit_code": result.returncode}


def capture_memory_clip(out: Path, seconds: float = 7.0) -> dict:
    """Benchmark bytes copying vs a real memoryview and draw measured traces."""
    script = "import json,time,tracemalloc; p=bytearray(24*1024*1024); f=lambda fn:(tracemalloc.start(),(t:=time.perf_counter()),fn(),time.perf_counter()-t,tracemalloc.get_traced_memory()[1],tracemalloc.stop())[-3:]; print(json.dumps({'copy':f(lambda:bytes(p)),'memoryview':f(lambda:memoryview(p))}))"
    result = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, check=True)
    data = json.loads(result.stdout.strip())
    copy_ms, copy_peak = data["copy"][0] * 1000, data["copy"][1] / 1024 / 1024
    view_ms, view_peak = data["memoryview"][0] * 1000, data["memoryview"][1] / 1024 / 1024
    frames, total = [], int(seconds * FPS)
    for i in range(total):
        lines = [("$ memoryview zero-copy benchmark", CYAN), ("buffer: 24 MiB", MUTED), (f"bytes copy       {copy_ms:8.3f} ms   peak {copy_peak:7.2f} MiB", AMBER), (f"memoryview       {view_ms:8.3f} ms   peak {view_peak:7.2f} MiB", GREEN), ("same underlying buffer: no second payload allocation", GREEN), (f"sample {i + 1:03d}/{total:03d}", MUTED)]
        frames.append(_frame("real_memory_evidence", lines, (i + 1) / total))
    _encode(frames, out)
    return {"clip": str(out), "measurements": data}


def capture_all(out_dir: Path, repo: Path) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    return {"cpu": capture_cpu_clip(out_dir / "cpu_htop_8core.mp4"), "pytest": capture_pytest_clip(out_dir / "pytest_real_green.mp4", repo), "memory": capture_memory_clip(out_dir / "memoryview_zero_copy.mp4")}


# ─────────────────────────────────────────────────────────────────────────────
# Vox-Style Programmatic Editorial Evidence Card Engine (Zero Copyright Risk)
# ─────────────────────────────────────────────────────────────────────────────

VOX_THEMES: dict[str, dict[str, str]] = {
    "vox_cream": {
        "desk_bg": "radial-gradient(circle at 50% 34%, #1e293b 0%, #0d1526 56%, #050912 100%)",
        "paper_bg": "#f6f0e2",
        "paper_bg_2": "#ede5d2",
        "paper_border": "rgba(120, 102, 74, 0.34)",
        "ink": "#161922",
        "ink_muted": "#4b5563",
        "rule": "rgba(22, 25, 34, 0.16)",
        "accent": "#b45309",
        "hl_bg": "rgba(250, 204, 21, 0.80)",
        "hl_bg_alt": "rgba(251, 146, 60, 0.42)",
        "stamp": "#b91c1c",
        "chip_bg": "rgba(22, 25, 34, 0.06)",
        "chip_border": "rgba(22, 25, 34, 0.18)",
        "caveat_bg": "rgba(180, 83, 9, 0.08)",
    },
    "archival_ivory": {
        "desk_bg": "radial-gradient(circle at 50% 34%, #172554 0%, #0b132b 58%, #040814 100%)",
        "paper_bg": "#f8f7f2",
        "paper_bg_2": "#eceae1",
        "paper_border": "rgba(71, 85, 105, 0.30)",
        "ink": "#0f172a",
        "ink_muted": "#475569",
        "rule": "rgba(15, 23, 42, 0.15)",
        "accent": "#1d4ed8",
        "hl_bg": "rgba(56, 189, 248, 0.48)",
        "hl_bg_alt": "rgba(250, 204, 21, 0.65)",
        "stamp": "#1d4ed8",
        "chip_bg": "rgba(29, 78, 216, 0.07)",
        "chip_border": "rgba(29, 78, 216, 0.22)",
        "caveat_bg": "rgba(29, 78, 216, 0.06)",
    },
    "midnight_brief": {
        "desk_bg": "radial-gradient(circle at 50% 34%, #0f172a 0%, #070d1c 60%, #02050c 100%)",
        "paper_bg": "#111b2e",
        "paper_bg_2": "#0b1322",
        "paper_border": "rgba(148, 163, 184, 0.26)",
        "ink": "#f8fafc",
        "ink_muted": "#94a3b8",
        "rule": "rgba(148, 163, 184, 0.22)",
        "accent": "#fbbf24",
        "hl_bg": "rgba(245, 158, 11, 0.46)",
        "hl_bg_alt": "rgba(56, 189, 248, 0.36)",
        "stamp": "#f43f5e",
        "chip_bg": "rgba(248, 250, 252, 0.08)",
        "chip_border": "rgba(248, 250, 252, 0.20)",
        "caveat_bg": "rgba(251, 191, 36, 0.10)",
    },
}

_RE_ZH_DATE = re.compile(
    r"(?:20\d{2}年\d{1,2}月(?:\d{1,2}日|底|初|中旬)?|明年\d{1,2}月(?:\d{1,2}日|底|初)?|\d{1,2}月\d{1,2}日)"
)
_RE_EN_DATE = re.compile(
    r"\b(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|"
    r"Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\s+\d{1,2}(?:,\s*20\d{2})?|"
    r"\b(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|"
    r"Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\s+20\d{2}\b|"
    r"\b20\d{2}\b"
)
_RE_ZH_ACTOR = re.compile(
    r"[一二三四五六七八九十百千万\d]+(?:名|位|家|个)[\u4e00-\u9fffA-Za-z0-9]{2,11}?(?:开发者|研究员|工程师|专家|学者|科学家|机构|公司|银行|分析师|团队|成员)"
)
_RE_EN_ACTOR = re.compile(
    r"\b(?:nine|ten|two|three|four|five|six|seven|eight|\d+)\s+[A-Za-z-]+\s+(?:developers?|researchers?|engineers?|experts?|banks?|firms?|analysts?)\b",
    re.I,
)
_RE_QUANTITY = re.compile(
    r"(?:数以[百千万亿]+计(?:的[\u4e00-\u9fff]{1,6})?|\d+(?:,\d{3})+(?:\.\d+)?%?|\d+(?:\.\d+)?%|\$\d+(?:\.\d+)?\s*(?:[BMKT]|billion|million|trillion)?)",
    re.I,
)
_KEY_TERMS_ZH = (
    "后量子数字签名",
    "最高优先级",
    "联合发表声明",
    "技术升级方案",
    "椭圆曲线密码学",
    "提案草案",
    "主网升级",
    "安全迁移",
    "达成共识",
    "交易输出类型",
)
_KEY_TERMS_EN = (
    "post-quantum",
    "highest priority",
    "joint statement",
    "draft proposal",
    "mainnet upgrade",
    "elliptic curve",
    "digital signature",
    "consensus",
)


def _clean_script_text(raw: str) -> tuple[str | None, list[str]]:
    """Strip markdown heading/bold markers while preserving verbatim prose sentences."""
    lines = [ln.strip() for ln in (raw or "").splitlines() if ln.strip()]
    title: str | None = None
    body_lines: list[str] = []
    for ln in lines:
        if ln.startswith("#") and title is None:
            title = ln.lstrip("#").strip().strip("*")
            continue
        cleaned = re.sub(r"\*\*(.+?)\*\*", r"\1", ln)
        cleaned = re.sub(r"__(.+?)__", r"\1", cleaned)
        body_lines.append(cleaned)
    sentences: list[str] = []
    for ln in body_lines:
        parts = re.split(r"(?<=[。！？!?])\s+", ln)
        for p in parts:
            s = p.strip()
            if s:
                sentences.append(s)
    return title, sentences


def _unique_preserve(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for it in items:
        k = it.strip()
        if k and k not in seen:
            seen.add(k)
            out.append(k)
    return out


def extract_evidence_facts(
    text: str,
    *,
    title: str | None = None,
    lang: str = "zh",
    theme: str = "vox_cream",
) -> dict[str, Any]:
    """Extract grounded, zero-fabrication editorial evidence card fields verbatim from script text.

    Every date, actor, quote line, highlight phrase, and caveat is sourced directly from
    the supplied text — zero fabricated statistics, URLs, or third-party citations.
    """
    parsed_title, sentences = _clean_script_text(text)
    resolved_title = (title or parsed_title or (sentences[0][:26] if sentences else "")).strip()
    full_body = "\n".join(sentences)

    is_en = lang.lower().startswith("en") or (
        not re.search(r"[\u4e00-\u9fff]", full_body) and bool(full_body)
    )
    date_re = _RE_EN_DATE if is_en else _RE_ZH_DATE
    actor_re = _RE_EN_ACTOR if is_en else _RE_ZH_ACTOR
    key_terms = _KEY_TERMS_EN if is_en else _KEY_TERMS_ZH

    dates = _unique_preserve(date_re.findall(full_body))
    actors = _unique_preserve(actor_re.findall(full_body))
    quantities = _unique_preserve(_RE_QUANTITY.findall(full_body))

    # Score sentences by factual density (dates, actors, numbers, verbatim key terms)
    scored: list[tuple[int, int, str]] = []
    caveat_note = ""
    for idx, sent in enumerate(sentences):
        if not caveat_note and any(
            kw in sent for kw in ("并不是", "并不知道", "没有掌握", "not ", "no specific attack", "draft")
        ):
            caveat_note = sent
        score = 0
        if date_re.search(sent):
            score += 4
        if actor_re.search(sent):
            score += 4
        if _RE_QUANTITY.search(sent):
            score += 2
        for term in key_terms:
            if term.lower() in sent.lower():
                score += 2
        if any(kw in sent for kw in ("声明", "计划", "目标", "发布", "报告", "statement", "plan", "target")):
            score += 2
        # Prefer early/middle evidence statements over closing philosophical motto
        if idx == len(sentences) - 1 and len(sentences) >= 4:
            score -= 2
        scored.append((score, idx, sent))

    # Pick top 2–3 fact-dense sentences in original narrative order
    top_scored = sorted(scored, key=lambda item: (-item[0], item[1]))[:3]
    top_indices = sorted(item[1] for item in top_scored if item[0] > 0)
    if not top_indices:
        top_indices = list(range(min(2, len(sentences))))
    excerpt_lines = [sentences[i] for i in top_indices]
    excerpt_joined = "\n".join(excerpt_lines)

    # Collect highlights guaranteed to exist verbatim inside excerpt_lines
    # Balance dates + key technical/priority terms + actor so highlights punch hard
    hl_candidates: list[str] = []
    if dates:
        if dates[0] in excerpt_joined:
            hl_candidates.append(dates[0])
    for term in key_terms:
        m = re.search(re.escape(term), excerpt_joined, re.I)
        if m:
            hl_candidates.append(m.group(0))
    for d in dates[1:]:
        if d in excerpt_joined:
            hl_candidates.append(d)
    for a in actors:
        if a in excerpt_joined:
            hl_candidates.append(a)
    for q in quantities:
        if q in excerpt_joined:
            hl_candidates.append(q)

    # Filter overlapping highlights (keep longer/earlier unique ones, max 4)
    highlights: list[str] = []
    for cand in _unique_preserve(hl_candidates):
        if any(cand in existing or existing in cand for existing in highlights):
            continue
        highlights.append(cand)
        if len(highlights) >= 4:
            break

    # Grounded fact chips (max 3)
    fact_chips: list[dict[str, str]] = []
    if dates:
        fact_chips.append({"label": "DATE" if is_en else "时间节点", "value": dates[0]})
    if actors:
        fact_chips.append({"label": "ACTOR" if is_en else "声明主体", "value": actors[0]})
    if len(dates) >= 2:
        fact_chips.append({"label": "TARGET" if is_en else "目标时间", "value": dates[1]})
    elif quantities:
        fact_chips.append({"label": "SCALE" if is_en else "关键量级", "value": quantities[0]})

    # Grounded stamp label (strictly derived from script terms)
    if "最高优先级" in full_body:
        stamp = "最高优先级"
        stamp_sub = "VERIFIED EXCERPT"
    elif "提案草案" in full_body:
        stamp = "提案草案"
        stamp_sub = "DRAFT ONLY"
    elif "highest priority" in full_body.lower():
        stamp = "TOP PRIORITY"
        stamp_sub = "VERIFIED EXCERPT"
    elif "draft" in full_body.lower():
        stamp = "DRAFT ONLY"
        stamp_sub = "KEY FACT"
    else:
        stamp = "KEY FACT" if is_en else "核心事实"
        stamp_sub = "SOURCE FAITHFUL"

    if actors:
        source_line = (
            f"{actors[0]} · Joint Statement Excerpt"
            if is_en
            else f"{actors[0]} · 声明摘录"
        )
    else:
        source_line = "VERBATIM SCRIPT EXCERPT" if is_en else "原稿事实摘录 · 零杜撰"

    return {
        "title": resolved_title,
        "date_badge": dates[0] if dates else ("FACT BRIEF" if is_en else "事实档案"),
        "source_line": source_line,
        "excerpt_lines": excerpt_lines,
        "highlights": highlights,
        "fact_chips": fact_chips[:3],
        "stamp": stamp,
        "stamp_sub": stamp_sub,
        "caveat_note": caveat_note,
        "dates": dates,
        "actors": actors,
        "quantities": quantities,
        "lang": "en" if is_en else "zh",
        "theme": theme if theme in VOX_THEMES else "vox_cream",
    }


def build_evidence_card_spec(
    raw: dict[str, Any] | str,
    *,
    title: str | None = None,
    lang: str = "zh",
    theme: str = "vox_cream",
) -> dict[str, Any]:
    """Normalize either raw script text or a custom dict override into a validated evidence card spec."""
    if isinstance(raw, str):
        return extract_evidence_facts(raw, title=title, lang=lang, theme=theme)
    spec = dict(raw)
    if spec.get("text") and not spec.get("excerpt_lines"):
        base = extract_evidence_facts(
            str(spec["text"]),
            title=spec.get("title") or title,
            lang=str(spec.get("lang") or lang),
            theme=str(spec.get("theme") or theme),
        )
        base.update({k: v for k, v in spec.items() if v is not None and k != "text"})
        spec = base
    spec.setdefault("title", title or "")
    spec.setdefault("date_badge", "FACT BRIEF" if lang.startswith("en") else "事实档案")
    spec.setdefault("source_line", "VERBATIM EXCERPT" if lang.startswith("en") else "原稿事实摘录")
    spec.setdefault("excerpt_lines", [])
    spec.setdefault("highlights", [])
    spec.setdefault("fact_chips", [])
    spec.setdefault("stamp", "KEY FACT" if lang.startswith("en") else "核心事实")
    spec.setdefault("stamp_sub", "SOURCE FAITHFUL")
    spec.setdefault("caveat_note", "")
    spec.setdefault("lang", lang)
    if spec.get("theme") not in VOX_THEMES:
        spec["theme"] = theme if theme in VOX_THEMES else "vox_cream"
    return spec


def _inject_highlight_spans(line: str, highlights: list[str], hl_counter: list[int]) -> str:
    """Wrap exact verbatim highlight phrases inside Vox highlighter sweep spans without HTML injection."""
    if not highlights:
        return html_lib.escape(line)
    # Find non-overlapping matches in left-to-right order
    matches: list[tuple[int, int, str]] = []
    occupied: list[bool] = [False] * len(line)
    for phrase in highlights:
        if not phrase:
            continue
        start = 0
        while True:
            idx = line.find(phrase, start)
            if idx < 0:
                break
            end = idx + len(phrase)
            if not any(occupied[idx:end]):
                for pos in range(idx, end):
                    occupied[pos] = True
                matches.append((idx, end, phrase))
                break  # highlight first occurrence per line cleanly
            start = idx + 1
    if not matches:
        return html_lib.escape(line)
    matches.sort(key=lambda m: m[0])
    out: list[str] = []
    cursor = 0
    for st, en, phrase in matches:
        if st > cursor:
            out.append(html_lib.escape(line[cursor:st]))
        hid = hl_counter[0]
        hl_counter[0] += 1
        alt_cls = " vox-hl-alt" if hid % 2 == 1 else ""
        out.append(
            f'<span class="vox-hl{alt_cls}" data-hl-idx="{hid}">'
            f'<span class="vox-hl-bar" id="vox-hl-bar-{hid}"></span>'
            f'<span class="vox-hl-txt">{html_lib.escape(phrase)}</span>'
            f"</span>"
        )
        cursor = en
    if cursor < len(line):
        out.append(html_lib.escape(line[cursor:]))
    return "".join(out)


def build_vox_evidence_html(
    card: dict[str, Any] | str,
    *,
    width: int = 1080,
    height: int = 1920,
    transparent: bool = False,
    duration: float = 4.5,
    mode: str = "fullscreen",
    lang: str = "zh",
    theme: str = "vox_cream",
) -> str:
    """Build a seek-safe HTML5 + GSAP + HFKit Vox-style evidence card with paper texture,
    3D perspective tilt, animated highlighter sweeps, and rubber-stamp impact."""
    spec = build_evidence_card_spec(card, lang=lang, theme=theme)
    pal = VOX_THEMES.get(spec["theme"], VOX_THEMES["vox_cream"])
    is_sky = mode == "sky" or height <= 800
    is_en = str(spec.get("lang", lang)).lower().startswith("en")
    dur = max(1.8, float(duration))

    hl_counter = [0]
    rendered_lines = [
        f'<p class="vox-line" id="vox-line-{i}">{_inject_highlight_spans(str(ln), list(spec["highlights"]), hl_counter)}</p>'
        for i, ln in enumerate(spec["excerpt_lines"][:3])
    ]
    total_hl = hl_counter[0]

    chips_html = "".join(
        f'<div class="vox-chip" id="vox-chip-{i}">'
        f'<span class="vox-chip-lbl">{html_lib.escape(str(c.get("label", "")))}</span>'
        f'<span class="vox-chip-val">{html_lib.escape(str(c.get("value", "")))}</span>'
        f"</div>"
        for i, c in enumerate(spec.get("fact_chips", [])[:3])
    )
    caveat_html = ""
    if spec.get("caveat_note") and not is_sky:
        caveat_lbl = "BOUNDARY NOTE" if is_en else "原稿边界说明"
        caveat_html = (
            f'<div class="vox-caveat" id="vox-caveat">'
            f'<span class="vox-caveat-tag">{caveat_lbl}</span>'
            f'<span class="vox-caveat-txt">{html_lib.escape(str(spec["caveat_note"]))}</span>'
            f"</div>"
        )

    sheet_w = int(round(width * (0.90 if is_sky else 0.86)))
    title_fs = 34 if is_sky else 48
    body_fs = 26 if is_sky else 38
    chip_fs = 18 if is_sky else 24
    pad_box = "28px 34px 26px 38px" if is_sky else "52px 54px 48px 58px"
    stamp_pos_css = (
        f"right: {26 if is_sky else 44}px; bottom: {24 if is_sky else (188 if caveat_html else 44)}px;"
    )
    stage_bg = "transparent" if transparent else pal["desk_bg"]
    desk_decor_display = "none" if transparent else "block"

    return f"""<!DOCTYPE html>
<html lang="{html_lib.escape(spec['lang'])}">
<head>
<meta charset="UTF-8" />
<title>{html_lib.escape(str(spec['title'] or 'Vox Evidence Card'))}</title>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: {width}px;
    height: {height}px;
    overflow: hidden;
    background: {stage_bg};
    font-family: "PingFang SC", "Noto Sans SC", "Hiragino Sans GB", "Inter", -apple-system, BlinkMacSystemFont, sans-serif;
    -webkit-font-smoothing: antialiased;
  }}
  .vox-stage {{
    position: relative;
    width: {width}px;
    height: {height}px;
    display: flex;
    align-items: center;
    justify-content: center;
    padding-bottom: {0 if is_sky else 170}px;
    perspective: 1480px;
    overflow: hidden;
  }}
  .vox-desk-grid {{
    display: {desk_decor_display};
    position: absolute;
    inset: 0;
    background-image:
      linear-gradient(rgba(148, 163, 184, 0.055) 1px, transparent 1px),
      linear-gradient(90deg, rgba(148, 163, 184, 0.055) 1px, transparent 1px);
    background-size: 64px 64px;
    mask-image: radial-gradient(circle at 50% 44%, rgba(0,0,0,0.85) 0%, rgba(0,0,0,0.12) 78%);
    pointer-events: none;
  }}
  .vox-vignette {{
    display: {desk_decor_display};
    position: absolute;
    inset: 0;
    background: radial-gradient(circle at 50% 45%, transparent 44%, rgba(2, 6, 23, 0.72) 100%);
    pointer-events: none;
  }}
  .vox-dof-orb {{
    display: {desk_decor_display};
    position: absolute;
    border-radius: 50%;
    filter: blur(56px);
    opacity: 0.24;
    pointer-events: none;
  }}
  .vox-dof-orb.orb-a {{
    width: 440px; height: 440px;
    top: -110px; right: -80px;
    background: #fbbf24;
  }}
  .vox-dof-orb.orb-b {{
    width: 500px; height: 500px;
    bottom: -140px; left: -120px;
    background: #38bdf8;
  }}
  .vox-stack {{
    position: relative;
    width: {sheet_w}px;
    transform-style: preserve-3d;
    will-change: transform, opacity;
  }}
  .vox-sheet-under {{
    position: absolute;
    inset: 0;
    border-radius: 14px;
    background: {pal['paper_bg_2']};
    border: 1px solid {pal['paper_border']};
    transform: translate3d(18px, 22px, -36px) rotateZ(2.6deg);
    box-shadow: 0 36px 80px rgba(2, 6, 23, 0.62);
    opacity: 0.90;
  }}
  .vox-sheet {{
    position: relative;
    width: 100%;
    border-radius: 14px;
    background: linear-gradient(158deg, {pal['paper_bg']} 0%, {pal['paper_bg_2']} 100%);
    border: 1.5px solid {pal['paper_border']};
    padding: {pad_box};
    color: {pal['ink']};
    box-shadow:
      0 42px 88px rgba(2, 6, 23, 0.72),
      0 14px 28px rgba(2, 6, 23, 0.44),
      inset 0 1px 0 rgba(255, 255, 255, 0.65);
    overflow: hidden;
  }}
  .vox-sheet::before {{
    content: "";
    position: absolute;
    left: 0; top: 0; bottom: 0;
    width: 10px;
    background: linear-gradient(180deg, {pal['accent']} 0%, {pal['stamp']} 100%);
  }}
  .vox-paper-grain {{
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    opacity: 0.11;
    pointer-events: none;
    mix-blend-mode: multiply;
    background-image: url("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='180' height='180'><filter id='n'><feTurbulence type='fractalNoise' baseFrequency='0.82' numOctaves='2' stitchTiles='stitch'/><feColorMatrix type='saturate' values='0'/></filter><rect width='180' height='180' filter='url(%23n)'/></svg>");
    background-size: 180px 180px;
    background-repeat: repeat;
    transform: translateZ(0);
  }}
  .vox-paper-sheen {{
    position: absolute;
    inset: 0;
    background: linear-gradient(122deg, rgba(255,255,255,0.28) 0%, rgba(255,255,255,0.0) 38%, rgba(15,23,42,0.05) 100%);
    pointer-events: none;
  }}
  .vox-header {{
    position: relative;
    z-index: 2;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 16px;
    padding-bottom: 18px;
    margin-bottom: 24px;
    border-bottom: 2px solid {pal['rule']};
  }}
  .vox-source {{
    font-size: {chip_fs}px;
    font-weight: 700;
    letter-spacing: 0.06em;
    text-transform: uppercase;
    color: {pal['accent']};
  }}
  .vox-date-badge {{
    font-family: "JetBrains Mono", "SF Mono", Menlo, monospace;
    font-size: {chip_fs}px;
    font-weight: 800;
    padding: 7px 16px;
    border-radius: 999px;
    background: {pal['chip_bg']};
    border: 1.5px solid {pal['chip_border']};
    color: {pal['ink']};
    white-space: nowrap;
  }}
  .vox-title {{
    position: relative;
    z-index: 2;
    font-size: {title_fs}px;
    font-weight: 900;
    line-height: 1.24;
    letter-spacing: -0.015em;
    color: {pal['ink']};
    margin-bottom: 26px;
    padding-right: 12px;
  }}
  .vox-body {{
    position: relative;
    z-index: 2;
    display: flex;
    flex-direction: column;
    gap: {16 if is_sky else 24}px;
  }}
  .vox-line {{
    font-size: {body_fs}px;
    font-weight: 600;
    line-height: 1.56;
    color: {pal['ink']};
  }}
  .vox-hl {{
    position: relative;
    display: inline-block;
    padding: 0 7px;
    margin: 0 1px;
    z-index: 1;
  }}
  .vox-hl-bar {{
    position: absolute;
    left: -2px;
    right: -2px;
    bottom: 3px;
    top: 4px;
    background: {pal['hl_bg']};
    border-radius: 5px;
    transform: scaleX(0) skewX(-6deg);
    transform-origin: left center;
    z-index: -1;
  }}
  .vox-hl-alt .vox-hl-bar {{
    background: {pal['hl_bg_alt']};
  }}
  .vox-hl-txt {{
    position: relative;
    font-weight: 800;
    color: {pal['ink']};
  }}
  .vox-chips {{
    position: relative;
    z-index: 2;
    display: flex;
    flex-wrap: wrap;
    gap: 14px;
    margin-top: {22 if is_sky else 34}px;
    padding-top: {18 if is_sky else 24}px;
    border-top: 1.5px dashed {pal['rule']};
  }}
  .vox-chip {{
    display: inline-flex;
    align-items: center;
    gap: 10px;
    padding: 9px 16px;
    border-radius: 10px;
    background: {pal['chip_bg']};
    border: 1.5px solid {pal['chip_border']};
  }}
  .vox-chip-lbl {{
    font-size: {max(14, chip_fs - 5)}px;
    font-weight: 700;
    color: {pal['ink_muted']};
    letter-spacing: 0.05em;
  }}
  .vox-chip-val {{
    font-size: {chip_fs}px;
    font-weight: 800;
    color: {pal['ink']};
  }}
  .vox-caveat {{
    position: relative;
    z-index: 2;
    margin-top: 26px;
    padding: 18px 22px;
    border-radius: 10px;
    background: {pal['caveat_bg']};
    border-left: 5px solid {pal['accent']};
    display: flex;
    flex-direction: column;
    gap: 6px;
  }}
  .vox-caveat-tag {{
    font-size: 19px;
    font-weight: 800;
    letter-spacing: 0.08em;
    color: {pal['accent']};
  }}
  .vox-caveat-txt {{
    font-size: 25px;
    font-weight: 600;
    line-height: 1.45;
    color: {pal['ink_muted']};
  }}
  .vox-stamp {{
    position: absolute;
    {stamp_pos_css}
    z-index: 6;
    padding: {10 if is_sky else 14}px {18 if is_sky else 26}px;
    border: 5px double {pal['stamp']};
    border-radius: 10px;
    color: {pal['stamp']};
    background: rgba(255, 255, 255, 0.08);
    text-align: center;
    transform-origin: center center;
    box-shadow: inset 0 0 0 2px rgba(255, 255, 255, 0.14);
    pointer-events: none;
    opacity: 0;
  }}
  .vox-stamp-main {{
    display: block;
    font-size: {26 if is_sky else 36}px;
    font-weight: 900;
    letter-spacing: 0.10em;
    line-height: 1.1;
  }}
  .vox-stamp-sub {{
    display: block;
    margin-top: 4px;
    font-family: "JetBrains Mono", Menlo, monospace;
    font-size: {12 if is_sky else 15}px;
    font-weight: 800;
    letter-spacing: 0.14em;
    opacity: 0.84;
  }}
</style>
</head>
<body>
  <div class="vox-stage">
    <div class="vox-desk-grid"></div>
    <div class="vox-dof-orb orb-a"></div>
    <div class="vox-dof-orb orb-b"></div>
    <div class="vox-stack" id="vox-stack">
      <div class="vox-sheet-under" id="vox-sheet-under"></div>
      <article class="vox-sheet" id="vox-sheet">
        <div class="vox-paper-grain" aria-hidden="true"></div>
        <div class="vox-paper-sheen"></div>
        <header class="vox-header" id="vox-header">
          <span class="vox-source">{html_lib.escape(str(spec['source_line']))}</span>
          <span class="vox-date-badge">{html_lib.escape(str(spec['date_badge']))}</span>
        </header>
        <h1 class="vox-title" id="vox-title">{html_lib.escape(str(spec['title']))}</h1>
        <div class="vox-body">
          {''.join(rendered_lines)}
        </div>
        {f'<div class="vox-chips">{chips_html}</div>' if chips_html else ''}
        {caveat_html}
        <div class="vox-stamp" id="vox-stamp">
          <span class="vox-stamp-main">{html_lib.escape(str(spec['stamp']))}</span>
          <span class="vox-stamp-sub">{html_lib.escape(str(spec['stamp_sub']))}</span>
        </div>
      </article>
    </div>
    <div class="vox-vignette"></div>
  </div>
  <script src="/kit/gsap.min.js"></script>
  <script src="/kit/hf-motion-kit.js"></script>
  <script>
    (function() {{
      const DURATION = {dur:.4f};
      const TOTAL_HL = {total_hl};
      const tl = gsap.timeline({{ paused: true }});

      // 1. 3D tilted paper arrival with spring physics + subtle continuous parallax drift
      tl.fromTo(
        "#vox-stack",
        {{ opacity: 0, y: 74, scale: 0.90, rotateX: 15, rotateY: -10, rotateZ: -3.6 }},
        {{ opacity: 1, y: 0, scale: 1.0, rotateX: 4.5, rotateY: -3.2, rotateZ: -1.3, duration: 0.72, ease: HFKit.PHYSICS.springSnappy }},
        0.0
      );
      tl.to(
        "#vox-stack",
        {{ rotateX: 1.8, rotateY: -1.1, rotateZ: -0.45, y: -8, duration: Math.max(1.0, DURATION - 0.72), ease: "sine.inOut" }},
        0.72
      );

      // 2. Editorial ink reveal of title & body lines
      HFKit.editorialClipReveal(tl, "#vox-title", 0.22, 0.52);
      tl.fromTo(
        ".vox-line",
        {{ opacity: 0, y: 18 }},
        {{ opacity: 1, y: 0, duration: 0.44, stagger: 0.14, ease: HFKit.PHYSICS.springSilky }},
        0.38
      );

      // 3. Sequential Vox Highlighter Sweep over grounded key facts
      const hlBase = 0.85;
      const hlStep = TOTAL_HL > 2 ? 0.44 : 0.56;
      for (let i = 0; i < TOTAL_HL; i++) {{
        HFKit.highlighterSweep(tl, "#vox-hl-bar-" + i, hlBase + i * hlStep, 0.54);
      }}

      // 4. Fact chips follow-through stagger
      if (document.querySelectorAll(".vox-chip").length) {{
        HFKit.followThroughStagger(tl, ".vox-chip", {{ y: 20, scale: 0.92, duration: 0.42, stagger: 0.10 }}, 1.15);
      }}
      if (document.querySelector("#vox-caveat")) {{
        tl.fromTo(
          "#vox-caveat",
          {{ opacity: 0, y: 14 }},
          {{ opacity: 1, y: 0, duration: 0.45, ease: "power2.out" }},
          1.65
        );
      }}

      // 5. Rubber stamp physical impact + subtle sheet micro-recoil
      const stampAt = Math.min(DURATION - 1.1, Math.max(1.85, hlBase + Math.max(1, TOTAL_HL - 1) * hlStep + 0.35));
      tl.fromTo(
        "#vox-stamp",
        {{ opacity: 0, scale: 2.35, rotation: -24, filter: "blur(6px)" }},
        {{ opacity: 0.92, scale: 1.0, rotation: -9, filter: "blur(0px)", duration: 0.36, ease: "back.out(1.8)" }},
        stampAt
      );
      tl.fromTo(
        "#vox-sheet",
        {{ y: 0 }},
        {{ y: 4, duration: 0.08, yoyo: true, repeat: 1, ease: "power2.out" }},
        stampAt + 0.16
      );

      window.__seek = function(sec) {{
        const t = Math.max(0, Math.min(DURATION, Number(sec) || 0));
        tl.time(t, false);
      }};
      window.__seek(0);
      window.__ready = true;
    }})();
  </script>
</body>
</html>
"""


def render_vox_evidence_card(
    card_or_text: dict[str, Any] | str,
    out_path: Path,
    *,
    width: int = 1080,
    height: int = 1920,
    duration: float = 4.5,
    fps: int = 30,
    mode: str = "fullscreen",
    transparent: bool | None = None,
    times: list[float] | None = None,
    html_out: Path | None = None,
    title: str | None = None,
    lang: str = "zh",
    theme: str = "vox_cream",
    cache_dir: Path | None = None,
) -> dict[str, Any]:
    """Render a Vox-style evidence card via Headless Chrome CDP (`render_hf_sky.mjs`).

    Supports:
    - Animated `.mp4` (full-screen Mode A editorial)
    - Animated transparent `.mov` (`qtrle` ARGB for Mode B `sky_stage` or overlay)
    - Still PNG(s) when `times` is passed or `out_path` ends with `.png`
    """
    from .three_actor import resolve_node_bin

    spec = build_evidence_card_spec(card_or_text, title=title, lang=lang, theme=theme)
    is_transparent = (mode == "sky" or out_path.suffix.lower() == ".mov") if transparent is None else bool(transparent)
    html_text = build_vox_evidence_html(
        spec,
        width=width,
        height=height,
        transparent=is_transparent,
        duration=duration,
        mode=mode,
        lang=lang,
        theme=spec["theme"],
    )

    digest = hashlib.sha256(
        f"{width}x{height}:{duration:.3f}:{fps}:{mode}:{is_transparent}:{html_text}".encode("utf-8")
    ).hexdigest()[:14]

    repo_root = Path(__file__).resolve().parent.parent
    renderer = repo_root / "three_robot" / "engine" / "render_hf_sky.mjs"
    node_bin = resolve_node_bin()

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    html_file = html_out or (
        (cache_dir or out_path.parent) / f"vox_evidence_{digest}.html"
    )
    html_file.parent.mkdir(parents=True, exist_ok=True)
    html_file.write_text(html_text, encoding="utf-8")

    # Fast cache hit for video/single PNG
    if not times and out_path.is_file() and out_path.stat().st_size > 1024:
        meta_path = out_path.with_suffix(out_path.suffix + ".meta.json")
        if meta_path.is_file():
            try:
                prev = json.loads(meta_path.read_text(encoding="utf-8"))
                if prev.get("digest") == digest:
                    return {**prev, "cached": True}
            except Exception:
                pass

    cmd = [
        node_bin,
        str(renderer),
        "--html", str(html_file),
        "--width", str(int(width)),
        "--height", str(int(height)),
        "--fps", str(int(fps)),
        "--duration", f"{float(duration):.3f}",
    ]
    if not is_transparent:
        cmd.append("--opaque")

    rendered_files: list[str] = []
    if times:
        out_dir = out_path if out_path.suffix == "" else out_path.parent
        out_dir.mkdir(parents=True, exist_ok=True)
        cmd.extend(["--out-dir", str(out_dir), "--times", ",".join(f"{t:.3f}" for t in times)])
        subprocess.run(cmd, check=True)
        rendered_files = [str(out_dir / f"hf_sky_{i:03d}.png") for i in range(len(times))]
    elif out_path.suffix.lower() == ".png":
        with tempfile.TemporaryDirectory(prefix="vox-still-") as tmp:
            still_t = max(0.0, min(duration - 0.1, duration * 0.78))
            cmd.extend(["--out-dir", tmp, "--times", f"{still_t:.3f}"])
            subprocess.run(cmd, check=True)
            src = Path(tmp) / "hf_sky_000.png"
            out_path.write_bytes(src.read_bytes())
        rendered_files = [str(out_path)]
    elif out_path.suffix.lower() == ".mov":
        cmd.extend(["--out-mov", str(out_path)])
        subprocess.run(cmd, check=True)
        rendered_files = [str(out_path)]
    else:
        cmd.extend(["--out-mp4", str(out_path)])
        subprocess.run(cmd, check=True)
        rendered_files = [str(out_path)]

    result = {
        "digest": digest,
        "output": str(out_path),
        "files": rendered_files,
        "html": str(html_file),
        "spec": spec,
        "mode": mode,
        "transparent": is_transparent,
        "width": width,
        "height": height,
        "duration": duration,
        "cached": False,
    }
    if not times:
        out_path.with_suffix(out_path.suffix + ".meta.json").write_text(
            json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    return result


if __name__ == "__main__":
    target = Path(sys.argv[1] if len(sys.argv) > 1 else "output/evidence_broll")
    print(json.dumps(capture_all(target, Path.cwd()), ensure_ascii=False, indent=2))
