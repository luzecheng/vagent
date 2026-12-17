"""Acting tracks are independent of Blender's frame traversal order."""
from __future__ import annotations

import json
from pathlib import Path
import random

import pytest

from vagent.animation.v2.performance import BOUNDS, CHANNELS, blend, gaze, sample


SOURCE = Path(__file__).resolve().parents[1] / "examples/animation/curly-v2/performance.json"
CONFIG = json.loads(SOURCE.read_text(encoding="utf-8"))
ORDER = "neutral happy proud confused suspicious surprised shocked angry frustrated embarrassed sad guilty curious determined relieved".split()


def test_reel_covers_15_distinct_performances_with_finite_channels():
    assert CONFIG["order"] == ORDER
    assert set(CONFIG["presets"]) == set(ORDER)
    assert len(set(p["label"] for p in CONFIG["presets"].values())) == 15
    assert len(ORDER) * CONFIG["demo"]["frames_each"] == 450
    signatures = set()
    for index, emotion in enumerate(ORDER):
        first = index * 30
        for frame in range(first, first+30):
            state = sample(CONFIG, emotion, frame, start=first, duration=30)
            assert all(BOUNDS[k][1] <= v <= BOUNDS[k][2] for k,v in state["values"].items())
            assert set(state["weights"]) == set(CHANNELS)
            assert set(state["values"]) == set(BOUNDS)
        values = sample(CONFIG, emotion, 15, micro=False)["values"]
        signatures.add(tuple(values.values()))
    assert len(signatures) == 15


def test_per_part_delays_and_release_can_be_changed_per_cue():
    delays = {"eyes": 2, "brows": 4, "mouth": 6, "head": 7, "body": 8, "tail": 12}
    def weights(frame, stagger=delays):
        return sample(CONFIG, "shocked", frame, start=17, delays=stagger, transition=4,
                      release=6, duration=24, intensity=.73)["weights"]
    for group, delay in delays.items():
        begin = 17+delay
        assert weights(begin-1)[group] == 0.
        assert 0 < weights(begin)[group] < weights(begin+1)[group] < .73
        assert weights(begin+3)[group] == pytest.approx(.73)
        assert weights(begin+17)[group] == pytest.approx(.73)
        assert .73 > weights(begin+19)[group] > weights(begin+23)[group] > 0
        assert weights(begin+24)[group] == 0.
    assert weights(17, {"tail":0, "eyes":8})["tail"] > 0
    assert weights(17, {"tail":0, "eyes":8})["eyes"] == 0
    assert sample(CONFIG,"shocked",0)["weights"] == {key:1. for key in CHANNELS}


def test_blend_keeps_untriggered_looker_and_hand_authored_expression():
    base = sample(CONFIG, "happy", 2, micro=False)
    layer = sample(CONFIG, "angry", 2, delays={"eyes":4}, intensity=.25, micro=False)
    state = blend(base, layer)
    assert state["values"]["pupil"] == base["values"]["pupil"]
    assert state["values"]["clench"] == pytest.approx(.25)
    assert state["values"]["smile"] == pytest.approx(.75-.86*.25)
    assert state["weights"]["mouth"] == 1.
    assert blend(base, sample(CONFIG,"shocked",2,intensity=0))["values"] == base["values"]


def test_look_transfer_and_manual_eyeball_controls():
    a, b = (0, -.4, .4), (.2, -.1, .6)
    assert gaze(a,b,5,6,4) == a
    assert gaze(a,b,7,6,4) == pytest.approx((.1,-.25,.5))
    assert gaze(a,b,9,6,4) == pytest.approx(b)
    assert gaze(a,b,6,6,0) == pytest.approx(b)
    with pytest.raises(ValueError):
        gaze(a,b[:2],6,6,4)
    v = sample(CONFIG, "neutral", 12, overrides={"cross":1., "lid_l":.19, "lid_r":.66})["values"]
    assert (v["cross"],v["lid_l"],v["lid_r"]) == (1.,.19,.66)
    assert sample(CONFIG,"suspicious",12)["values"]["yaw"] > 0


def test_random_access_gestures_micro_movement_and_blink():
    gestures = [{"type":"turn","frames":30,"amount":.45},
                {"type":"shake","frames":20,"amount":.22,"at":35}]
    def get(f):
        return sample(CONFIG,"neutral",f,gestures=gestures,phase=.03)["values"]
    expected = [get(f) for f in range(240)]
    shuffled = list(range(len(expected)))
    random.Random(9).shuffle(shuffled)
    assert all(get(f) == expected[f] for f in shuffled)
    assert expected[2]["turn"] < 0
    assert expected[10]["turn"] > .45
    assert expected[30]["turn"] == 0.
    assert expected[40]["turn"] > 0 > expected[50]["turn"]
    assert 1 <= sum(v["blink"] > .80 for v in expected) <= 7
    for key in ("bob","sway","side"):
        assert min(v[key] for v in expected) < 0 < max(v[key] for v in expected)
    stable = sample(CONFIG,"neutral",1,micro=False,gestures=[])
    assert stable == sample(CONFIG,"neutral",219,micro=False,gestures=[])


@pytest.mark.parametrize("options", [
    {"frame": -1}, {"frame": 1.5}, {"delays":{"eyes": -1}}, {"delays":{"eyse": 2}},
    {"intensity":float("nan")}, {"intensity":1.1}, {"duration":0},
    {"duration":7,"release":4,"transition":4}, {"release":5},
    {"overrides":{"not_a_channel":.7}}, {"overrides":{"pupil":5.}},
    {"gestures":[{"type":"typo"}]}, {"fps":0}, {"emotion":"missing"},
])
def test_reject_unusable_tracks(options):
    with pytest.raises(ValueError):
        sample(CONFIG, **({"emotion":"happy","frame":15} | options))

