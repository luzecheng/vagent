from vagent.qa.eval import evaluate
from vagent.qa.semantic import UnavailableVisionAdapter, VisualRequest


def test_unavailable_vision_adapter_abstains():
    result = UnavailableVisionAdapter().judge(VisualRequest(1, 1.0, "旁白", "画面", {}, {}, []))
    assert result.status == "unknown"
    assert result.confidence == "unknown"


def test_evaluation_separates_abstention_from_accuracy():
    report = {
        "video": "x.mp4",
        "semantic_audit": {"render_judgments": [{"shot_id": 1, "status": "unknown"}],
                           "design_findings": []},
        "findings": [],
    }
    data = evaluate(report, {"name": "t", "cases": [{"shot_id": 1, "expected": "aligned"}],
                            "repetition_cases": []})
    assert data["render_semantics"]["coverage"] == 0
    assert data["render_semantics"]["accuracy_on_scored"] is None
