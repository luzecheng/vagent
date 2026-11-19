from vagent.qa.critic import _similarity, _subtitle_findings, markdown
import numpy as np


def test_subtitle_checker_reports_out_of_range_with_source_text():
    findings = _subtitle_findings(
        [{"source_text": "一句旁白", "subs": [{"start": 1, "end": 3, "text": "字幕"}]}],
        2.0,
    )
    assert len(findings) == 1
    assert findings[0].category == "subtitle_timing"
    assert findings[0].source_text == "一句旁白"
    assert findings[0].status == "verified"


def test_frame_similarity_is_a_signal_not_a_semantic_claim():
    assert _similarity(np.zeros((2, 2)), np.zeros((2, 2))) == 1.0
    assert _similarity(np.zeros((2, 2)), np.ones((2, 2))) == 0.0


def test_markdown_mentions_unknown_multimodal_judgement():
    report = {
        "video": "clip.mp4", "language": "zh", "findings": [],
        "unverified_judgments": [{"shot_id": 1, "category": "visual_semantics",
                                  "evidence": "未调用视觉模型"}],
        "limitations": ["仅作测试"],
    }
    text = markdown(report)
    assert "未验证的多模态判断" in text
    assert "未调用视觉模型" in text
