"""Assemble and approve a new master in a staging folder before local release."""

from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from PIL import Image, ImageDraw
from ..cinema_ep2.publish import read, plate
from ..cinema_ep2.screening import write_page
from ..cinema_ep2.finish2 import snapshot
from ..v2.media import encode_args
from ..v2.cache import save
from ..viewer import library
from .checks import check
from .story import CHAPTERS, FLASHES
from .finish import edit
from .rhythm import cue_sheet, step_at


def encode(root, board, tmp, preview):
    size = (384, 216) if preview else (1280, 720)
    step = step_at(0, preview)
    build = root / "build"
    folder = build / ("rush" if preview else "frames")
    rows = read(build / "poses.json")
    photos = [snapshot(plate(folder, n - 1, step_at(n - 1, preview), size, board)) for n in FLASHES]
    for photo, key in zip(photos, ("left", "right", "portrait", "flight")):
        photo.save(tmp / (key + ".jpg"), quality=98, subsampling=0)
    thumb = tmp / "thumbs"
    thumb.mkdir()
    selects = {}
    for j, (r, end) in enumerate(zip(board["shots"], board["shots"][1:] + [dict(start=60)])):
        special = {
            "salon": 7,
            "tie": 56,
            "finder": 122,
            "switch": 220,
            "handoff": 445,
            "launch": 690,
            "kick": 752,
            "invert": 885,
            "wide": 1053,
            "echo": 1237,
            "flight": 1296,
            "silence": 1342,
            "drop": 1362,
            "print": 1404,
            "again": 1434,
        }
        n = special.get(r["id"], round((r["start"] * 0.49 + end["start"] * 0.51) * 24))
        selects[n] = (j, r["id"])
    sheet = Image.new("RGB", (4 * 320, ((len(selects) + 3) // 4) * 205), "#101b1c")
    pen = ImageDraw.Draw(sheet)
    name = "preview.mp4" if preview else "animation_zh.mp4"
    movie = tmp / name
    first = plate(folder, 0, step, size, board)
    first.save(tmp / "cover.jpg", quality=97, subsampling=0)
    cmd = [
        "ffmpeg",
        "-nostdin",
        "-v",
        "error",
        "-xerror",
        "-f",
        "rawvideo",
        "-pixel_format",
        "rgb24",
        "-video_size",
        f"{size[0]}x{size[1]}",
        "-framerate",
        "24",
        "-i",
        "pipe:0",
        "-i",
        str(build / "mix.wav"),
        "-i",
        str(tmp / "cover.jpg"),
        "-filter:v:0",
        f"scale={size[0]}:{size[1]}:out_color_matrix=bt709,setsar=1",
        *encode_args(quality=15),
        str(movie),
    ]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as proc:
        with proc.stdin as pipe:
            for n in range(1440):
                step = step_at(n, preview)
                if n % step == 0:
                    source = folder.with_name(folder.name + "_insert") if 1365 <= n < 1383 else folder
                    current = plate(source, n, step, size, board)
                frame = edit(current.copy(), n, rows, photos, board["grade"])
                if n in selects:
                    j, key = selects[n]
                    tile = frame.resize((320, 180), Image.Resampling.LANCZOS)
                    tile.save(thumb / (key + ".jpg"), quality=92)
                    x = j % 4 * 320
                    y = j // 4 * 205
                    sheet.paste(tile, (x, y))
                    pen.text((x + 8, y + 185), f"{j+1:02}  /  {n/24:05.2f} s    {key}", fill="#ffe1a8")
                pipe.write(frame.tobytes())
                if n % 144 == 0:
                    print("COMPOSE", n, flush=True)
    if proc.returncode:
        raise RuntimeError("FFmpeg did not finish")
    sheet.save(tmp / "shots.jpg", quality=95, subsampling=0)
    return movie


def publish(root, board, preview=False):
    build = root / "build"
    with TemporaryDirectory(dir=build, prefix=".grade-") as td:
        tmp = Path(td)
        save(build / "timing.json", cue_sheet(board, read(build / "sound.json")))
        movie = encode(root, board, tmp, preview)
        report = check(root, board, movie, preview)
        if not preview:
            from ...qa.motion_review import write_checks

            write_checks(root, board, movie=movie, candidate=movie.name)
        save(tmp / "review.json", report)
        if not (preview and (root / "rendered.json").exists()):
            (build / "thumbs").mkdir(exist_ok=True)
            for image in (tmp / "thumbs").glob("*.jpg"):
                image.replace(build / "thumbs" / image.name)
            shutil.copyfile(tmp / "cover.jpg", build / "frame-0001.jpg")
            save(build / "board.json", board)
        for name in [
            "cover.jpg",
            "shots.jpg",
            "review.json",
            "portrait.jpg",
            "left.jpg",
            "right.jpg",
            "flight.jpg",
        ]:
            dst = build / ("preview_" + name) if preview else (build if name == "cover.jpg" else root) / name
            (tmp / name).replace(dst)
        movie.replace(root / movie.name)
        save(root / ("build/preview_board.json" if preview else "rendered.json"), board)
        if not preview:
            from ..publishing import write_notes

            write_notes(root)
        write_page(root, board, report, episode=4, chapters=CHAPTERS, scene="Wink.blend")
        if root.parent.name == "Animation-Studio":
            library(root.parent)
    return root / movie.name
