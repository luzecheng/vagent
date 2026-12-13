"""Tests for topic-adaptive 3D World Themes (routing, priority overrides, and engine integration)."""
from __future__ import annotations

import json
import types
from pathlib import Path

from robotfilm.speech_driver import build_speech_plan, resolve_episode_world_theme
from robotfilm.three_actor import ENGINE_DIR, engine_fingerprint
from vagent.orchestrator import WORLD_THEMES, plan_episode, route_script, select_world_theme


def test_select_world_theme_matches_all_ten_domains():
    assert set(WORLD_THEMES) == {
        "midnight_forest",
        "quantum_vault",
        "rainy_metropolis",
        "morning_metropolis",
        "warm_atelier",
        "editorial_studio",
        "macro_warroom",
        "zen_ink_pavilion",
        "bio_horizon",
        "cloud_observatory",
    }

    t_tech, _, _ = select_world_theme("比特币开发者加快后量子数字签名升级，不再单独依赖椭圆曲线密码学。")
    assert t_tech == "quantum_vault"

    t_fin, _, _ = select_world_theme("美联储利率周期与美国国债收益率飙升，背后是财政预算与资本市场博弈。")
    assert t_fin == "rainy_metropolis"

    t_edu, _, _ = select_world_theme("不要让过去的教育限制未来的可能性，读书学习与思维框架决定你的判断力。")
    assert t_edu == "warm_atelier"

    t_phil, _, _ = select_world_theme("成熟不是从不犯错，而是在自由与习惯之间找到属于自己的人生勇气。")
    assert t_phil == "midnight_forest"

    t_edit, _, _ = select_world_theme("今天做一期商业人物传记与行业复盘：拆解这位创始人从零到独角兽的品牌沉浮。")
    assert t_edit == "editorial_studio"

    t_war, _, _ = select_world_theme("地缘政治冲突、关税贸易战与全球供应链重组，如何改写美元周期与主权基金资产配置？")
    assert t_war == "macro_warroom"

    t_zen, _, _ = select_world_theme("读懂王阳明心学与庄子的处世智慧，在东方哲学与国学留白中修心养静气。")
    assert t_zen == "zen_ink_pavilion"

    t_bio, _, _ = select_world_theme("脑科学、抗衰长寿与具身智能人形机器人前沿：为什么睡眠与代谢决定人类寿命？")
    assert t_bio == "bio_horizon"

    t_morn, _, _ = select_world_theme("清晨都市的深圳湾春笋与阳光玻璃幕墙天际线，开启智慧城市新一天。")
    assert t_morn == "morning_metropolis"


def test_new_world_themes_have_room_tones_and_broll_palettes():
    from robotfilm.broll import _PROCEDURAL_PALETTES, build_hero_broll_prompt
    from vagent.audio.foley import ROOM_TONE_THEMES, synthesize_room_tone

    for th in ("morning_metropolis", "editorial_studio", "macro_warroom", "zen_ink_pavilion", "bio_horizon"):
        assert th in ROOM_TONE_THEMES
        assert th in _PROCEDURAL_PALETTES
        prompt_info = build_hero_broll_prompt("sample", world_theme=th)
        assert prompt_info["world_theme"] == th
        assert prompt_info["prompt"]
        bed = synthesize_room_tone(1.0, world_theme=th)
        assert bed.shape[1] == 2
        assert float(bed.std()) > 0.01


def test_route_script_and_manual_theme_override(tmp_path: Path):
    dec_auto = route_script("九名比特币开发者提出后量子签名与主网密码学技术升级方案。")
    assert dec_auto.world_theme == "quantum_vault"
    assert dec_auto.world_theme_reason

    dec_override = route_script("九名比特币开发者提出后量子签名方案。", world_theme_override="warm_atelier")
    assert dec_override.world_theme == "warm_atelier"
    assert "手工指定" in dec_override.world_theme_reason

    # plan_episode persists world_theme into orchestration_plan_zh.json
    ep = tmp_path / "ep_route"
    ep.mkdir()
    (ep / "script_zh.txt").write_text("宏观经济周期与美债收益率变化如何影响普通人贷款利率？\n", encoding="utf-8")
    payload = plan_episode(ep, lang="zh")
    assert payload["episode"]["world_theme"] == "rainy_metropolis"
    saved = json.loads((ep / "robot2" / "review" / "orchestration_plan_zh.json").read_text(encoding="utf-8"))
    assert saved["episode"]["world_theme"] == "rainy_metropolis"


