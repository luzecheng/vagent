from pathlib import Path
import types

import pytest

from robotfilm.poses import POSES, resolve
from robotfilm.series_assets import validate
from robotfilm.shotlist import warnings
from robotfilm.manim_selector import _scene_source, _template_for


def test_named_poses_are_reusable_and_unknown_names_fail():
    assert resolve("look_up") == POSES["look_up"]
    for new_pose in ("reflect", "heart", "breathe", "reach", "cross_arms"):
        assert new_pose in POSES
        assert resolve(new_pose) == POSES[new_pose]
    with pytest.raises(ValueError, match="unknown robot pose"):
        resolve("cartwheel")


def test_series_assets_require_nine_unique_props_and_sheet(tmp_path):
    assets = tmp_path / "assets"
    assets.mkdir()
    for name in ("side_parts.png", "front_00_stand.png", "front_01_hand_up.png", "front_03_arm_shoulder.png"):
        (assets / name).touch()
    folder = tmp_path / "episode"
    (folder / "robot2/frames").mkdir(parents=True)
    (folder / "robot2/frames/道具图_v1.png").touch()
    result = validate(folder, list("abcdefghi"), assets)
    assert result["style"] == "robot-night-v1"
    with pytest.raises(ValueError, match="exactly 9"):
        validate(folder, list("abcdefgh"), assets)


def test_prop_free_episode_passes_series_assets_film_and_checker(tmp_path):
    import json
    from vagent.episode.check import check_folder
    from robotfilm.robot_story import Film

    assets = tmp_path / "assets"
    assets.mkdir()
    for name in ("side_parts.png", "front_00_stand.png", "front_01_hand_up.png", "front_03_arm_shoulder.png"):
        (assets / name).touch()
    ep = tmp_path / "prop_free_ep"
    (ep / "robot2").mkdir(parents=True)

    # Empty PROPS does not require 道具图_v1.png
    manifest = validate(ep, [], assets)
    assert manifest == {"style": "robot-night-v1", "prop_names": [], "prop_sheet": None}

    # Film initializes cleanly with PROPS = [] and no props sheet
    tl = {"shots": [{"id": 1, "start": 0.0, "end": 2.0, "quote": "", "subs": []}], "duration": 2.0}
    (ep / "timeline.json").write_text(json.dumps(tl), encoding="utf-8")
    beats = types.SimpleNamespace(BEATS={1: {"walk": 1.0, "pose": "think"}}, PROPS=[], MACHINE=None,
                                  MANIM_AUTO=False, SVG_DIAGRAMS=False)
    film = Film(ep, tl, 1080, 1920, beats, "zh")
    assert film.props == {}
    assert film.asset_manifest["prop_sheet"] is None

    # episode check passes with PROPS = [] and no 道具图_v1.png
    (ep / "script_zh.txt").write_text("测试第一句。", encoding="utf-8")
    board = {
        "title": "测试",
        "cover_title": "测试",
        "cover_subtitle": "副标题",
        "shots": [{"id": 1, "scene": "walk", "narration": "测试第一句。", "visual": "robot walks"}],
    }
    (ep / "storyboard.json").write_text(json.dumps(board, ensure_ascii=False), encoding="utf-8")
    (ep / "robot2/beats.py").write_text(
        "PROPS = []\nSOLID_PROPS = False\nMACHINE = None\nMANIM_AUTO = False\n"
        "BEATS = {1: {'walk': 1.0, 'pose': 'think'}}\n",
        encoding="utf-8",
    )
    report = check_folder(ep, phase="pre-render")
    codes = {i.code for i in report.issues if i.level == "error"}
    assert "BEATS002" not in codes
    assert "ASSET001" not in codes


def test_long_shots_need_split_or_timed_actions():
    rows = [{"id": 1, "dur": 18.0, "moves": ["walks"]}]
    assert any("long" in message for message in warnings(rows))
    rows[0]["moves"].append("think / point / look_up")
    assert not any("long" in message for message in warnings(rows))


def test_manim_selector_has_technical_templates():
    assert _template_for({"labels": ["pytest", "PASSED"]}, "136 个单元测试全部绿灯") == "tests_green"
    assert _template_for({"labels": ["memoryview"]}, "零拷贝推流") == "zero_copy"
    assert _template_for({"labels": ["CPU"]}, "算力爆发 475%") == "metric_burst"
    source = _scene_source(["代码", "系统", "结果"], "架构流转", "flow", "architecture_flow")
    assert "architecture_flow" in source


def test_manim_template_containment_and_window_bounds():
    green_src = _scene_source(["pytest", "136 passed"], "测试绿灯", "flow", "tests_green")
    assert "to_corner(UL)" not in green_src, "text elements must not use screen corners outside container"
    assert "bash — pytest" in green_src
    assert "136 passed" in green_src
    assert "summary_box" in green_src
    burst_src = _scene_source(["CPU", "475%"], "算力爆发", "flow", "metric_burst")
    assert "next_to(axes, DOWN" in burst_src
    zero_src = _scene_source(["memoryview"], "零拷贝", "flow", "zero_copy")
    assert "next_to(VGroup" in zero_src


def test_manim_kit_exposes_stage_contract_and_motifs():
    from robotfilm import manim_kit

    assert (manim_kit.STAGE_PIXEL_WIDTH, manim_kit.STAGE_PIXEL_HEIGHT) == (1000, 600)
    assert (manim_kit.STAGE_OVERLAY_X, manim_kit.STAGE_OVERLAY_Y) == (40, 385)
    assert manim_kit.STAGE_FPS == 30
    for motif in (
        "compare_gauges",
        "ratio_ruin_bar",
        "two_axis_quadrant",
        "selective_filter",
        "checklist_cards",
        "fork_stress_test",
        "repeated_game_tracks",
        "dual_pillars_banner",
        "three_step_loop",
        "growth_curve",
        "relationship_graph",
        "state_transition",
        "layer_sprout",
        "causal_loop",
        "dual_curve_data",
        "rolling_snowball",
        "knowledge_network",
        "foundation_plinth",
        "branching_tree",
        "cursor_correction",
        "spatial_reflow_checklist",
        "distance_compress_meters",
        "recharge_breather",
    ):
        assert motif in manim_kit.MOTIFS
        assert callable(getattr(manim_kit, f"build_{motif}"))


