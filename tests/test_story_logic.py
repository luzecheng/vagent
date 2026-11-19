from types import SimpleNamespace

from vagent.story_logic import validate, validate_against_beats


def test_logic_contract_validates_actor_object_and_shot_references():
    plan = {
        "version": 1,
        "actors": {"ben": {}, "girl": {}},
        "objects": {"stick": {}},
        "shots": [{
            "id": 1,
            "actors": {"girl": {"relation": "ahead_of", "relative_to": "ben", "held_prop": "stick"}},
            "objects": {"stick": {"state": "in_hand", "owner": "girl"}},
            "events": [{"actor": "girl", "action": "pick_up", "object": "stick"}],
            "continuity": {},
        }],
    }
    assert validate(plan, {"shots": [{"id": 1}]}) == []


def test_logic_contract_catches_wrong_holder_and_non_walking_pair():
    plan = {
        "version": 1,
        "actors": {"ben": {}, "girl": {}},
        "objects": {"stick": {}},
        "shots": [{
            "id": 1,
            "actors": {
                "ben": {"moving": True},
                "girl": {"relation": "ahead_of", "relative_to": "ben", "held_prop": "stick", "moving": True},
            },
            "objects": {}, "events": [], "continuity": {"move_together": ["ben", "girl"]},
        }],
    }
    beats = SimpleNamespace(
        ACTORS={"ben": {"offset": 0}, "girl": {"offset": 0.2}}, PRIMARY_ACTOR="ben",
        BEATS={1: {"actions": [{"pose": "stand", "duration": 3}], "actors": {"girl": {"offset": -0.1}}}},
    )
    codes = {issue.code for issue in validate_against_beats(plan, beats)}
    assert {"LOGIC008", "LOGIC009", "LOGIC010"} <= codes
