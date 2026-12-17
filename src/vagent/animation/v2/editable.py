"""Publish verified V2 Blender edits without touching the frame cache or V1 assets."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import wave

from .assets import verify
from .cache import HERE, digest, fingerprint, save
from .jobs import SCENES


def _validate(stem, segments, markers, wav):
    if (
        not isinstance(stem, str)
        or not stem.strip()
        or stem in {".", ".."}
        or "/" in stem
        or "\\" in stem
        or stem.startswith("-")
        or "\x00" in stem
    ):
        raise ValueError("Expected a filename stem")
    end = 0
    for i, part in enumerate(segments):
        scene = part["scene"]
        name = scene["adapter"]
        if name not in SCENES and name != "print":
            raise ValueError(f"Unsupported adapter {name}")
        if name == "guest" and len(segments) != 1:
            raise ValueError("A guest set needs its own single-scene edit")
        if name == "print" and (i == 0 or i != len(segments) - 1):
            raise ValueError("Only one final print insert is supported")
        if (
            type(part["start"]) is not int
            or type(part["end"]) is not int
            or part["start"] != end
            or part["end"] <= end
        ):
            raise ValueError("Use contiguous half-open segments from frame zero")
        end = part["end"]
        span = end - part["start"]
        if "frames" in scene and (type(scene["frames"]) is not int or scene["frames"] < span):
            raise ValueError("The segment overruns its source scene")
    if not end:
        raise ValueError("At least one studio segment is required")
    for t, name in markers:
        if (
            type(t) is not int
            or not 0 <= t < end
            or not isinstance(name, str)
            or not name.strip()
            or "\x00" in name
            or len(name.encode()) > 63
        ):
            raise ValueError(f"Invalid timeline marker at frame {t}")
    with wave.open(str(wav), "rb") as track:
        if (track.getframerate(), track.getnchannels(), track.getnframes()) != (48000, 2, end * 1600):
            raise ValueError("Expected 48 kHz stereo WAV exactly covering the edit")
    return end


def export(root: Path, stem: str, segments: list[dict], wav: Path, markers: list[list]) -> Path:
    """Sample motion, embed sound and reopen a temporary file before atomic publication.

    Segment and marker clocks are zero based. Adapters receive a local frame.
    The original source offset remains a property of each scene specification.
    """
    root, wav = Path(root).resolve(), Path(wav).resolve()
    total = _validate(stem, segments, markers, wav)
    lock = verify(root / "library")
    target = root / (stem + ".blend")
    reports = root / "build" / "editable"
    if target.is_symlink() or reports.resolve() != reports:
        raise ValueError("Refusing a redirected edit destination")
    reports.mkdir(parents=True, exist_ok=True)
    spec = dict(
        stem=stem,
        frames=total,
        segments=segments,
        markers=markers,
        digest=lock["digest"],
        wav=str(wav),
        audio_sha256=digest(wav),
        library=str(root / "library"),
    )
    if segments[-1]["scene"]["adapter"] == "print":
        photo = root / "baseline/build/portrait.jpg"
        spec.update(portrait=str(photo), portrait_sha256=digest(photo))
    log = reports / (stem + ".log")
    if log.is_symlink():
        raise ValueError("Refusing a redirected log")
    with TemporaryDirectory(dir=reports) as temp, log.open("w", encoding="utf8") as handle:
        work = Path(temp)
        save(work / "job.json", spec)
        candidate = work / "candidate.blend"
        cmd = ["blender", "-b", "--factory-startup", "--disable-autoexec", "-t", "1"]
        for script in ("bake_job.py", "bake_check.py"):
            args = [str(candidate)] if script == "bake_check.py" else []
            result = subprocess.run(
                [*cmd, *args, "--python-exit-code", "3", "-P", str(HERE / script), "--", str(work)],
                stdout=handle,
                stderr=subprocess.STDOUT,
            )
            if result.returncode:
                raise RuntimeError(f"{script} failed. See {log}\n" + log.read_text()[-1500:])
        info = json.loads((work / "checked.json").read_text())
        if info.get("frames") != total or not info.get("verified"):
            raise ValueError("Incomplete verification record")
        info.update(
            sha256=digest(candidate),
            blend=target.name,
            asset_lock=lock["digest"],
            markers=markers,
            segments_hash=fingerprint(segments),
        )
        save(work / "report.json", info)
        candidate.replace(target)
        (work / "report.json").replace(reports / (stem + ".json"))
    return target
