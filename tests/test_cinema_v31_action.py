"""Scene-independent motion and episode-specific timing regression cases."""

from math import sin, pi, prod
import json
import pytest
from PIL import Image
from vagent.animation.cinema_v31 import motion as m
from vagent.animation.cinema_v31.optics import tracking_shutter
from vagent.animation.cinema_ep3 import story, action, finish, workflow
from vagent.animation.cinema_ep2.screening import write_page
from vagent.animation.v2.cache import save


def test_stride_locks_world_mark_then_changes_support():
    gait = m.Stride(period=0.2, step=0.25)
    for k in (-3, 0, 1, 6, 7):

        def foot(phase):
            return gait.pose((phase + k) * gait.period)["feet"][k % 2]

        assert foot(0.1) == foot(0.57)
        assert foot(0.1)[2]
        assert foot(1.0)[1] > 0.01 and not foot(1.0)[2]
        assert foot(2.1)[0] - foot(0.1)[0] == pytest.approx(0.5)
    assert m.Stride(step=-0.2).pose(0.6)["x"] < 0


@pytest.mark.parametrize("change", [{"period": 0}, {"lift": -1}, {"stance": 2}, {"step": float("inf")}])
def test_invalid_gait(change):
    with pytest.raises(ValueError):
        m.Stride(**change)


def test_ballistic_bounce():
    start, end = (0, 0, 0), (1, 0, 1)
    assert m.arc(0, 0, 1, start, end, 0.4) == start
    assert m.arc(1, 0, 1, start, end, 0.4) == end
    assert m.arc(0.5, 0, 1, start, end, 0.4) == (0.5, 0, 0.9)
    incoming = (-3, 1, 2)
    reflected = m.reflect(incoming, (2, 0, 0), 0.7, 0.1)
    assert reflected == pytest.approx((2.1, 0.9, 1.8))
    assert m.reflect(reflected, (2, 0, 0)) == reflected
    assert m.flight(5, 5, start, reflected) == start
    with pytest.raises(ValueError):
        m.reflect(incoming, (0, 0, 0))


def test_volume_follow_through_settle():
    assert prod(m.squash(0.6)) == pytest.approx(1.0)
    assert m.ring(0, 0.1) == 0
    assert abs(m.ring(0.19, 0.1)) > 0.5
    assert abs(m.ring(1.7, 0.1)) < 0.001
    assert m.kick(0, [(0.1, 0.3)]) == 0


def test_shots_are_frame_exact_and_seekable():
    assert len(story.SHOTS) == 44
    for t, name, _ in story.SHOTS:
        assert int(t * 24) == t * 24
        assert story.cut(t) == (name, 0)
    assert [story.cut(n / 24)[0] for n in story.FLASHES] == ["strongman", "print", "hero"]
    a = story.plan()["action"]
    for n in range(1440):
        sample = action.trajectory(n / 24, a)
        assert sample["scale"] > 0.2
        assert sample["z"] >= 0
    assert action.trajectory(32.67, a)["jam"] == 1
    assert action.trajectory(33.15, a)["jam"] == 0
    assert action.trajectory(33.2, a)["x"] > action.trajectory(33, a)["x"]
    assert action.trajectory(19.5, a)["x"] == pytest.approx(action.trajectory(19.5 - 1e-9, a)["x"])
    assert action.trajectory(38, a)["z"] == 0.002


def test_first_frame_and_cuts_skip_pan_blur():
    img = Image.new("RGB", (100, 100))
    rows = [dict(eye=[i, 0, 0], id=k) for i, k in enumerate(("a", "b", "b"))]
    assert tracking_shutter(img, rows, 0, 1) is img
    assert tracking_shutter(img, rows, 1, 1) is img
    assert tracking_shutter(img, rows, 2, 1) is not img


def test_episode_three_screening_links(tmp_path):
    b = story.plan()
    path = write_page(
        tmp_path,
        b,
        dict(
            preview=False, file="animation_zh.mp4", frames=1440, fps=24, internal_render_resolution="1280x720"
        ),
        episode=3,
        chapters=story.CHAPTERS,
        scene="Quickstep.blend",
    )
    html = path.read_text()
    assert "Quickstep.blend" in html and "第 03 集" in html and "HalfFace.blend" not in html
    assert "失控" in html and "单镜循环" in html


@pytest.mark.parametrize("setting,value", [("follow", -1), ("shake", 50), ("scatter", 2.5)])
def test_settings_fail_before_render(tmp_path, setting, value):
    b = story.plan()
    b["action"][setting] = value
    save(tmp_path / "animation.json", b)
    with pytest.raises(ValueError):
        workflow.board_at(tmp_path)


def test_cannot_silently_mix_takes(tmp_path):
    b = story.plan()
    save(tmp_path / "build/poses.json", [])
    save(tmp_path / "build/readback.json", {})
    (tmp_path / "Quickstep.blend").write_bytes(b"example only")
    save(tmp_path / "build/take.json", workflow.take(tmp_path, b))
    b["grade"]["warmth"] = 0.05
    workflow.validate(tmp_path, b)
    b["action"]["shake"] = 0.4
    with pytest.raises(ValueError, match="fresh project"):
        workflow.validate(tmp_path, b)


def test_flash_has_the_approved_source_and_return_to_film():
    base = Image.new("RGB", (384, 216), "#254524")
    photos = [finish.snapshot(Image.new("RGB", base.size, c)) for c in ("#aa2222", "#22aa22", "#2222aa")]
    rows = [dict(id="still")] * 1440
    for i, n in enumerate(story.FLASHES):
        assert min(finish.edit(base.copy(), n, rows, photos, {}).getpixel((10, 10))) > 192
        assert finish.edit(base.copy(), n + 10, rows, photos, {}).getpixel((192, 108))[i] > 145
    assert finish.edit(base.copy(), 1200, rows, photos, {}).tobytes() == base.tobytes()


def test_cues_recompile_with_v2_clock_and_reject_shifted_samples():
    from vagent.animation.cinema_ep3.music import MARKS
    from vagent.animation.cinema_ep3.rhythm import cue_sheet

    cues = [{"frame": round(t * 24), "sample": round(t * 24) * 2000, "sound": s} for s, t in MARKS.items()]
    audio = {"sample_rate": 48000, "cues": cues}
    b = story.plan()
    sheet = cue_sheet(b, audio)
    assert len(sheet["cameras"]) == 44 and sheet["frames"] == 1440
    assert len(sheet["audio"]) == len(cues)
    assert next(c["beat"] for c in sheet["audio"] if c["sound"] == "canvas") == "dent"
    audio["cues"][12]["sample"] += 100
    with pytest.raises(ValueError, match="clock"):
        cue_sheet(b, audio)
