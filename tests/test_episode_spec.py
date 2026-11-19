"""The episode input contract: defaults, unknown fields, and Chinese errors."""
import json

import pytest

from vagent.episode.spec import SPEC_VERSION, load_storyboard


def _write(tmp_path, data):
    path = tmp_path / "storyboard.json"
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return path


def test_spec_version_is_exported():
    assert SPEC_VERSION == 1


def test_minimal_storyboard_and_renderer_compatible_defaults(tmp_path):
    path = _write(tmp_path, {"shots": [{"id": 1, "narration": "你好。", "scene": "walk"}]})
    board = load_storyboard(path)
    shot = board.shots[0]
    assert shot.params == {}
    assert shot.highlight == []
    assert shot.act == ""
    assert shot.hold == 0.0
    assert board.script == ""
    assert board.scenery is False


def test_unknown_fields_are_kept(tmp_path):
    path = _write(tmp_path, {"shots": [{"id": 1, "narration": "你好。", "scene": "walk", "future": 42}]})
    board = load_storyboard(path)
    assert board.shots[0].future == 42  # type: ignore[attr-defined]


def test_missing_shots_is_a_chinese_error(tmp_path):
    path = _write(tmp_path, {"title": "没有镜头"})
    with pytest.raises(ValueError) as exc:
        load_storyboard(path)
    message = str(exc.value)
    assert "shots" in message
    assert "缺少字段" in message


def test_wrong_field_types_are_chinese_errors(tmp_path):
    path = _write(tmp_path, {"shots": [{"id": "one", "narration": 1, "scene": "walk"}]})
    with pytest.raises(ValueError) as exc:
        load_storyboard(path)
    message = str(exc.value)
    assert "id" in message and "整数" in message
    assert "narration" in message and "字符串" in message


def test_bad_json_reports_the_position(tmp_path):
    path = tmp_path / "storyboard.json"
    path.write_text("{oops", encoding="utf-8")
    with pytest.raises(ValueError) as exc:
        load_storyboard(path)
    assert "不是合法 JSON" in str(exc.value)
    assert "第 1 行" in str(exc.value)


def test_top_level_must_be_an_object(tmp_path):
    path = _write(tmp_path, [])
    with pytest.raises(ValueError) as exc:
        load_storyboard(path)
    assert "顶层必须是一个对象" in str(exc.value)


def test_bool_id_is_rejected(tmp_path):
    path = _write(tmp_path, {"shots": [{"id": True, "narration": "你好。", "scene": "walk"}]})
    with pytest.raises(ValueError) as exc:
        load_storyboard(path)
    assert "整数" in str(exc.value)


def test_unmapped_validation_error_has_a_chinese_fallback(tmp_path):
    path = _write(tmp_path, {"scenery": "maybe", "shots": [{"id": 1, "narration": "你好。", "scene": "walk"}]})
    with pytest.raises(ValueError) as exc:
        load_storyboard(path)
    message = str(exc.value)
    assert "格式不对" in message
    assert "valid boolean" not in message


def test_invalid_utf8_is_a_chinese_error(tmp_path):
    path = tmp_path / "storyboard.json"
    path.write_bytes(b"\xff\xfe")
    with pytest.raises(ValueError) as exc:
        load_storyboard(path)
    assert "读不了" in str(exc.value)


def test_beats_models_validate_a_static_structure():
    from vagent.episode.spec import Beats

    beats = Beats.model_validate({
        "props": ["a", "b"],
        "beats": {1: {"walk": 2.0, "pose": "look_up"}},
        "flags": {},
    })
    assert beats.beats[1].walk == 2.0
    assert beats.props == ["a", "b"]
