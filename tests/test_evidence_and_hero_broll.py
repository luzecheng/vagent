"""Tests for Module 5: Vox-Style Evidence Card Engine & 4-Second GenAI Hero B-Roll Slot Plugin."""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from robotfilm.blender_physics_broll import (
    PHYSICS_SCENES,
    compute_stone_skipping_events,
    infer_physics_scene,
)
from robotfilm.blender_robot_lakeside import (
    compute_robot_lakeside_skip_plan,
    generate_visor_textures_pil,
    synth_robot_lakeside_sfx,
)
from robotfilm.broll import (
    HERO_BROLL_MAX_SECONDS,
    HERO_BROLL_MAX_SLOTS,
    HERO_BROLL_MIN_SECONDS,
    HERO_BROLL_PROVIDERS,
    BlenderPhysicsProvider,
    HeroBrollRequest,
    Kling3Provider,
    LocalClipProvider,
    ProceduralHeroProvider,
    SeedanceProvider,
    Veo3Provider,
    WanLocalProvider,
    build_hero_broll_prompt,
    build_hero_headline_html,
    build_procedural_hero_html,
    clamp_hero_duration,
    enforce_no_text_prompt,
    get_hero_broll_provider,
    prepare_hero_broll_slots,
    resolve_hero_provider,
)
from robotfilm.evidence_capture import (
    VOX_THEMES,
    build_evidence_card_spec,
    build_vox_evidence_html,
    extract_evidence_facts,
)
from robotfilm.fast_compose import build_fast3d_ffmpeg_cmd
from robotfilm.speech_driver import apply_hero_broll_to_layout_segments

BITCOIN_SCRIPT = """# 比特币正在加速抗量子升级

面对近期市场对密码学安全的担忧，比特币开发者已经开始加快行动。

12月3日，九名比特币资深开发者联合发表声明，将后量子数字签名列为他们当前最高优先级的工作。

他们计划在2027年1月底前，提出一系列技术升级方案。

当然，开发者也明确表示，目前他们并不知道任何具体攻击，也没有掌握非公开信息。

而且，明年1月底的目标是完成提案草案，并不是完成主网升级。

**一个系统的长期安全，不仅取决于它今天有多安全，还取决于当外部威胁发生变化时，它能否及时完成自我升级。**
"""


class TestVoxEvidenceFactExtraction:
    def test_extracts_grounded_bitcoin_facts_zero_fabrication(self):
        card = extract_evidence_facts(BITCOIN_SCRIPT, lang="zh")
        assert card["title"] == "比特币正在加速抗量子升级"
        assert "12月3日" in card["dates"]
        assert "2027年1月底" in card["dates"]
        assert any("九名比特币资深开发者" in a for a in card["actors"])
        assert card["stamp"] == "最高优先级"
        assert card["excerpt_lines"], "should extract verbatim fact-dense lines"
        # Every extracted highlight must appear verbatim in the excerpt lines
        joined = "\n".join(card["excerpt_lines"])
        assert card["highlights"]
        for hl in card["highlights"]:
            assert hl in joined, f"Highlight {hl!r} must exist verbatim in excerpt"
        # Caveat note must be verbatim from script
        assert "并不知道任何具体攻击" in card["caveat_note"] or "提案草案" in card["caveat_note"]

    def test_extracts_english_facts_cleanly(self):
        en_text = (
            "# Bitcoin Post-Quantum Upgrade\n\n"
            "On December 3, nine senior developers published a joint statement placing "
            "post-quantum digital signatures as their highest priority.\n"
            "They target a draft proposal by January 2027, not a mainnet upgrade."
        )
        card = extract_evidence_facts(en_text, lang="en")
        assert card["lang"] == "en"
        assert card["stamp"] == "TOP PRIORITY"
        assert any("December 3" in d for d in card["dates"])
        assert any("nine senior developers" in a.lower() for a in card["actors"])
        joined = "\n".join(card["excerpt_lines"])
        for hl in card["highlights"]:
            assert hl in joined

    def test_build_vox_evidence_html_contains_paper_3d_highlighter_and_stamp(self):
        card = extract_evidence_facts(BITCOIN_SCRIPT, lang="zh", theme="vox_cream")
        html = build_vox_evidence_html(card, width=1080, height=1920, duration=4.5, mode="fullscreen")
        assert "feTurbulence" in html, "should include procedural SVG paper fiber grain"
        assert "perspective: 1480px" in html, "should include 3D perspective stage"
        assert "HFKit.highlighterSweep" in html, "should animate highlighter sweep via HFKit"
        assert "vox-stamp" in html and "最高优先级" in html
        assert "window.__seek" in html and "window.__ready = true" in html
        assert "12月3日" in html
        assert "九名比特币资深开发者" in html

    def test_sky_mode_html_uses_transparent_stage(self):
        spec = build_evidence_card_spec(BITCOIN_SCRIPT, theme="archival_ivory")
        html = build_vox_evidence_html(spec, width=1000, height=600, transparent=True, mode="sky")
        assert "background: transparent;" in html
        assert "display: none;" in html  # hides dark desk background when transparent
        assert set(VOX_THEMES.keys()) == {"vox_cream", "archival_ivory", "midnight_brief"}


