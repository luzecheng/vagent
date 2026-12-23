import shutil

import pytest

from tools.critic_v2_benchmark import (
    KINDS, VARIANTS, contract, label, predict, render, score,
)
from vagent.qa.v2.events import Intent, evaluate
from vagent.qa.v2.media import decode, frame_signals


def test_balanced_case_matrix_frozen_per_family():
    assert len(KINDS) == 8
    for kind in KINDS:
        for family in (0, 1):
            intent = Intent.model_validate(contract(kind, family))
            rules = intent.events + intent.relations
            assert sum(rule.id == "target" for rule in rules) == 1
            assert [label(kind, family, v)["defective"] for v in VARIANTS] == [False, True, False]
            assert label(kind, family, "fault")["first_changed_frame"] is not None


def decision(verdict, onset=24):
    return dict(event_id="target", category="action", type="missing_action",
                verdict=verdict, start_frame=onset)


def test_separate_frozen_prediction_and_target_verdict():
    fixed = {"id": decision("fail", 27)}
    correct = score({"id": label("missing_action", 0, "fault")}, fixed)
    assert correct["accuracy"] == correct["recall"] == 1
    assert correct["onset_mae_frames"] == 3 and correct["onset_mae_ms"] == 125
    flipped = score({"id": label("missing_action", 0, "legal")}, fixed)
    assert flipped["accuracy"] == 0 and flipped["false_positive_rate"] == 1
    assert flipped["recall"] is None and flipped["onset_mae_ms"] is None
    assert fixed == {"id": decision("fail", 27)}


def test_abstention_wrong_type_and_damage_do_not_count_as_correct():
    types = ["fault", "fault", "fault", "normal", "legal", "legal"]
    gold = {i: label("missing_action", 0, variant) for i, variant in enumerate(types)}
    broken = predict({"checks": [decision("pass"), {"category": "technical", "verdict": "fail"}]})
    predictions = {
        0: decision("fail"), 1: decision("unknown"), 2: decision("pass"),
        3: broken, 4: decision("pass"), 5: dict(decision("pass"), type="prop_loss"),
    }
    result = score(gold, predictions)
    assert result["tp"] == result["tn"] == result["fn"] == 1
    assert result["errors"] == 1 and result["abstained"] == 3
    assert result["coverage"] == result["recall"] == 0.5
    assert result["end_to_end_recall"] == result["accuracy_all"] == 1 / 3
    assert result["accuracy"] == 2 / 3 and result["precision"] == 1
    assert score(gold, {})["accuracy"] is None
    assert predict({"checks": [decision("pass"), decision("fail")]})["verdict"] == "unknown"
    with pytest.raises(ValueError):
        score({}, predictions)


@pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="Requires FFmpeg")
@pytest.mark.parametrize("kind", KINDS)
def test_decoded_fault_and_difficult_control(tmp_path, kind):
    for variant in ("fault", "legal"):
        video = tmp_path / (variant + ".mp4")
        render(video, kind, 1, variant)
        media = decode(video)
        intent = Intent.model_validate(contract(kind, 1))
        _, checks = evaluate(intent, [], frame_signals(media), media)
        target = predict({"checks": checks})
        assert target["verdict"] == ("fail" if variant == "fault" else "pass")
        if variant == "fault":
            assert target["start_frame"] == label(kind, 1, variant)["start_frame"]
