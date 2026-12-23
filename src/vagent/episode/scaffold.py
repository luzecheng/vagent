"""One-command episode scaffold: turn a raw Chinese script into a schema-valid storyboard.json + robot2/beats.py.

Guarantees:
1. Strips Markdown `# headings`, `【headings】`, `**bold**`, and backticks from spoken shot narration
   so `story.narrate.check_script()` passes with ZERO `SCRIPT002` mismatches.
2. Emits valid `diagram_zh` entries (legal `DIAGRAM_KINDS`, `<= 12` char labels, zero fabricated numbers)
   so `vagent episode check --phase pre-tts --strict` passes with ZERO errors on the first try.
3. Computes an upfront spoken-duration estimate before TTS so overly long scripts (>90s) are surfaced early.
4. Pairs the Chinese voice clone with a continuous MuseTalk inset and English Kokoro with full-width
   captions. Existing projects keep their selected actor when revising the hook.
"""
from __future__ import annotations

from datetime import date
import json
from pathlib import Path
import re
from typing import Any

from .. import config as configmod
from .check import DIAGRAM_KINDS, check_folder
from .beats_ast import parse as parse_beats, require_active_actor

DEFAULT_ACTOR = "real_pip"
REAL_PIP_VOICES = {"zh": "personal_clone", "en": "kokoro"}
EPISODE_ACTORS = (DEFAULT_ACTOR, "cycles_lakeside", "three3d", "2d")


def saved_actor(folder: Path) -> str:
    """Revisions and resumed series retain the project's stage without executing its code."""
    path = folder / "robot2" / "beats.py"
    if not path.is_file():
        return DEFAULT_ACTOR
    saved = parse_beats(path).flags.get("ACTOR")
    require_active_actor(saved)
    return saved if saved in EPISODE_ACTORS else "cycles_lakeside"


def _real_pip_beats(shots: list[dict[str, Any]], settings: dict[str, Any] | None = None) -> str:
    presenter = [
        'REAL_PIP = {',
        '    "pack": "presenter_46s_v1",',
        '    "background": "alpine_lake",',
        '    "presence": {"zh": "always", "en": "off"},',
        '    "lip_sync": {"zh": "musetalk", "en": "off"},',
        '    # Set lip_sync to "repair" for selected cues or "off" for original footage.',
        '    # Use hide only in cutaways mode. Each entry selects a shot or "shot.subtitle".',
        '    "hide": [],',
        '    "repair": [],',
        '}',
    ]
    if settings is not None:
        presenter = ["REAL_PIP = {", *(f"    {k!r}: {v!r}," for k, v in settings.items()), "}"]
    lines = [
        '"""Configure the real presenter and lip sync separately for each language."""',
        'ACTOR = "real_pip"',
        *presenter,
        'PROPS = []',
        'FAST_HOOK = False',
        'STEADY_CAMERA = True',
        'SUBTITLE_PANEL = False',
        'THREE3D_PACE = False',
        'SKY_ENGINE = "manim"',
        'MANIM_AUTO = False',
        'MANIM_SKY_FRAMELESS = True',
        'MANIM_DIAGRAM_FPS = 25',
        'MANIM_SKY_OVERLAY = {',
    ]
    for lang in ("zh", "en"):
        lines.append(
            f'    "{lang}": {{"script": "robot2/manim_sky_{lang}.py", "scene": "SkyExplainFull", '
            '"fps": 25, "x": 20, "y": 410, "width": 1040, "height": 624, "alpha": 1.0},'
        )
    lines.extend(["}", "", "BEATS = {"])
    lines.extend(f'    {shot["id"]}: {{}},' for shot in shots)
    return "\n".join([*lines, "}", ""])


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


_RE_LEAD_FILLER = re.compile(
    r"^(?:但如果你把|如果你把|但如果你|如果你|但如果|但是|然而|其实|而且|因此|所以|因为|那么|当然|也就是说|换句话说|不过|当你把|当你)"
)
_DANGLING_LABEL_TAIL = frozenset("一个更的了在是和而但很最就把将对从为到向并却被让给")


