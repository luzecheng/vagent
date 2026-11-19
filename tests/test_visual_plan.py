"""General visual plan: coverage, continuation, triggers and timing binding."""
import json

import pytest

from vagent import config as configmod
from vagent.script import parse
from vagent.visual.planner import catalog
from vagent.visual.render import sample_plan
from vagent.visual.schema import (
    PlanShot,
    Trigger,
    VisualPlan,
    bound_plan,
    merge_continues,
    problems,
    to_scene_specs,
    write_plan,
)

TIMELINE = {
    "duration": 12.0,
    "sentences": [
        {"id": 1, "text": "第一句。", "start": 1.0, "end": 3.0, "clip_start": 0.7, "clip_end": 3.2},
        {"id": 2, "text": "第二句。", "start": 3.2, "end": 6.0, "clip_start": 3.0, "clip_end": 6.2},
        {"id": 3, "text": "第三句。", "start": 6.2, "end": 9.0, "clip_start": 6.0, "clip_end": 9.2},
    ],
}
SENTENCES = {1: "第一句。", 2: "第二句。", 3: "第三句。"}


def _narrator(shot_id, ids, text="第一句", triggers=None):
    return PlanShot(id=shot_id, sentences=ids, intent="讲述", component="narrator",
                    content={"text": text}, triggers=triggers or [])


def test_plan_covers_every_sentence_and_merges_continue():
    plan = VisualPlan(shots=[
        _narrator(1, [1], "第一句"),
        PlanShot(id=2, sentences=[2], intent="延续", component="continue", continues=1),
        _narrator(3, [3], "第三句"),
    ])
    assert problems(plan, SENTENCES) == []
    merged = merge_continues(plan)
    assert [shot.sentences for shot in merged.shots] == [[1, 2], [3]]


def test_continue_must_point_to_the_current_visual():
    plan = VisualPlan(shots=[
        _narrator(1, [1], "第一句"),
        PlanShot(id=2, sentences=[2, 3], intent="延续", component="continue", continues=99),
    ])
    assert any("continue" in message for message in problems(plan, SENTENCES))


def test_continue_triggers_must_belong_to_its_sentences():
    plan = VisualPlan(shots=[
        _narrator(1, [1], "第一句"),
        PlanShot(id=2, sentences=[2], intent="延续", component="continue", continues=1,
                 triggers=[Trigger(sentence_id=3)]),
    ])
    assert any("continue 的触发点" in message for message in problems(plan, SENTENCES))


def test_dialogue_content_needs_at_least_two_lines():
    plan = VisualPlan(shots=[
        PlanShot(id=1, sentences=[1, 2], intent="问答", component="dialogue",
                 content={"lines": [{"who": "other", "text": "问"}]},
                 triggers=[Trigger(sentence_id=1), Trigger(sentence_id=2)]),
        _narrator(2, [3], "第三句"),
    ])
    assert any("content 不合法" in message for message in problems(plan, SENTENCES))


def test_trigger_must_belong_to_the_shot():
    plan = VisualPlan(shots=[
        _narrator(1, [1], "第一句", [Trigger(sentence_id=2)]),
        _narrator(2, [2, 3], "第二句"),
    ])
    assert any("触发点" in message for message in problems(plan, SENTENCES))


def test_number_must_come_from_the_shot_narration():
    plan = VisualPlan(shots=[
        _narrator(1, [1], "增长 5 倍"),
        _narrator(2, [2, 3], "第二句"),
    ])
    assert any("数据红线" in message for message in problems(plan, SENTENCES))


def test_to_scene_specs_binds_trigger_sentences_to_real_times():
    plan = VisualPlan(shots=[
        PlanShot(id=1, sentences=[1, 2], intent="问答", component="dialogue",
                 content={"lines": [{"who": "other", "text": "第一句"},
                                    {"who": "me", "text": "第二句"}]},
                 triggers=[Trigger(sentence_id=1), Trigger(sentence_id=2)]),
        _narrator(2, [3], "第三句", [Trigger(sentence_id=3)]),
    ])
    specs = to_scene_specs(plan, TIMELINE)
    assert [spec.component for spec in specs] == ["dialogue", "punchline"]
    assert specs[0].reveals == [0.9, 3.1]
    assert specs[0].start == 0.0
    assert specs[1].start == specs[0].end
    bound = bound_plan(plan, specs, TIMELINE)
    assert bound["shots"][0]["triggers"][1]["at"] == 3.2


