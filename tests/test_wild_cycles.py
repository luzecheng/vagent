"""Offline tests: the animation clock and renderer boundary do not need Metal or paid TTS."""

from pathlib import Path
import json
import numpy as np
import pytest

from vagent.animation import render, wild, wild_score
from vagent.animation.cycles_wild import frames, finish, river
from vagent.animation.family import read_board

BOARD = Path(__file__).resolve().parents[1] / "examples/animation/wildheart/01.json"


def example():
    return dict(
        fps=30,
        frames=45,
        lines=[
            dict(start=0.04, until=0.23, action="drink"),
            dict(start=0.23, until=0.51, action="run"),
            dict(start=0.51, until=1.5, action="howl"),
        ],
    )


def test_frame_cuts_are_not_held_across_shots():
    p = example()
    indices = list(frames.exposure(p))
    assert [k for i, n in indices for k in range(i, i + n)] == list(range(45))
    assert (6, 1) in indices and (7, 1) in indices and (16, 2) in indices
    assert all((i, 1) in indices for i in range(7, 16))


def test_reuse_requires_matching_plan_and_sampling(tmp_path, monkeypatch):
    plan = example()
    monkeypatch.setenv("WILD_SAMPLES", "3")
    k = frames.folder(tmp_path, plan)
    assert k == frames.folder(tmp_path, json.loads(json.dumps(plan)))
    monkeypatch.setenv("WILD_SAMPLES", "9")
    assert k != frames.folder(tmp_path, plan)
    monkeypatch.setenv("WILD_SAMPLES", "3")
    plan["lines"][1]["action"] = "walk"
    assert k != frames.folder(tmp_path, plan)


def test_flux_and_advection():
    h = np.array([[1.0, 0.25, -0.5]], "f")
    assert np.allclose(river.flux(h, h, 2), [[-0.5, -0.125, 0.25 + river.G / 2]])
    f = np.broadcast_to(h, (4, 3, 3))
    assert np.isfinite(river.flux(f, 0 * f, 1)).all()
    field = np.zeros(river.X.shape)
    field[0, 0] = 7
    assert river.sample(field, -100, -100) == 7


def test_preview_webgl_render_cycles(tmp_path, monkeypatch):
    board = read_board(BOARD.read_bytes())
    build = tmp_path / "build"
    build.mkdir()
    order = []
    plan = {"duration": 10}
    monkeypatch.setattr(wild, "prepare", lambda *_: plan)
    monkeypatch.setattr(wild_score, "mix", lambda *_: None)
    monkeypatch.setattr(render, "_preview", lambda *_: order.append("three") or [0.5])
    monkeypatch.setattr(render, "_webgl", lambda *_, **kw: pytest.fail("Unexpected WebGL final"))
    monkeypatch.setattr(
        finish, "render_stage", lambda *_: (order.append("cycles") or [0.5], {"renderer": "Cycles"})
    )
    monkeypatch.setattr(render, "_first_frame", lambda _, cover: cover.touch())
    monkeypatch.setattr(render, "_mux", lambda _, audio, cover, out, board: out.touch())
    monkeypatch.setattr(render, "verify", lambda *_: {})
    monkeypatch.setattr(wild, "inspect_cut", lambda *_: {"checked": True})
    monkeypatch.setattr(render, "subtitles", lambda _: "")
    render.produce(board, tmp_path, preview=True)
    assert order == ["three"]
    render.produce(board, tmp_path)
    assert order == ["three", "cycles"]
    review = json.loads((tmp_path / "review.json").read_text())
    assert review == {"production": {"renderer": "Cycles"}, "checked": True}
