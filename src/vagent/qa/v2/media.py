"""Evidence measured on the delivered streams, never on a planned soundtrack."""
from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from hashlib import file_digest
from pathlib import Path
import json
import subprocess

import numpy as np


def digest(path: Path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def _output(args):
    return subprocess.check_output(args, stderr=subprocess.PIPE)


@dataclass
class Media:
    path: Path
    sha256: str
    info: dict
    pts: np.ndarray
    rgb: np.ndarray
    sound: np.ndarray | None
    rms: np.ndarray
    fps: float
    duration: float

    def span(self, start, stop):
        return (int(np.searchsorted(self.pts, start - 1e-7)),
                int(np.searchsorted(self.pts, stop - 1e-7)))


def decode(path: Path):
    source_hash = digest(path)
    probe = ["ffprobe", "-v", "error"]
    raw = json.loads(_output([*probe, "-show_streams", "-show_format", "-of", "json", path]))
    streams = raw["streams"]
    video = next((s for s in streams if s["codec_type"] == "video"
                  and not s.get("disposition", {}).get("attached_pic")), None)
    if not video:
        raise ValueError("Missing main video stream")
    audio = next((s for s in streams if s["codec_type"] == "audio"), None)
    try:
        fps = float(Fraction(video["avg_frame_rate"] if video.get("avg_frame_rate") not in
                             (None, "0/0") else video["r_frame_rate"]))
    except ZeroDivisionError as exc:
        raise ValueError("Invalid video time base") from exc
    if fps <= 0 or not np.isfinite(fps):
        raise ValueError("No positive frame rate")
    lines = _output([*probe, "-select_streams", "V:0", "-show_entries",
                     "frame=best_effort_timestamp_time", "-of", "csv=p=0", path])
    pts = np.array([float(row.split(b",")[0]) for row in lines.splitlines()
                    if row and row[:1] in b"-0123456789"])
    if not len(pts) or not np.isfinite(pts).all() or np.any(np.diff(pts) <= 0):
        raise ValueError("Missing or non-monotone frame timestamps")
    origin = pts[0]
    pts -= origin
    duration = float(video.get("duration") or pts[-1] + 1 / fps)
    if not np.isfinite(duration) or duration <= pts[-1]:
        raise ValueError("Last frame exceeds declared duration")
    cmd = ["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-i", path]
    w, h = (96, 54) if video["width"] >= video["height"] else (54, 96)
    pixels = _output([*cmd, "-map", "0:V:0", "-vf", f"scale={w}:{h}:flags=area",
                      "-fps_mode", "passthrough", "-pix_fmt", "rgb24", "-f", "rawvideo", "-"])
    rgb = np.frombuffer(pixels, np.uint8).reshape(-1, h, w, 3)
    if len(rgb) != len(pts):
        raise ValueError("PTS and decoded frame counts differ")
    pcm = None
    rms = np.array([])
    audio_shift = None
    if audio:
        # Keep both channels for phase-inverted stereo. Downmix only for ASR.
        pcm = np.frombuffer(_output([*cmd, "-map", "0:a:0", "-ar", "16000", "-ac", "2",
                                     "-f", "f32le", "-"]), dtype="<f4").reshape(-1, 2)
        if not len(pcm) or not np.isfinite(pcm).all():
            raise ValueError("Missing or invalid audio samples")
        audio_shift = float(audio.get("start_time", origin)) - origin
        boundaries = np.rint((np.r_[pts, duration] - audio_shift) * 16000).astype(int)
        boundaries = boundaries.clip(0, len(pcm))
        energy = np.r_[0., np.cumsum((pcm ** 2).mean(axis=1), dtype=float)]
        rms = np.sqrt(np.diff(energy[boundaries]) / np.maximum(1, np.diff(boundaries)))
    info = dict(width=video["width"], height=video["height"], codec=video["codec_name"],
                fps=fps, duration=duration, frames=len(pts), time_base=video["time_base"],
                first_pts=float(origin), max_frame_interval_error=float(
                    np.max(np.abs(np.diff(pts) - 1 / fps), initial=0)),
                audio_codec=audio["codec_name"] if audio else None,
                audio_offset=audio_shift, audio_seconds=len(pcm) / 16000 if audio else None,
                audio_channels=audio["channels"] if audio else None,
                audio_rate=int(audio["sample_rate"]) if audio else None,
                pcm_peak=float(np.abs(pcm).max()) if audio else None,
                subtitles=sum(s["codec_type"] == "subtitle" for s in streams))
    if source_hash != digest(path):
        raise ValueError("Media changed during decode")
    return Media(path, source_hash, info, pts, rgb, pcm, rms, fps, duration)


def runs(mask):
    edges = np.flatnonzero(np.diff(np.r_[False, mask, False].astype(np.int8)))
    return [(int(i), int(j)) for i, j in edges.reshape(-1, 2)]


def frame_signals(media):
    # Chunk the RGB reductions to keep the working set bounded.
    channels = media.rgb.mean(axis=(1, 2))
    luma = channels @ np.array([0.2126, 0.7152, 0.0722])
    change = np.zeros(len(media.pts))
    for i in range(1, len(change), 100):
        chunk = media.rgb[i-1:i+100].astype(np.int16)
        change[i:i+100] = np.abs(np.diff(chunk, axis=0)).mean(axis=(1, 2, 3))
    signals = {"pixels.luma": luma, "pixels.change": change}
    if media.sound is not None:
        signals["audio.rms"] = media.rms
    return signals


def local_transcript(media, model, language):
    """Never download weights. Require a locally installed faster-whisper model."""
    from faster_whisper import WhisperModel

    engine = WhisperModel(model, device="cpu", compute_type="int8", local_files_only=True)
    spans, _ = engine.transcribe(media.sound.mean(axis=1), language=language,
                                 beam_size=3, condition_on_previous_text=False,
                                 word_timestamps=True, vad_filter=False)
    shift = media.info["audio_offset"]
    return [dict(text=w.word, start=w.start + shift, end=w.end + shift)
            for seg in spans for w in seg.words or []]
