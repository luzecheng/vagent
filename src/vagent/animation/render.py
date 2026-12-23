"""Local previews and deliverables for the Animation Studio project format."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from PIL import Image, ImageStat

from vagent.config import PROJECT

from .board import Board
from .score import mix
from .timeline import COVER_TIME, prepare, subtitles

ENGINE = PROJECT / "three_robot" / "engine"
STAGE = ENGINE / "animation" / "index.html"
STORYBOOK_RENDERER = ENGINE / "render_storybook.mjs"


def _node():
    import os
    import shutil

    for candidate in (
        os.environ.get("VAGENT_NODE_BIN"),
        "/opt/homebrew/opt/node@22/bin/node",
        "/usr/local/opt/node@22/bin/node",
        shutil.which("node"),
    ):
        if candidate and Path(candidate).is_file():
            check = subprocess.run(
                [candidate, "-e", "process.exit(typeof WebSocket==='function'?0:1)"],
                capture_output=True,
                timeout=10,
            )
            if check.returncode == 0:
                return candidate
    raise RuntimeError("Animation Studio needs Node.js 22+ with WebSocket support")


def _run(*cmd):
    subprocess.run([str(v) for v in cmd], check=True)


def _webgl(path, board, duration, *, qa=False, workers=1):
    width, height, fps = (360, 640, 10) if qa else (1080, 1920, 30)
    stage_html = {
        "vagent.family/1": STAGE.with_name("bedroom.html"),
        "vagent.wild/1": STAGE.parent / "wild/index.html",
    }.get(board.format, STAGE)
    _run(
        _node(),
        STORYBOOK_RENDERER,
        "--html",
        stage_html,
        "--plan",
        path.with_suffix(".json"),
        "--out",
        path,
        "--duration",
        duration,
        "--lang",
        board.lang,
        "--workers",
        workers,
        "--fps",
        fps,
        "--width",
        width,
        "--height",
        height,
    )


def _probe(video):
    out = subprocess.check_output(["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(video)])
    return json.loads(out)["streams"]


def _preview(board, plan, folder):
    build = folder / "build"
    times = [COVER_TIME] + [(s["start"] + s["end"]) / 2 for s in plan["lines"]] + [plan["duration"] - 1.42]
    path = build / "preview.mp4"
    path.with_suffix(".json").write_text(json.dumps({**plan, "qa": times}))
    _webgl(path, board, len(times) / 10, qa=True)
    if int(_probe(path)[0]["nb_frames"]) != len(times):
        raise ValueError("Incomplete 3D preflight")
    _run("ffmpeg", "-loglevel", "error", "-y", "-i", path, "-q:v", "2", build / "frame-%04d.jpg")
    cols = min(len(times), 5)
    # A compact index complements full-size, individually selectable frames in the viewer.
    sheet = Image.new("RGB", (cols * 180, ((len(times) + cols - 1) // cols) * 320))
    for i in range(len(times)):
        with Image.open(build / f"frame-{i+1:04}.jpg") as im:
            if ImageStat.Stat(im.convert("L")).stddev[0] < 4:
                raise ValueError(f"Blank preview at {times[i]:.2f}s")
            sheet.paste(im.resize((180, 320)), (180 * (i % cols), 320 * (i // cols)))
    sheet.save(folder / "shots.jpg", quality=91)
    return times


def _mux(stage, audio, cover, output, board, *, copy_audio=False):
    """Store a JPEG as MP4 cover art while keeping the main H.264 stream intact."""
    audio_args = (["-c:a", "copy"] if copy_audio else [
        "-af", "loudnorm=I=-16:TP=-1.6:LRA=9", "-c:a", "aac", "-ar", 48000, "-b:a", "224k",
    ])
    _run(
        "ffmpeg", "-v", "error", "-y", "-i", stage, "-i", audio, "-i", cover,
        "-map", "0:V:0", "-map", "1:a:0", "-map", "2:v:0",
        "-c:v", "copy", "-disposition:v:1", "attached_pic", *audio_args,
        "-metadata", f"title={board.title}",
        "-metadata:s:a:0", "language=" + ("eng" if board.lang == "en" else "zho"),
        "-movflags", "+faststart", output,
    )


def _first_frame(video, target):
    _run("ffmpeg", "-v", "error", "-y", "-i", video, "-map", "0:V:0",
         "-frames:v", 1, "-q:v", 1, target)
    with Image.open(target) as image:
        if image.size != (1080, 1920) or ImageStat.Stat(image.convert("L")).stddev[0] < 4:
            raise ValueError("Blank or incorrectly sized animation cover")


def verify(video, plan):
    streams = _probe(video)
    art = [s for s in streams if s.get("disposition", {}).get("attached_pic")]
    if len(art) != 1 or (art[0]["codec_name"], art[0]["width"], art[0]["height"]) != ("mjpeg", 1080, 1920):
        raise ValueError("Expected one embedded 1080×1920 JPEG cover")
    v = next((s for s in streams if s["codec_type"] == "video" and s not in art), {})
    a = next((s for s in streams if s["codec_type"] == "audio"), {})
    if (v.get("width"), v.get("height"), v.get("r_frame_rate"), int(v.get("nb_frames", 0))) != (
        1080,
        1920,
        "30/1",
        plan["frames"],
    ):
        raise ValueError("Unexpected video dimensions, frame rate or length")
    if abs(float(a.get("duration", 0)) - plan["duration"]) > 0.06:
        raise ValueError("Audio length differs from the story timeline")
    _run("ffmpeg", "-v", "error", "-xerror", "-i", video, "-map", "0:V:0", "-map", "0:a:0", "-f", "null", "-")
    return {
        "frames": plan["frames"],
        "duration": plan["duration"],
        "audio": a["codec_name"],
        "embedded_cover": True,
        "captions": len(plan["subs"]),
        "shots": len(plan["lines"]),
        "estimated_alignment": [i + 1 for i, s in enumerate(plan["lines"]) if not s["exact"]],
    }


def produce(board: Board | dict, folder: Path, *, preview=False, workers=3):
    from .metal import selected as is_metal
    if is_metal(board):
        from .metal.pipeline import produce as render_metal
        return render_metal(folder, board, preview=preview)

    from .viewer import write_viewer
    from ..qa.motion_review import prepare as prepare_checks, write_checks

    active_board = board.model_dump(mode="json")
    if board.format == "vagent.wild/1":
        from .series import FORMAT, PRODUCTION, cinema_edit

        edit = cinema_edit(folder, active_board)
        if edit.get("format") == FORMAT:
            if edit.get("production") != PRODUCTION:
                raise ValueError("本集为独立横屏工程，请按本集制作说明操作，避免旧流程覆盖。")
            from .series_render import produce as produce_series

            return produce_series(folder, edit, preview=preview)
    prepare_checks(folder, active_board)
    build = folder / "build"
    if board.format == "vagent.wild/1":
        from .wild import prepare as prepare_film
        from .wild_score import mix as mix_film
    else:
        prepare_film, mix_film = prepare, mix
    plan = prepare_film(board, folder)
    cycles = board.format == "vagent.wild/1" and not preview
    (build / "board.json").write_text(board.model_dump_json(indent=2))
    if not cycles:
        times = _preview(board, plan, folder)
        write_viewer(board, folder, times)
    if preview:
        return folder / "studio.html"

    out = folder / f"animation_{board.lang}.mp4"
    mix_film(plan, build)
    stage = build / "timeline.mp4"
    if cycles:
        from .cycles_wild.finish import render_stage

        times, render_stats = render_stage(folder, plan)
    else:
        _webgl(stage, board, plan["duration"], workers=workers)
    temp = build / "export.mp4"
    cover = build / "export-cover.jpg"
    _first_frame(stage, cover)
    _mux(stage, build / "mix.wav", cover, temp, board)
    report = verify(temp, plan)
    if board.format == "vagent.wild/1":
        from .wild import inspect_cut

        report.update(inspect_cut(temp, plan, build))
        report["production"] = render_stats
    # Preserve the previous export until the new movie passes decoding and A/V checks.
    write_checks(folder, active_board, movie=temp, candidate=out.name)
    temp.replace(out)
    cover.replace(build / "cover.jpg")
    (folder / f"captions_{board.lang}.srt").write_text(subtitles(plan), encoding="utf-8")
    (folder / "review.json").write_text(json.dumps(report, indent=2))
    (folder / "rendered.json").write_text(board.model_dump_json(indent=2), encoding="utf-8")
    summary = " ".join(s.text for s in board.shots[:2])
    tags = "#3DAnimation #Storytime" if board.lang == "en" else "#三维动画 #故事时间"
    notes = f"# {board.title}\n\n{summary}\n\n{tags}\n"
    if board.format == "vagent.wild/1":
        notes = (
            f"# 《{board.series}》第{board.episode}集 · {board.title}\n\n{board.hook}\n\n"
            f"亲子讨论 · {board.question}\n\n#原创动画 #{board.theme} #动物冒险\n"
        )
    from ..delivery import write_generated_notes

    write_generated_notes(folder, notes, source="animation")
    write_viewer(board, folder, times, out)
    stage.unlink(missing_ok=True)
    from ..studio.production import observe

    observe(folder, out, board.lang)
    return out
