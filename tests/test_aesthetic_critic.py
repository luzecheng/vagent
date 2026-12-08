"""Tests for Module 7: 5-Metric VLM Aesthetic Critic & Targeted Auto-Repair."""
from __future__ import annotations

import json
from pathlib import Path

from PIL import Image, ImageDraw

from vagent.qa.aesthetic_critic import (
    AESTHETIC_METRICS,
    AESTHETIC_PASS_THRESHOLD,
    GeminiVisionCriticAdapter,
    JsonAestheticAdapter,
    OpenAIVisionCriticAdapter,
    apply_targeted_aesthetic_repairs,
    evaluate_deterministic_aesthetic,
    format_aesthetic_markdown,
    resolve_vlm_adapter,
    run_aesthetic_critic,
)


def _make_sample_frames(folder: Path, *, flat: bool = False) -> list[dict]:
    qa_dir = folder / "robot2" / "review" / "qa_frames_zh"
    qa_dir.mkdir(parents=True, exist_ok=True)
    records = []
    colors = [
        ((10, 22, 48), (251, 191, 36)),
        ((244, 238, 222), (185, 28, 28)),
        ((12, 26, 56), (56, 189, 248)),
        ((18, 20, 40), (52, 211, 153)),
    ]
    for idx in range(4):
        p = qa_dir / f"frame_{idx:02d}.png"
        if flat:
            im = Image.new("RGB", (270, 480), (14, 18, 28))
        else:
            bg, fg = colors[idx]
            im = Image.new("RGB", (270, 480), bg)
            dr = ImageDraw.Draw(im)
            # Distinct visual shapes per act so visual_entropy & contrast are genuine
            dr.rectangle((30, 80 + idx * 14, 240, 200 + idx * 12), fill=fg)
            dr.ellipse((95 + idx * 8, 240, 175 + idx * 8, 330), fill=(240, 246, 255))
            dr.rectangle((45, 372, 225, 412), fill=(8, 12, 24))
            dr.rectangle((65, 384, 205, 400), fill=(255, 245, 210))
        im.save(p)
        records.append({"slug": f"frame_{idx:02d}", "label": f"Act {idx+1}", "time": float(idx * 6.0), "path": str(p)})
    return records


