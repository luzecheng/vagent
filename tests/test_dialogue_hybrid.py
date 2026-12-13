"""Automated tests for `vagent dialogue` Route B Hybrid 3D Storybook + Manim integration."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from vagent.dialogue import (
    default_storybook_spec,
    list_storybook_assets,
    list_storybook_templates,
    parse_dialogue_script,
    resolve_storybook_html,
    scaffold_dialogue_episode,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
VAGENT_BIN = REPO_ROOT / ".venv" / "bin" / "vagent"


SAMPLE_ZH_SCRIPT = """# 墙上的怪兽——影子实验

【故事开场】
**小明：** 妈妈快看，墙上有一只大怪兽！
**妈妈：** 仔细看看台灯前面是什么？

【原理揭秘】
**小明：** 原来是我的小恐龙挡住了台灯的光！
**妈妈：** 没错，这就是光的直线传播和认知心理学里的知觉修正。
"""

SAMPLE_EN_SCRIPT = """# Why Does the Moon Follow Us?

## Act 1
**Son:** Mom, look up! The moon is walking right beside us!
**Mom:** Notice how the trees pass behind us while the moon stays put?

## Act 2
**Son:** Why does the moon look like it moves with us?
**Mom:** Because the moon is so far away that our viewing angle barely changes.
"""


def test_storybook_assets_and_templates_discovery():
    assets = list_storybook_assets()
    names = {a["name"] for a in assets}
    assert "toy_dino.glb" in names
    assert "desk_lamp.glb" in names
    for a in assets:
        assert a["size_kb"] > 0
        assert a["url"].startswith("/storybook_assets/")
        assert Path(a["path"]).is_file()

    templates = list_storybook_templates()
    assert {"bedroom_shadow", "night_walk", "study_desk"}.issubset(templates.keys())


def test_auto_voice_without_private_recording(tmp_path, monkeypatch):
    monkeypatch.setattr("vagent.dialogue.presets.PROMPTS_DIR", tmp_path)
    for partial in (False, True):
        if partial:
            (tmp_path / "mom.wav").touch()
        cast, _, _ = parse_dialogue_script(SAMPLE_ZH_SCRIPT, preset="mom_son")
        assert cast["mom"]["tts"]["zh"]["provider"] == "kokoro"
        assert cast["mom"]["tts"]["zh"]["voice"] == "zf_008"


def test_parse_dialogue_script_zh_and_en(tmp_path, monkeypatch):
    # The parser only checks for a complete prompt pair, never synthesizes audio.
    monkeypatch.setattr("vagent.dialogue.presets.PROMPTS_DIR", tmp_path)
    (tmp_path / "mom.wav").touch()
    (tmp_path / "mom.txt").write_text("测试", encoding="utf-8")
    cast_zh, turns_zh, lang_zh = parse_dialogue_script(SAMPLE_ZH_SCRIPT, preset="mom_son")
    assert lang_zh == "zh"
    assert len(turns_zh) == 4
    assert turns_zh[0]["speaker"] == "son"
    assert turns_zh[1]["speaker"] == "mom"
    assert cast_zh["son"]["label"] == "小明"
    assert cast_zh["mom"]["tts"]["zh"]["provider"] == "cosyvoice"
    assert cast_zh["mom"]["tts"]["zh"]["voice"] == "cv2:mom"
    assert "温柔耐心" in cast_zh["mom"]["tts"]["zh"]["instruct"]
    assert "**" not in turns_zh[0]["text"]

    # Fast Kokoro fallback remains available via tts_mode="kokoro"
    cast_fast, _, _ = parse_dialogue_script(SAMPLE_ZH_SCRIPT, preset="mom_son", tts_mode="kokoro")
    assert cast_fast["mom"]["tts"]["zh"]["provider"] == "kokoro"
    assert cast_fast["mom"]["tts"]["zh"]["voice"] == "zf_008"

    cast_en, turns_en, lang_en = parse_dialogue_script(SAMPLE_EN_SCRIPT, preset="mom_son")
    assert lang_en == "en"
    assert len(turns_en) == 4
    son_en_tts = cast_en["son"]["tts"]["en"]
    assert son_en_tts["voice"] == "am_liam"
    assert son_en_tts["speed"] <= 0.92
    assert son_en_tts["pitch_semitones"] == 0.0


def test_scaffold_hybrid_and_resolve_storybook_html(tmp_path: Path):
    script_p = tmp_path / "story_zh.md"
    script_p.write_text(SAMPLE_ZH_SCRIPT, encoding="utf-8")
    out_dir = tmp_path / "ep_hybrid"

    res = scaffold_dialogue_episode(
        script_p,
        out_dir,
        preset="mom_son",
        mode="hybrid",
        storybook="bedroom_shadow",
        hero_prop="toy_dino.glb",
        workers=3,
    )
    assert res["mode"] == "hybrid"
    assert res["storybook"] == "bedroom_shadow"
    assert res["hybrid_split_shot"] == 3  # Act boundary between Act 1 (1-2) and Act 2 (3-4)
    assert res["title"] == "墙上的怪兽——影子实验"

    sb = json.loads((out_dir / "storyboard.json").read_text(encoding="utf-8"))
    assert sb["format"] == "hybrid_dialogue"
    assert sb["hybrid_split_shot"] == 3
    assert sb["storybook_3d"]["template"] == "bedroom_shadow"
    assert sb["storybook_3d"]["workers"] == 3
    assert sb["storybook_3d"]["props"]["hero"] == "toy_dino.glb"

    resolved = resolve_storybook_html(out_dir, sb)
    assert resolved is not None and resolved.name == "storybook_stage.html" and resolved.is_file()

    # Episode-local `storybook_3d.html` must take priority over built-in template
    local_override = out_dir / "storybook_3d.html"
    local_override.write_text("<html></html>", encoding="utf-8")
    assert resolve_storybook_html(out_dir, sb) == local_override


def test_scaffold_pure_manim_mode(tmp_path: Path):
    script_p = tmp_path / "story_en.md"
    script_p.write_text(SAMPLE_EN_SCRIPT, encoding="utf-8")
    out_dir = tmp_path / "ep_manim"

    res = scaffold_dialogue_episode(script_p, out_dir, preset="mom_son", mode="manim")
    assert res["mode"] == "manim"
    assert res["hybrid_split_shot"] is None
    sb = json.loads((out_dir / "storyboard.json").read_text(encoding="utf-8"))
    assert sb["format"] == "manim_dialogue"
    assert "storybook_3d" not in sb
    assert resolve_storybook_html(out_dir, sb) is None


def test_default_storybook_spec_and_cli_assets(tmp_path: Path):
    spec = default_storybook_spec("night_walk", split_shot=5)
    assert spec["template"] == "night_walk"
    assert spec["split_shot"] == 5
    assert spec["workers"] == 3

    proc = subprocess.run(
        [str(VAGENT_BIN), "dialogue", "assets", "--json"],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=True,
    )
    data = json.loads(proc.stdout)
    assert any(a["name"] == "toy_dino.glb" for a in data["assets"])
    assert "bedroom_shadow" in data["templates"]
    assert "night_walk" in data["templates"]
    assert "study_desk" in data["templates"]

    # Also test CLI scaffold end-to-end
    script_p = tmp_path / "cli_story.md"
    script_p.write_text(SAMPLE_EN_SCRIPT, encoding="utf-8")
    cli_out = tmp_path / "cli_ep"
    scaf = subprocess.run(
        [
            str(VAGENT_BIN),
            "dialogue",
            "scaffold",
            str(script_p),
            "--out",
            str(cli_out),
            "--mode",
            "hybrid",
            "--storybook",
            "night_walk",
        ],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=True,
    )
    assert "hybrid (3D=night_walk" in scaf.stdout
    assert (cli_out / "storyboard.json").is_file()
    assert (cli_out / "dialogue_manim_en.py").is_file()
