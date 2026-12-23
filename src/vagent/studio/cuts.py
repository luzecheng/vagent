"""Frame-addressed, non-destructive editorial renders for Studio.

The original picture clock is always the source of first/stop, even after a
retime. Each cached reel starts on a keyframe and contains uncompressed audio.
Assemble by copying picture packets and encoding audio *once* across all cuts.
This is editorial work on rendered media, not a replacement for scene baking.
"""
from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from ..animation.v2.cache import fingerprint, save
from .projects import safe

SR = 48000
_FORMATS = {".mp4": "mov", ".mov": "mov", ".m4v": "mov", ".mkv": "matroska", ".webm": "matroska"}
_FFMPEG = ["ffmpeg", "-v", "error", "-xerror", "-nostdin", "-filter_complex_threads", "2"]


def _run(args):
    try:
        proc = subprocess.run(args, capture_output=True, timeout=1800)
    except subprocess.TimeoutExpired as err:
        raise ValueError("镜头处理超时") from err
    if proc.returncode:
        raise ValueError(f"{args[0]} 处理失败 {proc.stderr.decode(errors='replace')[-700:]}")
    return proc.stdout


def _media(project: Path, name: str) -> Path:
    if not isinstance(name, str) or not name or "\x00" in name:
        raise ValueError("请指定项目内的视频")
    rel = Path(name)
    if rel.is_absolute() or ".." in rel.parts or rel.suffix.lower() not in _FORMATS:
        raise ValueError("视频应为项目内的 MP4、M4V、MOV、MKV 或 WebM")
    path = safe(project, name).resolve()
    if not path.is_relative_to(project) or path.suffix.lower() not in _FORMATS or not path.is_file():
        raise ValueError("视频不存在或越过项目目录")
    return path


def _input(path):
    # Never auto-detect playlists, fetch network segments or follow MOV drefs.
    return ["-protocol_whitelist", "file", "-f", _FORMATS[path.suffix.lower()], "-i", str(path)]


def _encode(args, path):
    # Headroom for finalizing MP4 indexes and other processes. FFmpeg stops at
    # its size limit, so we also verify the frame count before exposing a cut.
    budget = shutil.disk_usage(path.parent).free - 64 * 1024**2
    if budget <= 0:
        raise ValueError("缓存空间不足 64 MiB，已停止剪辑")
    _run([*args, "-fs", str(budget), str(path)])


def _digest(path):
    with path.open("rb") as fp:
        return hashlib.file_digest(fp, "sha256").hexdigest()


@dataclass(frozen=True)
class _Movie:
    path: Path
    digest: str
    frames: int
    rate: Fraction
    width: int
    height: int
    audio: bool
    identity: tuple

    def check(self):
        if self.identity != _identity(self.path):
            raise ValueError("源素材正在变化，请重新载入")


def _identity(path):
    st = path.lstat()
    return st.st_ino, st.st_size, st.st_ctime_ns, st.st_mtime_ns


def _probe(path, *, expect=None):
    identity = _identity(path)
    args = ["ffprobe", "-v", "error", "-of", "json", "-show_streams"]
    streams = json.loads(_run(args + _input(path)))["streams"]
    video = next((s for s in streams if s["codec_type"] == "video"
                  and not s.get("disposition", {}).get("attached_pic")), None)
    audio = next((s for s in streams if s["codec_type"] == "audio"), None)
    if not video:
        raise ValueError("未找到可剪辑的视频轨道")
    try:
        rate = Fraction(video["avg_frame_rate"])
    except (KeyError, ZeroDivisionError, ValueError) as err:
        raise ValueError("无法读取视频帧率") from err
    frames = video.get("nb_frames")
    if not frames:
        counted = json.loads(_run(args + ["-select_streams", "V:0", "-count_frames"] + _input(path)))
        frames = counted["streams"][0].get("nb_read_frames")
    width, height = video["width"], video["height"]
    if not frames or not 0 < rate <= 240 or not 0 < int(frames) or min(width, height) < 2:
        raise ValueError("没有有效的画面或帧率异常")
    movie = _Movie(path, _digest(path), int(frames), rate, width, height, bool(audio), identity)
    movie.check()
    if expect:
        count, fps, _, _, sound = expect
        if ((movie.frames, rate, width, height, movie.audio) != expect or video["codec_name"] != "h264"
                or abs(float(video.get("duration", 0)) - count / fps) > .001):
            raise ValueError("候选画面帧数、帧率、时长或尺寸错误")
        if sound and (audio["sample_rate"] != str(SR) or audio["channels"] != 2
                      or abs(float(audio.get("duration", 0)) - count / fps) > .001):
            raise ValueError("候选音轨时长或规格错误")
    return movie


def _integer(value, low, high, label):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{label} 应为 {low} 至 {high} 的整数")
    return value


@dataclass(frozen=True)
class _Edit:
    first: int
    stop: int
    frames: int
    hold: int
    zoom: float
    pan_x: float
    pan_y: float
    clip: _Movie | None
    clip_audio: bool

    @property
    def moving(self):
        return self.frames - self.hold

    def identity(self):
        return {**vars(self), "clip": self.clip.digest if self.clip else None}


