"""Tests for native full-MP4 audio+video watch-fix-rewatch closed loop."""
from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess
from types import SimpleNamespace

import pytest

from vagent import cli
from vagent.qa import video_review as vr


@pytest.fixture(scope="module")
def sample_mp4(tmp_path_factory) -> bytes:
    if not shutil.which("ffmpeg"):
        pytest.skip("ffmpeg required")
    path = tmp_path_factory.mktemp("vid") / "sample.mp4"
    subprocess.run(
        [
            "ffmpeg", "-nostdin", "-v", "error",
            "-f", "lavfi", "-i", "color=c=navy:s=128x128:r=15:d=0.5",
            "-f", "lavfi", "-i", "sine=frequency=440:duration=0.5",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
            str(path),
        ],
        check=True,
    )
    return path.read_bytes()


def _make_robot_episode(tmp_path: Path, mp4_bytes: bytes) -> tuple[Path, Path]:
    ep = tmp_path / "2026-12-20_demo"
    r2 = ep / "robot2"
    r2.mkdir(parents=True)
    movie = r2 / "robot2_portrait.mp4"
    movie.write_bytes(mp4_bytes)
    (r2 / "beats.py").write_text(
        "ACTOR = 'cycles_lakeside'\nSUBTITLE_PANEL = True\nMANIM_SKY_FRAMELESS = False\nROOM_TONE = True\n",
        encoding="utf-8",
    )
    return ep, movie


def test_two_consecutive_clean_passes_succeed(tmp_path, sample_mp4):
    ep, movie = _make_robot_episode(tmp_path, sample_mp4)
    review_json = tmp_path / "clean.json"
    review_json.write_text(
        json.dumps(
            [
                {"verdict": "pass", "audio_sync_ok": True, "motion_smooth_ok": True, "summary": "第1遍音画同步流畅", "flaws": []},
                {"verdict": "pass", "audio_sync_ok": True, "motion_smooth_ok": True, "summary": "第2遍复看确认无问题", "flaws": []},
            ]
        ),
        encoding="utf-8",
    )
    res = vr.run_video_review_loop(ep, lang="zh", review_json=review_json, max_rounds=3, clean_passes_required=2)
    assert res["ok"] is True
    assert res["status"] == "passed"
    assert res["consecutive_clean_passes"] == 2
    assert len(res["rounds"]) == 2
    assert Path(res["json_path"]).is_file()
    md = Path(res["md_path"]).read_text(encoding="utf-8")
    assert "第 1 轮审看" in md and "第 2 轮审看" in md and "passed" in md
    assert res["video_info"]["has_audio"] is True
    assert vr.is_real_mp4(movie) is True


