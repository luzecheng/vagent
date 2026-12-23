"""beats.py static parsing and episode input checks."""
import json
from pathlib import Path

import pytest
from PIL import Image

from vagent.episode.beats_ast import DYNAMIC, parse
from vagent.episode.check import (
    DIAGRAM_MOTIFS,
    CheckFatal,
    _missing_robot_assets,
    check_folder,
    format_json,
    format_text,
)
from vagent.run_manifest import sha256_file

PROPS = ["a", "b", "c", "d", "e", "f", "g", "h", "i"]
BEATS_OK = """
PROPS = %r
SOLID_PROPS = True
BEATS = {
  1: dict(walk=2.0, pose="look_up", actions=[{"pose": "point", "duration": 3}],
          stations=[("a", 0.7, 150)]),
  2: dict(walk=2.0, pose="think"),
}
""" % (PROPS,)
TIMELINE_OK = {
    "duration": 10.0,
    "lang": "zh",
    "shots": [
        {"id": 1, "start": 0.0, "end": 5.0, "voice_end": 4.5,
         "subs": [{"text": "第一句。", "start": 0.1, "end": 4.5}]},
        {"id": 2, "start": 5.0, "end": 10.0, "voice_end": 9.5,
         "subs": [{"text": "第二句。", "start": 5.1, "end": 9.5}]},
    ],
}


def _board(shots=None, script="script.txt"):
    if shots is None:
        shots = [
            {"id": 1, "narration": "第一句。", "scene": "walk", "act": "第一幕"},
            {"id": 2, "narration": "第二句。", "scene": "walk", "act": "第一幕"},
        ]
    return {"title": "测试", "script": script, "shots": shots}


def _episode(tmp_path, *, board=None, beats=BEATS_OK, timeline="default",
             script="第一句。第二句。", voice=True):
    folder = tmp_path / "ep"
    folder.mkdir()
    (folder / "robot2/frames").mkdir(parents=True)
    Image.new("RGB", (1, 1)).save(folder / "robot2/frames/道具图_v1.png")
    board = board if board is not None else _board()
    if script is not None:
        board = {**board, "script": str(folder / "script.txt")}
    (folder / "storyboard.json").write_text(json.dumps(board, ensure_ascii=False), encoding="utf-8")
    if script is not None:
        (folder / "script.txt").write_text(script, encoding="utf-8")
    if beats is not None:
        (folder / "robot2/beats.py").write_text(beats, encoding="utf-8")
    if timeline == "default":
        timeline = TIMELINE_OK
    if timeline is not None:
        (folder / "timeline.json").write_text(json.dumps(timeline, ensure_ascii=False), encoding="utf-8")
    if voice and timeline is not None:
        (folder / "build").mkdir(exist_ok=True)
        (folder / "build/voice.wav").write_bytes(b"")
    return folder


def _codes(report):
    return {issue.code for issue in report.issues}


# ---------------------------------------------------------------- happy path
def test_a_good_episode_has_no_errors(tmp_path):
    report = check_folder(_episode(tmp_path), phase="pre-render")
    assert report.ok, format_text(report)
    assert report.errors == 0
    assert report.warnings == 1          # one grouped SVG002


def test_pre_tts_does_not_require_a_timeline(tmp_path):
    report = check_folder(_episode(tmp_path, timeline=None), phase="pre-tts")
    assert report.ok
    assert "TL000" in _codes(report)


def test_missing_folder_is_fatal(tmp_path):
    with pytest.raises(CheckFatal):
        check_folder(tmp_path / "nope")


def test_format_text_and_json(tmp_path):
    report = check_folder(_episode(tmp_path), phase="pre-tts")
    data = format_json(report)
    assert data["spec_version"] == 1
    assert data["summary"]["errors"] == 0


def test_stale_diagram_plan_is_an_error(tmp_path):
    folder = _episode(tmp_path)
    review = folder / "robot2/review"
    review.mkdir(parents=True)
    (review / "diagram_plan_zh.json").write_text(json.dumps({
        "version": 1,
        "inputs": {"storyboard_sha256": "stale", "timeline_sha256": sha256_file(folder / "timeline.json")},
        "plans": [],
    }), encoding="utf-8")
    report = check_folder(folder, phase="pre-render")
    assert not report.ok
    assert "DGRAM006" in _codes(report)


# ---------------------------------------------------------------- storyboard
def test_sb001_bad_json_is_fatal(tmp_path):
    folder = _episode(tmp_path)
    (folder / "storyboard.json").write_text("{oops", encoding="utf-8")
    report = check_folder(folder)
    assert report.fatal
    assert "SB001" in _codes(report)


def test_sb002_empty_shots(tmp_path):
    report = check_folder(_episode(tmp_path, board={"title": "x", "shots": []}))
    assert "SB002" in _codes(report)


def test_sb003_duplicate_ids(tmp_path):
    board = _board([
        {"id": 1, "narration": "第一句。", "scene": "walk"},
        {"id": 1, "narration": "第二句。", "scene": "walk"},
    ])
    report = check_folder(_episode(tmp_path, board=board))
    assert "SB003" in _codes(report)


def test_sb004_missing_narration(tmp_path):
    board = _board([{"id": 1, "scene": "walk"}, {"id": 2, "narration": "第二句。", "scene": "walk"}])
    report = check_folder(_episode(tmp_path, board=board))
    assert "SB004" in _codes(report)


