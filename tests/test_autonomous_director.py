from __future__ import annotations

import ast
from pathlib import Path

from vagent.episode.director import (
    _align_supplied_en_script,
    generate_manim_sky_script,
    plan_six_acts,
)


def _sample_long_zh_timeline() -> dict:
    return {
        "duration": 108.0,
        "cover": {"title": "不要排场，要实用"},
        "shots": [
            {"id": 1, "start": 0.0, "end": 12.0, "subs": [{"start": 1.6, "end": 11.2, "text": "当你不再需要通过消费证明自己，就会发现真实需求的满足成本比想象低得多。"}]},
            {"id": 2, "start": 12.0, "end": 26.0, "subs": [{"start": 12.3, "end": 25.0, "text": "比如一辆二十万元的汽车已经满足出行，但为了显得更有身份，你可能花五十万元买车。"}]},
            {"id": 3, "start": 26.0, "end": 42.0, "subs": [{"start": 26.4, "end": 41.0, "text": "追求排场往往是虚荣的表现，当你追求实用时消费标准由真实需求决定，追求虚荣时由他人眼光决定。"}]},
            {"id": 4, "start": 42.0, "end": 58.0, "subs": [{"start": 42.4, "end": 57.0, "text": "为了维持排场你需要赚更多的钱，不得不投入更多时间和精力，甚至失去了真正享受生活的时间。"}]},
            {"id": 5, "start": 58.0, "end": 74.0, "subs": [{"start": 58.4, "end": 73.0, "text": "虚荣真正昂贵的地方，是让你付出更多的人生时间，去维持别人眼中的自己。"}]},
            {"id": 6, "start": 74.0, "end": 92.0, "subs": [{"start": 74.4, "end": 91.0, "text": "每次消费之前不妨问自己一个问题：把钱花在真正改善生活的地方，把时间投入学习和热爱。"}]},
            {"id": 7, "start": 92.0, "end": 108.0, "subs": [{"start": 92.4, "end": 106.5, "text": "生活追求实用，精神追求丰富，人生追求自由。不必花费自己的人生，去维护别人眼中的人生。"}]},
        ],
    }


def test_plan_six_acts_non_repeating_and_extracts_real_numbers():
    tl = _sample_long_zh_timeline()
    acts = plan_six_acts(tl, lang="zh", title="不要排场，要实用")
    assert 5 <= len(acts) <= 6
    builders = [a["builder"] for a in acts]
    # Every act gets its own distinct manim_kit visual metaphor (zero monotony!)
    assert len(builders) == len(set(builders))
    assert builders[0] == "cursor_correction"
    assert builders[-1] == "spotlight_quote"
    assert "compare_gauges" in builders
    gauge_act = next(a for a in acts if a["builder"] == "compare_gauges")
    assert gauge_act["nums"] is not None
    assert "二十万元" in gauge_act["nums"][0]
    assert "五十万元" in gauge_act["nums"][1]


def test_generate_manim_sky_script_ast_valid_bilingual(tmp_path: Path):
    tl_zh = _sample_long_zh_timeline()
    res_zh = generate_manim_sky_script(tmp_path, tl_zh, lang="zh", title="不要排场，要实用")
    src_zh = Path(res_zh["path"]).read_text(encoding="utf-8")
    ast.parse(src_zh)
    assert "class SkyExplainFull(SkyStageScene):" in src_zh
    assert "build_cursor_correction(" in src_zh
    assert "build_compare_gauges(" in src_zh
    assert "build_spotlight_quote(" in src_zh

    tl_en = {
        "duration": 96.0,
        "shots": [
            {"id": 1, "start": 0.0, "end": 16.0, "subs": [{"start": 1.6, "end": 15.0, "text": "Once you stop buying to prove yourself, real needs cost far less."}]},
            {"id": 2, "start": 16.0, "end": 34.0, "subs": [{"start": 16.5, "end": 33.0, "text": "A $20k car covers your commute, yet for status you spend $50k instead."}]},
            {"id": 3, "start": 34.0, "end": 54.0, "subs": [{"start": 34.5, "end": 53.0, "text": "The real cost of vanity is hidden beneath appearances: your time and freedom."}]},
            {"id": 4, "start": 54.0, "end": 76.0, "subs": [{"start": 54.5, "end": 75.0, "text": "Before you buy anything, ask yourself one simple rule and focus on utility."}]},
            {"id": 5, "start": 76.0, "end": 96.0, "subs": [{"start": 76.5, "end": 94.0, "text": "Don't spend your own life maintaining the life inside someone else's eyes."}]},
        ],
    }
    res_en = generate_manim_sky_script(tmp_path, tl_en, lang="en", title="Skip the Status, Choose Utility")
    src_en = Path(res_en["path"]).read_text(encoding="utf-8")
    ast.parse(src_en)
    assert "class SkyExplainFull(SkyStageScene):" in src_en


def test_align_supplied_en_script_preserves_all_sentences():
    zh_shots = [
        {"id": 1, "narration": "第一段中文内容比较长一些用来测试比例分配。"},
        {"id": 2, "narration": "第二段中文内容。"},
        {"id": 3, "narration": "第三段中文收尾金句。"},
    ]
    en_raw = "# Skip Status\n\nSentence one is here. Sentence two follows.\n\nSentence three lands here.\n\nFinal takeaway lands strong."
    pack = _align_supplied_en_script(en_raw, zh_shots)
    assert pack["title_en"] == "Skip Status"
    assert len(pack["shots"]) == 3
    joined = " ".join(s["narration_en"] for s in pack["shots"])
    assert "Sentence one" in joined
    assert "Final takeaway" in joined