class TestHeroBrollPlugin:
    def test_duration_clamping_enforces_2026_golden_rule(self):
        assert clamp_hero_duration(0.5) == HERO_BROLL_MIN_SECONDS
        assert clamp_hero_duration(4.0) == 4.0
        assert clamp_hero_duration(35.0) == HERO_BROLL_MAX_SECONDS
        assert clamp_hero_duration(None) == 4.0

    def test_no_text_guard_appended_automatically(self):
        p = enforce_no_text_prompt("Quantum light beam sweeping across a vault")
        assert "no text" in p.lower()
        assert "no watermark" in p.lower()

    def test_topic_prompt_builder_for_bitcoin_quantum_vault(self):
        bundle = build_hero_broll_prompt(
            BITCOIN_SCRIPT,
            title="比特币正在加速抗量子升级",
            world_theme="quantum_vault",
            slot="opening_hook",
            duration=12.0,
        )
        assert bundle["duration"] == HERO_BROLL_MAX_SECONDS
        assert "quantum" in bundle["prompt"].lower()
        assert "vault" in bundle["prompt"].lower()
        assert "no text" in bundle["prompt"].lower()
        assert "text" in bundle["negative_prompt"].lower()

    def test_all_provider_adapters_build_valid_payloads(self):
        req = HeroBrollRequest(
            prompt="Deep cobalt quantum vault beam pulse",
            negative_prompt="text, logo",
            duration=9.0,  # should be clamped inside payloads
            world_theme="quantum_vault",
        )
        veo = Veo3Provider(api_key="test-veo")
        vp = veo.build_payload(req)
        assert vp["parameters"]["durationSeconds"] == int(HERO_BROLL_MAX_SECONDS)
        assert "no text" in vp["instances"][0]["prompt"].lower()

        kling = Kling3Provider(api_key="test-kling")
        kp = kling.build_payload(req)
        assert kp["model_name"] == "kling-v3"
        assert kp["duration"] == str(int(HERO_BROLL_MAX_SECONDS))

        seedance = SeedanceProvider(api_key="test-seedance")
        sp = seedance.build_payload(req)
        assert sp["model"] == "seedance-1-5-pro"
        assert "--dur 5" in sp["content"][0]["text"]

        wan = WanLocalProvider(endpoint_url="http://127.0.0.1:8188/api/wan/generate")
        wp = wan.build_payload(req)
        assert wp["duration"] == HERO_BROLL_MAX_SECONDS
        assert wan.is_configured()

        for name in HERO_BROLL_PROVIDERS:
            assert get_hero_broll_provider(name).name == name

    def test_auto_provider_falls_back_to_procedural_offline(self, monkeypatch):
        for env_key in ("VEO_API_KEY", "GOOGLE_API_KEY", "KLING_API_KEY", "SEEDANCE_API_KEY", "ARK_API_KEY", "WAN_LOCAL_URL"):
            monkeypatch.delenv(env_key, raising=False)
        prov = resolve_hero_provider("auto")
        assert isinstance(prov, ProceduralHeroProvider)

    def test_procedural_and_headline_html_seek_contract(self):
        bg_html = build_procedural_hero_html(width=1080, height=1920, duration=4.0, world_theme="quantum_vault")
        assert "window.__seek" in bg_html and "window.__ready = true" in bg_html
        hl_html = build_hero_headline_html(
            "九名比特币核心开发者罕见联手",
            eyebrow="POST-QUANTUM ALERT",
            subtitle="但他们说：现在根本没有攻击",
            duration=4.0,
        )
        assert "九名比特币核心开发者罕见联手" in hl_html
        assert "HFKit.enterWithAnticipation" in hl_html
        assert "background: transparent;" in hl_html

    def test_prepare_hero_broll_slots_enforces_max_2_and_caches(self, tmp_path: Path):
        specs = [
            {"slot": "opening_hook", "start": 0.0, "duration": 4.0, "provider": "procedural"},
            {"slot": "climax_hero", "start": 30.0, "duration": 3.5, "provider": "procedural"},
            {"slot": "ignored_third", "start": 50.0, "duration": 3.0, "provider": "procedural"},
        ]
        res1 = prepare_hero_broll_slots(
            tmp_path,
            "zh",
            specs,
            script_text=BITCOIN_SCRIPT,
            title="比特币正在加速抗量子升级",
            world_theme="quantum_vault",
            width=360,
            height=640,
            fps=15,
            use_ffmpeg_fallback=True,
        )
        assert len(res1) == HERO_BROLL_MAX_SLOTS
        assert res1[0]["cached"] is False
        assert Path(res1[0]["editorial_asset"]).is_file()
        assert res1[0]["transition_out"] == "zoom_out"

        # Second call hits disk cache cleanly
        res2 = prepare_hero_broll_slots(
            tmp_path,
            "zh",
            specs,
            script_text=BITCOIN_SCRIPT,
            title="比特币正在加速抗量子升级",
            world_theme="quantum_vault",
            width=360,
            height=640,
            fps=15,
            use_ffmpeg_fallback=True,
        )
        assert res2[0]["cached"] is True
        assert res2[0]["editorial_asset"] == res1[0]["editorial_asset"]


