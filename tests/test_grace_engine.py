"""Tests for the opt-in ～GRACE (hyperframes_stage) engine bridge, registry, and clean_output support."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

from grace.bridge import (
    _balanced_caption_html,
    find_hyperframes_cli,
    output_mp4_for,
    scaffold_grace_project,
)
from vagent.orchestrator import route_script
from vagent.tools import default_registry


def test_hyperframes_stage_registered_without_changing_default_robot_routing():
    reg = default_registry()
    desc = reg.get("hyperframes_stage")
    assert desc is not None
    assert desc.descriptor.engine == "hyperframes"
    assert desc.descriptor.kind == "hyperframes_stage"
    assert "spatialReflowStage" in desc.descriptor.motifs
    assert "cursorCorrectionBeat" in desc.descriptor.motifs

    # Default routing MUST remain Robot + Manim (manim_sky_*)
    dec = route_script("长期定投靠的是复利效应，过了拐点收益会加速放大。")
    assert dec.primary_tool.name == "manim_sky_curve"

    # Opt-in ～GRACE resolves hyperframes_stage first with clean Manim/Cairo fallback chain
    chain = [d.name for d in reg.resolve_chain("curve_and_data", preferred_primary="hyperframes_stage")]
    assert chain == ["hyperframes_stage", "manim_auto_sky", "cairo_native_stage"]

    health = reg.health_snapshot()
    assert "hyperframes_stage" in health
    assert health["hyperframes_stage"].available == bool(find_hyperframes_cli())


def test_scaffold_grace_project_copies_kit_and_generates_synced_captions(tmp_path):
    ep = tmp_path / "2026-11-28_demo"
    (ep / "build").mkdir(parents=True)
    (ep / "build/voice.wav").write_bytes(b"RIFFdemo")

    timeline = {
        "duration": 12.5,
        "shots": [
            {
                "id": 1,
                "act": "open",
                "start": 0.0,
                "end": 5.5,
                "narration": "复利，就是让过去积累的成果，成为下一次增长的基础。",
                "subs": [
                    {"text": "复利，就是让过去积累的成果，成为下一次增长的基础", "start": 1.6, "end": 5.2},
                ],
            },
            {
                "id": 2,
                "act": "close",
                "start": 5.5,
                "end": 12.5,
                "narration": "让时间放大你的努力。",
                "subs": [
                    {"text": "让时间放大你的努力", "start": 5.6, "end": 10.8},
                ],
            },
        ],
    }
    (ep / "timeline.json").write_text(json.dumps(timeline, ensure_ascii=False), encoding="utf-8")

    proj = scaffold_grace_project(ep, lang="zh")
    assert (proj / "meta.json").is_file()
    assert (proj / "assets/gsap.min.js").is_file()
    assert (proj / "assets/hf-motion-kit.js").is_file()
    assert (proj / "assets/hf-motion-kit.css").is_file()
    assert (proj / "assets/voice/voice.wav").read_bytes() == b"RIFFdemo"

    caps = (proj / "compositions/g-captions.html").read_text(encoding="utf-8")
    assert "window.HFKit.bindCaptions" in caps
    assert "<br>" in caps  # long line automatically balanced with <br>
    assert "让时间放大你的努力" in caps

    acts = json.loads((proj / "acts_timing.json").read_text(encoding="utf-8"))
    assert acts["duration"] == 12.5
    assert [a["act"] for a in acts["acts"]] == ["open", "close"]
    assert output_mp4_for(ep, "zh") == ep / "grace_portrait.mp4"
    assert output_mp4_for(ep, "en") == ep / "grace_en_portrait.mp4"


def test_balanced_caption_html_avoids_single_char_orphan():
    zh = _balanced_caption_html("短期差距不大，随时间推移差距越来越明显", "zh")
    assert "<br>" in zh
    en = _balanced_caption_html("Truly valuable learning is mastering a reusable method for great outcomes", "en")
    assert "<br>" in en


def test_clean_output_recognizes_grace_episodes(tmp_path):
    spec = importlib.util.spec_from_file_location(
        "clean_output",
        Path(__file__).resolve().parents[1] / "skill/make-video/clean_output.py",
    )
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)

    ep = tmp_path / "2026-11-28_ab"
    ep.mkdir()
    (ep / "robot2_portrait.mp4").write_bytes(b"robot")
    (ep / "grace_portrait.mp4").write_bytes(b"grace")
    (ep / "script_zh.txt").write_text("测试", encoding="utf-8")
    (ep / "publish_notes.md").write_text("# notes", encoding="utf-8")
    assert mod.is_episode(ep) is True
