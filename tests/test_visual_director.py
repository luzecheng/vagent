from types import SimpleNamespace

from vagent.visual.director import _attach_timeline_anchors, build_plan
from robotfilm.robot_story import director_visibility
from robotfilm.svg_diagrams import price_state_phase, price_state_points


def test_director_selects_state_and_diagram_strategies_without_topic_rules():
    board = {"shots": [
        {"id": 1, "act": "状态变化", "narration": "草稿随后变成成果。",
         "visual": "同一个物件逐渐变成完整成果。", "diagram_zh": {"kind": "flow", "labels": ["草稿", "成果"]}},
        {"id": 2, "act": "关系比较", "narration": "两条路径形成对照。",
         "visual": "两条路径并列展示结果。", "diagram_zh": {"kind": "trend", "labels": ["路径一", "路径二"]}},
    ]}
    beats = SimpleNamespace(BEATS={
        1: {"stations": [("draft", 0.5, 180)], "actions": [{"pose": "work"}]},
        2: {"stations": []},
    })
    plan = build_plan(board, beats, "zh")
    assert [shot.strategy for shot in plan.shots] == ["object_state", "informational_diagram"]
    assert plan.shots[0].recommended_camera != plan.shots[1].recommended_camera
    assert plan.shots[0].composition["safe_margin"] == 0.06


def test_director_marks_repeated_semantic_signature():
    board = {"shots": [
        {"id": 1, "act": "运行", "narration": "运行。", "visual": "机器人在工作台上逐渐运行。"},
        {"id": 2, "act": "继续运行", "narration": "继续。", "visual": "机器人在工作台上逐渐运行。"},
    ]}
    beats = SimpleNamespace(BEATS={
        1: {"stations": [("terminal", 0.5, 180)], "actions": [{"pose": "work"}]},
        2: {"stations": [("terminal", 0.5, 180)], "actions": [{"pose": "work"}]},
    })
    plan = build_plan(board, beats, "zh")
    assert plan.shots[1].repetition_risk == "high"
    assert plan.warnings


def test_object_state_records_conditional_price_change_without_profit_claim():
    board = {"shots": [{"id": 1, "act": "投资逻辑",
                         "narration": "恐慌的时候，资产价格可能大幅下跌。",
                         "visual": "价格线受到冲击后下跌。",
                         "diagram_zh": {"kind": "trend", "labels": ["价格波动"]}}]}
    beats = SimpleNamespace(BEATS={1: {"stations": [("coin", 0.5, 180)],
                                       "actions": [{"pose": "think"}]}})
    shot = build_plan(board, beats, "zh").shots[0]
    assert shot.strategy == "object_state"
    assert shot.state_model["entity"] == "asset_price"
    assert shot.state_model["subsequent_state"] == "可能大幅下跌"
    assert "投资必然盈利" in shot.state_model["forbidden_inferences"]


def test_price_state_uses_subtitle_anchors_instead_of_fractional_progress():
    board = {"shots": [{"id": 1, "act": "投资逻辑",
                         "narration": "恐慌的时候，资产价格可能大幅下跌。",
                         "visual": "价格线受到冲击后下跌。"}]}
    beats = SimpleNamespace(BEATS={1: {"stations": [("coin", 0.5, 180)],
                                       "actions": [{"pose": "think"}]}})
    plan = build_plan(board, beats, "zh")
    _attach_timeline_anchors(plan, {"shots": [{"id": 1, "start": 10.0, "end": 30.0,
                                                "subs": [
                                                    {"text": "先说明价格波动", "start": 10.0, "end": 15.0},
                                                    {"text": "恐慌的时候", "start": 20.0, "end": 22.0},
                                                    {"text": "可能大幅下跌", "start": 25.0, "end": 30.0},
                                                ]}]})
    assert plan.shots[0].state_model["event_at"] == 10.0
    assert plan.shots[0].state_model["outcome_at"] == 15.0


def test_artifact_focus_turns_off_robot_and_legacy_layers():
    visibility = director_visibility({"entity": "asset_price", "focus": "artifact"})
    assert visibility["robot"] is False
    assert visibility["legacy_fx"] is False
    assert visibility["story_state"] is False
    assert visibility["background_decoration"] is False
    assert visibility["single_price_entity"] is True


def test_price_renderer_has_one_downward_path_after_anchored_outcome():
    state = {"event_at": 10.0, "outcome_at": 15.0}
    assert price_state_phase(9.9, state, 18.2) == "volatility"
    assert price_state_phase(12.0, state, 18.2) == "shock"
    assert price_state_phase(16.0, state, 18.2) == "conditional_drop"
    points = price_state_points(100.0, 50.0)
    assert points[6][1] > points[5][1]
    assert points[7][1] == points[6][1]