class TestZoomOutAndOverlayCompositing:
    def test_apply_hero_broll_to_layout_segments_splits_opening_cleanly(self):
        base = [
            {"mode": "sky_stage", "start": 0.0, "end": 18.0, "shot_ids": [1, 2, 3]},
            {"mode": "ted_closeup", "start": 18.0, "end": 25.0, "shot_ids": [4]},
        ]
        slots = [
            {
                "slot": "opening_hook",
                "shot_id": 1,
                "start": 0.0,
                "end": 4.0,
                "editorial_asset": "/tmp/hero.mp4",
                "editorial_overlay": "/tmp/headline.mov",
                "pip_mode": "hidden",
                "transition_out": "zoom_out",
                "transition_dur": 0.45,
            }
        ]
        merged = apply_hero_broll_to_layout_segments(base, slots)
        assert merged[0]["mode"] == "editorial"
        assert merged[0]["start"] == 0.0 and merged[0]["end"] == 4.0
        assert merged[0]["transition_out"] == "zoom_out"
        assert merged[0]["editorial_overlay"] == "/tmp/headline.mov"
        assert merged[1]["mode"] == "sky_stage"
        assert merged[1]["start"] == 4.0 and merged[1]["end"] == 18.0

    def test_fast_compose_ffmpeg_executes_zoom_out_and_overlay(self, tmp_path: Path):
        stage_mp4 = tmp_path / "stage.mp4"
        hero_mp4 = tmp_path / "hero.mp4"
        overlay_png = tmp_path / "headline.png"
        audio_wav = tmp_path / "audio.wav"
        out_mp4 = tmp_path / "out.mp4"

        # Generate tiny synthetic inputs via FFmpeg
        subprocess.run(
            ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=0x0b1630:s=360x640:r=15:d=3.0",
             "-c:v", "libx264", "-pix_fmt", "yuv420p", str(stage_mp4)],
            check=True,
        )
        subprocess.run(
            ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=0x1d4ed8:s=360x640:r=15:d=2.0",
             "-c:v", "libx264", "-pix_fmt", "yuv420p", str(hero_mp4)],
            check=True,
        )
        subprocess.run(
            ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=0xfbbf24@0.8:s=360x640:d=0.1",
             "-frames:v", "1", "-pix_fmt", "rgba", str(overlay_png)],
            check=True,
        )
        subprocess.run(
            ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono:d=3.0", str(audio_wav)],
            check=True,
        )

        segments = [
            {
                "mode": "editorial",
                "start": 0.0,
                "end": 1.8,
                "editorial_asset": str(hero_mp4),
                "editorial_overlay": str(overlay_png),
                "pip_mode": "hidden",
                "transition_out": "zoom_out",
                "transition_dur": 0.45,
            },
            {"mode": "sky_stage", "start": 1.8, "end": 3.0},
        ]
        cmd, _ = build_fast3d_ffmpeg_cmd(
            stage_mp4=stage_mp4,
            audio_wav=audio_wav,
            out_mp4=out_mp4,
            width=360,
            height=640,
            fps=15,
            duration=3.0,
            expected_frames=45,
            layout_segments=segments,
            closing_fade=False,
            use_videotoolbox=False,
        )
        fc = cmd[cmd.index("-filter_complex") + 1]
        assert "eval=frame" in fc
        assert "overlay=x=(W-w)/2:y=(H-h)/2" in fc
        assert "ed_comp_" in fc
        subprocess.run(cmd, check=True)
        assert out_mp4.is_file() and out_mp4.stat().st_size > 2000


