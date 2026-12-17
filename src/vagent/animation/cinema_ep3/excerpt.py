"""Review an action shot or completed range while other plates are still in flight."""

from pathlib import Path
import argparse, subprocess
from tempfile import TemporaryDirectory
from ..cinema_ep2.publish import read, plate
from ..cinema_ep2.finish2 import snapshot
from ..cinema_v3.delivery import _verify
from ..v2.media import encode_args
from ..v2.cache import save, fingerprint
from .story import FLASHES
from .workflow import board_at, validate
from .finish import edit


def render(root, first=432, stop=984):
    board = board_at(root)
    validate(root, board)
    if not 0 <= first < stop <= 1440:
        raise ValueError("Expected a half-open range within 0..1440")
    build = root / "build"
    rows = read(build / "poses.json")
    size = (1280, 720)

    def load(n):
        return plate(build / "frames", n, 1, size, board)

    photos = [
        snapshot(load(f - 1)) if first < end and stop > f else None
        for f, end in zip(FLASHES, (864, 1200, 1425))
    ]
    name = "action_23s" if (first, stop) == (432, 984) else f"frames_{first}_{stop}"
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
            "1280x720",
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
            "scale=1280:720:out_color_matrix=bt709,setsar=1",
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
        save(build / (name + ".json"), dict(proof, first=first, stop=stop, board=fingerprint(board)))
        movie.replace(root / movie.name)
        return root / movie.name


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("--first", type=int, default=432)
    parser.add_argument("--stop", type=int, default=984)
    args = parser.parse_args()
    print(render(args.project.resolve(), args.first, args.stop))
