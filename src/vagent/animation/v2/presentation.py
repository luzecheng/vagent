"""Typography only for demonstrations and review. Never added to narrative frames."""

from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess

from PIL import Image, ImageDraw, ImageFont
from .media import encode_args, inspect, run, soundtrack_check
from .cache import save


@lru_cache
def face(size):
    for path in [
        "/System/Library/Fonts/STHeiti Medium.ttc",
        "/System/Library/Fonts/Hiragino Sans GB.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]:
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    raise RuntimeError("Install a CJK font for the demonstration labels")


def plaque(label, detail, idx, total):
    im = Image.new("RGBA", (988, 150))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 0, 987, 149), radius=33, fill=(9, 33, 40, 232))
    d.rounded_rectangle((27, 24, 132, 126), radius=23, fill="#ffc86c")
    d.text((80, 73), f"{idx:02}", anchor="mm", font=face(45), fill="#163033")
    d.text((163, 49), label, anchor="lm", font=face(46), fill="#fff5df")
    d.text((165, 106), detail, anchor="lm", font=face(28), fill="#bdd7d4")
    d.text((947, 74), f"{idx} / {total}", anchor="rm", font=face(29), fill="#ffcf76")
    return im


def demo(frames, wav, target, labels, cues):
    # Feed labels as a second, time-varying video track. Only static captions
    # are rasterised here. All character motion comes from the scene renderer.
    with TemporaryDirectory(dir=target.parent) as tmp:
        tmp = Path(tmp)
        for i, path in enumerate(frames):
            (tmp / f"f{i:05d}.jpg").symlink_to(path.resolve())
        for i, (start, title, sub) in enumerate(labels):
            plate = tmp / f"plate{i}.png"
            plaque(title, sub, i + 1, len(labels)).save(plate)
            for n in range(start, labels[i + 1][0] if i + 1 < len(labels) else len(frames)):
                (tmp / f"l{n:05d}.png").symlink_to(plate.resolve())
        movie = tmp / "candidate.mp4"
        cover = tmp / "cover.jpg"
        with Image.open(frames[min(18, len(frames) - 1)]) as im:
            im.resize((1080, 1920), Image.Resampling.LANCZOS).save(cover, quality=96)
        args = encode_args(quality=17)
        args[1] = "[film]"
        run(
            "ffmpeg",
            "-v",
            "error",
            "-xerror",
            "-framerate",
            30,
            "-i",
            tmp / "f%05d.jpg",
            "-i",
            wav,
            "-i",
            cover,
            "-framerate",
            30,
            "-i",
            tmp / "l%05d.png",
            "-filter_complex",
            "[0:v]scale=1080:1920:flags=lanczos:in_range=full:out_range=tv:in_color_matrix=bt601:out_color_matrix=bt709,setsar=1[scene];[scene][3:v]overlay=x=46:y=1660:shortest=1,format=yuv420p[film]",
            *args,
            movie,
        )
        report = inspect(movie, len(frames))
        report.update(labels=labels, shots=len(labels), aac_offset_samples=soundtrack_check(movie, wav, cues))
        movie.replace(target)
        save(target.with_suffix(".json"), report)
        return report


def sheet(movie, frames, output, cols=5, width=216):
    sel = "+".join(f"eq(n\\,{i})" for i in sorted(set(frames)))
    rows = (len(set(frames)) + cols - 1) // cols
    run(
        "ffmpeg",
        "-y",
        "-v",
        "error",
        "-xerror",
        "-i",
        movie,
        "-map",
        "0:V:0",
        "-vf",
        f"select={sel},scale={width}:-2,tile={cols}x{rows}:padding=4:margin=4:color=0x102027",
        "-frames:v",
        1,
        "-q:v",
        2,
        output,
    )