class TestBlenderPhysicsHeroProvider:
    def test_stone_skipping_plan_fits_hero_duration_and_counts_exact_skips(self):
        plan = compute_stone_skipping_events(duration=4.0, fps=24, skips=7, is_portrait=True)
        assert plan["scene"] == "stone_skipping"
        assert plan["total_frames"] == 96
        skips = [e for e in plan["events"] if e["kind"] == "skip"]
        sinks = [e for e in plan["events"] if e["kind"] == "sink"]
        assert len(skips) == 7
        assert len(sinks) == 1
        # Monotonically increasing timestamps & strictly within 4.0s clip
        times = [e["t"] for e in plan["events"]]
        assert times == sorted(times)
        assert 0.0 < times[0] < times[-1] < 4.0
        # Progressive accelerating cadence (later bounces shorter than earlier ones)
        assert skips[0]["dt_next"] > skips[-1]["dt_next"]

    def test_provider_payload_and_registry_integration(self):
        assert "blender_physics" in HERO_BROLL_PROVIDERS
        prov = get_hero_broll_provider("blender_physics", samples=10)
        assert isinstance(prov, BlenderPhysicsProvider)
        req = HeroBrollRequest(
            prompt="Calm lake with stone skipping 5 times",
            negative_prompt="text",
            duration=12.0,  # clamped to HERO_BROLL_MAX_SECONDS
            width=1080,
            height=1920,
            fps=24,
            world_theme="zen_ink_pavilion",
            physics_scene="stone_skipping",
            scene_params={"skips": 5},
        )
        payload = prov.build_payload(req)
        assert payload["provider"] == "blender_physics"
        assert payload["scene"] == "stone_skipping"
        assert payload["duration"] == HERO_BROLL_MAX_SECONDS
        assert payload["samples"] == 10
        assert payload["scene_params"] == {"skips": 5}
        assert infer_physics_scene("石头在湖面连打10个水漂") in PHYSICS_SCENES

    def test_prepare_hero_broll_routes_physics_scene_and_isolates_cache_keys(self, tmp_path: Path, monkeypatch):
        calls: list[dict] = []

        def fake_render(out_mp4: Path, **kwargs):
            calls.append(kwargs)
            out_mp4.parent.mkdir(parents=True, exist_ok=True)
            out_mp4.write_bytes(b"FAKE_MP4_" * 300)
            return {"provider": "blender_physics", "scene": kwargs["scene"], "skips": kwargs["scene_params"].get("skips"), "video": str(out_mp4)}

        monkeypatch.setattr("robotfilm.blender_physics_broll.resolve_blender_bin", lambda explicit_bin=None: "/usr/bin/blender")
        monkeypatch.setattr("robotfilm.blender_physics_broll.render_blender_physics_clip", fake_render)

        spec_5 = [{"slot": "opening_hook", "duration": 4.0, "physics_scene": "stone_skipping", "scene_params": {"skips": 5}}]
        res_a = prepare_hero_broll_slots(tmp_path, "zh", spec_5, world_theme="zen_ink_pavilion", width=540, height=960, fps=24)
        assert res_a[0]["provider"] == "blender_physics"
        assert res_a[0]["cached"] is False
        assert len(calls) == 1

        # Same spec hits cache
        res_b = prepare_hero_broll_slots(tmp_path, "zh", spec_5, world_theme="zen_ink_pavilion", width=540, height=960, fps=24)
        assert res_b[0]["cached"] is True
        assert len(calls) == 1

        # Changing skips count creates distinct cache key and re-renders
        spec_10 = [{"slot": "opening_hook", "duration": 4.0, "physics_scene": "stone_skipping", "scene_params": {"skips": 10}}]
        res_c = prepare_hero_broll_slots(tmp_path, "zh", spec_10, world_theme="zen_ink_pavilion", width=540, height=960, fps=24)
        assert res_c[0]["cached"] is False
        assert res_c[0]["editorial_asset"] != res_a[0]["editorial_asset"]
        assert len(calls) == 2

    def test_robot_lakeside_skip_preset_plan_visor_and_sfx(self, tmp_path: Path):
        assert "robot_lakeside_skip" in PHYSICS_SCENES
        assert infer_physics_scene("陶瓷白机器人在日落湖面打水漂互动") == "robot_lakeside_skip"
        assert infer_physics_scene("石头在平静湖面连打10个水漂") == "stone_skipping"

        plan = compute_robot_lakeside_skip_plan(duration=4.5, fps=24, skips=5, is_portrait=True)
        assert plan["scene"] == "robot_lakeside_skip"
        assert plan["total_frames"] == 108
        assert plan["t_windup_start"] < plan["t_windup_peak"] < plan["t_release"]
        skips = [e for e in plan["events"] if e["kind"] == "skip"]
        sinks = [e for e in plan["events"] if e["kind"] == "sink"]
        assert len(skips) == 5 and len(sinks) == 1
        assert plan["t_release"] < skips[0]["t"] < sinks[0]["t"] < 4.5
        assert skips[0]["dt_next"] > skips[-1]["dt_next"]

        visor_paths = generate_visor_textures_pil(tmp_path / "visor")
        assert set(visor_paths.keys()) == {"greet", "blink", "focus_lake", "happy_watch", "happy_cam"}
        for p in visor_paths.values():
            assert Path(p).is_file() and Path(p).stat().st_size > 2000

        sfx_wav = Path(synth_robot_lakeside_sfx(tmp_path / "hook.sfx.wav", plan, plan["events"]))
        assert sfx_wav.is_file() and sfx_wav.stat().st_size > 100000



