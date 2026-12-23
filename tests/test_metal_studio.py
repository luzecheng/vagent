"""A two-shot film runs 1 + 2 seconds at 24 fps, even before any GPU is available."""

import shutil
import subprocess

import pytest

from vagent.animation.metal.scene import validate
from vagent.animation.viewer import library
from vagent.studio import production, projects


@pytest.fixture
def project(tmp_path):
    p = tmp_path / "A #1"
    (p / "build/series").mkdir(parents=True)
    board = dict(
        format="vagent.metal/1", engine="metal", title="Glass <sun>", lang="en",
        width=320, height=180, fps=24,
        shots=[
            dict(id="lift", frames=24, text="Up.", objects=[dict(kind="glass")]),
            dict(id="turn", frames=48, text="Turn & fall.", objects=[dict(kind="sphere")]),
        ],
    )
    projects.save(p / "animation.json", board)
    return p, board


def test_studio_clock_uses_absolute_frames_not_estimated_durations(project):
    p, _ = project
    b = projects.Versions(p, "en").base
    assert b["estimated"] is False
    assert [(s["id"], s["first"], s["stop"]) for s in b["shots"]] == [
        ("lift", 0, 24), ("turn", 24, 72)
    ]
    assert b["shots"][1]["text"] == "Turn & fall."
    assert b["fps"] == 24 and b["video"] == ""
    # A left-over voice timeline cannot replace the render clock.
    projects.save(p / "build/timeline.json", dict(shots=[dict(start=0), dict(start=2)], frames=96))
    assert projects.source_board(p, "en") == b


def test_studio_binds_only_current_metal_picture(project, monkeypatch):
    p, board = project
    film = p / "animation_en.mp4"
    film.touch()
    projects.save(p / "rendered.json", dict(validate(board), movie=film.name, movie_sha256="test"))
    media = dict(count=72, fps=24, width=320, height=180, sha256="test")
    monkeypatch.setattr(projects, "media", lambda _: dict(media))
    b = projects.source_board(p, "en")
    assert b["video"] == film.name and b["media"]["count"] == 72
    assert not b["estimated"]
    for field, wrong in (("fps", 30), ("count", 71), ("width", 180), ("height", 320), ("sha256", "other")):
        saved = media[field]
        media[field] = wrong
        b = projects.source_board(p, "en")
        assert b["video"] == "" and b["unbound"] == film.name
        assert b["fps"] == 24 and b["shots"][-1]["stop"] == 72
        media[field] = saved
    # An edit that preserves total duration can still move the cut.
    board["shots"][0]["frames"], board["shots"][1]["frames"] = 30, 42
    projects.save(p / "animation.json", board)
    assert projects.source_board(p, "en")["unbound"] == film.name


def test_gallery_distinguishes_preview_from_final(tmp_path, project):
    from vagent.animation.metal.viewer import write_viewer

    p, board = project
    preview = p / "build/series/preview.mp4"
    preview.touch()
    write_viewer(p, board, preview)
    index = library(tmp_path).read_text()
    assert 'href="A%20%231/build/series/preview.mp4"' in index and "animation_en.mp4" not in index
    assert "Glass &lt;sun&gt;" in index
    page = (p / "studio.html").read_text()
    assert "build/series/preview.mp4" in page
    assert 'data-frame="24"' in page and "Turn &amp; fall." in page
    assert "Glass <sun>" not in page
    assert projects.library(tmp_path)[0]["languages"] == ["en"]
    assert projects.source_board(p, "en")["video"] == ""
    film = p / "animation_en.mp4"
    film.touch()
    projects.save(p / "rendered.json", dict(validate(board), movie=film.name, movie_sha256="test"))
    write_viewer(p, board, film)
    index = library(tmp_path).read_text()
    assert 'href="A%20%231/animation_en.mp4"' in index
    assert "animation_zh.mp4" not in index and "build/series/preview.mp4" not in index
    assert "animation_en.mp4" in (p / "studio.html").read_text()


def test_metal_viewer_preserves_custom_page_and_rejects_unrelated_video(project):
    from vagent.animation.metal.viewer import write_viewer

    p, board = project
    page = p / "studio.html"
    page.write_text("custom")
    film = p / "animation_en.mp4"
    film.touch()
    write_viewer(p, board, film)
    assert page.read_text() == "custom"
    (p / "animation_zh.mp4").touch()
    with pytest.raises(ValueError):
        write_viewer(p, board, p / "animation_zh.mp4")
    assert projects.library(p)[0]["languages"] == ["en"]
    with pytest.raises(ValueError):
        projects.source_board(p, "zh")
    assert projects.read(p / "build/board.json")["movie"] == film.name


def test_observe_english_release_without_an_estimated_clock(project, monkeypatch):
    if not all(shutil.which(tool) for tool in ("ffmpeg", "ffprobe")):
        pytest.skip("requires FFmpeg")
    from vagent.studio import evolution

    p, board = project
    film = p / "animation_en.mp4"
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i",
                    "testsrc2=s=320x180:r=24:d=3", "-c:v", "libx264", str(film)], check=True)
    projects.save(p / "rendered.json", dict(validate(board), movie=film.name, movie_sha256=projects.media(film)["sha256"]))
    monkeypatch.setenv("VAGENT_EVOLUTION", "rules")
    observed = []

    def run(root, versions, version, **opts):
        observed.append([x["frames"] for x in versions.base["shots"]])
        return dict(run="test", mode="rules", decision="review")

    monkeypatch.setattr(evolution, "run", run)
    assert production.observe(p, film, "en") is not None
    assert observed == [[24, 48]]
