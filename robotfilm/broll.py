"""Optional real-screen B-roll overlays for Robot episodes.

The clip is visual evidence only: its audio is never mixed into the episode.
Beats can declare ``BROLL_CLIPS = {shot_id: path_or_spec}``; frames are cached
under ``robot2/broll/<lang>/`` and composited as a small picture-in-picture.
Missing clips or ffmpeg failures are non-fatal and leave the normal diagram
layer in place.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
from pathlib import Path


def _spec(value):
    if isinstance(value, str):
        return {"path": value}
    return dict(value or {})


def prepare(folder: Path, lang: str, clips: dict | None, fps: int = 30) -> dict[int, dict]:
    if not clips:
        return {}
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return {}
    out = {}
    root = folder / "robot2" / "broll" / lang
    root.mkdir(parents=True, exist_ok=True)
    for raw_id, raw in clips.items():
        shot_id = int(raw_id)
        spec = _spec(raw)
        source = Path(spec.get("path", ""))
        if not source.is_absolute():
            source = folder / source
        if not source.is_file():
            continue
        digest = hashlib.sha256(f"{source}:{source.stat().st_mtime_ns}:{spec}".encode()).hexdigest()[:12]
        frame_dir = root / f"shot_{shot_id:03d}_{digest}"
        frames = sorted(frame_dir.glob("frame_*.png"))
        if not frames:
            frame_dir.mkdir(parents=True, exist_ok=True)
            scale = int(spec.get("width", 420))
            result = subprocess.run([
                ffmpeg, "-v", "error", "-y", "-i", str(source),
                "-vf", f"fps={float(spec.get('fps', fps))},scale={scale}:-2:flags=lanczos",
                str(frame_dir / "frame_%06d.png"),
            ], capture_output=True, text=True)
            if result.returncode != 0:
                continue
            frames = sorted(frame_dir.glob("frame_*.png"))
        if frames:
            out[shot_id] = {
                "frames": [str(p) for p in frames],
                "fps": float(spec.get("fps", fps)),
                "x": float(spec.get("x", 0.55)),
                "y": float(spec.get("y", 0.12)),
                "width": float(spec.get("width", 420)),
                "alpha": float(spec.get("alpha", 0.96)),
                "label": str(spec.get("label", "")),
            }
    (root / "selection.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    return out
