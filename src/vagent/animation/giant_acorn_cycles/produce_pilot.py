"""Package the 10-Second Cycles Pilot into VAgent Animation Studio (MP4 + SeedAudio 1.5 audio mux + gallery).

Run ONLY after GPU is free:
  # 1. Lookdev check (6 key frames at 540x960 Cycles)
  .venv/bin/python -m vagent.animation.giant_acorn_cycles.produce_pilot output/Animation-Studio/GiantAcorn-Pilot-Cycles --lookdev

  # 2. Full 10s Cycles render (300 frames @ 30fps, 1080x1920)
  .venv/bin/python -m vagent.animation.giant_acorn_cycles.produce_pilot output/Animation-Studio/GiantAcorn-Pilot-Cycles --samples 20

  # 3. Mux SeedAudio 1.5 movie-grade audio once generated via `seedaudio15` skill
  .venv/bin/python -m vagent.animation.giant_acorn_cycles.produce_pilot output/Animation-Studio/GiantAcorn-Pilot-Cycles --mux-only --audio <seedaudio15.wav>
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import time
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
DURATION_S = 10.0
FPS = 30
TOTAL_FRAMES = 300

SHOTS = (
    (1, 0, 3, "黄金时刻逆光树梢，卷卷吐舌专注慢动作伸爪逼近闪光巨无霸橡果", "抒情弦乐华尔兹、微风树叶、轻缓心跳"),
    (2, 3, 5, "螺旋卷毛小鸭啾啾拍翅欢快落枝歪头啾鸣，卷卷僵住睁大眼睛", "唱片刮停死寂、小翅膀扑棱、清脆一声啾"),
    (3, 5, 7, "极近景特写：啾啾一脸天真抬起小橘脚丫一勾，果蒂脆断木屑飞溅", "留白静音、清脆干木折断咔嗒声、小金毛轻弹"),
    (4, 7, 10, "巨无霸橡果砸扁卷卷脑袋，悬空半拍错拍眨眼抱果坠落，啾啾歪头扑翅", "沉闷敲头咚声、卡通下坠哨音、树叶哗啦"),
)


def _run_blender(project: Path, mode: str, *extra: str, samples: int = 22, res_x: int = 720, res_y: int = 1280):
    cmd = [
        "blender", "-b", "--factory-startup", "--disable-autoexec", "--python-exit-code", "3",
        "-t", "7",
        "-P", str(HERE / "pilot_treetop.py"), "--", str(project), mode, *extra,
    ]
    env = {
        **os.environ,
        "PILOT_SAMPLES": str(samples),
        "PILOT_W": str(res_x),
        "PILOT_H": str(res_y),
    }
    subprocess.run(cmd, env=env, check=True)


def _load_cn_font(size: int):
    for p in ("/System/Library/Fonts/STHeiti Medium.ttc", "/System/Library/Fonts/PingFang.ttc"):
        if Path(p).is_file():
            try:
                return ImageFont.truetype(p, size)
            except OSError:
                pass
    return ImageFont.load_default()


def build_lookdev_sheet(project: Path) -> Path:
    ld = project / "build" / "lookdev_v2"
    files = sorted(ld.glob("v2_ld_*.jpg"))
    w, h = 540, 960
    sheet = Image.new("RGB", (3 * w + 4 * 10, 2 * h + 3 * 10), "#081C1C")
    draw = ImageDraw.Draw(sheet)
    for i, fp in enumerate(files[:6]):
        im = Image.open(fp).convert("RGB").resize((w, h), Image.Resampling.LANCZOS)
        x = 10 + (i % 3) * (w + 10)
        y = 10 + (i // 3) * (h + 10)
        sheet.paste(im, (x, y))
        draw.rectangle([x, y, x + 195, y + 32], fill=(8, 28, 28))
        draw.text((x + 8, y + 8), fp.stem, fill=(255, 218, 108))
    out = ld / "lookdev_v2_sheet.jpg"
    sheet.save(out, quality=95)
    return out


def build_cover_and_sheet(project: Path) -> tuple[Path, Path]:
    frames = project / "build" / "frames_v2"
    if not frames.is_dir():
        frames = project / "build" / "frames"
    # Hero cover frame: t=5.48s (f0164) Pip's mischievous sly side-eye smirk leaning over the Giant Acorn!
    src = frames / "f0164.jpg"
    if not src.is_file():
        src = frames / "f0000.jpg"
    im = Image.open(src).convert("RGB").resize((1080, 1920), Image.Resampling.LANCZOS)
    ov = Image.new("RGBA", (1080, 1920), (0, 0, 0, 0))
    dr = ImageDraw.Draw(ov)
    for y in range(1380, 1920):
        a = int(195 * ((y - 1380) / 540.0) ** 1.35)
        dr.line([(0, y), (1080, y)], fill=(8, 26, 26, a))
    dr.rounded_rectangle([270, 92, 810, 152], radius=28, fill=(8, 28, 28, 185))
    dr.text((540, 122), "Cycles 电影级 2.0 · 高空对决 10 秒样片", font=_load_cn_font(28), fill=(255, 224, 118, 255), anchor="mm")
    dr.text((540, 1625), "巨无霸橡果", font=_load_cn_font(96), fill=(255, 246, 214, 255), anchor="mm", stroke_width=4, stroke_fill=(10, 32, 30, 235))
    dr.text((540, 1732), "卷卷 × 啾啾 · 原生 720p 光追毛毡版", font=_load_cn_font(38), fill=(255, 214, 98, 255), anchor="mm")
    cov = project / "build" / "cover.jpg"
    Image.alpha_composite(im.convert("RGBA"), ov).convert("RGB").save(cov, quality=95, subsampling=0)

    # 12-frame contact sheet
    picks = [0, 40, 78, 104, 120, 158, 173, 186, 213, 222, 248, 286]
    w, h = 360, 640
    sheet = Image.new("RGB", (4 * w + 5 * 8, 3 * h + 4 * 8), "#102825")
    for i, fidx in enumerate(picks):
        fp = frames / f"f{fidx:04d}.jpg"
        if fp.is_file():
            tile = Image.open(fp).convert("RGB").resize((w, h), Image.Resampling.LANCZOS)
            sheet.paste(tile, (8 + (i % 4) * (w + 8), 8 + (i // 4) * (h + 8)))
    sh_path = project / "shots.jpg"
    sheet.save(sh_path, quality=94, subsampling=0)
    return cov, sh_path


def encode_pilot(project: Path, cover_path: Path, audio_path: Path | None = None) -> tuple[Path, dict]:
    frames = project / "build" / "frames_v2"
    if not frames.is_dir():
        frames = project / "build" / "frames"
    out_mp4 = project / "animation_zh.mp4"
    tmp_mp4 = project / "build" / "candidate.mp4"

    cmd = [
        "ffmpeg", "-y", "-v", "error", "-xerror",
        "-framerate", str(FPS), "-start_number", "0", "-i", str(frames / "f%04d.jpg"),
    ]
    if audio_path and audio_path.is_file():
        cmd.extend(["-i", str(audio_path)])
        a_map = "1:a:0"
        c_idx = "2:v:0"
    else:
        cmd.extend(["-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000"])
        a_map = "1:a:0"
        c_idx = "2:v:0"
    cmd.extend(["-i", str(cover_path)])
    cmd.extend([
        "-map", "0:v:0", "-map", a_map, "-map", c_idx,
        "-filter:v:0", "scale=1080:1920:flags=lanczos,scale=in_range=full:out_range=tv:in_color_matrix=bt601:out_color_matrix=bt709,format=yuv420p",
        "-c:v:0", "libx264", "-preset", "slow", "-crf", "15", "-g", "30",
        "-color_primaries:v:0", "bt709", "-color_trc:v:0", "bt709", "-colorspace:v:0", "bt709",
        "-c:a", "aac", "-ar", "48000", "-b:a", "224k", "-metadata:s:a:0", "language=zxx",
        "-c:v:1", "copy", "-disposition:v:1", "attached_pic",
        "-metadata", "title=第 1 集：巨无霸橡果 · 高空对决（Cycles 样片）",
        "-t", str(DURATION_S), "-movflags", "+faststart",
        str(tmp_mp4),
    ])
    subprocess.run(cmd, check=True)
    tmp_mp4.replace(out_mp4)
    report = {
        "file": out_mp4.name,
        "width": 1080,
        "height": 1920,
        "fps": FPS,
        "internal_render_resolution": "720x1280",
        "internal_animation_cadence_fps": FPS,
        "duration_s": DURATION_S,
        "dialogue": False,
        "engine": "CYCLES 2.0 (Apple Silicon Metal + 115k Wool Hair Curves + 6-Light Deep Emerald Forest Rig)",
        "audio_source": str(audio_path) if audio_path else "silent_placeholder_ready_for_seedaudio15",
        "sha256": hashlib.sha256(out_mp4.read_bytes()).hexdigest(),
    }
    return out_mp4, report


def write_metadata(project: Path, report: dict):
    shots_payload = [{"id": i, "start": a, "end": b, "visual": v, "sound": s, "notes": ""} for i, a, b, v, s in SHOTS]
    board = {
        "format": "vagent.curly/1",
        "title": "第 1 集：巨无霸橡果 · 高空对决（卷卷×啾啾 Cycles 样片）",
        "lang": "zh",
        "dialogue": False,
        "timeline": "timeline.json",
        "episode_start": 76,
        "episode_end": 86,
        "fps": 30,
        "shots": shots_payload,
    }
    raw = json.dumps(board, ensure_ascii=False, indent=2) + "\n"
    (project / "animation.json").write_text(raw, encoding="utf-8")
    (project / "build" / "board.json").write_text(raw, encoding="utf-8")
    (project / "rendered.json").write_text(raw, encoding="utf-8")
    (project / "timeline.json").write_text(json.dumps({"title": board["title"], "fps": 30, "duration": 10, "shots": shots_payload}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (project / "review.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (project / "studio.html").write_text(
        f'<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>{board["title"]}</title>'
        f'<body style="background:#112320;color:#fff8e8;font:15px system-ui;max-width:960px;margin:auto;padding:24px">'
        f'<h1>{board["title"]}</h1><video controls playsinline poster="build/cover.jpg" src="animation_zh.mp4" '
        f'style="width:min(100%,420px);border-radius:14px;display:block;margin:16px 0"></video>'
        f'<p><a href="shots.jpg" style="color:#ffd166">查看 12 帧总览</a> · '
        f'<a href="GiantAcorn_Pilot_Cycles.blend" style="color:#ffd166">下载 Cycles .blend 工程</a></p></body></html>',
        encoding="utf-8",
    )


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("project", type=Path)
    ap.add_argument("--lookdev", action="store_true", help="Render 6 Cycles lookdev frames only")
    ap.add_argument("--mux-only", action="store_true", help="Re-mux existing frames with new audio")
    ap.add_argument("--audio", type=Path, help="Optional SeedAudio 1.5 soundtrack (.wav/.mp3)")
    ap.add_argument("--samples", type=int, default=20)
    ap.add_argument("--preview-540", action="store_true", help="Render 540x960 faster Cycles pass")
    args = ap.parse_args()

    project = args.project.resolve()
    project.mkdir(parents=True, exist_ok=True)
    if args.lookdev:
        _run_blender(project, "lookdev", samples=args.samples, res_x=720, res_y=1280)
        sheet = build_lookdev_sheet(project)
        print(f"Native-HD Lookdev v2 sheet ready -> {sheet}", flush=True)
        return

    if not args.mux_only:
        rx, ry = (720, 1280) if args.preview_540 else (1080, 1920)
        _run_blender(project, "save", samples=args.samples, res_x=rx, res_y=ry)
        _run_blender(project, "render", "0", str(TOTAL_FRAMES), samples=args.samples, res_x=rx, res_y=ry)

    cov, _ = build_cover_and_sheet(project)
    mp4, rep = encode_pilot(project, cov, audio_path=args.audio)
    write_metadata(project, rep)
    print(f"Pilot ready -> {mp4}", flush=True)


if __name__ == "__main__":
    main()
