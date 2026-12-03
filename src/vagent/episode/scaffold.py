"""One-command episode scaffold: turn a raw Chinese script into a schema-valid storyboard.json + robot2/beats.py.

Guarantees:
1. Strips Markdown `# headings`, `【headings】`, `**bold**`, and backticks from spoken shot narration
   so `story.narrate.check_script()` passes with ZERO `SCRIPT002` mismatches.
2. Emits valid `diagram_zh` entries (legal `DIAGRAM_KINDS`, `<= 12` char labels, zero fabricated numbers)
   so `vagent episode check --phase pre-tts --strict` passes with ZERO errors on the first try.
3. Computes an upfront spoken-duration estimate before TTS so overly long scripts (>90s) are surfaced early.
4. Scaffolds a ready-to-render `robot2/beats.py` wired for the Three.js 3D talking robot (`ACTOR = "three3d"`).
"""
from __future__ import annotations

from datetime import date
import json
from pathlib import Path
import re
from typing import Any

from .. import config as configmod
from .check import DIAGRAM_KINDS, check_folder

_HEADING_RE = re.compile(r"^[ \t]*(?:【([^】\n]+)】|#+[ \t]+(.+?))[ \t]*$")
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[。！？!?；;…])(?:[”’」』）)]*)")
_HAN_RE = re.compile(r"[\u4e00-\u9fff]")
_LATIN_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9'’\-.%$]*")
_STRIP_LABEL_RE = re.compile(r"[\d\s，、,。．.！!？?：:；;“”\"'’（）()【】《》—…\-]")


def extract_title_and_paragraphs(raw_script: str) -> tuple[str, list[str]]:
    """Extract an optional title from leading `# heading` / `【heading】` and return spoken paragraphs."""
    title = ""
    paragraphs: list[str] = []
    for raw_line in raw_script.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        m = _HEADING_RE.match(line)
        if m:
            if not title:
                title = (m.group(1) or m.group(2) or "").strip()
            continue
        cleaned = line.replace("**", "").replace("`", "").strip()
        if cleaned:
            paragraphs.append(cleaned)
    return title, paragraphs


def estimate_duration_zh(
    raw_script: str,
    *,
    rate_chars_per_s: float = 4.5,
    speed: float = 1.05,
) -> dict[str, Any]:
    """Estimate spoken Chinese video duration and pacing health before invoking TTS."""
    _, paragraphs = extract_title_and_paragraphs(raw_script)
    full = "".join(paragraphs)
    han_chars = len(_HAN_RE.findall(full))
    latin_tokens = len(_LATIN_RE.findall(full))
    effective_units = han_chars + latin_tokens * 1.4
    sentences = [s for p in paragraphs for s in _split_sentences(p)]
    speak_s = effective_units / max(1.0, rate_chars_per_s * speed)
    pause_s = max(0, len(sentences) - 1) * 0.42 + max(0, len(paragraphs) - 1) * 0.28
    total_s = round(1.6 + speak_s + pause_s + 1.8, 1)

    if total_s > 90.0:
        pacing = "long"
        advice = f"预估 {total_s:.0f}s（偏长，视频号/Shorts 完播率黄金区间为 60–85s；可精简一版或保留完整原文）"
    elif total_s < 35.0:
        pacing = "short"
        advice = f"预估 {total_s:.0f}s（偏短，可补充一个具体例子）"
    else:
        pacing = "ideal"
        advice = f"预估 {total_s:.0f}s（处于短视频黄金时长区间）"
    return {
        "han_chars": han_chars,
        "latin_tokens": latin_tokens,
        "paragraphs": len(paragraphs),
        "sentences": len(sentences),
        "estimated_s": total_s,
        "pacing": pacing,
        "advice": advice,
    }


def _split_sentences(paragraph: str) -> list[str]:
    parts = [p.strip() for p in _SENTENCE_SPLIT_RE.split(paragraph) if p.strip()]
    return parts or ([paragraph.strip()] if paragraph.strip() else [])


