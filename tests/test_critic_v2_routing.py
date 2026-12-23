"""Independent tests for the local HAVE routing policy."""
from collections import Counter
from copy import deepcopy

import pytest

from vagent.qa.v2.routing import select_checks


BASE = {1, 2, 8, 22, 23, 24}
SPEECH = {6, 7, 9, 10}


def chosen(rows):
    return {r["dimension_id"] for r in rows if r["selected"]}


def test_complete_catalog_and_conditional_applicability():
    rows = select_checks({}, {})
    assert [r["dimension_id"] for r in rows] == list(range(1, 26))
    assert len({r["name"] for r in rows}) == 25
    assert Counter(r["domain"] for r in rows) == {
        "video_quality": 5, "audio_quality": 5,
        "audio_video_consistency": 11, "condition_consistency": 4,
    }
    assert chosen(rows) == BASE
    assert all(r["reason"] and bool(r["required_by"]) == r["selected"] for r in rows)
    assert all(r["applicability"] == "unknown" for r in rows if not r["selected"])


def test_wordless_animation_keeps_mandatory_actions_and_single_click():
    intent = dict(text=True, speech=False, action=True, human=False,
                  sfx=True, timed_event=True, multi_shot=True, style=True)
    missing = dict(audio=False, action=False, timed_event=False, multi_shot=False)
    originals = deepcopy((intent, missing))
    rows = select_checks(intent, missing)
    assert chosen(rows) == BASE | {12, 19, 20, 21, 25}
    for row in rows:
        if row["dimension_id"] in SPEECH | {4, 5, 18}:
            assert row["applicability"] == "not_applicable"
    assert "intent.timed_event" in rows[18]["required_by"]
    assert (intent, missing) == originals


def test_missing_dialogue_and_voiceover_have_different_obligations():
    missing = {"speech": False, "audio": False, "visible_speaker": False}
    assert chosen(select_checks({"speech": True, "visible_speaker": True}, missing)) == BASE | SPEECH | {18}
    voiceover = select_checks({"speech": True, "visible_speaker": False}, {"human": True})
    assert chosen(voiceover) == BASE | SPEECH | {4}
    assert voiceover[17]["applicability"] == "not_applicable"


def test_unexpected_speech_on_wordless_film_cannot_cancel_prohibition():
    rules = {"speech": False, "forbid_speech": True, "audio": False}
    rows = select_checks(rules, {"speech": True, "visible_speaker": True})
    assert chosen(rows) == BASE | SPEECH | {18}
    assert "intent.forbid_speech" in rows[22]["required_by"]
    assert "signals.speech" in rows[9]["required_by"]


def test_reference_video_missing_brief_and_intentional_silence():
    assert chosen(select_checks({"text": False}, {"speech": True})) == {1, 2, 8} | SPEECH
    assert chosen(select_checks({"audio": False}, {"audio": False})) == BASE - {8}
    assert chosen(select_checks({"text": True}, {"audio": False})) == BASE


@pytest.mark.parametrize(("tag", "dim"), [
    ("background", 3), ("human", 4), ("clothes", 5), ("subject", 11),
    ("action", 12), ("scene_audio", 13), ("causality", 14), ("scale", 15),
    ("spatial", 16), ("atmosphere", 17), ("timed_event", 19),
    ("multi_shot", 20), ("sfx", 21),
])
def test_positive_evidence_from_either_source_is_additive(tag, dim):
    positive = {tag: True}
    negative = {tag: False}
    for left, right in ((positive, negative), (negative, positive)):
        checks = select_checks(left, right)
        assert chosen(checks) == BASE | {dim}
        assert checks[dim - 1]["applicability"] == "applicable"
    assert dim not in chosen(select_checks(negative, negative))


def test_frozen_recheck_ids_survive_candidate_losing_its_visible_signals():
    previous = chosen(select_checks({"speech": False}, {"action": True, "timed_event": True}))
    rules = {"speech": False, "action": False}
    observed = {"action": False, "timed_event": None, "sfx": True}
    checks = select_checks(rules, observed, required=iter([*previous, 19]))
    assert chosen(checks) == previous | {21}
    assert checks[18]["required_by"] == ["required"]
    assert checks == select_checks(rules, observed, required=previous)


@pytest.mark.parametrize(("intent", "signals"), [
    ({"speech": True, "forbid_speech": True}, {}),
    ({"human": False, "clothes": True}, {}),
    ({"speech": False, "visible_speaker": True}, {}),
    ({}, {"speech": True, "audio": False}),
    ({"audio": False, "sfx": True}, {}),
    ({"style": "no"}, {}), ({}, {"speech": 1}),
    ({"unknown_tag": True}, {}), ({}, {"style": True}),
    ({}, {"model_available": False}), ([], {}),
])
def test_malformed_or_inconsistent_source_is_rejected(intent, signals):
    with pytest.raises(ValueError):
        select_checks(intent, signals)


@pytest.mark.parametrize("required", [[True], [0], [26], [19.0], ["12"], "18", None, 9])
def test_bad_mandatory_ids_rejected(required):
    with pytest.raises(ValueError):
        select_checks({}, {}, required=required)