class TestAestheticCriticEngine:
    def test_high_craft_episode_passes_all_5_metrics_above_85(self, tmp_path: Path):
        (tmp_path / "script_zh.txt").write_text("12月3日，比特币加速抗量子升级。", encoding="utf-8")
        (tmp_path / "storyboard.json").write_text(
            json.dumps({
                "title": "比特币加速抗量子升级",
                "cover_title": "比特币加速抗量子升级",
                "shots": [
                    {"id": 1, "start": 0.0, "end": 5.0, "narration": "比特币加速抗量子升级。",
                     "subs": [{"text": "比特币加速抗量子升级", "start": 0.2, "end": 4.8}]},
                ],
            }, ensure_ascii=False),
            encoding="utf-8",
        )
        beats_dir = tmp_path / "robot2"
        beats_dir.mkdir(parents=True, exist_ok=True)
        (beats_dir / "beats.py").write_text(
            'FAST_HOOK = True\n'
            'THREE3D_LAYOUT_MODES = True\n'
            'THREE3D_WORLD_THEME = "quantum_vault"\n'
            'KINETIC_CAPTIONS = True\n'
            'HERO_BROLL = [{"slot": "opening_hook", "headline": "比特币加速抗量子升级", "subtitle": "九名开发者联手"}]\n'
            'EVIDENCE_CARDS = {1: "12月3日"}\n'
            'SKY_OVERLAY = {"zh": {"engine": "hyperframes", "html": "robot2/hf_sky_zh.html"}}\n'
            'BEATS = {1: {"layout_mode": "holo_split"}, 2: {"layout_mode": "ted_closeup"}}\n',
            encoding="utf-8",
        )
        frames = _make_sample_frames(tmp_path, flat=False)
        report = run_aesthetic_critic(tmp_path, "zh", frame_records=frames, vlm="off")
        assert report["passed"] is True
        assert report["overall_score"] >= AESTHETIC_PASS_THRESHOLD
        for m in AESTHETIC_METRICS:
            assert report["scores"][m] >= AESTHETIC_PASS_THRESHOLD
        assert Path(report["json_path"]).is_file()
        assert Path(report["md_path"]).is_file()
        md = format_aesthetic_markdown(report)
        assert "Hook Punch" in md and "Typography Hygiene" in md

    def test_flawed_episode_scores_below_85_and_auto_repairs(self, tmp_path: Path):
        (tmp_path / "script_zh.txt").write_text(
            "12月3日，比特币开发者提出后量子密码学升级，并不是主网升级。", encoding="utf-8"
        )
        (tmp_path / "storyboard.json").write_text(
            json.dumps({
                "title": "Cryp- tography Upgrade",
                "cover_title": "Cryp- tography Upgrade",
                "shots": [
                    {
                        "id": 1, "start": 0.0, "end": 8.0,
                        "narration": "12月3日，比特币开发者提出后量子密码学升级，并不是主网升级。",
                        "diagram_zh": {"kind": "flow", "motif": "generic", "labels": ["a"]},
                        "subs": [{"text": "Cryp- tography upgrade is not a mainnet upgrade", "start": 0.2, "end": 7.5}],
                    },
                ],
            }, ensure_ascii=False),
            encoding="utf-8",
        )
        beats_dir = tmp_path / "robot2"
        beats_dir.mkdir(parents=True, exist_ok=True)
        (beats_dir / "beats.py").write_text(
            'ACTOR = "three3d"\nTHREE3D_WORLD_THEME = "auto"\nBEATS = {1: {"walk": 0.0}}\n',
            encoding="utf-8",
        )
        frames = _make_sample_frames(tmp_path, flat=True)
        report = run_aesthetic_critic(tmp_path, "zh", frame_records=frames, vlm="off", auto_repair=True)
        assert report["passed"] is False
        assert report["overall_score"] < AESTHETIC_PASS_THRESHOLD
        assert report["issues"] and report["suggestions"]
        assert report["repairs_applied"], "should automatically apply targeted repairs below 85"

        # Verify targeted repairs were actually written to beats.py & storyboard.json + backups created
        repaired_beats = (beats_dir / "beats.py").read_text(encoding="utf-8")
        assert "FAST_HOOK = True" in repaired_beats
        assert "SUBTITLE_PANEL = False" in repaired_beats
        assert "KINETIC_CAPTIONS = False" in repaired_beats
        assert "THREE3D_LAYOUT_MODES = True" in repaired_beats
        assert "quantum_vault" in repaired_beats
        assert (beats_dir / "beats.py.pre_aesthetic_repair.bak").is_file()

        repaired_sb = json.loads((tmp_path / "storyboard.json").read_text(encoding="utf-8"))
        assert repaired_sb["cover_title"] == "Cryptography Upgrade"
        assert report["post_repair_overall"] > report["overall_score"]

    def test_vlm_json_adapter_fuses_scores_with_cv_baseline(self, tmp_path: Path):
        frames = _make_sample_frames(tmp_path, flat=False)
        vlm_file = tmp_path / "vlm_review.json"
        vlm_file.write_text(
            json.dumps({
                "scores": {
                    "hook_punch": 94,
                    "typography_hygiene": 91,
                    "visual_entropy": 90,
                    "layer_harmony": 92,
                    "metaphor_fidelity": 95,
                },
                "art_director_note": "Crisp editorial hierarchy and strong opening punch.",
                "issues": [],
                "suggestions": [],
            }),
            encoding="utf-8",
        )
        report = run_aesthetic_critic(tmp_path, "zh", frame_records=frames, vlm_json=vlm_file)
        assert report["backend"] == "json_vlm+cv_hybrid"
        assert report["art_director_note"] == "Crisp editorial hierarchy and strong opening punch."
        assert report["overall_score"] >= 85

    def test_vlm_adapter_payload_builders_valid(self, tmp_path: Path):
        img = tmp_path / "grid.png"
        Image.new("RGB", (64, 64), (10, 20, 40)).save(img)

        gem = GeminiVisionCriticAdapter(api_key="test-gem")
        gp = gem.build_payload([img], "Score this grid")
        assert gp["contents"][0]["parts"][1]["inline_data"]["mime_type"] == "image/png"

        oai = OpenAIVisionCriticAdapter(api_key="test-oai")
        op = oai.build_payload([img], "Score this grid")
        assert op["messages"][0]["content"][1]["type"] == "image_url"

        assert resolve_vlm_adapter("off") is None
