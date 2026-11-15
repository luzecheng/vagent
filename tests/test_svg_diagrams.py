import cairo

from robotfilm.robot_story import Film, normalize_timeline
from robotfilm.svg_diagrams import auto_plan, draw


def test_auto_plan_uses_storyboard_semantics_without_inventing_data():
    timeline = {"shots": [{"id": 1, "narration": "不断尝试、不断修改、不断学习。"}]}
    board = {"shots": [{"id": 1, "act": "成长", "highlight": ["尝试", "修改", "学习"]}]}
    plan = auto_plan(timeline, board)
    assert plan[1]["kind"] == "cycle"
    assert plan[1]["labels"] == ["尝试", "修改", "学习"]


def test_auto_plan_aligns_diagram_reveal_to_first_subtitle():
    timeline = {"shots": [{"id": 1, "start": 0.0, "end": 5.0, "subs": [
        {"start": 1.2, "end": 2.5, "text": "先打开终端"},
        {"start": 2.6, "end": 4.8, "text": "再开始创造"},
    ]}]}
    plan = auto_plan(timeline, {"shots": [{"id": 1, "diagram_zh": {
        "kind": "flow", "motif": "terminal_door", "labels": ["终端", "创造"], "icons": ["door", "tool"]
    }}]})
    assert plan[1]["reveal_at"] == 1.2
    assert plan[1]["hold_until"] == 4.8


def test_structured_diagram_overrides_legacy_keyword_fallback():
    timeline = {"shots": [{"id": 1, "narration": "不断修改和学习。"}]}
    board = {"shots": [{"id": 1, "diagram_zh": {
        "kind": "flow", "labels": ["想法", "工具"], "icons": ["bulb", "tool"]
    }}]}
    plan = auto_plan(timeline, board)
    assert plan[1]["kind"] == "flow"
    assert plan[1]["icons"] == ["bulb", "tool"]


def test_audio_motif_is_corrected_when_story_is_about_cli():
    timeline = {"shots": [{"id": 4, "narration": "开始使用 Codex CLI，把想法变成工具。"}]}
    board = {"shots": [{"id": 4, "narration": "开始使用 Codex CLI，把想法变成工具。",
                         "diagram_zh": {"kind": "flow", "motif": "audio_to_text",
                                        "labels": ["终端", "想法", "工具"],
                                        "icons": ["microphone", "file-text", "tool"]}}]}
    assert auto_plan(timeline, board)[4]["motif"] == "terminal_to_tool"


def test_svg_diagram_draws_progressive_vector_pixels():
    class Film:
        W, H, portrait, ground, height, u = 1080, 1920, True, 1300, 900, 1.0

    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 1080, 1920)
    draw(Film(), cairo.Context(surface), {"kind": "flow", "labels": ["想法", "工具"],
                                          "icons": ["bulb", "tool"], "color": (1, 1, 1)},
         2.0, 0.0, 5.0)
    pixels = bytes(surface.get_data())
    assert any(value != 0 for value in pixels)


def test_robot_timeline_clips_subtitles_to_episode_audio_duration():
    tl = {"duration": 5.0, "shots": [{"start": 0.0, "end": 5.0, "voice_end": 5.2,
                                       "subs": [{"start": 4.7, "end": 5.2, "text": "结尾"}]}]}
    normalized = normalize_timeline(tl)
    assert normalized["shots"][0]["voice_end"] == 5.0
    assert normalized["shots"][0]["subs"][0]["end"] == 5.0


def test_svg_mode_suppresses_unrelated_decorative_stations():
    film = Film.__new__(Film)
    film.svg_diagrams, film.svg_props = True, set()
    assert not film.show_station("coin")
    film.svg_props = {"terminal"}
    assert film.show_station("terminal")
    assert not film.show_station("sofa")
