"""The output tidy-up keeps only the publishable episode deliverables."""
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


def test_keeps_only_publishable_deliverables(tmp_path, monkeypatch):
    d = tmp_path / "2026-11-11_x"
    for rel in ("publish_notes.md", "script_zh.txt", "script_en.txt", "storyboard.json", "build/voice.wav", "robot2/robot2_portrait.mp4",
                "robot2/robot2_en_portrait.mp4", "robot2/beats.py", "robot2/frames/道具图_v1.png",
                "robot2/review/sheet_portrait.png", "robot2/review/30424733d2f451c15ba796faa1a34c2c.jpg"):
        (d / rel).parent.mkdir(parents=True, exist_ok=True)
        (d / rel).write_text("x")
    trashed = []
    monkeypatch.setattr(clean_output.subprocess, "run", lambda cmd, check: trashed.extend(Path(p) for p in cmd[1:])
                        or [p.unlink() for p in map(Path, cmd[1:])])
    clean_output.clean(d, go=True)
    left = sorted(p.relative_to(d).as_posix() for p in d.rglob("*") if p.is_file())
    assert left == ["publish_notes.md", "robot2_en_portrait.mp4", "robot2_portrait.mp4",
                    "script_en.txt", "script_zh.txt"]
    assert any(p.name.endswith(".jpg") for p in trashed)


def test_keep_audio_preserves_reusable_voice_and_timelines(tmp_path, monkeypatch):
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
        "build/voice_review_zh.json",
        "build/zh/mix_temp.wav",
        "robot2/robot2_portrait.mp4",
        "robot2/three3d_cache_zh/abc/frames/frame_00000.png",
    ):
        (d / rel).parent.mkdir(parents=True, exist_ok=True)
        (d / rel).write_text("x")

    trashed = []

    def fake_run(cmd, check):
        for p in map(Path, cmd[1:]):
            trashed.append(p)
            if p.is_dir():
                import shutil
                shutil.rmtree(p)
            elif p.exists():
                p.unlink()

    monkeypatch.setattr(clean_output.subprocess, "run", fake_run)
    clean_output.clean(d, go=True, keep_audio=True)
    left = sorted(p.relative_to(d).as_posix() for p in d.rglob("*") if p.is_file())
    assert left == [
        "build/voice.wav",
        "build/voice_en.wav",
        "build/voice_review_zh.json",
        "publish_notes.md",
        "robot2_portrait.mp4",
        "script_en.txt",
        "script_zh.txt",
        "timeline.json",
        "timeline_en.json",
    ]
    assert any(p.name == "three3d_cache_zh" for p in trashed)
    assert any(p.name == "mix_temp.wav" for p in trashed)