def test_sb005_unknown_scene(tmp_path):
    board = _board([
        {"id": 1, "narration": "第一句。", "scene": "nope"},
        {"id": 2, "narration": "第二句。", "scene": "walk"},
    ])
    report = check_folder(_episode(tmp_path, board=board))
    assert "SB005" in _codes(report)


def test_sb006_params_must_be_an_object(tmp_path):
    board = _board([
        {"id": 1, "narration": "第一句。", "scene": "walk", "params": "x"},
        {"id": 2, "narration": "第二句。", "scene": "walk"},
    ])
    report = check_folder(_episode(tmp_path, board=board))
    assert "SB006" in _codes(report)
    assert not report.fatal


def test_sb007_quote_and_highlight_must_be_in_the_narration(tmp_path):
    board = _board([
        {"id": 1, "narration": "第一句。", "scene": "walk", "quote": "不存在", "highlight": ["也没有"]},
        {"id": 2, "narration": "第二句。", "scene": "walk"},
    ])
    report = check_folder(_episode(tmp_path, board=board))
    assert "SB007" in _codes(report)


def test_sb007_english_highlight_uses_the_english_narration(tmp_path):
    board = _board([
        {"id": 1, "narration": "第一句。", "scene": "walk",
         "narration_en": "First step.", "highlight_en": ["step"]},
        {"id": 2, "narration": "第二句。", "scene": "walk"},
    ])
    report = check_folder(_episode(tmp_path, board=board))
    assert not any(i.code == "SB007" for i in report.issues)


def test_sb007_english_highlight_missing_from_english_narration_warns(tmp_path):
    board = _board([
        {"id": 1, "narration": "第一句。", "scene": "walk",
         "narration_en": "First step.", "highlight_en": ["nope"]},
        {"id": 2, "narration": "第二句。", "scene": "walk"},
    ])
    report = check_folder(_episode(tmp_path, board=board))
    assert "SB007" in _codes(report)


def test_sb008_partial_english_is_a_warning(tmp_path):
    board = _board([
        {"id": 1, "narration": "第一句。", "scene": "walk", "narration_en": "First."},
        {"id": 2, "narration": "第二句。", "scene": "walk"},
    ])
    report = check_folder(_episode(tmp_path, board=board))
    assert any(i.code == "SB008" and i.level == "warn" for i in report.issues)


def test_script_missing_is_a_warning_and_strict_makes_it_an_error(tmp_path):
    folder = _episode(tmp_path, script=None)
    normal = check_folder(folder, phase="pre-tts")
    strict = check_folder(folder, phase="pre-tts", strict=True)
    assert any(i.code == "SCRIPT001" and i.level == "warn" for i in normal.issues)
    assert any(i.code == "SCRIPT001" and i.level == "error" for i in strict.issues)
    assert any(i.code == "SVG002" and i.level == "warn" for i in strict.issues)


def test_script_mismatch_is_an_error(tmp_path):
    report = check_folder(_episode(tmp_path, script="第一句。第二句。改"), phase="pre-tts")
    assert any(i.code == "SCRIPT002" and i.level == "error" for i in report.issues)


# ---------------------------------------------------------------- beats
def test_beats001_syntax_error(tmp_path):
    report = check_folder(_episode(tmp_path, beats="BEATS = {1: dict(walk=)\n"))
    assert "BEATS001" in _codes(report)


def test_beats002_props_must_be_nine_unique_strings(tmp_path):
    beats = 'PROPS = ["a", "b", "c", "d", "e", "f", "g", "h"]\nBEATS = {1: dict(walk=1), 2: dict(walk=1)}\n'
    report = check_folder(_episode(tmp_path, beats=beats))
    assert "BEATS002" in _codes(report)


def test_beats003_ids_must_match_the_storyboard(tmp_path):
    beats = 'PROPS = %r\nBEATS = {1: dict(walk=1)}\n' % (PROPS,)
    report = check_folder(_episode(tmp_path, beats=beats))
    assert "BEATS003" in _codes(report)


def test_beats004_negative_walk(tmp_path):
    beats = 'PROPS = %r\nBEATS = {1: dict(walk=-1), 2: dict(walk=1)}\n' % (PROPS,)
    report = check_folder(_episode(tmp_path, beats=beats))
    assert "BEATS004" in _codes(report)


def test_beats005_station_prop_must_be_in_props(tmp_path):
    beats = ('PROPS = %r\nBEATS = {1: dict(walk=1, stations=[("zzz", 0.7, 150)]), '
             '2: dict(walk=1)}\n') % (PROPS,)
    report = check_folder(_episode(tmp_path, beats=beats))
    assert "BEATS005" in _codes(report)


def test_beats006_station_geometry(tmp_path):
    beats = ('PROPS = %r\nBEATS = {1: dict(walk=1, stations=[("a", 1.5, 0)]), '
             '2: dict(walk=1)}\n') % (PROPS,)
    report = check_folder(_episode(tmp_path, beats=beats))
    assert "BEATS006" in _codes(report)


def test_beats007_unknown_named_pose(tmp_path):
    beats = 'PROPS = %r\nBEATS = {1: dict(walk=1, pose="fly"), 2: dict(walk=1)}\n' % (PROPS,)
    report = check_folder(_episode(tmp_path, beats=beats))
    assert "BEATS007" in _codes(report)