def test_shared_sentence_triggers_use_successive_subtitle_screens():
    timeline = {
        "duration": 12.0,
        "sentences": TIMELINE["sentences"],
        "screens": [
            {"sentence_id": 1, "start": 0.7, "end": 2.0, "lines": ["第一句"]},
            {"sentence_id": 2, "start": 3.0, "end": 4.5, "lines": ["第二句前半"]},
            {"sentence_id": 2, "start": 4.6, "end": 6.0, "lines": ["第二句后半"]},
            {"sentence_id": 3, "start": 6.2, "end": 9.0, "lines": ["第三句"]},
        ],
    }
    plan = VisualPlan(shots=[
        PlanShot(id=1, sentences=[1, 2], intent="问答", component="dialogue",
                 content={"lines": [{"who": "other", "text": "第一句"},
                                    {"who": "me", "text": "前半"},
                                    {"who": "me", "text": "后半"}]},
                 triggers=[Trigger(sentence_id=1), Trigger(sentence_id=2), Trigger(sentence_id=2)]),
        _narrator(2, [3], "第三句", [Trigger(sentence_id=3)]),
    ])
    specs = to_scene_specs(plan, timeline)
    assert specs[0].reveals == [0.6, 2.9, 4.5]
    bound = bound_plan(plan, specs, timeline)
    assert [trigger["at"] for trigger in bound["shots"][0]["triggers"]] == [0.7, 3.0, 4.6]


def test_sample_plan_keeps_whole_shots_and_a_subset_script():
    script = parse.split("第一句。第二句。第三句。")
    plan = VisualPlan(shots=[
        _narrator(1, [1], "第一句"),
        _narrator(2, [2, 3], "第二句"),
    ])
    config = configmod.load()
    sub, subset, estimated = sample_plan(plan, script, config, seconds=1.0)
    assert [shot.id for shot in sub.shots] == [1]
    assert [sentence.id for sentence in subset.sentences] == [1]
    assert estimated > 0


def test_sample_plan_reports_the_selected_total_not_the_rejected_trial():
    script = parse.split("第一句。第二句。第三句。")
    plan = VisualPlan(shots=[
        _narrator(1, [1], "第一句"),
        _narrator(2, [2, 3], "第二句"),
    ])
    config = configmod.load()
    config["tts"]["rate"]["zh_chars_per_s"] = 1.0
    sub, _, estimated = sample_plan(plan, script, config, seconds=4.0)
    assert [shot.id for shot in sub.shots] == [1]
    assert estimated == 3.4


def test_sample_plan_can_start_at_a_later_window(monkeypatch):
    script = parse.split("第一句。第二句。第三句。")
    plan = VisualPlan(shots=[
        _narrator(1, [1], "第一句"),
        _narrator(2, [2], "第二句"),
        _narrator(3, [3], "第三句"),
    ])
    from vagent.visual import render as render_mod

    def fake_estimate(subset, lang, config):
        return float(sum({1: 3.0, 2: 10.0, 3: 10.0}[s.id] for s in subset.sentences))

    monkeypatch.setattr(render_mod, "estimate_seconds", fake_estimate)
    sub, subset, estimated = render_mod.sample_plan(plan, script, configmod.load(), seconds=20.0)
    assert [shot.id for shot in sub.shots] == [2, 3]
    assert [sentence.id for sentence in subset.sentences] == [2, 3]
    assert estimated == 20.0


def test_sample_plan_prefers_component_variety(monkeypatch):
    script = parse.split("第一句。第二句。第三句。第四句。")
    plan = VisualPlan(shots=[
        PlanShot(id=1, sentences=[1], intent="a", component="dialogue", content={}),
        PlanShot(id=2, sentences=[2], intent="b", component="dialogue", content={}),
        PlanShot(id=3, sentences=[3], intent="c", component="narrator", content={}),
        PlanShot(id=4, sentences=[4], intent="d", component="timeline", content={}),
    ])
    from vagent.visual import render as render_mod

    def fake_estimate(subset, lang, config):
        return float(sum({1: 10.0, 2: 10.0, 3: 1.0, 4: 9.0}[s.id] for s in subset.sentences))

    monkeypatch.setattr(render_mod, "estimate_seconds", fake_estimate)
    sub, _, _ = render_mod.sample_plan(plan, script, configmod.load(), seconds=20.0)
    assert [shot.id for shot in sub.shots] == [2, 3, 4]


def test_write_plan_keeps_numbered_narration(tmp_path):
    script = parse.split("第一句。第二句。")
    plan = VisualPlan(shots=[_narrator(1, [1, 2], "第一句")])
    path = tmp_path / "visual_plan.json"
    write_plan(path, plan, script)
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["narration"] == [{"id": 1, "text": "第一句。"}, {"id": 2, "text": "第二句。"}]
    assert data["plan"]["shots"][0]["sentences"] == [1, 2]


def test_catalog_offers_the_four_components_and_continue():
    text = catalog()
    for name in ("narrator", "dialogue", "compare_cards", "timeline", "continue"):
        assert name in text