def test_speech_driver_world_theme_priority_order(tmp_path: Path):
    ep = tmp_path / "ep_prio"
    review = ep / "robot2" / "review"
    review.mkdir(parents=True)
    tl = {
        "duration": 6.0,
        "lang": "zh",
        "shots": [{"id": 1, "start": 0.0, "end": 6.0, "narration": "比特币抗量子密码学升级方案"}],
    }

    # 3) Auto-detected from narration -> quantum_vault
    assert resolve_episode_world_theme(tl, None, ep) == "quantum_vault"

    # 2) Orchestration plan overrides auto-detection -> rainy_metropolis
    (review / "orchestration_plan_zh.json").write_text(
        json.dumps({"episode": {"world_theme": "rainy_metropolis"}}),
        encoding="utf-8",
    )
    assert resolve_episode_world_theme(tl, None, ep) == "rainy_metropolis"

    # 1) Explicit beats.py override beats orchestration plan -> warm_atelier
    beats = types.SimpleNamespace(THREE3D_WORLD_THEME="warm_atelier")
    assert resolve_episode_world_theme(tl, beats, ep) == "warm_atelier"

    # Embedded in build_speech_plan output
    plan = build_speech_plan(None, tl, beats, episode_folder=ep)
    assert plan["world_theme"] == "warm_atelier"

    # Independent morning_metropolis theme + explicit THREE3D_CITY_MODE forwarding
    beats_morn = types.SimpleNamespace(THREE3D_WORLD_THEME="morning_metropolis")
    plan_morn = build_speech_plan(None, tl, beats_morn, episode_folder=ep)
    assert plan_morn["world_theme"] == "morning_metropolis"

    beats_mode = types.SimpleNamespace(THREE3D_WORLD_THEME="rainy_metropolis", THREE3D_CITY_MODE="morning_clear")
    plan_mode = build_speech_plan(None, tl, beats_mode, episode_folder=ep)
    assert plan_mode["world_theme"] == "rainy_metropolis"
    assert plan_mode["world_spec"]["city_mode"] == "morning_clear"


def test_quantum_vault_keeps_robot_stationary():
    tl = {
        "duration": 16.0,
        "lang": "zh",
        "shots": [
            {"id": 1, "start": 0.0, "end": 4.0, "narration": "比特币抗量子密码学防御迎来进展。"},
            {"id": 2, "start": 4.0, "end": 8.0, "narration": "已有393笔实验性交易在主网确认。"},
            {"id": 3, "start": 8.0, "end": 12.0, "narration": "签名搜索次数减少了7到20倍。"},
            {"id": 4, "start": 12.0, "end": 16.0, "narration": "工程师正在把安全落到实处。"},
        ],
    }
    # Even when THREE3D_PACE and THREE3D_WALK_IN are True, quantum_vault locks robot stationary!
    beats_qv = types.SimpleNamespace(
        THREE3D_WORLD_THEME="quantum_vault",
        THREE3D_PACE=True,
        THREE3D_WALK_IN=True,
        BEATS={1: {"walk": 2.0}, 2: {"walk": 1.8}, 3: {"walk": 1.6}, 4: {"walk": 0.0}},
    )
    plan_qv = build_speech_plan(None, tl, beats_qv)
    assert plan_qv["world_theme"] == "quantum_vault"
    assert plan_qv["walk_in_enabled"] is False
    assert plan_qv["pace_enabled"] is False
    assert all(pt["rx"] == 0.0 and pt["walk"] == 0.0 for pt in plan_qv["stage_track"])

    # Other outdoor/terrace themes (e.g. morning_metropolis) still allow pacing normally
    beats_mm = types.SimpleNamespace(
        THREE3D_WORLD_THEME="morning_metropolis",
        THREE3D_PACE=True,
        THREE3D_WALK_IN=False,
    )
    plan_mm = build_speech_plan(None, tl, beats_mm)
    assert plan_mm["world_theme"] == "morning_metropolis"
    assert plan_mm["pace_enabled"] is True


def test_world_themes_js_present_and_fingerprinted():
    assert (ENGINE_DIR / "world_themes.js").is_file()
    fp = engine_fingerprint()
    assert len(fp) == 16
