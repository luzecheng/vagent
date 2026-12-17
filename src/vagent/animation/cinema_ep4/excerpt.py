"""Review an action shot or completed range while other plates are still in flight."""

from pathlib import Path
import argparse, subprocess
from tempfile import TemporaryDirectory
from ..cinema_ep2.publish import read, plate
from ..cinema_ep2.finish2 import snapshot
from ..cinema_v3.delivery import _verify
from ..v2.media import encode_args
from ..v2.cache import save, fingerprint, digest
from .story import FLASHES
from .workflow import board_at, validate
from .finish import edit


def render(root, preview=False):
    board = board_at(root)
    validate(root, board)
    first, stop = 1176, 1440
    build = root / "build"
    rows = read(build / "poses.json")
    size = (384, 216) if preview else (1280, 720)
    cache = "rush" if preview else "frames"

    def load(n):
        return plate(build / (cache + "_insert" if 1365 <= n < 1383 else cache), n, 1, size, board)

    photos = [None, None, None, snapshot(plate(build / cache, 1370, 1, size, board))]
    name = "preview_finale" if preview else "finale_11s"
    seconds = (stop - first) / 24
    with TemporaryDirectory(dir=build) as work:
        tmp = Path(work)
        cover = tmp / "cover.jpg"
        movie = tmp / (name + ".mp4")
        load(first).save(cover, quality=97, subsampling=0)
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
            "-ss",
            str(first / 24),
            "-t",
            str(seconds),
            "-i",
            str(build / "mix.wav"),
            "-i",
            str(cover),
            "-filter:v:0",
            f"scale={size[0]}:{size[1]}:out_color_matrix=bt709,setsar=1",
            "-af",
            f"afade=t=in:d=0.01,afade=t=out:st={max(0,seconds-.05)}:d=0.05",
            *encode_args(quality=15),
            str(movie),
        ]
        with subprocess.Popen(cmd, stdin=subprocess.PIPE) as proc:
            with proc.stdin as pipe:
                for n in range(first, stop):
                    pipe.write(edit(load(n), n, rows, photos, board["grade"]).tobytes())
        if proc.returncode:
            raise RuntimeError("Excerpt encoding failed")
        proof = _verify(movie, size, stop - first, 24)
        save(
            build / (name + ".json"),
            dict(proof, first=first, stop=stop, sha256=digest(movie), board=fingerprint(board)),
        )
        return movie.replace((build if preview else root) / movie.name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("--preview", action="store_true")
    args = parser.parse_args()
    print(render(args.project.resolve(), args.preview))
