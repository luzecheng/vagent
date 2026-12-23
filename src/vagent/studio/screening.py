"""Bounded, read-only inspection on the actual cut. Ranges are zero-based [first, stop).

Only signal and clock discrepancies are measured here. The motion signal includes camera
and graphics movement, and no level of motion or audio energy proves story quality.
"""

from __future__ import annotations

from fractions import Fraction
import json
from pathlib import Path
import re
import subprocess

import numpy as np

from ..qa.v2.media import digest, runs
from .cuts import _FORMATS, _input

# Limit decoded statistics as well as declared media length. No raw movie is buffered.
_MAX_FRAMES = 108_000
_MAX_BLOCKS = 200_000
_FFMPEG = [
    "ffmpeg",
    "-v",
    "error",
    "-nostdin",
    "-xerror",
    "-copyts",
    "-threads",
    "2",
    "-filter_threads",
    "1",
]
_PRINT = r"mode=print:file='pipe\:1'"


def _run(args):
    try:
        return subprocess.run(
            args, stdin=subprocess.DEVNULL, capture_output=True, check=True, timeout=600
        ).stdout
    except (OSError, subprocess.SubprocessError) as exc:
        raise ValueError(f"{args[0]} 无法完整解码候选片，请检查工具、封装和片源") from exc


def _timeline(board):
    if not isinstance(board, dict):
        raise ValueError("请指定有效分镜")
    fps, shots = board.get("fps"), board.get("shots")
    if type(fps) is not int or not 1 <= fps <= 120 or not isinstance(shots, list) or not shots:
        raise ValueError("审片需要整数帧率和分镜")
    seen, cursor = set(), 0
    for shot in shots:
        if not isinstance(shot, dict):
            raise ValueError("无效的分镜")
        key, frames, hold = shot.get("id"), shot.get("frames"), shot.get("hold", 0)
        if not isinstance(key, str) or not key.strip() or key in seen:
            raise ValueError("镜号须为不重复的非空字符串")
        if type(frames) is not int or type(hold) is not int or not 0 <= hold < frames:
            raise ValueError("请检查总帧数和末尾静止时长")
        seen.add(key)
        cursor += frames
    if cursor > _MAX_FRAMES:
        raise ValueError("请分段审片，每段不超过 108000 帧")
    return fps, cursor


def _stats(args, prefix, fields, limit):
    # The input metadata has been cleared, so a file cannot inject fake signal readings.
    raw = _run(args + ["-f", "null", "-"])
    pts = np.array(re.findall(rb"(?m)^frame:\d+\s+pts:\s*(-?\d+)", raw), dtype=np.float64)
    if not 0 < len(pts) <= limit or not np.isfinite(pts).all():
        raise ValueError("解码结果为空、时间戳无效或过长")
    data = []
    for field in fields:
        key = re.escape(f"lavfi.{prefix}.{field}=".encode())
        values = np.array(re.findall(rb"(?m)^" + key + rb"(\S+)", raw), dtype=np.float64)
        if field.endswith("_level"):  # silence is -inf dBFS
            values = np.power(10.0, values / 20)
        if len(values) != len(pts) or not np.isfinite(values).all():
            raise ValueError("解码指标不完整，请复查片源和 FFmpeg 滤镜")
        data.append(values)
    return pts, *data


def _video(path, video):
    w, h = (96, 54) if video["width"] >= video["height"] else (54, 96)
    # Keep native PTS. No -r or frame interpolation that could hide dropped frames.
    vf = (
        f"scale={w}:{h}:flags=area:out_range=full,format=yuv444p,settb=AVTB,"
        f"metadata=mode=delete,signalstats,metadata={_PRINT}"
    )
    args = [
        *_FFMPEG,
        *_input(path),
        "-map",
        "0:V:0",
        "-vf",
        vf,
        "-fps_mode",
        "passthrough",
        "-frames:v",
        str(_MAX_FRAMES + 1),
    ]
    pts, luma, high, dy, du, dv = _stats(
        args, "signalstats", ["YAVG", "YMAX", "YDIF", "UDIF", "VDIF"], _MAX_FRAMES
    )
    # Rounded microseconds are more accurate than FFmpeg's formatted pts_time field.
    return pts / 1e6, luma, (luma < 2.0) & (high < 12.0), (dy + 0.5 * (du + dv)) / 2