def _edit(shot, source, lookup, fps):
    limit = source.frames if source else 2**31 - 1
    first = _integer(shot.get("first"), 0, limit - 1, "first")
    stop = _integer(shot.get("stop"), first + 1, limit, "stop")
    frames = _integer(shot.get("frames", stop - first), 1, fps * 3600, "frames")
    hold = _integer(shot.get("hold", 0), 0, frames - 1, "hold")
    crop = []
    for name, low, high, default in (("zoom", 1, 2, 1), ("pan_x", -1, 1, 0), ("pan_y", -1, 1, 0)):
        value = shot.get(name, default)
        if type(value) not in (float, int) or not low <= value <= high:
            raise ValueError(f"{name} 超出范围")
        crop.append(float(value))
    if not isinstance(shot.get("clip", ""), str):
        raise ValueError("替换视频路径无效")
    clip = lookup(shot["clip"]) if shot.get("clip") else None
    if not source and not clip:
        raise ValueError(f"请为镜头 {shot['id']} 选择视频片段")
    if "clip_digest" in shot and (not clip or clip.digest != shot["clip_digest"]):
        raise ValueError("替换视频已变更，请重新选择片段")
    clip_audio = shot.get("clip_audio", False)
    if type(clip_audio) is not bool or (clip_audio and not (clip and clip.audio)):
        raise ValueError("使用替换声音需要有声的替换视频")
    return _Edit(first, stop, frames, hold, *crop, clip, clip_audio)


def _tempo(speed):
    # Keep each atempo stage in its overlap-add range.
    filters = []
    while speed > 2 or speed < .5:
        stage = 2 if speed > 2 else .5
        filters.append(f"atempo={stage}")
        speed /= stage
    if speed != 1:
        filters.append(f"atempo={speed:.12f}")
    return filters


