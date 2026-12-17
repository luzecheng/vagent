"""Offline S01E01 pilot. The two scripted beats are fixed to the episode clock."""
import hashlib
import json
import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image, ImageStat

from . import project, sound


HERE = Path(__file__).resolve().parent
SCENE = ("kit.py", "cast.py", "feather.py", "felt.py", "studio.py", "ep01_slice.py")


def _run(*args):
    subprocess.run([str(arg) for arg in args], check=True)


def _blender(script, *args, edit=None):
    cmd = ["blender", "-b", "--factory-startup", "--disable-autoexec", "-t", "7"]
    if edit:
        cmd.append(str(edit))
    cmd.extend(["--python-exit-code", "3", "-P", str(HERE / script), "--", *map(str, args)])
    env = {**os.environ, "CURLY_NATIVE": "1", "CURLY_SAMPLES": "3"}
    subprocess.run(cmd, env=env, check=True)


def _cache(folder):
    record = folder / "build/render.json"
    if not record.exists():
        return None
    info = json.loads(record.read_text())
    digest = hashlib.sha256(b"".join((HERE / name).read_bytes() for name in SCENE)).hexdigest()
    if info.get("source") != digest or [info.get(k) for k in ("width","height","fps","frames")] != [1080,1920,30,270]:
        return None
    directory = (folder / info["directory"]).resolve()
    if directory.parent != (folder / "build/frames").resolve():
        raise ValueError("Expected the Curly project frame cache")
    for i in range(270):
        frame = directory / f"f{i:04d}.jpg"
        if not frame.is_file() or frame.stat().st_size < 4000:
            return None
        with frame.open('rb') as fh:
            fh.seek(-2,2)
            if fh.read()!=b'\xff\xd9':
                return None
    return directory, info


def _validate_board(folder):
    board = project.CurlyBoard.model_validate_json((folder / "animation.json").read_bytes())
    outline = project.load_timeline(folder / "timeline.json")
    sample = outline["sample"]
    if [board.episode_start, board.episode_end, board.fps] != [sample["start"], sample["end"], outline["fps"]]:
        raise ValueError("The scene is authored for S01E01, seconds 7 through 16 only")
    expected = [s for s in outline["shots"] if sample["start"] <= s["start"] < sample["end"]]
    if [(x.id,x.start,x.end) for x in board.shots] != [(x["id"],x["start"],x["end"]) for x in expected]:
        raise ValueError("The Curly pilot is timed for shots 03 and 04")
    return board


def _inspect(movie, work):
    """Judge blank or frozen frames in the decoded file and extract the contact sheet."""
    import numpy as np
    selected = [0, 45, 75, 118, 126, 144, 153, 156, 166, 193, 231, 269]
    cuts = {44,131}
    raw = subprocess.check_output([
        "ffmpeg", "-v", "error", "-xerror", "-i", str(movie), "-map", "0:V:0",
        "-vf", "scale=144:256:flags=area,format=gray", "-f", "rawvideo", "-"
    ])
    signal = np.frombuffer(raw, dtype=np.uint8).reshape(270,256,144).astype("f")
    if np.min(signal.std(axis=(1,2))) < 7:
        raise ValueError("A decoded frame is blank")
    change = np.abs(np.diff(signal,axis=0)).mean(axis=(1,2))
    if min(np.convolve(change, np.ones(12),mode='valid'))<.08:
        raise ValueError("Motion stopped for 12 frames")
    major = (np.argsort(change)[-2:] + 1).tolist()
    if set(major)!=cuts:
        raise ValueError(f"Check camera changes in frames {major}")
    _run("ffmpeg","-v","error","-i",movie,"-map","0:V:0","-vf",
         "select='" + "+".join(f"eq(n,{k})" for k in selected) + "',scale=360:640:flags=lanczos",
         "-fps_mode","passthrough","-q:v","1",work/"shot%02d.jpg")
    sheet = Image.new("RGB",(4*360+5*8,3*640+4*8),"#103837")
    for i in range(len(selected)):
        with Image.open(work/f"shot{i+1:02d}.jpg") as im:
            sheet.paste(im,(8+(i%4)*368,8+(i//4)*648))
    sheet.save(work/"shots.jpg",quality=94,subsampling=0)
    return {"contact_frames_0based":selected, "camera_cuts_0based":sorted(major),
            "decoded_frames":len(signal),"min_frame_contrast":round(float(signal.std(axis=(1,2)).min()),2)}


def _encode(folder, board, frames, settings):
    from ..render import verify, _probe

    build = folder/"build"
    out = folder/"animation_zh.mp4"
    plan = dict(duration=9.,frames=270,subs=[],lines=[{"exact":True} for _ in board.shots])
    with TemporaryDirectory(dir=build) as temp:
        work = Path(temp)
        video = work/"candidate.mp4"
        cover = work/"cover.jpg"
        with Image.open(frames/"f0000.jpg") as im:
            if im.size!=(1080,1920) or ImageStat.Stat(im.convert('L')).stddev[0]<7:
                raise ValueError("Invalid opening artwork")
        cover.write_bytes((frames/"f0000.jpg").read_bytes())
        _run("ffmpeg","-v","error","-xerror","-framerate","30","-start_number","0","-i",frames/"f%04d.jpg",
             "-i",build/"mix.wav","-i",cover,"-map","0:v:0","-map","1:a:0","-map","2:v:0",
             "-filter:v:0","scale=in_range=full:out_range=tv:in_color_matrix=bt601:out_color_matrix=bt709,format=yuv420p",
             "-c:v:0","libx264","-preset","fast","-crf","15","-g","30","-threads:v:0","5",
             "-color_primaries:v:0","bt709","-color_trc:v:0","bt709","-colorspace:v:0","bt709",
             "-c:a","aac","-ar","48000","-b:a","224k","-metadata:s:a:0","language=zxx",
             "-c:v:1","copy","-disposition:v:1","attached_pic","-metadata",f"title={board.title}",
             "-movflags","+faststart",video)
        report = verify(video,plan)
        audio = next(s for s in _probe(video) if s["codec_type"]=="audio")
        if (audio["codec_name"],audio["channels"],audio["sample_rate"])!=("aac",2,"48000"):
            raise ValueError("Expected 48 kHz stereo AAC")
        report.update(_inspect(video,work))
        report.update(production=settings,episode_seconds=[7,16],dialogue=False,
                      sound="build/sound.json",sound_rate=48000,channels=2,
                      sha256=hashlib.sha256(video.read_bytes()).hexdigest())
        video.replace(out)
        cover.replace(build/"cover.jpg")
        (work/"shots.jpg").replace(folder/"shots.jpg")
        (folder/"review.json").write_text(json.dumps(report,indent=2)+"\n")
    from .catalog import build as catalog
    catalog(folder)
    project.build(folder)
    return out


def pilot(folder):
    folder = folder.resolve()
    board = _validate_board(folder)
    project.build(folder)
    sound.render(folder)
    edit = folder / "CurlySlice.blend"
    if not edit.exists():
        _blender("ep01_slice.py",folder,"save")
        _blender("check_edit.py",edit=edit)
    if not (folder / "assets/CurlyStudio.blend").exists():
        _blender("library_assets.py",folder)
    cached = _cache(folder)
    if not cached:
        _blender("ep01_slice.py",folder,"render")
        cached = _cache(folder)
    if not cached:
        raise ValueError("Missing, outdated or incomplete native frame set")
    return _encode(folder,board,*cached)