def _pack_paragraph_into_shots(paragraph: str, max_chars: int) -> list[str]:
    """Split a long paragraph into sentence-aligned shots without ever altering characters."""
    if len(paragraph) <= max_chars:
        return [paragraph]
    sents = _split_sentences(paragraph)
    if len(sents) <= 1:
        return [paragraph]
    packed: list[str] = []
    cur = ""
    for sent in sents:
        if cur and len(cur) + len(sent) > max_chars:
            packed.append(cur)
            cur = sent
        else:
            cur += sent
    if cur:
        packed.append(cur)
    return packed


def _safe_label(text: str, fallback: str) -> str:
    """Build a valid <=12-char label containing ZERO digits so it never triggers SVG001."""
    clauses = [c.strip() for c in re.split(r"[，,；;：:。！？!?]", text) if c.strip()]
    for clause in clauses:
        clean = _STRIP_LABEL_RE.sub("", clause)
        if 2 <= len(clean) <= 10:
            return clean
        if len(clean) > 10:
            return clean[:10]
    clean_all = _STRIP_LABEL_RE.sub("", text)
    if len(clean_all) >= 2:
        return clean_all[:10]
    return fallback[:12]


def _pick_diagram_zh(text: str, shot_idx: int, total_shots: int) -> dict[str, Any]:
    """Choose a strictly schema-valid diagram_zh skeleton."""
    if "？" in text or "?" in text:
        kind = "questions"
    elif any(k in text for k in ("不是", "而是", "还是", "但是", "但", "相比", "对比", "不要")):
        kind = "comparison_split"
    elif any(k in text for k in ("循环", "反复", "持续", "越", "滚雪球", "复利")):
        kind = "cycle"
    elif any(k in text for k in ("增长", "上升", "下降", "趋势", "长期", "越来越多")):
        kind = "trend"
    else:
        kind = "flow"
    assert kind in DIAGRAM_KINDS

    clauses = [c.strip() for c in re.split(r"[，,；;：:。！？!?]", text) if c.strip()]
    labels: list[str] = []
    for clause in clauses:
        lbl = _safe_label(clause, "")
        if lbl and lbl not in labels:
            labels.append(lbl)
        if len(labels) == 2:
            break
    if not labels:
        labels = [f"要点{_zh_num(shot_idx + 1)}"]
    return {
        "kind": kind,
        "motif": "generic",
        "labels": labels,
        "icons": [],
    }


def _zh_num(n: int) -> str:
    digits = "零一二三四五六七八九十"
    if 0 <= n <= 10:
        return digits[n]
    return "多"


def _act_name(idx: int, total: int) -> str:
    if total <= 3:
        return ("开场引入", "核心观点", "收尾总结")[min(idx, 2)]
    frac = idx / max(1, total - 1)
    if frac < 0.22:
        return "开场引入"
    if frac < 0.62:
        return "现象剖析"
    if frac < 0.88:
        return "实用原则"
    return "金句收尾"


def _pick_scene_and_pose(text: str, idx: int, total: int) -> tuple[str, str, str]:
    """Return (storyboard_scene, robot_pose, mood) using valid repo pose names."""
    if idx == 0:
        return "walk", "stand", "calm"
    if idx == total - 1:
        return "face_camera", "wave", "warm"
    if "？" in text or "?" in text:
        return "question", "shrug", "tension"
    if any(k in text for k in ("不是", "而是", "还是", "但是", "不要")):
        return "compare", "explain", "calm"
    if any(k in text for k in ("原则", "自由", "精神", "人生", "真正")):
        return "look_up", "heart", "warm"
    return "walk", "explain", "calm"


def _render_beats_py(shots: list[dict[str, Any]], actor: str) -> str:
    lines = [
        '"""Auto-scaffolded robot beats for Three.js 3D talking actor (prop-free sky-stage mode)."""',
        "from __future__ import annotations",
        "",
        f'ACTOR = "{actor}"',
        "PROPS = []",
        "STEADY_CAMERA = True",
        "MICRO_SFX = True",
        'THREE3D_STYLE = "stage"',
        "THREE3D_FULL_STAGE = True",
        "THREE3D_WALK_IN = True",
        "THREE3D_PACE = True",
        "",
        "BEATS = {",
    ]
    prev_act = None
    for idx, shot in enumerate(shots):
        sid = shot["id"]
        act = shot.get("act", "")
        _, pose, mood = _pick_scene_and_pose(shot["narration"], idx, len(shots))
        walk = 0.0
        if idx == 0:
            walk = 2.0
        elif act != prev_act and idx < len(shots) - 1:
            walk = 1.6
        prev_act = act
        lines.append(
            f'    {sid}: {{"walk": {walk:.1f}, "pose": "{pose}", "mood": "{mood}"}},'
        )
    lines.append("}")
    lines.append("")
    return "\n".join(lines)


