import importlib.util
import json
from pathlib import Path

import numpy as np
import pytest

from robotfilm.derivatives import pick_best_highlight_window
from robotfilm.final_review import similar_scenes
from robotfilm.highlights import verify_tail
from robotfilm.robot_story import clip_timeline
from story.captions import cover_labels, readable, write_srt
from story.narrate import _split_long
from vagent.episode import series
from vagent.tts.base import SR


def test_complete_reasoning_and_actual_audio_margins():
    lines = [
        "你关注什么？",
        "一个人身边的朋友只讨论汽车。",
        "另一个人身边的朋友讨论创业。",
        "五年之后，他们的目标不同。",
        "今天试试。",
    ]
    starts = [1, 8, 15, 22, 29]
    rows = [
        dict(shot_ids=[i + 1], text=t, start_sample=a * SR, end_sample=(a + 6.7) * SR)
        for i, (t, a) in enumerate(zip(lines, starts))
    ]
    audio = np.zeros(37 * SR)
    for s in rows:
        s["end_sample"] = round(s["end_sample"])
        audio[s["start_sample"] + SR // 10 : s["end_sample"] - SR // 10] = 0.2
    t = clip_timeline({"duration": 37, "shots": [], "sentences": rows}, 0.5, 37)
    result = pick_best_highlight_window(t, voice=audio)
    assert result["shot_ids"] == [2, 3, 4]
    assert result["full_text"] == "".join(lines[1:4])
    assert 28.10 < result["end"] < 28.60
    assert result["boundary"] == "waveform"


def test_split_take_never_ends_mid_clause_and_no_forced_truncation():
    t = {
        "duration": 31,
        "sentences": [
            {"start_sample": i * 15 * SR, "end_sample": (i * 15 + 14) * SR, "text": s}
            for i, s in enumerate(["如果你试过，", "就会明白。"])
        ],
    }
    with pytest.raises(ValueError, match="complete"):
        pick_best_highlight_window(t)
    assert pick_best_highlight_window(t, max_s=31)["full_text"] == "如果你试过，就会明白。"


def test_tail_detects_extra_audio(monkeypatch):
    monkeypatch.setattr(
        "robotfilm.highlights.subprocess.check_output", lambda cmd: np.zeros(8000, dtype="f4").tobytes()
    )
    with pytest.raises(ValueError, match="Unsafe"):
        verify_tail("clip", dict(start=10, end=10.98, next_speech=10.99))


def test_caption_breaks_and_trim(tmp_path):
    line = "Could the information you take in every day be quietly steering your life?"
    assert any("every day" in line[a:b] for a, b in _split_long(line, 0, len(line)))
    subs = readable(
        [dict(start=1.5, end=2.26, text="好的参照物"), dict(start=2.31, end=4.5, text="让人看见可能性")], "zh"
    )
    assert len(subs) == 1 and subs[0]["text"] == "好的参照物 让人看见可能性"
    t = clip_timeline(dict(duration=6, shots=[dict(start=0, end=6, subs=subs)]), 1.22, 6)
    f = tmp_path / "sample.srt"
    write_srt(t, f)
    assert "00:00:00,280 --> 00:00:03,280" in f.read_text()


def test_series_question_and_duplicate_frames():
    tl = {
        "cover": {"title": "社会比较", "episode": 4},
        "shots": [{"narration": "同样跑五公里，为什么有人只当热身？"}],
    }
    assert cover_labels(tl, "zh")["subtitle"] == "第 4 集 · 社会比较"
    assert "热身" in cover_labels(tl, "zh")["title"]
    a = {"sky_signatures": ["aa", "bb", "cc"]}
    assert similar_scenes(a, a)
    assert not similar_scenes(a, {"sky_signatures": ["aa", "bb", "ff"]})


def _deliver(d, l):
    r = d / "robot2"
    media = r / "derivatives"
    media.mkdir(exist_ok=True, parents=True)
    movie = "robot2" + ("_en" if l == "en" else "") + "_portrait.mp4"
    (r / movie).write_bytes(b"test")
    meta = dict(
        start=1,
        end=21,
        duration=20,
        full_text="script",
        source_mp4="../" + movie,
        highlight_mp4=l + ".mp4",
        covers=[l + "a.png", l + "b.png"],
    )
    for name in [meta["highlight_mp4"], *meta["covers"]]:
        (media / name).write_bytes(b"test")
    (media / f"highlight_meta_{l}.json").write_text(json.dumps(meta))


def test_chinese_numbered_scripts():
    parts = series.parse_series("第一集：入门\n甲。\n第十集：实践\n乙。\n第十二集：总结\n丙。")
    assert list(parts) == [1, 10, 12]
    with pytest.raises(ValueError):
        series.parse_series("第一集：入门\n甲。\n第1集：重复\n乙。")


def test_queue_isolates_languages_and_rechecks_missing_files(monkeypatch, tmp_path):
    text = "系列主题\n第1集：信息——输入\n第一篇。\n# 第2集：观察\n第二篇。"
    calls = []

    def run(script, folder, *, langs, **kwargs):
        calls.append((script, langs[0]))
        if calls == [("第一篇。", "zh")]:
            raise RuntimeError("voice")
        _deliver(folder, langs[0])

    monkeypatch.setattr(series, "run_autonomous_director", run)
    assert len(series.run_series(text, tmp_path, plan=True)["jobs"]) == 4
    assert not calls
    state = series.run_series(text, tmp_path, retries=0)
    assert state["jobs"]["01_zh"]["status"] == "failed"
    assert state["jobs"]["01_en"]["status"] == "done"
    state = series.run_series(text, tmp_path)
    assert len(calls) == 5 and calls[-1] == ("第一篇。", "zh")
    assert state["jobs"]["01_zh"]["attempts"] == 2
    series.run_series(text, tmp_path)
    assert len(calls) == 5
    (tmp_path / "02_观察/robot2/derivatives/ena.png").unlink()
    series.run_series(text, tmp_path)
    assert calls[5:] == [("第二篇。", "en")]
    assert (tmp_path / "分集审片.html").is_file()
    series.run_series(text, tmp_path, archive=True)
    assert (tmp_path / "01_信息/robot2_portrait.mp4").exists()
    series.run_series(text, tmp_path, archive=True)
    assert len(calls) == 6
    with pytest.raises(ValueError):
        series.run_series(text.replace("第二篇。", "改。"), tmp_path)


def test_archive_promotes_relative_paths_and_keeps_sources(tmp_path):
    spec = importlib.util.spec_from_file_location(
        "clean_output", series.REPO_ROOT / "skill/make-video/clean_output.py"
    )
    clean = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(clean)
    _deliver(tmp_path, "zh")
    for rel in ("storyboard.json", "robot2/beats.py", "robot2/manim_sky_zh.py"):
        (tmp_path / rel).write_text("x")
    clean.clean(tmp_path, True, keep_source=True)
    assert series._complete(tmp_path, "zh") == "robot2_portrait.mp4"
    assert (tmp_path / "robot2/manim_sky_zh.py").exists()
    meta = tmp_path / "derivatives/highlight_meta_zh.json"
    data = json.loads(meta.read_text())
    data["source_mp4"] = "/legacy/robot2/robot2_portrait.mp4"
    meta.write_text(json.dumps(data))
    assert clean.repair_metadata(tmp_path) == 4
    assert json.loads(meta.read_text())["source_mp4"] == "../robot2_portrait.mp4"
    (tmp_path / "derivatives/zha.png").unlink()
    with pytest.raises(FileNotFoundError):
        clean.repair_metadata(tmp_path)
