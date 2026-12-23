"""Independent examples for the portable, GPU-free Metal scene evaluator."""
import json
from pathlib import Path

import pytest

from vagent.animation.metal import scene


def story(**shot):
    return {"format": "vagent.metal/1", "engine": "metal", "title": "Transit",
            "shots": [{"id": "one", "frames": 5, "objects": [{"kind": "box"}], **shot}]}


def test_shot_boundaries_and_proxy_preserve_time():
    doc = story(frames=48)
    doc["shots"].append({"id": "two", "frames": 72, "objects": [
        {"kind": "sphere", "keyframes": [{"frame": 71, "position": [71, 0, 0]}]}
    ]})
    board = scene.validate(doc)
    assert board == scene.validate(json.loads(json.dumps(board)))
    assert scene.plan(board) == {"profile": {"width": 1280, "height": 720, "fps": 30},
                                 "frames": 120, "samples": list(range(120))}
    assert scene.frame(board, 47)["objects"][0]["kind"] == "box"
    assert scene.frame(board, 48)["objects"][0]["kind"] == "sphere"
    assert scene.frame(board, 48)["objects"][0]["position"] == [0, 0, 0]
    last = scene.frame(board, 119)
    assert last["objects"][0]["position"] == [71, 0, 0]
    assert scene.frame(board, 119, preview=True) == {**last, "width": 640, "height": 360}
    for n in [-1, 120, True, 2.5]:
        with pytest.raises(ValueError):
            scene.frame(board, n)


def test_keyframes_are_independent_and_sparse():
    doc = story(
        camera={"keyframes": [{"frame": 0, "width": 4}, {"frame": 4, "width": 8, "ease": "smooth"}]},
        light={"power": 2, "keyframes": [{"frame": 2, "power": 8, "ease": "hold"}]},
        objects=[{"kind": "glass", "color": "#000000", "keyframes": [
            {"frame": 1, "rotation": [1, 2, 3]},
            {"frame": 4, "position": [4, 8, 12], "color": "#ffffff"}
        ]}])
    board = scene.validate(doc)
    first, mid = scene.frame(board, 1), scene.frame(board, 2)
    assert first["camera"]["width"] == pytest.approx(4.625)
    assert (first["light"]["power"], mid["light"]["power"]) == (2, 8)
    item = mid["objects"][0]
    assert item["position"] == [2, 4, 6]
    assert item["rotation"] == [1, 2, 3]
    assert item["color"].lower() == "#808080"
    assert set(item) == {"position", "rotation", "size", "kind", "color", "metallic", "emission", "opacity"}
    assert set(first["camera"]) == {"eye", "target", "width", "tilt", "dof"}
    assert set(first["light"]) == {"key", "power", "lamp", "warmth", "fog", "sky", "exposure"}
    assert "position" not in doc["shots"][0]["objects"][0]


def test_ring_repetition_and_stagger():
    board = scene.validate(story(objects=[{
        "kind": "sphere", "repeat": {"count": 4, "radius": 2, "delay": 1, "turn": [0, 1, 0]},
        "keyframes": [{"frame": 4, "position": [0, 4, 0]}],
    }]))
    items = scene.frame(board, 2)["objects"]
    assert len(items) == 4
    for item, want in zip(items, [[2, 2, 0], [0, 1, 2], [-2, 0, 0], [0, 0, -2]]):
        assert item["position"] == pytest.approx(want)
    assert items[3]["rotation"] == [0, 3, 0]


@pytest.mark.parametrize("patch", [
    {"frames": 0}, {"frames": True}, {"id": "../bad"}, {"id": ""}, {"word": "typo"},
    {"camera": {"width": "6"}}, {"camera": {"target": [0, 1, 6]}},
    {"light": {"key": [0, 0, 0]}}, {"light": {"warmth": float("nan")}},
    {"objects": [{"kind": "sphere", "size": [1, -2, 1]}]},
    {"objects": [{"kind": "sphere", "position": [0, 1]}]},
    {"objects": [{"kind": "box", "color": "#eeee"}]},
    {"objects": [{"kind": "glass", "repeat": {"count": 4097}}]},
    {"objects": [{"kind": "box", "repeat": {"count": 3000}}, {"kind": "box", "repeat": {"count": 2000}}]},
    {"objects": [{"kind": "glass", "keyframes": [{"frame": 1, "kind": "shadow"}]}]},
    {"objects": [{"kind": "circle"}]},
    {"camera": {"keyframes": [{"frame": 5, "width": 2}]}},
    {"camera": {"keyframes": [{"frame": 2, "width": 2}, {"frame": 2, "width": 3}]}},
    {"light": {"keyframes": [{"frame": 1, "exposur": .9}]}},
    {"light": {"keyframes": [{"frame": 1, "power": float("inf")}]}},
    {"camera": {"keyframes": [{"frame": 1, "width": 6, "ease": "spring"}]}},
])
def test_invalid_shot(patch):
    with pytest.raises(ValueError):
        scene.validate(story(**patch))


@pytest.mark.parametrize("patch", [
    {"format": "vagent.cinema.episode/1"}, {"engine": "blender"}, {"lang": "jpn"},
    {"width": 130}, {"height": 4097}, {"fps": 26}, {"fps": 30.0}, {"fps": True},
    {"shots": []}, {"shots": story()["shots"] * 2}, {"shots": story(frames=1000001)["shots"]},
])
def test_invalid_board(patch):
    with pytest.raises(ValueError):
        scene.validate({**story(), **patch})


def test_degenerate_direction_detected_even_between_valid_keys():
    doc = story(light={"key": [0, 1, 0], "keyframes": [{"frame": 4, "key": [0, -1, 0]}]})
    board = scene.validate(doc)
    assert scene.frame(board, 1)["light"]["key"] == [0, .5, 0]
    with pytest.raises(ValueError, match="one at frame 2"):
        scene.frame(board, 2)


def test_example_is_serializable_at_each_frame():
    board = scene.validate(json.loads(Path(scene.__file__).with_name("example.json").read_text()))
    assert [(s["id"], s["frames"]) for s in board["shots"]] == [("drop", 48), ("orbit", 72)]
    for n in range(120):
        data = scene.frame(board, n)
        assert data["frame"] == n and data["objects"]
        json.dumps(data, allow_nan=False)