def test_beats008_action_duration(tmp_path):
    beats = ('PROPS = %r\nBEATS = {1: dict(walk=1, actions=[{"pose": "point", "duration": 0}]), '
             '2: dict(walk=1)}\n') % (PROPS,)
    report = check_folder(_episode(tmp_path, beats=beats))
    assert "BEATS008" in _codes(report)


def test_beats009_dynamic_update_is_a_warning(tmp_path):
    beats = 'PROPS = %r\nBEATS = {}\nBEATS.update({1: dict(walk=1), 2: dict(walk=1)})\n' % (PROPS,)
    report = check_folder(_episode(tmp_path, beats=beats))
    assert any(i.code == "BEATS009" and i.level == "warn" for i in report.issues)


def test_pose_check_degrades_to_a_warning_when_the_renderer_is_unavailable(tmp_path, monkeypatch):
    from vagent.episode import check as checkmod
    monkeypatch.setattr(checkmod, "_pose_names", lambda: None)
    report = check_folder(_episode(tmp_path), phase="pre-tts")
    assert any(i.code == "BEATS009" and "poses" in i.message for i in report.issues)


def test_beats010_beats_without_storyboard(tmp_path):
    folder = _episode(tmp_path)
    (folder / "storyboard.json").unlink()
    report = check_folder(folder)
    assert "BEATS010" in _codes(report)


def test_beats011_out_and_after_must_reference_real_things(tmp_path):
    beats = ('PROPS = %r\nBEATS = {1: dict(walk=1, stations=[("a", 0.7, 150, {"out": 99}), '
             '("a", 0.7, 150, {"after": "nope"})]), 2: dict(walk=1)}\n') % (PROPS,)
    report = check_folder(_episode(tmp_path, beats=beats))
    assert "BEATS011" in _codes(report)


def test_beats012_hold_shape_and_prop(tmp_path):
    beats = 'PROPS = %r\nBEATS = {1: dict(walk=1, hold=("a", 0, 0)), 2: dict(walk=1)}\n' % (PROPS,)
    report = check_folder(_episode(tmp_path, beats=beats))
    assert "BEATS012" in _codes(report)


def test_asset001_props_sheet_is_required(tmp_path):
    folder = _episode(tmp_path)
    (folder / "robot2/frames/道具图_v1.png").unlink()
    report = check_folder(folder)
    assert "ASSET001" in _codes(report)


def test_asset002_helper_finds_missing_robot_assets(tmp_path):
    missing = _missing_robot_assets(tmp_path)
    assert missing, "a temp project root has no robotfilm/assets"


def test_asset002_is_reported_by_the_checker(tmp_path, monkeypatch):
    from vagent.episode import check as checkmod
    monkeypatch.setattr(checkmod, "_missing_robot_assets", lambda root: ["side_parts.png"])
    report = check_folder(_episode(tmp_path), phase="pre-tts")
    assert "ASSET002" in _codes(report)


def test_pre_render_requires_beats(tmp_path):
    report = check_folder(_episode(tmp_path, beats=None), phase="pre-render")
    assert "BEATS010" in _codes(report)


# ---------------------------------------------------------------- timeline
def test_tl001_bad_timeline_json(tmp_path):
    folder = _episode(tmp_path)
    (folder / "timeline.json").write_text("{oops", encoding="utf-8")
    report = check_folder(folder, phase="pre-render")
    assert "TL001" in _codes(report)


def test_tl002_duration_must_be_positive(tmp_path):
    report = check_folder(_episode(tmp_path, timeline={"duration": 0, "shots": []}), phase="pre-render")
    assert "TL002" in _codes(report)


def test_tl003_ids_must_match_the_storyboard(tmp_path):
    timeline = json.loads(json.dumps(TIMELINE_OK))
    timeline["shots"][1]["id"] = 3
    report = check_folder(_episode(tmp_path, timeline=timeline), phase="pre-render")
    assert "TL003" in _codes(report)


def test_tl003_rejects_non_object_between_matching_shots(tmp_path):
    timeline = json.loads(json.dumps(TIMELINE_OK))
    timeline["shots"].insert(1, None)
    report = check_folder(_episode(tmp_path, timeline=timeline), phase="pre-render", strict=True)
    assert any(issue.level == "error" and issue.code == "TL003" and "shots[1]" in issue.message
               for issue in report.issues), format_text(report)


def test_tl004_end_must_be_after_start(tmp_path):
    timeline = json.loads(json.dumps(TIMELINE_OK))
    timeline["shots"][0]["end"] = 0
    report = check_folder(_episode(tmp_path, timeline=timeline), phase="pre-render")
    assert "TL004" in _codes(report)


def test_tl005_subtitles_stay_inside_the_episode(tmp_path):
    timeline = json.loads(json.dumps(TIMELINE_OK))
    timeline["shots"][0]["subs"][0]["end"] = 99
    report = check_folder(_episode(tmp_path, timeline=timeline), phase="pre-render")
    assert "TL005" in _codes(report)


@pytest.mark.parametrize("invalid", [None, 0, "bad", []])
def test_tl005_identifies_non_object_subtitle(tmp_path, invalid):
    timeline = json.loads(json.dumps(TIMELINE_OK))
    timeline["shots"][1]["subs"] = [invalid]
    report = check_folder(_episode(tmp_path, timeline=timeline), phase="pre-render", strict=True)
    assert any(issue.level == "error" and issue.code == "TL005" and issue.where == "timeline.json"
               and "镜头 2" in issue.message and "subs[0]" in issue.message
               for issue in report.issues), format_text(report)


