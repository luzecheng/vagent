"""Immutable scene inputs, independently recoverable frames and atomic metadata."""
from __future__ import annotations
import json
from pathlib import Path
from hashlib import sha256
from tempfile import NamedTemporaryFile

HERE = Path(__file__).resolve().parent
CURLY = HERE.parent / "curly"


def digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def fingerprint(value):
    return sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False,
                             separators=(",", ":")).encode("utf-8")).hexdigest()


def save(path: Path, value):
    text = json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    path.parent.mkdir(exist_ok=True, parents=True)
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as dest:
        dest.write(text)
    Path(dest.name).replace(path)


def image_key(scene, lock, options, sources):
    # Audio and display names do not invalidate expensive image work.
    return fingerprint(dict(scene=scene, assets=lock, render=options,
        renderer={p.parent.name+"/"+p.name:digest(p) for p in sorted(sources)}))


def record(folder, frame):
    return folder / f"f{frame:04d}.json", folder / f"f{frame:04d}.jpg"


def valid(folder, frame, key, width):
    path, jpg = record(folder, frame)
    if path.is_symlink() or jpg.is_symlink():
        return False
    try:
        row = json.loads(path.read_text())
        return (row["frame"] == frame and row["key"] == key and
                row["size"] == [width, width*16//9] and row["sha256"] == digest(jpg)
                and isinstance(row["measurement"], dict) and row["metrics_hash"] == fingerprint(row["measurement"]))
    except (OSError, ValueError, KeyError, TypeError):
        return False