def _trim_clean_label(raw: str, limit: int = 10) -> str:
    clean = _STRIP_LABEL_RE.sub("", raw)
    stripped = _RE_LEAD_FILLER.sub("", clean)
    if len(stripped) >= 4:
        clean = stripped
    if len(clean) <= limit:
        return clean
    cut = clean[:limit]
    while len(cut) > 3 and cut[-1] in _DANGLING_LABEL_TAIL:
        cut = cut[:-1]
    return cut


def _safe_label(text: str, fallback: str) -> str:
    """Build a valid <=12-char label containing ZERO digits so it never triggers SVG001."""
    clauses = [c.strip() for c in re.split(r"[，,；;：:。！？!?]", text) if c.strip()]
    for clause in clauses:
        lbl = _trim_clean_label(clause, limit=10)
        if len(lbl) >= 2:
            return lbl
    lbl_all = _trim_clean_label(text, limit=10)
    if len(lbl_all) >= 2:
        return lbl_all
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


def _render_beats_py(shots: list[dict[str, Any]], actor: str, real_pip_settings: dict[str, Any] | None = None) -> str:
    actor_l = str(actor).lower()
    if actor_l == "real_pip":
        return _real_pip_beats(shots, real_pip_settings)
    is_cycles = actor_l == "cycles_lakeside"
    lines = [
        '"""VAgent presentation stage and shot directions."""',
        "from __future__ import annotations",
        "",
        f'ACTOR = "{actor}"',
        "PROPS = []",
        "SOLID_PROPS = False",
        "MACHINE = None",
        "SVG_DIAGRAMS = False",
        "SVG_PROPS = []",
        "STEADY_CAMERA = True",
        "FAST_HOOK = True",
        "MICRO_SFX = True",
        "BROADCAST_VOICE_POLISH = True",
        "ROOM_TONE = False  # False (studio-clean voice default) | 'auto' | theme name",
        "BREATH_VACUUM = True",
        "KINETIC_CAPTIONS = False  # clean static borderless subtitles (no kinetic pop or moving pill)",
        "SUBTITLE_PANEL = False    # no dark capsule/panel box behind subtitles",
        'SKY_ENGINE = "manim" if ACTOR == "cycles_lakeside" else "auto"',
        'THREE3D_STYLE = "stage"',
        "THREE3D_FULL_STAGE = True",
        "THREE3D_CINEMATIC = True",
        f"THREE3D_AUTO_CAMERA = {not is_cycles}",
        f"THREE3D_WALK_IN = {not is_cycles}",
        f"THREE3D_PACE = {not is_cycles}",
        f"THREE3D_CLOSEUPS = {not is_cycles}",
        "THREE3D_LAYOUT_MODES = True",
        "THREE3D_SEMANTIC_DIRECTION = True",
        f"SUBTITLE_Y = {0.818 if is_cycles else 0.794}",
        'THREE3D_WORLD_THEME = "lakeside_pier_real" if ACTOR == "cycles_lakeside" else "auto"',
        "# 100% Full-Episode Blender Cycles Lakeside config (4.5s stone-skipping hook -> unbroken talking pier):",
        "CYCLES_LAKESIDE = {",
        '    "hook_duration": 4.5,',
        '    "auto_motion": True,',
        '    "skips": 5,',
        '    "render_width": 540,',
        '    "render_height": 960,',
        '    "render_fps": 16,',
        '    "samples": 8,',
        '    "world_theme": "zen_ink_pavilion",',
        '    "opening_headline": True,',
        "}",
        "# Frameless transparent Manim sky stage (y=265, height=560 clears WeChat Channels top UI and sits cleanly above sunset horizon & robot!):",
        "MANIM_DIAGRAM_FPS = 20",
        "MANIM_SKY_FRAMELESS = True",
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
    actor: str = DEFAULT_ACTOR,
    with_beats: bool = True,
    max_chars_per_shot: int = 58,
    overwrite: bool = False,
    hook_diagnose: bool = True,
    hook_choice: str = "original",
    force_hook_options: bool = False,
    hook_use_llm: bool = False,
    real_pip_settings: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Create a schema-valid episode directory from raw Chinese copywriting and verify with pre-tts checks."""
    require_active_actor(actor)
    out_dir = Path(out_dir).resolve()
    sb_path = out_dir / "storyboard.json"
    if sb_path.exists() and not overwrite:
        raise FileExistsError(f"已存在 {sb_path}（如需覆盖请传 --overwrite）")

    raw_original = script_text
    diagnosis: dict[str, Any] | None = None
    active_script = script_text
    selected_choice = "original"

    if hook_diagnose or str(hook_choice).strip().lower() not in {"", "original", "0", "orig", "verbatim"}:
        from .narrative_hook import diagnose_hook_and_arc, resolve_hook_script

        need_variants = force_hook_options or str(hook_choice).strip().lower() in {"1", "2", "3"}
        cfg = configmod.load() if hook_use_llm else None
        diagnosis = diagnose_hook_and_arc(
            raw_original,
            title=title,
            use_llm=hook_use_llm,
            cfg=cfg,
            force_variants=need_variants,
        )
        active_script, selected_choice = resolve_hook_script(raw_original, diagnosis, hook_choice)

    parsed_title, paragraphs = extract_title_and_paragraphs(active_script)
    if not paragraphs:
        raise ValueError("文稿为空：去掉标题行后没有任何口播正文")

    final_title = (title or parsed_title or out_dir.name).strip()
    estimate = estimate_duration_zh(active_script)

    shot_texts: list[str] = []
    voice_groups = []
    group_length = 0
    for number, para in enumerate(paragraphs, 1):
        parts = _pack_paragraph_into_shots(para, max_chars=max_chars_per_shot)
        shot_texts.extend(parts)
        # Short declarative lines benefit from the preceding line's context.
        # narration_spans also separates acts, cast changes and explicit holds.
        group = f"paragraph_{number}" if len(para) <= 70 else None
        if (voice_groups and voice_groups[-1] and group_length + len(para) <= 48
                and min(len(para), group_length) <= 16
                and paragraphs[number - 2].endswith(("。", "；")) and para.endswith(("。", "；"))):
            group = voice_groups[-1]
            group_length += len(para)
        else:
            group_length = len(para)
        voice_groups.extend([group] * len(parts))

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
        if voice_groups[idx]:
            shot["voice_group_zh"] = voice_groups[idx]
        # Surface short punchy closing or bold-like sentences as gold quote suggestion on first/last shot
        if idx in (0, total - 1) and len(text) <= 28:
            shot["quote"] = text.rstrip("。！？!?")
        shots.append(shot)

    out_dir.mkdir(parents=True, exist_ok=True)
    script_path = out_dir / "script_zh.txt"
    script_path.write_text(active_script.strip() + "\n", encoding="utf-8")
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
    personal = with_beats and actor == "real_pip"
    if personal:
        storyboard["presenter_voice"] = REAL_PIP_VOICES.copy()
    sb_path.write_text(json.dumps(storyboard, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    beats_path: Path | None = None
    if with_beats:
        beats_path = out_dir / "robot2" / "beats.py"
        beats_path.parent.mkdir(parents=True, exist_ok=True)
        beats_path.write_text(_render_beats_py(shots, actor, real_pip_settings), encoding="utf-8")

    hook_files: dict[str, Any] | None = None
    if diagnosis is not None:
        from .narrative_hook import write_hook_artifacts

        hook_files = write_hook_artifacts(
            out_dir,
            raw_original,
            diagnosis,
            selected_choice=selected_choice,
        )

    report = check_folder(out_dir, phase="pre-tts", strict=True)
    voice_label = "中文使用本人克隆音色，英文使用 Kokoro" if personal else ("豆包渊博小叔 2.0" if with_beats else "本地")
    next_commands = [
        f".venv/bin/python -m story.render {out_dir} --stills --lang zh --tts final  # {voice_label} 定稿配音",
        f".venv/bin/python -m robotfilm.robot_story {out_dir} --lang zh --actor {actor}",
    ]
    if not personal:
        next_commands.insert(0, f".venv/bin/python -m story.render {out_dir} --stills --lang zh --tts fast   # 本地快速预览配音")
    if diagnosis is not None and diagnosis.get("variants") and selected_choice == "original":
        next_commands.insert(
            0,
            f".venv/bin/vagent episode select-hook {out_dir} --choice 1   # 或 2 / 3（查看 {out_dir / 'hook_options.md'}）",
        )

    return {
        "folder": str(out_dir),
        "title": final_title,
        "script_path": str(script_path),
        "storyboard_path": str(sb_path),
        "beats_path": str(beats_path) if beats_path else None,
        "shots": len(shots),
        "estimate": estimate,
        "hook": {
            "selected_choice": selected_choice,
            "total_score": diagnosis["total_score"],
            "stop_score": diagnosis["dimensions"]["STOP"]["score"],
            "needs_hook_upgrade": diagnosis["needs_hook_upgrade"],
            "verdict": diagnosis["verdict"],
            "dimensions": diagnosis["dimensions"],
            "variants_count": len(diagnosis.get("variants", [])),
            "hook_options_md": hook_files["hook_options_md"] if hook_files else None,
            "diagnosis_json": hook_files["diagnosis_json"] if hook_files else None,
        } if diagnosis is not None else None,
        "check_ok": report.ok,
        "check_errors": report.errors,
        "check_warnings": report.warnings,
        "issues": [{"level": i.level, "code": i.code, "message": i.message, "where": i.where} for i in report.issues],
        "next_commands": next_commands,
    }


def select_episode_hook(
    folder: Path,
    choice: str,
    *,
    actor: str | None = None,
    with_beats: bool = True,
    max_chars_per_shot: int = 58,
    use_llm: bool = False,
) -> dict[str, Any]:
    """Switch an existing scaffolded episode between ``original`` and hook variant ``1``/``2``/``3``."""
    from .narrative_hook import diagnose_hook_and_arc, resolve_hook_script, write_hook_artifacts

    ep = Path(folder).resolve()
    review_dir = ep / "robot2" / "review"
    orig_backup = review_dir / "script_zh_original.txt"
    script_path = ep / "script_zh.txt"
    if orig_backup.is_file():
        raw_original = orig_backup.read_text(encoding="utf-8")
    elif script_path.is_file():
        raw_original = script_path.read_text(encoding="utf-8")
    else:
        raise FileNotFoundError(f"未找到原稿文件：{script_path}")

    diag_path = review_dir / "hook_diagnosis.json"
    diagnosis: dict[str, Any] | None = None
    if diag_path.is_file() and not use_llm:
        try:
            loaded = json.loads(diag_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict) and loaded.get("dimensions"):
                diagnosis = loaded
        except (OSError, json.JSONDecodeError):
            diagnosis = None

    need_variants = str(choice).strip().lower() in {"1", "2", "3"}
    if diagnosis is None or (need_variants and not diagnosis.get("variants")):
        cfg = configmod.load() if use_llm else None
        diagnosis = diagnose_hook_and_arc(
            raw_original,
            use_llm=use_llm,
            cfg=cfg,
            force_variants=True,
        )

    chosen_script, normalized_choice = resolve_hook_script(raw_original, diagnosis, choice)

    # Rewriting a hook must not silently opt an existing project into full MuseTalk.
    selected_actor = actor or saved_actor(ep)
    settings = None
    if with_beats and selected_actor == "real_pip":
        flags = parse_beats(ep / "robot2" / "beats.py").flags
        if flags.get("ACTOR") == "real_pip":
            settings = flags.get("REAL_PIP", {})
    res = scaffold_episode(
        chosen_script,
        ep,
        title=diagnosis.get("title") or None,
        actor=selected_actor,
        real_pip_settings=settings,
        with_beats=with_beats,
        max_chars_per_shot=max_chars_per_shot,
        overwrite=True,
        hook_diagnose=False,
    )
    hook_files = write_hook_artifacts(
        ep,
        raw_original,
        diagnosis,
        selected_choice=normalized_choice,
    )
    res["hook"] = {
        "selected_choice": normalized_choice,
        "total_score": diagnosis["total_score"],
        "stop_score": diagnosis["dimensions"]["STOP"]["score"],
        "needs_hook_upgrade": diagnosis["needs_hook_upgrade"],
        "verdict": diagnosis["verdict"],
        "dimensions": diagnosis["dimensions"],
        "variants_count": len(diagnosis.get("variants", [])),
        "hook_options_md": hook_files["hook_options_md"],
        "diagnosis_json": hook_files["diagnosis_json"],
    }
    return res


def default_output_dir(output_root: Path, title: str) -> Path:
    return output_root / f"{date.today().isoformat()}_{slugify_title(title)}"
