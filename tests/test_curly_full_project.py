"""The full episode and 9s motion test share a storyboard, not a playback range."""
import json
import re
import sys
from types import ModuleType

import pytest

from vagent.animation.curly import full_project as episode
from vagent.animation.curly import project as pilot
from vagent.animation.viewer import library
from vagent.cli import main


def test_full_episode_clock_and_playback(tmp_path):
    page = episode.build(tmp_path)
    board = json.loads((tmp_path / 'animation.json').read_bytes())
    assert board['format'] == 'vagent.curly.episode/1'
    assert board['dialogue'] is False
    assert board['fps'] == 30 and board['duration'] == 60 and board['frames'] == 1800
    assert board['shots'] == pilot.storyboard()['shots']
    assert board['source'] == pilot.storyboard()['source']
    assert 'sample' not in board
    assert (tmp_path / 'build/board.json').read_bytes() == (tmp_path / 'animation.json').read_bytes()
    assert not (tmp_path / 'rendered.json').exists()
    html = page.read_text()
    assert '样片' not in html and '测试' not in html
    assert not any(url in html for url in ('http:', 'https:'))
    payload = json.loads(re.search('id="payload">(.*?)</script>', html)[1])
    assert payload['plan'] == board
    assert dict(payload['markers']) == {
        '卷毛弹回': 362, '水珠': 715, '尾巴回弹': 1114, '快门': 1617, '翘角': 1688
    }
    assert 'Curly-S01E01.blend' not in html


def test_imports_notes_without_changing_original_snapshot(tmp_path):
    page = episode.build(tmp_path)
    timeline = tmp_path / 'timeline.json'
    data = json.loads(timeline.read_bytes())
    note = '</script><script>alert(1)</script>检查右角'
    data['shots'][11]['notes'] = note
    data['shots'][11]['visual'] = '两边照片翘角'
    content = json.dumps(data, ensure_ascii=False)
    timeline.write_text(content)
    (tmp_path / 'Curly-S01E01.blend').touch()
    (tmp_path / 'assets').mkdir()
    (tmp_path / 'assets/CurlyStudio.blend').touch()
    episode.build(tmp_path)
    assert timeline.read_text() == content
    html = page.read_text()
    assert note not in html
    assert 'Curly-S01E01.blend' in html and 'assets/CurlyStudio.blend' in html
    payload = json.loads(re.search('id="payload">(.*?)</script>', html)[1])
    assert payload['plan'] == data
    assert json.loads((tmp_path / 'animation.json').read_bytes()) == episode.episode().model_dump()


@pytest.mark.parametrize('change', [
    {'id': 4}, {'start': 12}, {'end': 15}, {'visual': ''}, {'sound': ' '}, {'notes': 'a' * 4001},
])
def test_refuses_broken_review_board(tmp_path, change):
    page = episode.build(tmp_path)
    original = page.read_bytes()
    tl = tmp_path / 'timeline.json'
    data = json.loads(tl.read_bytes())
    data['shots'][2].update(change)
    tl.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        episode.build(tmp_path)
    assert page.read_bytes() == original


def test_storyboard_collision_protection(tmp_path):
    page = pilot.build(tmp_path)
    old = page.read_bytes()
    with pytest.raises(ValueError):
        episode.build(tmp_path)
    assert page.read_bytes() == old
    output = tmp_path / 'second'
    output.mkdir()
    (output / 'build').symlink_to(tmp_path / 'build', target_is_directory=True)
    before = (tmp_path / 'build/board.json').read_bytes()
    with pytest.raises(ValueError):
        episode.build(output)
    assert (tmp_path / 'build/board.json').read_bytes() == before


def test_edition_labels_and_rendered_snapshot(tmp_path):
    for folder, build in [('Clip', pilot.build), ('Full #1', episode.build)]:
        p = tmp_path / folder
        build(p)
        (p / 'animation_zh.mp4').touch()
        build(p)
        assert not (p / 'rendered.json').exists()
        (p / 'animation_zh.mp4').write_bytes(b'index sample')
        (p / 'build/cover.jpg').write_bytes(b'art')
        build(p)
        assert (p / 'rendered.json').read_bytes() == (p / 'build/board.json').read_bytes()
    html = library(tmp_path).read_text()
    assert html.count('无对白') == 2
    assert '12 镜' in html and '2 镜' in html
    assert 'Full%20%231/build/cover.jpg' in html
    assert 'Full%20%231/animation_zh.mp4">▶ 播放成片' in html
    assert 'Clip/animation_zh.mp4">▶ 播放样片' in html
    (tmp_path / 'Full #1/build/board.json').write_text('{"format":"vagent.curly.episode/1","shots":[]}')
    assert 'Full%20' not in library(tmp_path).read_text()


def test_full_cli_dispatch_only(tmp_path, monkeypatch, capsys):
    episode.build(tmp_path)
    called = []
    module = ModuleType('vagent.animation.curly.full_production')
    module.render = lambda folder: called.append(folder)
    monkeypatch.setitem(sys.modules, module.__name__, module)
    cmd = ['animation', 'render', str(tmp_path)]
    assert main(cmd) == 0
    assert main([*cmd, '--board', str(tmp_path / 'timeline.json')]) == 1
    assert '--board' in capsys.readouterr().err
    assert main(['animation', 'pilot', str(tmp_path)]) == 1
    assert main(['animation', 'preview', str(tmp_path)]) == 1
    assert called == [tmp_path.resolve()]