def _reel(target, source, edit, spec, preview):
    _, fps, width, height, sound = spec
    # Seek to a whole second before the cut, then trim in the decoded clock.
    seek = max(0, edit.first // fps - 1)
    first, stop = edit.first - seek * fps, edit.stop - seek * fps
    args = list(_FFMPEG)
    if edit.clip:
        args += _input(edit.clip.path)
    if not edit.clip or (sound and not edit.clip_audio and source and source.audio):
        args += ["-ss", str(seek)] + _input(source.path)
    vfirst, vstop = (0, edit.clip.frames) if edit.clip else (first, stop)
    # Fit the source to the target aspect ratio before applying the camera.
    picture = [
        f"[0:V:0]trim=start_frame={vfirst}:end_frame={vstop}",
        "settb=AVTB", f"setpts=N*{edit.moving}*1000000/({vstop-vfirst}*{fps})",
        "tpad=stop_mode=clone:stop=1", f"fps={fps}:round=up",
        f"trim=end_frame={edit.moving}", f"tpad=stop_mode=clone:stop={edit.hold}",
        f"scale={width}:{height}:force_original_aspect_ratio=increase:force_divisible_by=2",
        f"crop={width}:{height}",
    ]
    if edit.zoom > 1:
        picture += [f"crop=trunc(iw/{edit.zoom}/2)*2:trunc(ih/{edit.zoom}/2)*2:"
                    f"(iw-ow)*{(edit.pan_x+1)/2}:(ih-oh)*{(edit.pan_y+1)/2}",
                    f"scale={width}:{height}"]
    picture.append("setsar=1,format=yuv420p[v]")
    graph = ",".join(picture)
    if sound:
        samples = SR // fps
        if not edit.clip_audio and not (source and source.audio):
            audio = ["anullsrc=r=48000:cl=stereo"]
        else:
            if edit.clip_audio:
                index = 0
                start, end = 0, round(edit.clip.frames * SR / edit.clip.rate)
            else:
                index = 1 if edit.clip else 0
                start, end = first * samples, stop * samples
            audio = [f"[{index}:a:0]aresample={SR}:first_pts=0",
                     f"atrim=start_sample={start}:end_sample={end}", "asetpts=PTS-STARTPTS",
                     "aformat=channel_layouts=stereo"]
            tempo = _tempo((end - start) / (edit.moving * samples))
            if tempo:
                audio.extend(["apad=pad_len=4096", *tempo])
        audio.extend([f"atrim=end_sample={edit.moving * samples}", f"apad=whole_len={edit.frames * samples}",
                      f"atrim=end_sample={edit.frames * samples}", "asetpts=N/SR/TB[a]"])
        graph += ";" + ",".join(audio)
    args += ["-filter_complex", graph, "-map", "[v]"]
    if sound:
        args += ["-map", "[a]", "-c:a", "pcm_s16le"]
    args += ["-c:v", "libx264", "-threads", "3", "-preset", "veryfast" if preview else "fast",
             "-crf", "23" if preview else "15", "-bf", "0", "-r", str(fps),
             "-video_track_timescale", str(SR), "-movie_timescale", str(SR)]
    _encode(args, target)


def _assemble(target, reels, spec):
    listing = target.with_suffix(".txt")
    # Use generated local names so even a project name with quotes, spaces or
    # newlines cannot inject concat directives. Hard links pin the reel inode.
    lines = []
    for index, reel in enumerate(reels):
        link = listing.parent / f"reel{index}.mov"
        link.hardlink_to(reel)
        lines.append(f"file {link.name}\n")
    listing.write_text("".join(lines), encoding="utf-8")
    args = [*_FFMPEG, "-protocol_whitelist", "file", "-f", "concat", "-safe", "1",
            "-i", str(listing), "-map", "0:v:0", "-c:v", "copy"]
    if spec[-1]:
        args += ["-map", "0:a:0", "-af", "asetpts=N/SR/TB", "-c:a", "aac", "-b:a", "192k"]
    args += ["-movflags", "+faststart", "-video_track_timescale", str(SR),
             "-movie_timescale", str(SR)]
    _encode(args, target)


def _cached(path, spec, producer, *, sources=()):
    manifest = path.with_suffix(".json")
    if (path.is_file() and not path.is_symlink() and manifest.is_file() and not manifest.is_symlink()):
        try:
            record = json.loads(manifest.read_bytes())
            if (record["key"] == path.name and record["spec"] == list(spec)
                    and record["sha256"] == _digest(path)):
                return True
        except (ValueError, KeyError, TypeError):
            pass
    with TemporaryDirectory(dir=path.parent) as work:
        temp = Path(work) / path.name
        producer(temp)
        movie = _probe(temp, expect=spec)
        for media in sources:
            if media:
                media.check()
        temp.replace(path)
        save(manifest, {"key": path.name, "sha256": movie.digest, "spec": spec})
    return False


def render(project: Path, board: dict, cache: Path, *, shot_id: str | None = None,
           preview: bool = False) -> dict:
    """Render a shot or complete candidate. No project board or master is updated."""
    if not isinstance(board, dict) or not isinstance(board.get("media", {}), dict):
        raise ValueError("分镜数据无效")
    project = Path(project).resolve()
    cache = Path(cache)
    if cache.is_symlink():
        raise ValueError("缓存目录不能是符号链接")
    cache = cache.resolve()
    fps = _integer(board.get("fps"), 1, 120, "fps")
    if SR % fps:
        raise ValueError("帧率须与 48 kHz 时钟对齐")
    shots = board.get("shots")
    if not isinstance(shots, list) or not shots or not all(isinstance(s, dict) for s in shots):
        raise ValueError("缺少分镜")
    if any(type(s.get("id")) not in (str, int) or not str(s["id"]).strip() for s in shots):
        raise ValueError("镜号应为字符串或整数")
    by_id = {str(s["id"]): s for s in shots}
    if len(by_id) != len(shots):
        raise ValueError("镜号应唯一且非空")
    if shot_id is not None:
        if str(shot_id) not in by_id:
            raise ValueError("未知镜号")
        shots = [by_id[str(shot_id)]]

    inputs = {}

    def lookup(name):
        path = _media(project, name)
        if path not in inputs:
            inputs[path] = _probe(path)
        return inputs[path]

    source = lookup(board.get("video")) if board.get("video") else None
    expected = board.get("media", {}).get("sha256")
    if expected and (not source or source.digest != expected):
        raise ValueError("原片已变更，请重新载入工程")
    if source and source.rate != fps:
        raise ValueError("工程帧率与原片不符")
    edits = [_edit(shot, source, lookup, fps) for shot in shots]
    sound = bool(source and source.audio) or any(edit.clip_audio for edit in edits)
    canvas = source or edits[0].clip
    scale = min(1, 640 / max(canvas.width, canvas.height)) if preview else 1
    width, height = (max(2, round(n * scale / 2) * 2) for n in (canvas.width, canvas.height))
    clock = (fps, width, height, sound)
    cache.mkdir(parents=True, exist_ok=True)
    version = _digest(Path(__file__))
    reels = []
    reused = 0
    for edit in edits:
        key = fingerprint([version, source.digest if source else None, clock, preview, edit.identity()])
        path = cache / f"shot-{key}.mov"
        spec = (edit.frames, *clock)
        reused += _cached(path, spec, lambda target: _reel(target, source, edit, spec, preview),
                          sources=(source, edit.clip))
        reels.append(path)

    frames = sum(edit.frames for edit in edits)
    key = fingerprint([version, [path.name for path in reels]])
    path = cache / f"cut-{key}.mp4"
    spec = (frames, *clock)
    assembled = _cached(path, spec, lambda target: _assemble(target, reels, spec))
    for media in inputs.values():
        media.check()
    return dict(path=str(path), reused=reused, rendered=len(edits) - reused, frames=frames,
                fps=fps, duration=frames / fps, width=width, height=height, audio=sound,
                cached=assembled, preview=preview)
