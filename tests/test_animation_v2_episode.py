from pathlib import Path
import yaml
import pytest
from vagent.animation.v2.episode import timeline, evaluate
from vagent.animation.v2.rhythm import load_yaml


def test_new_guest_choreography_and_story(tmp_path):
    recipe, spec, labels = timeline(tmp_path)
    assert spec["frames"] == 240 and spec["shutter"] == 225
    assert labels[0][0] == 0 and labels[-1][0] == 199
    assert len(labels) == 7
    assert [b["intensity"] for b in spec["plan"]["beats"] if b["action"] == "raise_tripod"] == [0.55, 1]
    assert {
        "character.squirrel",
        "character.duck",
        "prop.camera",
        "prop.comb",
        "prop.stool",
        "environment.studio",
    } <= set(recipe["requires"])
    assert "长颈鹿" in (tmp_path / "build/guest/script_zh.txt").read_text()


@pytest.mark.parametrize("key", ["camera", "shutter", "steps", "cue"])
def test_reject_bad_scene(tmp_path, key):
    recipe = load_yaml(tmp_path, "guest.yaml")
    if key == "camera":
        recipe["cameras"].pop("tiny")
    if key == "shutter":
        recipe["comedy_sequence"]["beats"][-1]["sounds"].pop(1)
    if key == "steps":
        recipe["cast"]["extension_m"] = [0.3]
    if key == "cue":
        recipe["comedy_sequence"]["beats"][1]["id"] = "bad"
    path = tmp_path / "config/guest.yaml"
    path.parent.mkdir()
    path.write_text(yaml.safe_dump(recipe))
    with pytest.raises(ValueError):
        timeline(tmp_path)


def test_portrait_checks_include_both_clients_and_shutter():
    scene = dict(plan=dict(beats=[]), shutter=1)
    rows = [
        dict(
            signals=dict(
                guest=[0.2, 0.6, 1],
                snail=[0.4, 0.5, 2],
                camera=cam,
                button_error_mm=0.01,
                shutter=int(i == 1),
                extension=0.2,
                bend=1,
            )
        )
        for i, cam in enumerate(["tiny", "pair"])
    ]
    assert all(evaluate(rows, scene)["gates"].values())
    rows[1]["signals"]["snail"][0] = -1
    assert not evaluate(rows, scene)["gates"]["both_in_portrait"]
