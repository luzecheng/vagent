from types import SimpleNamespace

from vagent.visual.director import build_plan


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
