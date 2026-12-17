"""Check isolated screenings and gallery integration without opening a real project."""

import json
import re

import pytest

from vagent.animation import viewer
from vagent.animation.cinema_ep2.screening import ScreenBoard, write_page


@pytest.fixture
def recipe():
    return {
        "format": "vagent.cinema.episode/1",
        "title": "卷卷照相馆 02 · 长颈鹿的半张脸",
        "shots": [
            {"id": "hoof", "start": 0.0, "text": "雨后的街道。"},
            {"id": "tower", "start": 21, "text": "塔越搭越高。"},
            {"id": "bow", "start": 42, "text": "她微微低头。"},
            {"id": "leaf", "start": 56, "text": "树叶上的小蜗牛。"},
        ],
        "duration": 60, "fps": 24, "width": 1280, "height": 720,
        "grade": {"grain": 0.5, "warmth": 0.045},
    }


def media(preview=False):
    return dict(file="preview.mp4" if preview else "animation_zh.mp4", preview=preview, frames=1440, fps=24,
                internal_render_resolution="384x216" if preview else "1280x720")


def payload(page):
    return json.loads(re.search(r"^const data=(.*);$", page, re.M)[1])


def test_preview_publish_and_preview_again(recipe, tmp_path):
    folder = tmp_path / "Curly episode"
    (folder / "build").mkdir(parents=True)
    board = json.dumps(recipe).encode()
    for file in ("animation.json", "build/board.json"):
        (folder / file).write_bytes(board)
    (folder / "preview.mp4").touch()
    (folder / "build/preview_cover.jpg").touch()
    preview = write_page(folder, recipe, media(preview=True))
    studio = folder / "studio.html"
    assert preview.name == "preview.html" and studio.read_bytes() == preview.read_bytes()
    assert payload(preview.read_text())["file"] == "preview.mp4"
    assert payload(preview.read_text())["cover"] == "build/preview_cover.jpg"
    assert payload(preview.read_text())["review"] == "build/preview_review.json"
    assert payload(preview.read_text())["sheet"] == "build/preview_shots.jpg"
    html = viewer.library(tmp_path).read_text()
    assert "Curly%20episode/preview.mp4" in html and "Curly%20episode/build/preview_cover.jpg" in html
    assert recipe["title"] in html and "4 镜" in html and "16/9" in html and "无对白" in html

    (folder / "rendered.json").write_bytes(board)
    (folder / "animation_zh.mp4").touch()
    (folder / "build/cover.jpg").touch()
    assert write_page(folder, recipe, media()) == studio
    page = studio.read_text()
    assert payload(page)["board"] == recipe
    assert payload(page)["marks"] == [0, 504, 1008, 1344]
    assert payload(page)["file"] == "animation_zh.mp4"
    assert payload(page)["cover"] == "build/cover.jpg"
    assert payload(page)["review"] == "review.json"
    assert payload(page)["sheet"] == "shots.jpg"
    assert "HalfFace.blend" in page and "animation.json" in page and "build/thumbs/" in page
    assert "单镜循环" in page and "导出" in page
    html = viewer.library(tmp_path).read_text()
    assert "Curly%20episode/animation_zh.mp4" in html and "Curly%20episode/build/cover.jpg" in html
    assert "逐帧审片" in html and "preview.mp4" not in html

    write_page(folder, {**recipe, "title": "明日试光"}, media(preview=True))
    assert studio.read_text() == page and "明日试光" in preview.read_text()


def test_board_preserves_json_without_inserting_scripts(tmp_path, recipe):
    injected = '__DATA__</script><script>throw "x"</script>'
    recipe["title"] = recipe["shots"][0]["text"] = injected
    page = write_page(tmp_path, recipe, media()).read_text()
    assert page.count("<script>") == page.count("</script>") == 1
    assert injected not in page and payload(page)["board"] == recipe


@pytest.mark.parametrize("key, value", [
    ("id", "../private"), ("id", "https://example.org"), ("start", 0), ("start", -2),
    ("start", 60), ("start", 43), ("start", float("inf")),
])
def test_reject_bad_shot_timeline(recipe, key, value):
    recipe["shots"][1][key] = value
    with pytest.raises(ValueError):
        ScreenBoard.model_validate(recipe)


@pytest.mark.parametrize("change", [{"frames": 1439}, {"fps": 30}, {"file": "untrusted.mp4"}])
def test_faults_preserve_existing_screening(tmp_path, recipe, change):
    page = tmp_path / "studio.html"
    page.write_text("previous edition")
    with pytest.raises(ValueError):
        write_page(tmp_path, recipe, {**media(), **change})
    assert page.read_text() == "previous edition"
