"""Two uncropped, frame-locked portrait players inside one vertical comparison."""

import json
from math import cos, sin
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image, ImageDraw
from .media import run, inspect, encode_args, soundtrack_check
from .presentation import face
from .cache import save
from .slice import NAME


def background(path, report, plan):
    paper = "#f7f1e2"
    ink = "#102c32"
    muted = "#aec7c3"
    accent = "#ffbf61"
    teal = "#85dcc5"
    im = Image.new("RGB", (1080, 1920), ink)
    d = ImageDraw.Draw(im)

    def text(x, y, value, size, col=paper, anchor="lm"):
        d.text((x, y), value, font=face(size), fill=col, anchor=anchor)

    text(46, 62, "CURLY’S PHOTO STUDIO     /     S01  E01", 28, teal)
    text(42, 144, "就差这一根！", 76)
    text(490, 151, "梳毛与回弹", 40, muted)
    d.line(
        [(990 + (2 + 5 * t) * cos(t), 118 + (2 + 5 * t) * sin(t)) for t in [j * 0.05 for j in range(274)]],
        fill=accent,
        width=11,
    )
    d.line((38, 218, 1040, 218), fill="#3b5658", width=2)
    for x, version, title, col in [(24, "V1", "原片", paper), (552, "V2", "新版", accent)]:
        d.rounded_rectangle((x, 249, x + 83, 300), radius=18, fill=col)
        text(x + 41, 274, version, 29, ink, "mm")
        text(x + 102, 274, title, 34, col)
        d.rectangle((x, 320, x + 503, 1215), fill="#05191c")
    text(48, 1271, "第 7–16 秒 · 同步播放", 34)
    text(1030, 1271, "音轨  V2", 29, accent, "rm")
    d.rounded_rectangle((48, 1330, 1032, 1341), radius=5, fill="#486368")
    for key, title in [
        ("first", "轻梳"),
        ("second", "压平"),
        ("pop", "弹起"),
        ("check", "再看"),
        ("finish", "扑翅"),
    ]:
        beat = next(x for x in plan["beats"] if x["id"] == key)
        pos = 48 + 984 * beat["start"] / 270
        d.ellipse((pos - 7, 1328, pos + 7, 1342), fill=accent if key == "pop" else teal)
        text(pos, 1387, title, 28, muted, "mm")
    d.rounded_rectangle((34, 1460, 1046, 1822), radius=40, fill="#1b3d42")
    text(76, 1519, "梳齿轴线到卷毛表面的距离中位数", 31, muted)
    a = report["acceptance"]
    old = report.get("baseline", {}).get("median_tooth_axis_mm")
    text(76, 1603, f"V1   {old:.3f} mm" if old is not None else "V1", 39)
    text(540, 1603, f"V2   {a['median_tooth_axis_mm']:.4f} mm", 39, accent)
    d.line((76, 1664, 1007, 1664), fill="#446064", width=2)
    text(76, 1720, "新版反应延迟 · 以回弹为第 0 帧", 31, muted)
    labels = dict(eyes="眼", brows="眉", mouth="嘴", body="身体", tail="尾巴")
    text(
        76,
        1779,
        "      ".join(f"{value} +{a['measured_delays'][key]}" for key, value in labels.items()),
        34,
        teal,
    )
    text(48, 1876, "卷卷照相馆", 28, muted)
    text(1032, 1876, "30 FPS     /     270 FRAMES", 24, muted, "rm")
    im.save(path)


def compare(root: Path):
    report = json.loads((root / "animation_v2_qa_report.json").read_text())
    plan = json.loads((root / "build/slice/plan.json").read_text())["plan"]
    target = root / "animation_v1_v2_comparison.mp4"
    with TemporaryDirectory(dir=root / "build") as d:
        d = Path(d)
        bg = d / "bg.png"
        background(bg, report, plan)
        head = Image.new("RGBA", (12, 47), "#ffbf61")
        head.save(d / "cursor.png")
        filt = (
            "[0:V:0]scale=504:896:flags=lanczos,setsar=1[a];"
            "[1:V:0]scale=504:896:flags=lanczos,setsar=1[b];"
            "[2:v]fps=30[p];[p][a]overlay=24:320:shortest=1[left];"
            "[left][b]overlay=552:320:shortest=1[both];"
            "[both][3:v]overlay=x=42+984*t/9:y=1312,format=yuv420p[film]"
        )
        args = encode_args(art=4, quality=16)
        args[1] = "[film]"
        # Use the original PCM timeline so the comparison never compounds AAC priming.
        args[args.index("1:a:0")] = "5:a:0"
        movie = d / "review.mp4"
        run(
            "ffmpeg",
            "-v",
            "error",
            "-xerror",
            "-i",
            root / "animation_v1_baseline_9s.mp4",
            "-i",
            root / (NAME + ".mp4"),
            "-loop",
            1,
            "-framerate",
            30,
            "-i",
            bg,
            "-i",
            d / "cursor.png",
            "-i",
            root / (NAME + ".jpg"),
            "-i",
            root / "build/slice/mix.wav",
            "-filter_complex",
            filt,
            *args,
            movie,
        )
        meta = inspect(movie, 270)
        meta["aac_offset_samples"] = soundtrack_check(
            movie, root / "build/slice/mix.wav", report["acceptance"]["sound_frames"].values()
        )
        run(
            "ffmpeg",
            "-v",
            "error",
            "-ss",
            5.63,
            "-i",
            movie,
            "-map",
            "0:V:0",
            "-frames:v",
            1,
            "-q:v",
            2,
            d / "test.jpg",
        )
        movie.replace(target)
        (d / "test.jpg").replace(target.with_suffix(".jpg"))
        save(target.with_suffix(".json"), meta)
    return target
