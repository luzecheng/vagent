"""Parse two-character dialogue scripts and scaffold a portrait full-screen Manim dialogue episode."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from .presets import build_cast, resolve_speaker_id
from .storybook import STORYBOOK_TEMPLATES, default_storybook_spec

SPEAKER_LINE_RE = re.compile(r"^[ \t]*([\u4e00-\u9fffA-Za-z0-9_（）()]{1,12})[：:][ \t]*(.+?)[ \t]*$")
HEADING_RE = re.compile(r"^[ \t]*(【[^】\n]*】|#+[ \t].*)[ \t]*$")
SENTENCE_SPLIT_ZH = re.compile(r"(?<=[。！？!?])")
SENTENCE_SPLIT_EN = re.compile(r"(?<=[.!?])\s+")


def _detect_lang(text: str) -> str:
    han = len(re.findall(r"[\u4e00-\u9fff]", text))
    latin = len(re.findall(r"[A-Za-z]", text))
    return "zh" if han >= max(4, latin // 4) else "en"


def parse_dialogue_script(
    script_text: str,
    *,
    preset: str = "mom_son",
    tts_mode: str = "auto",
) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]], str]:
    """Parse lines like `妈妈：...` / `儿子：...` into `(cast, turns, lang)`."""
    lang = _detect_lang(script_text)
    cast = build_cast(preset, tts_mode=tts_mode)
    cast_ids = list(cast.keys())
    custom_map: dict[str, str] = {}

    turns: list[dict[str, Any]] = []
    current_act = "对话展开" if lang == "zh" else "Dialogue"
    last_speaker = cast_ids[0]

    for raw_line in script_text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if HEADING_RE.match(line):
            current_act = line.strip("#【】 ").strip() or current_act
            continue
        clean_line = line.replace("**", "").strip()
        m = SPEAKER_LINE_RE.match(clean_line)
        if m:
            raw_spk, body = m.group(1).strip(), m.group(2).strip()
            spk_id = resolve_speaker_id(raw_spk, cast)
            if spk_id not in cast:
                # Map arbitrary custom names (e.g. '小明', '外婆') cleanly onto the 2 preset slots
                if raw_spk not in custom_map:
                    slot_idx = min(len(custom_map), len(cast_ids) - 1)
                    target_id = cast_ids[slot_idx]
                    custom_map[raw_spk] = target_id
                spk_id = custom_map[raw_spk]
            # Preserve the script's exact display label (e.g. '小明' instead of generic '儿子')
            if lang == "zh":
                cast[spk_id]["label"] = raw_spk
            else:
                cast[spk_id]["label_en"] = raw_spk
            last_speaker = spk_id
            text = body
        else:
            spk_id = last_speaker
            text = clean_line
        if not text:
            continue
        # Keep each turn crisp: split long multi-sentence turns while preserving exact speaker
        splitter = SENTENCE_SPLIT_ZH if lang == "zh" else SENTENCE_SPLIT_EN
        pieces = [p.strip() for p in splitter.split(text) if p.strip()]
        if not pieces:
            pieces = [text]
        # Merge very short fragments with the previous piece so TTS sounds natural
        merged: list[str] = []
        min_len = 8 if lang == "zh" else 20
        for pc in pieces:
            if merged and len(merged[-1]) + len(pc) <= (28 if lang == "zh" else 95) and (len(pc) < min_len or len(merged[-1]) < min_len):
                merged[-1] = (merged[-1] + ("" if lang == "zh" else " ") + pc).strip()
            else:
                merged.append(pc)
        for seg in merged:
            turns.append({"speaker": spk_id, "text": seg, "act": current_act})

    return cast, turns, lang


def _starter_manim_script(lang: str) -> str:
    return f'''"""Portrait 1080x1920 Full-Screen Manim Dialogue Scene ({lang}).

