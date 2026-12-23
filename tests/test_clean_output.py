"""Public copies stay small. Preserve the editable project and allow-list cache cleanup."""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("clean_output", ROOT / "skill/make-video/clean_output.py")
clean_output = importlib.util.module_from_spec(spec)
spec.loader.exec_module(clean_output)


def test_animation_studio_project_survives_robot_cleanup(tmp_path, monkeypatch):
    for name in ("animation.json", "studio.html", "publish_notes.md", "animation_en.mp4"):
        (tmp_path / name).write_text("x")
    monkeypatch.setattr(clean_output, "_trash_paths", lambda paths: (_ for _ in ()).throw(AssertionError(paths)))
    assert not clean_output.is_episode(tmp_path)
    clean_output.clean(tmp_path, go=True)
    assert len(list(tmp_path.iterdir())) == 4


def test_keeps_only_publishable_deliverables(reviewed_stub_media, tmp_path, monkeypatch):
    d = tmp_path / "2026-11-11_x"
    for rel in ("publish_notes.md", "script_zh.txt", "script_en.txt", "storyboard.json", "build/voice.wav", "robot2/robot2_portrait.mp4",
                "robot2/robot2_en_portrait.mp4", "robot2/beats.py", "robot2/frames/道具图_v1.png",
                "robot2/review/sheet_portrait.png", "robot2/review/30424733d2f451c15ba796faa1a34c2c.jpg"):
        (d / rel).parent.mkdir(parents=True, exist_ok=True)
        (d / rel).write_text("x")
    from vagent import delivery

    (d / "storyboard.json").write_text("{}")
    monkeypatch.setattr(delivery, "_check_movie", lambda *args: None)
    monkeypatch.setattr(delivery, "_trash", lambda paths: (_ for _ in ()).throw(AssertionError(paths)))
    clean_output.clean(d, go=True)
    dest = tmp_path / "视频成品" / d.name
    assert {p.name for p in dest.iterdir()} == {"中文版.mp4", "英文版.mp4", "发布文案.md"}
    assert (dest / "发布文案.md").read_text() == "x"
    archive = tmp_path / "制作工程" / d.name
    assert not d.exists() and archive.is_dir()
    for item in ("storyboard.json", "robot2/beats.py", "build/voice.wav", "robot2/frames/道具图_v1.png",
                 "robot2/review/sheet_portrait.png", "script_zh.txt", "script_en.txt"):
        assert (archive / item).is_file()
    # Re-delivering an already-archived project in 制作工程 stays in place without duplicating.
    clean_output.clean(archive, go=True)
    assert archive.is_dir() and not (tmp_path / "制作工程" / f"{d.name} (2)").exists()


def test_keep_audio_preserves_reusable_voice_and_timelines(reviewed_stub_media, tmp_path, monkeypatch):
    d = tmp_path / "2026-12-02_keep"
    for rel in (
        "publish_notes.md",
        "script_zh.txt",
        "script_en.txt",
        "timeline.json",
        "timeline_en.json",
        "storyboard.json",
        "build/voice.wav",
        "build/voice_en.wav",
        "build/voice_hook.wav",
        "build/voice_review_zh.json",
        "build/zh/mix_temp.wav",
        "build/robot2_zh/voice_norm.wav",
        "build/robot2_zh/premix.wav",
        "build/robot2_zh/sfx_pcm/pop.wav",
        "build/robot2_zh_with_hook_sfx.wav",
        "robot2/robot2_portrait.mp4",
        "robot2/three3d_cache_zh/abc/frames/frame_00000.png",
        "robot2/manim/sky_zh/SkyExplainFull_abcd1234.mov",
        "robot2/manim/sky_zh/_media_abcd1234/videos/partial.mov",
        "robot2/manim/sky_zh/_media_abcd1234/texts/chunk.svg",
    ):
        (d / rel).parent.mkdir(parents=True, exist_ok=True)
        (d / rel).write_text("x")

    from vagent import delivery

    (d / "storyboard.json").write_text("{}")
    monkeypatch.setattr(delivery, "_check_movie", lambda *args: None)
    trashed = []

    def recycle(paths):
        for p in paths:
            trashed.append(p.relative_to(d).as_posix())
            p.unlink()

    monkeypatch.setattr(delivery, "_trash", recycle)
    clean_output.clean(d, go=True, keep_audio=True)
    assert set(trashed) == {
        "robot2/three3d_cache_zh/abc/frames/frame_00000.png",
        "robot2/manim/sky_zh/_media_abcd1234/videos/partial.mov",
        "robot2/manim/sky_zh/_media_abcd1234/texts/chunk.svg",
        "build/zh/mix_temp.wav",
        "build/voice_hook.wav",
        "build/robot2_zh/voice_norm.wav",
        "build/robot2_zh/premix.wav",
        "build/robot2_zh/sfx_pcm/pop.wav",
        "build/robot2_zh_with_hook_sfx.wav",
    }
    archive = tmp_path / "制作工程" / d.name
    assert not d.exists() and archive.is_dir()
    assert not (archive / "build/zh/mix_temp.wav").exists()
    assert not (archive / "robot2/manim/sky_zh/_media_abcd1234").exists()
    assert (archive / "robot2/manim/sky_zh/SkyExplainFull_abcd1234.mov").is_file()
    for rel in ("build/voice.wav", "build/voice_en.wav", "build/voice_review_zh.json",
                "timeline.json", "timeline_en.json", "storyboard.json", "robot2/robot2_portrait.mp4"):
        assert (archive / rel).is_file()


def test_source_cleanup_preserves_speech_plans(tmp_path, monkeypatch):
    (tmp_path / "robot2").mkdir()
    (tmp_path / "publish_notes.md").write_text("x")
    plans = [tmp_path / "robot2" / f"motion_plan_{lang}.json" for lang in ("zh", "en")]
    for path in plans:
        path.write_text("{}")
    monkeypatch.setattr(clean_output, "_trash_paths", lambda paths: (_ for _ in ()).throw(AssertionError(paths)))
    clean_output.clean(tmp_path, go=True, keep_source=True)
    assert all(path.is_file() for path in plans)