def test_watch_fix_rerender_rewatch_closed_loop(tmp_path, sample_mp4):
    from types import SimpleNamespace

    ep, movie = _make_robot_episode(tmp_path, sample_mp4)
    review_json = tmp_path / "fix_then_pass.json"
    review_json.write_text(
        json.dumps(
            [
                {
                    "verdict": "fix", "audio_sync_ok": False, "motion_smooth_ok": False,
                    "summary": "发现字幕灰框与背景底噪",
                    "flaws": [
                        {
                            "timestamp": "00:00.1",
                            "severity": "high",
                            "category": "caption_layout",
                            "problem": "底部字幕残留半透明灰框且遮挡人物",
                            "fix": "关闭 SUBTITLE_PANEL 并开启 MANIM_SKY_FRAMELESS",
                            "repair_action": {"kind": "subtitle_layout", "target": "robot2/beats.py", "params": {}},
                        },
                        {
                            "timestamp": "00:00.2",
                            "severity": "high",
                            "category": "audio_quality",
                            "problem": "人声底部有持续雨声底噪",
                            "fix": "关闭 ROOM_TONE 保持干声纯净",
                            "repair_action": {"kind": "audio_remix", "target": "robot2/beats.py", "params": {}},
                        },
                    ],
                },
                {"verdict": "pass", "audio_sync_ok": True, "motion_smooth_ok": True, "summary": "重渲后灰框与底噪均消失", "flaws": []},
                {"verdict": "pass", "audio_sync_ok": True, "motion_smooth_ok": True, "summary": "连续第二轮复看通过", "flaws": []},
            ]
        ),
        encoding="utf-8",
    )
    rerenders: list[tuple[Path, str]] = []

    def fake_rerender(folder: Path, m: Path, lang: str) -> Path:
        rerenders.append((m, lang))
        subprocess.run(["ffmpeg", "-v", "error", "-i", str(m), "-c", "copy", "-metadata",
                        "title=revision", str(m.with_name("revision.mp4"))], check=True)
        m.with_name("revision.mp4").replace(m)
        return m

    res = vr.run_video_review_loop(
        ep,
        lang="zh",
        adapter=SimpleNamespace(name="test", watch=vr.JsonVideoReviewAdapter(review_json).watch),
        auto_fix=True,
        max_rounds=3,
        clean_passes_required=2,
        rerender_fn=fake_rerender,
    )
    assert res["ok"] is True
    assert res["status"] == "passed"
    assert res["consecutive_clean_passes"] == 2
    assert len(res["rounds"]) == 3
    assert len(rerenders) == 1
    assert res["rounds"][0]["rerendered"] is True
    assert res["total_repairs"] >= 3

    beats = (ep / "robot2/beats.py").read_text(encoding="utf-8")
    assert "SUBTITLE_PANEL = False" in beats
    assert "MANIM_SKY_FRAMELESS = True" in beats
    assert "ROOM_TONE = False" in beats
    assert (ep / "robot2/beats.py.pre_video_review.bak").is_file()


