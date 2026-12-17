"""Bring the highest-ranked video into the MP4 library without resizing it."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path


class DownloadError(RuntimeError):
    """One input failed. Other requests can continue."""


def require_ffmpeg() -> None:
    for name in ("ffmpeg", "ffprobe"):
        if not shutil.which(name):
            raise DownloadError(f"找不到 {name}，请安装 FFmpeg 并加入 PATH。")


def _probe(path: Path) -> dict:
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-of", "json", "-show_entries",
         "format=format_name,duration:stream=codec_type,codec_name,width,height,nb_frames", str(path)],
        capture_output=True, timeout=60,
    )
    if result.returncode:
        raise DownloadError("ffprobe 无法读取成片。")
    info = json.loads(result.stdout)
    streams = info.get("streams", [])
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    audio = next((s for s in streams if s.get("codec_type") == "audio"), {})
    container = info.get("format", {})
    if (not video or "mp4" not in container.get("format_name", "").split(",")
            or not video.get("width") or not video.get("height")
            or float(container.get("duration", 0)) <= 0 or video.get("nb_frames") == "0"):
        raise DownloadError("输出不是有效的 MP4 视频。")
    return {
        "width": video["width"], "height": video["height"],
        "duration_seconds": float(container["duration"]),
        "video_codec": video["codec_name"], "audio_codec": audio.get("codec_name"),
    }


def make_mp4(source: Path, output: Path) -> dict:
    # Try preserving both streams, then the video. Only re-encode video as a last resort.
    modes = (
        ("copy", ["-c", "copy"]),
        ("aac", ["-c:v", "copy", "-c:a", "aac", "-b:a", "192k"]),
        ("h264_aac", ["-c:v", "libx264", "-crf", "16", "-c:a", "aac", "-b:a", "192k"]),
    )
    for mode, codecs in modes:
        result = subprocess.run(
            ["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-y", "-i", str(source),
             "-map", "0:V:0", "-map", "0:a:0?", "-map_metadata", "-1", "-map_chapters", "-1",
             *codecs, "-movflags", "+faststart", "-f", "mp4", str(output)],
            capture_output=True, timeout=3600,
        )
        if result.returncode == 0:
            return {**_probe(output), "conversion": mode}
    raise DownloadError("FFmpeg 无法封装为 MP4，请检查源视频和磁盘空间。")