def slugify_title(title: str) -> str:
    clean = re.sub(r"[^\w\u4e00-\u9fff-]+", "", title.strip())
    return clean[:32] or "episode"


def scaffold_episode(
    script_text: str,
    out_dir: Path,
    *,
    title: str | None = None,
    actor: str = "three3d",
    with_beats: bool = True,
    max_chars_per_shot: int = 58,
    overwrite: bool = False,
) -> dict[str, Any]:
    """Create a schema-valid episode directory from raw Chinese copywriting and verify with pre-tts checks."""
    out_dir = Path(out_dir).resolve()
    sb_path = out_dir / "storyboard.json"
    if sb_path.exists() and not overwrite:
        raise FileExistsError(f"已存在 {sb_path}（如需覆盖请传 --overwrite）")

    parsed_title, paragraphs = extract_title_and_paragraphs(script_text)
    if not paragraphs:
        raise ValueError("文稿为空：去掉标题行后没有任何口播正文")

    final_title = (title or parsed_title or out_dir.name).strip()
    estimate = estimate_duration_zh(script_text)

    shot_texts: list[str] = []
    for para in paragraphs:
        shot_texts.extend(_pack_paragraph_into_shots(para, max_chars=max_chars_per_shot))

    shots: list[dict[str, Any]] = []
    total = len(shot_texts)
    for idx, text in enumerate(shot_texts):
        scene, _, _ = _pick_scene_and_pose(text, idx, total)
        shot: dict[str, Any] = {
            "id": idx + 1,
            "act": _act_name(idx, total),
            "scene": scene,
            "narration": text,
            "diagram_zh": _pick_diagram_zh(text, idx, total),
        }
        # Surface short punchy closing or bold-like sentences as gold quote suggestion on first/last shot
        if idx in (0, total - 1) and len(text) <= 28:
            shot["quote"] = text.rstrip("。！？!?")
        shots.append(shot)

    out_dir.mkdir(parents=True, exist_ok=True)
    script_path = out_dir / "script_zh.txt"
    script_path.write_text(script_text.strip() + "\n", encoding="utf-8")
    try:
        script_ref = str(script_path.relative_to(configmod.PROJECT))
    except ValueError:
        script_ref = str(script_path)

    storyboard = {
        "title": final_title,
        "cover_title": final_title,
        "cover_subtitle": "",
        "script": script_ref,
        "scenery": True,
        "shots": shots,
    }
    sb_path.write_text(json.dumps(storyboard, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    beats_path: Path | None = None
    if with_beats:
        beats_path = out_dir / "robot2" / "beats.py"
        beats_path.parent.mkdir(parents=True, exist_ok=True)
        beats_path.write_text(_render_beats_py(shots, actor=actor), encoding="utf-8")

    report = check_folder(out_dir, phase="pre-tts", strict=True)
    return {
        "folder": str(out_dir),
        "title": final_title,
        "script_path": str(script_path),
        "storyboard_path": str(sb_path),
        "beats_path": str(beats_path) if beats_path else None,
        "shots": len(shots),
        "estimate": estimate,
        "check_ok": report.ok,
        "check_errors": report.errors,
        "check_warnings": report.warnings,
        "issues": [{"level": i.level, "code": i.code, "message": i.message, "where": i.where} for i in report.issues],
        "next_commands": [
            f".venv/bin/python -m story.render {out_dir} --stills --lang zh --tts fast   # 20秒本地快速预览配音",
            f".venv/bin/python -m story.render {out_dir} --stills --lang zh --tts final  # CosyVoice 2 定稿配音",
            f".venv/bin/python -m robotfilm.robot_story {out_dir} --lang zh --actor {actor}",
        ],
    }


def default_output_dir(output_root: Path, title: str) -> Path:
    return output_root / f"{date.today().isoformat()}_{slugify_title(title)}"