def _audio(path, stream, origin, seconds, fps, expected, issue):
    if not stream:
        if expected is True:
            issue("missing_audio", "分镜要求有声，候选片缺少音轨")
        return dict(present=False, duration=0.0, peak=None), lambda a, b: None

    rate = int(stream["sample_rate"])
    if not 1 <= rate <= 384000:
        raise ValueError("音频采样率无效")
    # Measure all channels without a mono downmix that could cancel inverted stereo.
    af = (
        "aformat=sample_fmts=fltp,asettb=1/sr,ametadata=mode=delete,"
        "astats=metadata=1:reset=1:measure_perchannel=none:"
        f"measure_overall=Peak_level+RMS_level+Number_of_samples,ametadata={_PRINT}"
    )
    pts, peaks, rms, sizes = _stats(
        [*_FFMPEG, *_input(path), "-map", "0:a:0", "-af", af, "-frames:a", str(_MAX_BLOCKS + 1)],
        "astats.Overall",
        ["Peak_level", "RMS_level", "Number_of_samples"],
        _MAX_BLOCKS,
    )
    if (sizes <= 0).any() or (np.diff(pts) <= 0).any():
        raise ValueError("音频帧的样本数或时间戳无效")
    starts = pts / rate - origin
    ends = starts + sizes / rate
    offset, end = float(starts[0]), float(ends[-1])
    peak = float(peaks.max())
    # AAC priming and padding can differ by one codec block from the edit list.
    tolerance = max(1 / fps, 1024 / rate + 0.001)
    if abs(offset) > tolerance:
        issue("av_offset", f"音频起点与画面相差 {offset:.3f} 秒")
    if abs(end - seconds) > tolerance:
        issue("av_duration", f"音频终点与画面相差 {end - seconds:.3f} 秒")
    if len(pts) > 1 and np.max(np.abs(starts[1:] - ends[:-1])) > 0.002:
        issue("audio_gap", "音频时间戳出现缺口或重叠")
    if peak < 1e-5 and expected is not False:
        issue(
            "silent_track",
            "整条音轨近乎静音，请复听并确认创作意图",
            level="error" if expected is True else "warning",
        )
    if peak > 1e-4 and expected is False:
        issue("unexpected_sound", "静音预演出现声音")
    if peak >= 1:
        issue("mix_peak", "解码峰值达到满幅，请检查削波与真峰值", level="warning")

    def shot_rms(a, b):
        # Weight boundary blocks by overlap, an approximation at codec-block resolution.
        lo, hi = np.searchsorted(ends, a, side="right"), np.searchsorted(starts, b)
        if hi <= lo:
            return None
        weights = np.minimum(b, ends[lo:hi]) - np.maximum(a, starts[lo:hi])
        return float(np.sqrt(np.average(rms[lo:hi] ** 2, weights=weights)))

    return (
        dict(
            present=True,
            rate=rate,
            channels=stream["channels"],
            offset=offset,
            duration=end - offset,
            peak=peak,
        ),
        shot_rms,
    )


def _shot(shot, first, stop, pts, fps, luma, black, delta, rms, issue):
    key = shot["id"]
    end = min(stop, len(pts))
    count = max(0, end - first)
    summary = dict(
        id=key,
        first=first,
        stop=stop,
        frames=count,
        black_frames=0,
        frozen_frames=0,
        motion_mean=None,
        motion_peak=None,
        peak_frame=None,
        luma_mean=None,
        audio_rms=None,
    )
    if not count:
        return summary
    start_s, end_s = float(pts[first] - pts[0]), float(pts[end - 1] - pts[0] + 1 / fps)
    # A hard cut is not motion within the incoming shot.
    changes = delta[first + 1 : end]
    summary.update(
        luma_mean=float(luma[first:end].mean()),
        audio_rms=rms(start_s, end_s),
        black_frames=int(black[first:end].sum()),
        motion_mean=float(changes.mean()) if len(changes) else 0.0,
        motion_peak=float(changes.max()) if len(changes) else 0.0,
        peak_frame=first + 1 + int(changes.argmax()) if changes.any() else None,
    )
    if shot.get("allow_black") is not True:
        for a, b in runs(black[first:end]):
            issue(
                "black_frame",
                f"连续 {b-a} 帧接近全黑，请核对转场或底片",
                key,
                first + a,
                first + b,
                "warning",
            )
    if shot.get("allow_hold") is not True:
        active = min(end, stop - shot.get("hold", 0))
        # Exclude the declared trailing hold as well as black frames already reported.
        repeat = (
            (delta[first + 1 : active] < 0.03) & ~black[first + 1 : active] & ~black[first : active - 1]
        )
        for a, b in runs(repeat):
            if b - a < max(3, round(fps * 0.5)):
                continue
            summary["frozen_frames"] += b - a
            issue(
                "frozen_frames",
                f"连续 {b-a} 帧变化很小，请确认是否为有意停顿",
                key,
                first + a + 1,
                first + b + 1,
                "warning",
            )
    return summary