def test_cli_returns_2_on_unresolved_flaws(tmp_path, sample_mp4, monkeypatch):
    ep, _ = _make_robot_episode(tmp_path, sample_mp4)
    review_json = tmp_path / "flaw.json"
    review_json.write_text(
        json.dumps(
            {
                "verdict": "fix", "audio_sync_ok": False, "motion_smooth_ok": False,
                "summary": "00:00.3 音画不同步",
                "flaws": [
                    {
                        "timestamp": "00:00.3",
                        "severity": "critical",
                        "category": "audio_sync",
                        "problem": "口型滞后声音约 0.3 秒",
                        "fix": "重新对齐音频与动作时钟",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(cli, "load_env_file", lambda: None)
    code = cli.main(["video-review", str(ep), "--lang", "zh", "--review-json", str(review_json)])
    assert code == 2
    saved = json.loads((ep / "robot2/review/video_review_replay_zh.json").read_text(encoding="utf-8"))
    assert saved["status"] == "needs_fix"
    assert saved["rounds"][0]["flaws"][0]["timestamp"] == "00:00.3"


def test_agy_adapter_invokes_plan_mode_with_video_read_prompt(tmp_path, sample_mp4, monkeypatch):
    ep, movie = _make_robot_episode(tmp_path, sample_mp4)
    seen_cmd: list[str] = []

    def fake_run(cmd, **kwargs):
        seen_cmd.extend(cmd)
        envelope = {
            "result": json.dumps(
                {
                    "verdict": "pass",
                    "summary": "全片音画清晰流畅",
                    "audio_sync_ok": True,
                    "motion_smooth_ok": True,
                    "flaws": [],
                },
                ensure_ascii=False,
            )
        }
        return SimpleNamespace(returncode=0, stdout=json.dumps(envelope), stderr="")

    monkeypatch.setattr(vr.shutil, "which", lambda name: "/usr/local/bin/agy" if name == "agy" else None)
    monkeypatch.setattr(vr.subprocess, "run", fake_run)

    adapter = vr.AgyVideoReviewAdapter()
    assert adapter.is_configured() is True
    out = adapter.watch(movie, lang="zh", round_index=1, duration_s=42.0)
    assert out["verdict"] == "pass"
    assert "--mode" in seen_cmd and "plan" in seen_cmd
    assert "--add-dir" in seen_cmd and str(movie.parent.resolve()) in seen_cmd
    prompt_text = seen_cmd[seen_cmd.index("--prompt") + 1]
    assert '["frames", "audio"]' in prompt_text
    assert str(movie.resolve()) in prompt_text


def test_resolve_adapter_priority_and_off(tmp_path, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr(vr.shutil, "which", lambda name: "/usr/local/bin/agy" if name == "agy" else None)

    assert vr.resolve_video_review_adapter("off") is None
    assert vr.resolve_video_review_adapter("auto") is None
    assert isinstance(vr.resolve_video_review_adapter("agy"), vr.AgyVideoReviewAdapter)

    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    assert isinstance(vr.resolve_video_review_adapter("auto"), vr.OpenAIVideoReviewAdapter)

    monkeypatch.setenv("GEMINI_API_KEY", "gm-test")
    assert isinstance(vr.resolve_video_review_adapter("auto"), vr.GeminiVideoReviewAdapter)

    j = tmp_path / "r.json"
    j.write_text('{"verdict":"pass","flaws":[]}', encoding="utf-8")
    assert isinstance(vr.resolve_video_review_adapter("auto", review_json=j), vr.JsonVideoReviewAdapter)


def test_director_triggers_video_review_before_delivery(tmp_path, sample_mp4, monkeypatch):
    from vagent import delivery
    from vagent.episode import director, voice_review

    order: list[str] = []

    def scaffold(script, folder, **kwargs):
        folder.mkdir(parents=True, exist_ok=True)
        board = folder / "storyboard.json"
        board.write_text(json.dumps(dict(title="测试", shots=[dict(id=1, narration=script)])), encoding="utf-8")
        return dict(storyboard_path=board)

    def fake_mod(module, args, **kwargs):
        folder = Path(args[0])
        if module == "story.render":
            (folder / "timeline.json").write_text("{}", encoding="utf-8")
            return SimpleNamespace(returncode=0)
        media = folder / "robot2/derivatives"
        media.mkdir(parents=True, exist_ok=True)
        (media.parent / "robot2_portrait.mp4").write_bytes(sample_mp4)
        (media / "zh.mp4").write_bytes(b"h")
        (media / "zha.png").write_bytes(b"p")
        (media / "highlight_meta_zh.json").write_text(
            json.dumps(dict(source_mp4="../robot2_portrait.mp4", highlight_mp4="zh.mp4", covers=["zha.png"], hook_line="hi")),
            encoding="utf-8",
        )
        return SimpleNamespace(returncode=0)

    def fake_vrev(folder, movie, lang, **kwargs):
        order.append(f"video_review:{lang}")
        assert movie.is_file() and vr.is_real_mp4(movie)
        return dict(
            status="passed",
            ok=True,
            provider="agy",
            rounds=[{"round": 1}, {"round": 2}],
            consecutive_clean_passes=2,
            total_repairs=0,
            md_path=str(folder / f"robot2/review/video_review_{lang}.md"),
        )

    def fake_finalize(folder, *, movies):
        order.append("finalize")
        return [tmp_path / "视频成品/ep/中文版"]

    monkeypatch.setattr(director.configmod, "load", dict)
    monkeypatch.setattr(director, "scaffold_episode", scaffold)
    monkeypatch.setattr(director, "_run_python_module", fake_mod)
    monkeypatch.setattr(voice_review, "check", lambda folder: None)
    monkeypatch.setattr(director, "generate_manim_sky_script", lambda *a, **kw: {})
    monkeypatch.setattr(director, "run_qa_self_heal", lambda *a, **kw: dict(ok=True, attempts=1, repairs=[]))
    monkeypatch.setattr(vr, "ensure_video_review", fake_vrev)
    monkeypatch.setattr(delivery, "finalize", fake_finalize)
    monkeypatch.setenv("VAGENT_EVOLUTION", "off")
    monkeypatch.setenv("VAGENT_VIDEO_REVIEW", "agy")

    res = director.run_autonomous_director("第1集：测试\n内容。", tmp_path / "ep", langs=("zh",))
    assert order == ["video_review:zh", "finalize"]
    assert res["video_review"]["zh"]["status"] == "passed"
    assert res["video_review"]["zh"]["consecutive_clean_passes"] == 2