No 3D world, no 3D characters: pure dialogue audio paired with full-screen portrait
Manim visual storytelling. Edit `construct()` to replace the auto-generated storyboard
beats with bespoke animated story illustrations synced via `self.sync_to(t)`.
"""
from __future__ import annotations

from pathlib import Path
from vagent.dialogue.manim_stage import AutoDialogueScene, configure_portrait_dialogue

configure_portrait_dialogue(fps=30)

EP_DIR = Path(__file__).resolve().parent


class DialogueFullScene(AutoDialogueScene):
    EPISODE_DIR = EP_DIR
    LANG = "{lang}"
'''


def _pick_default_split_shot(shots: list[dict[str, Any]]) -> int | None:
    """Pick the natural transition shot between Part 1 (3D Storybook) and Part 2 (Manim Explanation)."""
    n = len(shots)
    if n < 2:
        return None
    # Prefer an act boundary closest to the 50% midpoint if multiple acts exist
    act_starts: list[int] = []
    prev_act = None
    for s in shots:
        act = str(s.get("act") or "")
        if prev_act is not None and act != prev_act:
            act_starts.append(int(s["id"]))
        prev_act = act
    target = (n / 2.0) + 1.0
    if act_starts:
        best = min(act_starts, key=lambda sid: abs(sid - target))
        if 2 <= best <= n:
            return best
    return max(2, (n // 2) + 1)


def scaffold_dialogue_episode(
    script_path: Path,
    out_dir: Path,
    *,
    preset: str = "mom_son",
    tts_mode: str = "auto",
    title: str = "",
    mode: str = "hybrid",
    storybook: str = "bedroom_shadow",
    hero_prop: str = "toy_dino.glb",
    split_shot: int | None = None,
    workers: int = 3,
) -> dict[str, Any]:
    """Create a complete portrait dialogue episode folder (Route B Hybrid 3D+Manim or Pure Manim)."""
    out_dir = out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    text = script_path.read_text(encoding="utf-8")
    cast, turns, lang = parse_dialogue_script(text, preset=preset, tts_mode=tts_mode)
    if not turns:
        raise ValueError(f"Dialogue script is empty: {script_path}")

    script_name = "script_zh.txt" if lang == "zh" else "script_en.txt"
    (out_dir / script_name).write_text(text, encoding="utf-8")

    # Prefer explicit title, else first Markdown H1 heading, else filename stem
    detected_h1 = ""
    for raw_ln in text.splitlines():
        st = raw_ln.strip()
        if st.startswith("#"):
            detected_h1 = st.lstrip("#").strip()
            break
        if st:
            break
    ep_title = title.strip() or detected_h1 or script_path.stem

    shots: list[dict[str, Any]] = []
    for idx, turn in enumerate(turns, 1):
        shot: dict[str, Any] = {
            "id": idx,
            "act": turn["act"],
            "speaker": turn["speaker"],
            "scene": "walk",
            "narration": turn["text"],
            "highlight": [],
        }
        if lang == "en":
            shot["narration_en"] = turn["text"]
            shot["highlight_en"] = []
        shots.append(shot)

    use_hybrid = (mode == "hybrid" and storybook != "none" and len(shots) >= 2)
    eff_split_shot: int | None = None
    if use_hybrid:
        if split_shot is not None:
            eff_split_shot = max(2, min(len(shots), int(split_shot)))
        else:
            eff_split_shot = _pick_default_split_shot(shots)

    rel_script = str(out_dir / script_name)
    storyboard: dict[str, Any] = {
        "title": ep_title,
        "cover_kicker": "亲子对话 · 科学故事" if (preset == "mom_son" and lang == "zh") else ("MOM & SON · STORY" if preset == "mom_son" else "DIALOGUE STORY"),
        "cover_title": ep_title,
        "cover_subtitle": "",
        "format": "hybrid_dialogue" if use_hybrid else "manim_dialogue",
        "aspect": "9:16",
        "lead_in_s": 0.45,
        "tail_s": 1.1,
        "script": rel_script,
        "scenery": False,
        "cast": cast,
        "shots": shots,
    }
    if use_hybrid and eff_split_shot is not None:
        tpl = storybook if storybook in STORYBOOK_TEMPLATES else "bedroom_shadow"
        sb_spec = default_storybook_spec(
            tpl,
            hero_prop=hero_prop,
            split_shot=eff_split_shot,
        )
        sb_spec["workers"] = max(1, int(workers))
        storyboard["hybrid_split_shot"] = eff_split_shot
        storyboard["storybook_3d"] = sb_spec

    (out_dir / "storyboard.json").write_text(json.dumps(storyboard, ensure_ascii=False, indent=2), encoding="utf-8")

    manim_file = out_dir / f"dialogue_manim_{lang}.py"
    if not manim_file.exists():
        manim_file.write_text(_starter_manim_script(lang), encoding="utf-8")

    return {
        "out_dir": str(out_dir),
        "lang": lang,
        "preset": preset,
        "mode": "hybrid" if use_hybrid else "manim",
        "storybook": (storyboard.get("storybook_3d") or {}).get("template") if use_hybrid else None,
        "hero_prop": hero_prop if use_hybrid else None,
        "hybrid_split_shot": eff_split_shot,
        "title": ep_title,
        "turns": len(turns),
        "speakers": {k: v.get("label" if lang == "zh" else "label_en", k) for k, v in cast.items()},
        "manim_script": str(manim_file),
    }
