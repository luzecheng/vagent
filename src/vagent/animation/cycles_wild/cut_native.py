"""Finish the 3-shot proof from the original episode timeline, without time stretching."""

import hashlib
import json
import subprocess
import sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageStat, ImageDraw
import soundfile as sf
from ..family import read_board
from ..render import _first_frame, _mux, verify
from ..wild import inspect_cut
from ..viewer import write_viewer
from ..timeline import subtitles
from .finish import paint, font
from .selects import indices, cache, RANGES


def sequences(source):
    seq = indices()
    p = dict(source)
    begin, stop = RANGES[1]
    shift = (begin - RANGES[0][1]) / 30
    p["frames"] = len(seq)
    p["duration"] = len(seq) / 30
    p["mouth"] = [source["mouth"][i] for i in seq]
    p["lines"] = [dict(s) for s in source["lines"][3:6]]
    if [s["action"] for s in p["lines"]] != ["chase", "listen", "surge"]:
        raise ValueError("Unexpected edit for S01E01")
    for s in p["lines"]:
        for key in ("start", "end", "until"):
            s[key] = min(p["duration"], s[key] - shift)
    p["lines"][0]["start"] = RANGES[0][1] / 30
    p["subs"] = [
        dict(s, start=max(RANGES[0][1] / 30, s["start"] - shift), end=s["end"] - shift)
        for s in source["subs"]
        if begin - 1 <= s["start"] * 30 < stop
    ]
    return p


def audio(build, cut):
    for name in ["voice", "mix"]:
        audio, rate = sf.read(build / f"{name}.wav", dtype="float32")
        chunks = []
        # Lead the image by three frames at the edit. The first spoken consonant
        # starts at frame 447, during the title's silent tail in the new cut.
        for a, b in [(0, 72), (445, 932)]:
            x = audio[a * rate // 30 : b * rate // 30].copy()
            if name == "mix":
                attack = round(rate * 0.016)
                release = round(rate * (0.094 if not a else 0.36))
                x[:attack] *= np.linspace(0, 1, attack).reshape((-1,) + (1,) * (x.ndim - 1))
                x[-release:] *= np.linspace(1, 0, release).reshape((-1,) + (1,) * (x.ndim - 1))
            chunks.append(x)
        joined = np.concatenate(chunks)
        assert len(joined) == len(indices()) * rate // 30
        sf.write(cut / f"{name}.wav", joined, rate)


def export(project):
    build = project / "build"
    source = json.loads((build / "timeline.json").read_text())
    p = sequences(source)
    board = read_board((project / "animation.json").read_bytes())
    board.shots = board.shots[3:6]
    board.title = board.title + " · 光追样片"
    cut = build / "proof"
    cut.mkdir(exist_ok=True)
    (cut / "timeline.json").write_text(json.dumps(p, ensure_ascii=False, indent=2))
    audio(build, cut)
    plates = cache(build)
    seq = indices()
    if plates.name != (build / "native.txt").read_text():
        raise RuntimeError("Native cache mismatch")
    paths = [plates / f"f{i:04d}.jpg" for i in seq]
    missing = [f.name for f in paths if not f.is_file()]
    if missing:
        raise RuntimeError(f"{len(missing)} plates missing, starting with {missing[0]}")
    times = [1.1] + [(s["start"] + s["end"]) / 2 for s in p["lines"]] + [p["duration"] - 0.72]
    picks = {round(t * 30): i + 1 for i, t in enumerate(times)}
    stage = cut / "picture.mp4"
    gallery = Image.new("RGB", (5 * 252, 448))
    cmd = [
        "ffmpeg",
        "-y",
        "-v",
        "error",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        "1080x1920",
        "-r",
        "30",
        "-i",
        "-",
        "-an",
        "-vf",
        "unsharp=5:5:0.26:5:5:0,scale=out_color_matrix=bt709,format=yuv420p",
        "-colorspace",
        "bt709",
        "-color_primaries",
        "bt709",
        "-color_trc",
        "bt709",
        "-c:v",
        "libx264",
        "-threads",
        "5",
        "-preset",
        "medium",
        "-crf",
        "14",
        "-movflags",
        "+faststart",
        str(stage),
    ]
    distinct = set()
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as video:
        try:
            for k, (f, i) in enumerate(zip(paths, seq)):
                distinct.add(hashlib.sha256(f.read_bytes()).digest())
                with Image.open(f) as raw:
                    if (
                        raw.size != (1080, 1920)
                        or ImageStat.Stat(raw.resize((54, 96)).convert("L")).stddev[0] < 5
                    ):
                        raise ValueError(f"Check {f}")
                    frame = paint(raw, i, source)
                if k in picks:
                    j = picks[k]
                    frame.resize((540, 960)).save(build / f"frame-{j:04}.jpg", quality=96)
                    gallery.paste(frame.resize((252, 448)), ((j - 1) * 252, 0))
                video.stdin.write(frame.tobytes())
        finally:
            video.stdin.close()
        if video.wait():
            raise RuntimeError("Picture encode failed")
    if len(distinct) != len(seq):
        raise ValueError("Repeated native plates")
    gallery.save(project / "shots.jpg", quality=96)
    cover = build / "cover.jpg"
    _first_frame(stage, cover)
    tmp = cut / "preview.mp4"
    # Loudnorm may extend the final analysis window. Trim at the PCM sample
    # boundary before encoding rather than rounding to the next AAC packet.
    audio_path = cut / "mix.m4a"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-i",
            str(cut / "mix.wav"),
            "-af",
            f"loudnorm=I=-16:TP=-1.6:LRA=9,aresample=48000,atrim=end_sample={len(seq)*1600},asetpts=N/SR/TB",
            "-c:a",
            "aac",
            "-b:a",
            "224k",
            str(audio_path),
        ],
        check=True,
    )
    _mux(stage, audio_path, cover, tmp, board, copy_audio=True)
    report = verify(tmp, p)
    report.update(inspect_cut(tmp, p, cut))
    d = ImageDraw.Draw(Image.new("L", (1080, 1920)))
    boxes = [
        d.textbbox((540, 1626), s["text"], font=font(55), anchor="mm", stroke_width=4) for s in p["subs"]
    ]
    if not all(54 <= l and r <= 1026 and 1574 <= t and b + 4 <= 1680 for l, t, r, b in boxes):
        raise ValueError("Caption bounds")
    report.update(
        audio_ranges=[[0, 72], [445, 932]],
        sample=True,
        renderer="Blender Cycles / Metal",
        native_pixels=[1080, 1920],
        unique_source_frames=len(distinct),
        source_ranges=RANGES,
        caption_bounds=boxes,
        samples_max=8,
        source_sha256=hashlib.sha256(tmp.read_bytes()).hexdigest(),
    )
    out = project / "animation_zh.mp4"
    tmp.replace(out)
    (project / "review.json").write_text(json.dumps(report, ensure_ascii=False, indent=2))
    (project / "captions_zh.srt").write_text(subtitles(p))
    for f in [project / "rendered.json", build / "board.json"]:
        f.write_text(board.model_dump_json(indent=2))
    write_viewer(board, project, times, out)
    print(out)


if __name__ == "__main__":
    export(Path(sys.argv[1]).resolve())
