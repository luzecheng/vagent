from copy import deepcopy
import json
from pathlib import Path

import pytest
import numpy as np
import soundfile as sf
from vagent.animation.v2.cache import save
from vagent.animation.v2.experiments import preset
from vagent.animation.v2.rhythm import rebound, load_yaml
from vagent.animation.v2.film import compile_edit, mix_release, validate_measures


def _inputs(root):
    role = []
    for shot in preset(root, "intents.json"):
        role.append(dict(actors={shot["lead"]: shot["emotion"], **shot.get("other", {})}))
    return [
        load_yaml(root, "film.yaml"),
        rebound(root),
        preset(root, "performance.json"),
        preset(root, "physics.json"),
        role,
    ]


def test_edit_respects_original_print_and_hero_clocks(tmp_path):
    parts = compile_edit(*_inputs(tmp_path))
    assert [f for part in parts for f in range(part["start"], part["end"])] == list(range(1800))
    assert parts[-1]["scene"]["adapter"] == "print" and parts[-1]["start"] == 1634
    assert sum(p["end"] - p["start"] for p in parts if p["id"] in ["original", "print"]) == 1035
    assert [(p["start"], p["end"]) for p in parts if p["id"] == "hero"] == [(210, 480)]
    assert all(
        m["emotion"] == m["intent"]
        for item in parts
        for m in item["scene"].get("motion", {}).get("acting", [])
    )


@pytest.mark.parametrize("bad", ["print", "overlap", "order", "feet", "dupe", "bad_preview", "short"])
def test_invalid_edit_fails_before_render(tmp_path, bad):
    args = _inputs(tmp_path)
    r, hero = args[:2]
    if bad == "print":
        r["print_start"] = 1635
    if bad == "overlap":
        r["shots"][0]["range"] = [430, 634]
    if bad == "order":
        r["hero"] = [480, 210]
    if bad == "feet":
        r["shots"][1]["steps"]["squirrel"][0]["R"] = [320, 321]
    if bad == "dupe":
        r["shots"].append(deepcopy(r["shots"][0]))
    if bad == "bad_preview":
        r["shots"][0]["preview"] = [0]
    if bad == "short":
        hero["frames"] -= 1
    with pytest.raises(ValueError):
        compile_edit(*args)


def test_sound_replacement_does_not_change_surrounding_samples(tmp_path):
    a = tmp_path / "baseline/build"
    b = tmp_path / "build/slice"
    for directory in (a, b, tmp_path / "build/film"):
        directory.mkdir(parents=True)
    orig = np.linspace(-0.3, 0.4, 9600).reshape(4800, 2)
    sf.write(a / "mix.wav", orig, 48000, subtype="PCM_24")
    sf.write(b / "mix.wav", np.ones((1600, 2)) * 0.5, 48000, subtype="PCM_24")
    save(
        a / "sound.json",
        dict(cues=[dict(frame_0based=f, sample=f * 1600, asset="a", name="a") for f in range(3)]),
    )
    cues = [dict(frame=0, sound="b", sample=0)]
    save(b / "sound.json", dict(cues=cues))
    path, frames = mix_release(tmp_path, dict(hero=[1, 2], frames=3), dict(plan=dict(audio=cues)))
    reference = sf.read(a / "mix.wav")[0]
    data = sf.read(path)[0]
    assert len(data) == 4800 and frames == [0, 1, 2]
    assert np.array_equal(data[:1600], reference[:1600]) and np.array_equal(data[3200:], reference[3200:])
    assert data[2400, 0] == 0.5
    with pytest.raises(ValueError):
        mix_release(tmp_path, dict(hero=[1, 2], frames=3), dict(plan=dict(audio=[])))


def test_edit_rejects_missed_vane_hit():
    rig = dict(planted_slips=[], annotation_mismatches=[], head_intersections=[], no_tooth_overlap=[])
    data = dict(rig=rig, main_surface_contacts=55, expected_contacts=56, wrist_max_mm=0.1)
    with pytest.raises(ValueError):
        validate_measures({"wet": data})
    validate_measures({"wet": data | {"main_surface_contacts": 56}})