def test_voice001_timeline_needs_the_voice_track(tmp_path):
    report = check_folder(_episode(tmp_path, voice=False), phase="pre-render")
    assert "VOICE001" in _codes(report)


def test_pre_render_requires_a_timeline(tmp_path):
    report = check_folder(_episode(tmp_path, timeline=None), phase="pre-render")
    assert "TL001" in _codes(report)


# ---------------------------------------------------------------- SVG diagrams
def test_svg001_bad_diagram_fields(tmp_path):
    board = _board([
        {"id": 1, "narration": "第一句。", "scene": "walk",
         "diagram_zh": {"kind": "nope", "labels": [], "icons": ["nope"]}},
        {"id": 2, "narration": "第二句。", "scene": "walk"},
    ])
    report = check_folder(_episode(tmp_path, board=board))
    assert "SVG001" in _codes(report)


def test_svg002_missing_diagram_is_a_warning(tmp_path):
    report = check_folder(_episode(tmp_path), phase="pre-tts")
    assert any(i.code == "SVG002" and i.level == "warn" for i in report.issues)


def test_explicit_diagrams_pass_with_no_issues(tmp_path):
    diagram = {"kind": "flow", "motif": "generic", "labels": ["想法", "工具"], "icons": []}
    board = _board([
        {"id": 1, "narration": "第一句。", "scene": "walk", "diagram_zh": diagram, "diagram_en": diagram},
        {"id": 2, "narration": "第二句。", "scene": "walk", "diagram_zh": diagram, "diagram_en": diagram},
    ])
    report = check_folder(_episode(tmp_path, board=board), phase="pre-tts")
    assert report.ok, format_text(report)
    assert report.issues == []
    assert "✅" in format_text(report)


def test_svg001_label_numbers_must_be_in_the_narration(tmp_path):
    board = _board([
        {"id": 1, "narration": "第一句。", "scene": "walk",
         "diagram_zh": {"kind": "flow", "labels": ["3 步"], "icons": []}},
        {"id": 2, "narration": "第二句。", "scene": "walk"},
    ])
    report = check_folder(_episode(tmp_path, board=board), phase="pre-tts")
    assert "SVG001" in _codes(report)


def test_svg001_unknown_motif_is_a_warning(tmp_path):
    good = {"kind": "flow", "motif": "generic", "labels": ["想法"], "icons": []}
    odd = {"kind": "flow", "motif": "nope", "labels": ["想法"], "icons": []}
    board = _board([
        {"id": 1, "narration": "第一句。", "scene": "walk", "diagram_zh": odd, "diagram_en": odd},
        {"id": 2, "narration": "第二句。", "scene": "walk", "diagram_zh": good, "diagram_en": good},
    ])
    report = check_folder(_episode(tmp_path, board=board), phase="pre-tts")
    assert any(i.code == "SVG001" and i.level == "warn" for i in report.issues)


def _write_prop_plan(folder, roles):
    path = folder / "robot2/review"
    path.mkdir(parents=True, exist_ok=True)
    (path / "diagram_plan_zh.json").write_text(json.dumps({
        "version": 1,
        "plans": [{"shot_id": 1, "enabled": True, "prop_roles": roles}],
    }, ensure_ascii=False), encoding="utf-8")


def test_prop_roles_missing_from_beats_is_an_error(tmp_path):
    folder = _episode(tmp_path)
    _write_prop_plan(folder, ["demand_order"])
    report = check_folder(folder, phase="pre-tts")
    assert "PROP002" in _codes(report)
    assert not report.ok


def test_prop_roles_must_be_used_by_the_planned_shot(tmp_path):
    beats = BEATS_OK.replace('SOLID_PROPS = True',
                             'SOLID_PROPS = True\nPROP_ROLES = {"a": "demand_order"}')
    folder = _episode(tmp_path, beats=beats)
    _write_prop_plan(folder, ["demand_order"])
    report = check_folder(folder, phase="pre-tts")
    assert report.ok, format_text(report)


def test_prop_roles_report_unused_mapping_for_the_planned_shot(tmp_path):
    beats = BEATS_OK.replace('SOLID_PROPS = True',
                             'SOLID_PROPS = True\nPROP_ROLES = {"b": "demand_order"}')
    folder = _episode(tmp_path, beats=beats)
    _write_prop_plan(folder, ["demand_order"])
    report = check_folder(folder, phase="pre-tts")
    assert "PROP005" in _codes(report)


def test_svg001_label_length_and_icon_count(tmp_path):
    board = _board([
        {"id": 1, "narration": "第一句。", "scene": "walk",
         "diagram_zh": {"kind": "flow", "labels": ["这是一个超过十二个字符的标签"], "icons": ["a", "b", "c", "d"]}},
        {"id": 2, "narration": "第二句。", "scene": "walk"},
    ])
    report = check_folder(_episode(tmp_path, board=board), phase="pre-tts")
    assert "SVG001" in _codes(report)


def test_svg002_partial_diagram_warns_for_the_missing_language(tmp_path):
    zh = {"kind": "flow", "labels": ["想法"], "icons": []}
    board = _board([
        {"id": 1, "narration": "第一句。", "scene": "walk", "narration_en": "First.",
         "diagram_zh": zh},
        {"id": 2, "narration": "第二句。", "scene": "walk", "narration_en": "Second.",
         "diagram_zh": zh, "diagram_en": zh},
    ])
    report = check_folder(_episode(tmp_path, board=board), phase="pre-tts")
    assert any(i.code == "SVG002" and "diagram_en" in i.message for i in report.issues)