def inspect(movie: Path, board: dict) -> dict:
    """Inspect one candidate against its exact board. Missing evidence never means success."""
    fps, expected = _timeline(board)
    path = Path(movie).absolute()
    if path.is_symlink() or not path.is_file() or path.suffix.lower() not in _FORMATS:
        raise ValueError("请指定本地候选视频，不能使用符号链接")
    checksum = digest(path)
    probe = [
        "ffprobe",
        "-v",
        "error",
        "-of",
        "json",
        "-show_entries",
        "stream=codec_type,width,height,avg_frame_rate,time_base,sample_rate,channels:"
        "stream_disposition=attached_pic",
        *_input(path),
    ]
    streams = json.loads(_run(probe)).get("streams", [])
    video = next(
        (
            s
            for s in streams
            if s["codec_type"] == "video" and not s.get("disposition", {}).get("attached_pic")
        ),
        None,
    )
    audio = next((s for s in streams if s["codec_type"] == "audio"), None)
    if video is None:
        raise ValueError("候选片缺少画面")
    try:
        rate = Fraction(video["avg_frame_rate"])
        tick = float(Fraction(video["time_base"]))
        if not 0 < rate <= 240 or tick <= 0:
            raise ValueError
    except (ValueError, KeyError, ZeroDivisionError) as exc:
        raise ValueError("候选片帧率或时基无效") from exc
    pts, luma, black, motion = _video(path, video)
    frames = len(pts)
    seconds = float(pts[-1] - pts[0] + 1 / float(rate))
    issues = []

    def issue(code, message, shot="", first=0, stop=frames, level="error"):
        issues.append(dict(code=code, shot=shot, first=first, stop=stop, level=level, message=message))

    if frames != expected:
        issue("frame_count", f"实际解码 {frames} 帧，分镜要求 {expected} 帧")
    if rate != fps:
        issue("fps", f"影片帧率 {rate}，要求 {fps}")
    clock_error = np.max(np.abs(pts - pts[0] - np.arange(frames) / float(rate)))
    if (np.diff(pts) <= 0).any() or clock_error > tick + 2e-6:
        issue("pts_gap", "画面时间戳偏离恒定帧率，请检查跳帧或变速")
    if abs(seconds - expected / fps) > tick + 2e-6:
        issue("duration", f"实际片长 {seconds:.3f} 秒，分镜要求 {expected/fps:.3f} 秒")
    sound, rms = _audio(path, audio, float(pts[0]), seconds, fps, board.get("audio"), issue)
    shots, cursor = [], 0
    for shot in board["shots"]:
        stop = cursor + shot["frames"]
        shots.append(_shot(shot, cursor, stop, pts, fps, luma, black, motion, rms, issue))
        cursor = stop
    if path.is_symlink() or checksum != digest(path):
        raise ValueError("审片时影片发生变化，请重新检查")
    return dict(
        sha256=checksum,
        frames=frames,
        fps=float(rate),
        duration=seconds,
        audio=sound,
        width=video["width"],
        height=video["height"],
        shots=shots,
        issues=issues,
        review="按解码时钟和缩略图帧差核对。表演、笑点、口型和声音语义仍需审看。",
    )
