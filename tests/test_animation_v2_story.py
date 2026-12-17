import json
from pathlib import Path
import pytest
from vagent.animation.v2.project import EXAMPLES, Board
from vagent.animation.v2.story import analyze, direct


def test_explain_ambiguity_and_preserve_direction():
    rules = json.loads((EXAMPLES / "direction.json").read_text())
    script = "啾啾失落，卷卷惊讶。"
    row = analyze(script, rules)
    assert row["ambiguous"] and set(row["evidence"]) == {"sad", "surprised"}
    assert set(row["roles"]) == {"squirrel", "duck"}
    assert analyze("camera", rules)["emotion"] == "neutral"
    assert analyze("Pip smiles", rules)["emotion"] == "happy"
    scene = dict(id=1, start=0, end=1, visual=script, emotion="guilty")
    out = direct(script, [scene], rules, dict(presets={"guilty": {}}))
    assert out["shots"][0]["directed_emotion"] == "guilty"
    with pytest.raises(ValueError):
        direct(script, [scene], rules, dict(presets={}))


def test_clock_guards():
    scene = dict(id=1, start=0, end=1, visual="look", sound="bell")
    args = dict(
        title="test", frames=30, asset_lock="a" * 64, shots=[scene], movie="demo.mp4", recipe="scene.yaml"
    )
    assert Board(**args).fps == 30
    for bad in [dict(frames=29), dict(movie="../bad.mp4"), dict(shots=[scene, scene])]:
        with pytest.raises(ValueError):
            Board(**(args | bad))