def test_diagram_motifs_match_the_classic_schema():
    from vagent.plan.schema import DiagramModel
    allowed = set(DiagramModel.model_fields["motif"].annotation.__args__)
    assert DIAGRAM_MOTIFS == allowed


# ---------------------------------------------------------------- CLI
def test_cli_check_exit_codes_and_json(tmp_path, capsys):
    from vagent import cli

    folder = _episode(tmp_path)
    assert cli.main(["episode", "check", str(folder), "--phase", "pre-tts"]) == 0
    assert "出片前检查" in capsys.readouterr().out

    assert cli.main(["episode", "check", str(folder), "--phase", "pre-render", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["spec_version"] == 1

    (folder / "robot2/beats.py").write_text("PROPS = []\nBEATS = {}\n", encoding="utf-8")
    assert cli.main(["episode", "check", str(folder), "--phase", "pre-tts"]) == 1

    (folder / "storyboard.json").write_text("{oops", encoding="utf-8")
    assert cli.main(["episode", "check", str(folder)]) == 2

    assert cli.main(["episode", "check", str(tmp_path / "nope")]) == 2


# ---------------------------------------------------------------- robot renderer gate
def test_robot_story_stops_before_load_beats_on_a_bad_episode(tmp_path, monkeypatch):
    import robotfilm.robot_story as rs
    from vagent.episode import check as checkmod
    from vagent.episode.check import Issue, Report

    folder = tmp_path / "ep"
    folder.mkdir()
    report = Report(folder=folder, phase="pre-render", spec_version=1,
                    issues=[Issue("error", "SB001", "缺少 storyboard.json", "storyboard.json")])
    monkeypatch.setattr(checkmod, "check_folder", lambda *a, **k: report)
    called = []
    monkeypatch.setattr(rs, "load_beats", lambda *a, **k: called.append(True))

    with pytest.raises(SystemExit) as exc:
        rs.main([str(folder), "--sheet"])

    assert exc.value.code == 2
    assert called == []


def test_robot_story_exits_2_when_the_folder_is_missing(tmp_path, monkeypatch):
    import robotfilm.robot_story as rs
    from vagent.episode import check as checkmod
    from vagent.episode.check import CheckFatal

    def fail(*args, **kwargs):
        raise CheckFatal("文件夹不存在")

    monkeypatch.setattr(checkmod, "check_folder", fail)
    with pytest.raises(SystemExit) as exc:
        rs.main([str(tmp_path / "nope"), "--sheet"])
    assert exc.value.code == 2


def test_robot_story_checks_pre_render_strictly_then_proceeds(tmp_path, monkeypatch):
    import robotfilm.robot_story as rs
    from vagent.episode import check as checkmod
    from vagent.episode.check import Report

    folder = tmp_path / "ep"
    (folder / "robot2").mkdir(parents=True)
    report = Report(folder=folder, phase="pre-render", spec_version=1)
    seen = {}

    def fake_check(path, phase="auto", strict=False, langs=None):
        seen.update(path=path, phase=phase, strict=strict, langs=langs)
        return report

    monkeypatch.setattr(checkmod, "check_folder", fake_check)
    monkeypatch.setattr(rs, "load_beats", lambda folder: object())
    monkeypatch.setattr(rs, "merged_timeline", lambda folder, lang: {"duration": 4.0, "shots": []})
    monkeypatch.setattr(rs, "normalize_timeline", lambda timeline: timeline)
    monkeypatch.setattr(rs, "sheet", lambda film, out, **kwargs: None)
    monkeypatch.setattr(rs, "layout_samples", lambda film: [])
    monkeypatch.setattr(rs, "sky_layout_warnings", lambda film, samples: [])

    class FakeFilm:
        renderer_trace = []

        def __init__(self, folder, timeline, W, H, beats, lang, world, svg_diagrams, *args, **kwargs):
            seen["lang"] = lang
            seen["svg_diagrams"] = svg_diagrams

    monkeypatch.setattr(rs, "Film", FakeFilm)

    assert rs.main([str(folder), "--sheet"]) is None
    assert seen["phase"] == "pre-render"
    assert seen["strict"] is True
    assert seen["langs"] == ["zh", "en"]
    assert seen["lang"] in ("zh", "en")
    assert seen["svg_diagrams"] is None

    seen.clear()
    assert rs.main([str(folder), "--sheet", "--lang", "zh"]) is None
    assert seen["langs"] == ["zh"]

    seen.clear()
    assert rs.main([str(folder), "--sheet", "--no-svg-diagrams"]) is None
    assert seen["svg_diagrams"] is False

    seen.clear()
    assert rs.main([str(folder), "--sheet", "--svg-diagrams"]) is None
    assert seen["svg_diagrams"] is True


# ---------------------------------------------------------------- audit edge cases
def test_timeline_top_level_must_be_an_object(tmp_path):
    folder = _episode(tmp_path)
    (folder / "timeline.json").write_text("[]", encoding="utf-8")
    report = check_folder(folder, phase="pre-render")
    assert "TL001" in _codes(report)


def test_subs_must_be_a_list(tmp_path):
    timeline = json.loads(json.dumps(TIMELINE_OK))
    timeline["shots"][0]["subs"] = 3
    report = check_folder(_episode(tmp_path, timeline=timeline), phase="pre-render")
    assert "TL005" in _codes(report)


def test_falsey_malformed_subs_is_still_reported(tmp_path):
    timeline = json.loads(json.dumps(TIMELINE_OK))
    timeline["shots"][0]["subs"] = 0
    report = check_folder(_episode(tmp_path, timeline=timeline), phase="pre-render")
    assert "TL005" in _codes(report)


def test_none_subs_is_reported(tmp_path):
    timeline = json.loads(json.dumps(TIMELINE_OK))
    timeline["shots"][0]["subs"] = None
    report = check_folder(_episode(tmp_path, timeline=timeline), phase="pre-render")
    assert "TL005" in _codes(report)


def test_nan_duration_is_rejected(tmp_path):
    timeline = json.loads(json.dumps(TIMELINE_OK))
    timeline["duration"] = float("nan")
    report = check_folder(_episode(tmp_path, timeline=timeline), phase="pre-render")
    assert "TL002" in _codes(report)


def test_invalid_storyboard_does_not_report_missing_storyboard(tmp_path):
    folder = _episode(tmp_path, board={"title": "x", "shots": []})
    report = check_folder(folder)
    assert "SB002" in _codes(report)
    assert "BEATS010" not in _codes(report)


def test_unavailable_modules_produce_explicit_warnings(tmp_path, monkeypatch):
    from vagent.episode import check as checkmod
    monkeypatch.setattr(checkmod, "_scene_names", lambda: None)
    monkeypatch.setattr(checkmod, "_icon_names", lambda: None)
    monkeypatch.setattr(checkmod, "_source_numbers", lambda: None)
    monkeypatch.setattr(checkmod, "_missing_robot_assets", lambda root: None)
    diagram = {"kind": "flow", "labels": ["想法"], "icons": []}
    board = _board([
        {"id": 1, "narration": "第一句。", "scene": "walk", "diagram_zh": diagram, "diagram_en": diagram},
        {"id": 2, "narration": "第二句。", "scene": "walk"},
    ])
    report = check_folder(_episode(tmp_path, board=board), phase="pre-tts")
    codes = _codes(report)
    assert "SB009" in codes
    assert "SVG003" in codes
    assert any(i.code == "BEATS009" and "series_assets" in i.message for i in report.issues)


def test_dynamic_station_value_is_not_a_false_error(tmp_path):
    beats = ('PROPS = %r\nX = 0.7\nBEATS = {1: dict(walk=1, stations=[("a", X, 150)]), '
             '2: dict(walk=1)}\n') % (PROPS,)
    report = check_folder(_episode(tmp_path, beats=beats), phase="pre-tts")
    assert "BEATS006" not in _codes(report)
    assert any(i.code == "BEATS009" and "station" in i.message for i in report.issues)


def test_dynamic_pose_produces_a_warning_not_an_error(tmp_path):
    beats = 'PROPS = %r\nP = "look_up"\nBEATS = {1: dict(walk=1, pose=P), 2: dict(walk=1)}\n' % (PROPS,)
    report = check_folder(_episode(tmp_path, beats=beats), phase="pre-tts")
    assert "BEATS007" not in _codes(report)
    assert any(i.code == "BEATS009" and "pose" in i.message for i in report.issues)


def test_dynamic_action_duration_warns_not_errors(tmp_path):
    beats = ('PROPS = %r\nD = 3\nBEATS = {1: dict(walk=1, '
             'actions=[{"pose": "point", "duration": D}]), 2: dict(walk=1)}\n') % (PROPS,)
    report = check_folder(_episode(tmp_path, beats=beats), phase="pre-tts")
    assert "BEATS008" not in _codes(report)
    assert any(i.code == "BEATS009" and "duration" in i.message for i in report.issues)


def test_dynamic_walk_warns_not_errors(tmp_path):
    beats = 'PROPS = %r\nW = 2\nBEATS = {1: dict(walk=W), 2: dict(walk=1)}\n' % (PROPS,)
    report = check_folder(_episode(tmp_path, beats=beats), phase="pre-tts")
    assert "BEATS004" not in _codes(report)
    assert any(i.code == "BEATS009" and "walk" in i.message for i in report.issues)


def test_dynamic_station_option_warns_not_errors(tmp_path):
    beats = ('PROPS = %r\nO = 99\nBEATS = {1: dict(walk=1, '
             'stations=[("a", 0.7, 150, {"out": O})]), 2: dict(walk=1)}\n') % (PROPS,)
    report = check_folder(_episode(tmp_path, beats=beats), phase="pre-tts")
    assert "BEATS011" not in _codes(report)
    assert any(i.code == "BEATS009" and "out" in i.message for i in report.issues)


def test_dynamic_station_key_does_not_false_error_after(tmp_path):
    beats = ('PROPS = %r\nK = "up"\nBEATS = {1: dict(walk=1, '
             'stations=[("a", 0.7, 150, {"key": K})]), '
             '2: dict(walk=1, stations=[("a", 0.7, 150, {"after": "up"})])}\n') % (PROPS,)
    report = check_folder(_episode(tmp_path, beats=beats), phase="pre-tts")
    assert "BEATS011" not in _codes(report)
    assert any(i.code == "BEATS009" and "key" in i.message for i in report.issues)


def test_dynamic_actions_container_warns_not_errors(tmp_path):
    beats = ('PROPS = %r\nA = [{"pose": "point", "duration": 3}]\n'
             'BEATS = {1: dict(walk=1, actions=A), 2: dict(walk=1)}\n') % (PROPS,)
    report = check_folder(_episode(tmp_path, beats=beats), phase="pre-tts")
    assert "BEATS008" not in _codes(report)
    assert any(i.code == "BEATS009" and "actions" in i.message for i in report.issues)


def test_dynamic_stations_container_warns_not_errors(tmp_path):
    beats = ('PROPS = %r\nS = [("a", 0.7, 150)]\n'
             'BEATS = {1: dict(walk=1, stations=S), 2: dict(walk=1)}\n') % (PROPS,)
    report = check_folder(_episode(tmp_path, beats=beats), phase="pre-tts")
    assert "BEATS005" not in _codes(report)
    assert any(i.code == "BEATS009" and "stations" in i.message for i in report.issues)


def test_dynamic_stations_container_suppresses_after(tmp_path):
    beats = ('PROPS = %r\nS = [("a", 0.7, 150, {"key": "up"})]\n'
             'BEATS = {1: dict(walk=1, stations=S), '
             '2: dict(walk=1, stations=[("a", 0.7, 150, {"after": "up"})])}\n') % (PROPS,)
    report = check_folder(_episode(tmp_path, beats=beats), phase="pre-tts")
    assert "BEATS011" not in _codes(report)


def test_dynamic_hold_container_warns_not_errors(tmp_path):
    beats = ('PROPS = %r\nH = ("a", 150, 0)\n'
             'BEATS = {1: dict(walk=1, hold=H), 2: dict(walk=1)}\n') % (PROPS,)
    report = check_folder(_episode(tmp_path, beats=beats), phase="pre-tts")
    assert "BEATS012" not in _codes(report)
    assert any(i.code == "BEATS009" and "hold" in i.message for i in report.issues)


def test_dynamic_whole_station_options_suppress_after(tmp_path):
    beats = ('PROPS = %r\nOPTS = {"key": "up"}\n'
             'BEATS = {1: dict(walk=1, stations=[("a", 0.7, 150, OPTS)]), '
             '2: dict(walk=1, stations=[("a", 0.7, 150, {"after": "up"})])}\n') % (PROPS,)
    report = check_folder(_episode(tmp_path, beats=beats), phase="pre-tts")
    assert "BEATS011" not in _codes(report)
    assert any(i.code == "BEATS009" and "选项" in i.message for i in report.issues)



def _beats(tmp_path, body: str) -> Path:
    path = tmp_path / "robot2/beats.py"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")
    return path


def test_literal_beats_are_read(tmp_path):
    path = _beats(tmp_path, """
PROPS = ["a", "b", "c", "d", "e", "f", "g", "h", "i"]
BEATS = {1: {"walk": 2.0, "pose": "look_up", "stations": [("a", 0.7, 150)]}}
""")
    parsed = parse(path)
    assert parsed.error is None
    assert parsed.props == list("abcdefghi")
    assert parsed.beats[1]["walk"] == 2.0
    assert parsed.beats[1]["pose"] == "look_up"


def test_dict_call_beats_are_read(tmp_path):
    path = _beats(tmp_path, """
PROPS = ["a", "b", "c", "d", "e", "f", "g", "h", "i"]
BEATS = {1: dict(walk=3.0, pose="point", actions=[{"pose": "work", "duration": 3}])}
""")
    parsed = parse(path)
    assert parsed.error is None
    assert parsed.beats[1]["walk"] == 3.0
    assert parsed.beats[1]["actions"][0]["duration"] == 3


def test_lambda_pose_is_dynamic_not_an_error(tmp_path):
    path = _beats(tmp_path, """
PROPS = ["a", "b", "c", "d", "e", "f", "g", "h", "i"]
BEATS = {1: dict(walk=2.0, pose=lambda lt, d: {"head": 0})}
""")
    parsed = parse(path)
    assert parsed.error is None
    assert parsed.beats[1]["pose"] is DYNAMIC


def test_beats_update_is_reported_and_skipped(tmp_path):
    path = _beats(tmp_path, """
BEATS = {}
BEATS.update({1: dict(walk=1.0)})
""")
    parsed = parse(path)
    assert parsed.error is None
    assert parsed.beats == {}
    assert parsed.beats_dynamic is True
    assert any("update" in note for note in parsed.dynamic)


def test_parsing_never_executes_the_file(tmp_path):
    sentinel = tmp_path / "sentinel"
    path = _beats(tmp_path, f"""
open({str(sentinel)!r}, "w").write("x")
PROPS = ["a", "b", "c", "d", "e", "f", "g", "h", "i"]
BEATS = {{1: dict(walk=1.0)}}
""")
    parsed = parse(path)
    assert parsed.error is None
    assert not sentinel.exists()


def test_syntax_error_is_a_chinese_error(tmp_path):
    path = _beats(tmp_path, "BEATS = {1: dict(walk=)\n")
    parsed = parse(path)
    assert parsed.error is not None
    assert "语法错误" in parsed.error
    assert "第 1 行" in parsed.error


def test_negative_numbers_and_flags_are_read(tmp_path):
    path = _beats(tmp_path, """
PROPS = ["a", "b", "c", "d", "e", "f", "g", "h", "i"]
SOLID_PROPS = True
SVG_DIAGRAMS = True
BEATS = {1: dict(walk=-1.5)}
""")
    parsed = parse(path)
    assert parsed.flags["SOLID_PROPS"] is True
    assert parsed.flags["SVG_DIAGRAMS"] is True
    assert parsed.beats[1]["walk"] == -1.5


def test_set_literal_flags_are_read(tmp_path):
    path = _beats(tmp_path, """
PROPS = ["a", "b", "c", "d", "e", "f", "g", "h", "i"]
SVG_PROPS = {"a", "b"}
BEATS = {1: dict(walk=1)}
""")
    parsed = parse(path)
    assert set(parsed.flags["SVG_PROPS"]) == {"a", "b"}


def test_dynamic_reassignment_clears_the_previous_beats(tmp_path):
    path = _beats(tmp_path, """
PROPS = ["a", "b", "c", "d", "e", "f", "g", "h", "i"]
BEATS = {1: dict(walk=1)}
BEATS = build()
""")
    parsed = parse(path)
    assert parsed.beats == {}
    assert parsed.beats_dynamic is True


def test_dynamic_reassignment_clears_a_stale_key_error(tmp_path):
    path = _beats(tmp_path, """
PROPS = ["a", "b", "c", "d", "e", "f", "g", "h", "i"]
BEATS = {True: dict(walk=1)}
BEATS = build()
""")
    parsed = parse(path)
    assert parsed.beat_key_error is None
    assert parsed.beats_dynamic is True


def test_subscript_assignment_marks_beats_dynamic(tmp_path):
    path = _beats(tmp_path, """
PROPS = ["a", "b", "c", "d", "e", "f", "g", "h", "i"]
BEATS = {1: dict(walk=1)}
BEATS[2] = dict(walk=1)
""")
    parsed = parse(path)
    assert parsed.beats_dynamic is True
    assert parsed.beats == {}


def test_delete_of_a_beat_key_marks_beats_dynamic(tmp_path):
    path = _beats(tmp_path, """
PROPS = ["a", "b", "c", "d", "e", "f", "g", "h", "i"]
BEATS = {1: dict(walk=1)}
del BEATS[1]
""")
    parsed = parse(path)
    assert parsed.beats_dynamic is True


def test_update_on_a_beat_mapping_marks_beats_dynamic(tmp_path):
    path = _beats(tmp_path, """
PROPS = ["a", "b", "c", "d", "e", "f", "g", "h", "i"]
BEATS = {1: dict(walk=1)}
BEATS[1].update(walk=2)
""")
    parsed = parse(path)
    assert parsed.beats_dynamic is True


def test_non_integer_beat_keys_are_reported(tmp_path):
    path = _beats(tmp_path, """
PROPS = ["a", "b", "c", "d", "e", "f", "g", "h", "i"]
BEATS = {True: dict(walk=1)}
""")
    parsed = parse(path)
    assert parsed.beat_key_error and "整数" in parsed.beat_key_error


def test_invalid_utf8_is_a_clean_error(tmp_path):
    path = tmp_path / "robot2/beats.py"
    path.parent.mkdir(parents=True)
    path.write_bytes(b"\xff\xfe")
    parsed = parse(path)
    assert parsed.error and "读不了" in parsed.error


@pytest.mark.parametrize("front", [True, (0.1, None), (0.6, [0.2]), (0.6, [1.2, 0.9])])
def test_rejects_front_settings_that_break_rendering(tmp_path, front):
    folder = _episode(tmp_path)
    beats = folder / "robot2/beats.py"
    beats.write_text(BEATS_OK.replace('dict(walk=2.0, pose="think")',
                                     f'dict(walk=2.0, pose="think", front={front!r})'))
    report = check_folder(folder, phase="pre-render")
    assert any(row.code == "BEATS004" and "front" in row.message for row in report.issues)


def test_pre_render_rejects_voice_from_another_timeline(tmp_path):
    folder = _episode(tmp_path, timeline={**TIMELINE_OK, "voice_sha256": "wrong-file"})
    report = check_folder(folder, phase="pre-render")
    assert "VOICE002" in _codes(report)


def test_sb011_warns_on_stiff_written_english_translationese(tmp_path):
    board = _board([
        {"id": 1, "narration": "第一句。", "scene": "walk",
         "narration_en": "Of course, we should not just ask for a conclusion; furthermore, it does not guarantee accuracy."},
        {"id": 2, "narration": "第二句。", "scene": "walk",
         "narration_en": "In the end, you should not hand over your judgment."},
    ])
    report = check_folder(_episode(tmp_path, board=board), phase="pre-tts")
    assert any(i.code == "SB011" and i.level == "warn" for i in report.issues)


def test_sb011_passes_natural_conversational_english(tmp_path):
    diagram = {"kind": "flow", "motif": "generic", "labels": ["想法", "工具"], "icons": []}
    board = _board([
        {"id": 1, "narration": "第一句。", "scene": "walk",
         "narration_en": "Don't just ask AI for a quick answer.",
         "diagram_zh": diagram, "diagram_en": diagram},
        {"id": 2, "narration": "第二句。", "scene": "walk",
         "narration_en": "Make it show its work—evidence you can actually test.",
         "diagram_zh": diagram, "diagram_en": diagram},
    ])
    report = check_folder(_episode(tmp_path, board=board), phase="pre-tts")
    assert not any(i.code == "SB011" for i in report.issues)
