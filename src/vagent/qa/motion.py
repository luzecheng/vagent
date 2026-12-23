"""Minimal Blender-compatible measurement helpers. No bpy or package imports."""
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
from tempfile import NamedTemporaryFile


def part_delta(reference, current):
    """Count extra and missing component IDs, including duplicates and swaps."""
    a, b = Counter(reference), Counter(current)
    return (a - b).total() + (b - a).total()


def socket_errors(grip, tip, socket, head_axis, *, rest_length, rest_angle):
    """Independent stage-space marks. The head axis runs in the XY swing plane."""
    x, y = tip[0] - grip[0], tip[1] - grip[1]
    u, v = head_axis[:2]
    if math.hypot(x, y) == 0 or math.hypot(u, v) == 0:
        raise ValueError("Cannot check a zero-length swing axis")
    rotation = math.atan2(x*v - y*u, x*u + y*v)
    return dict(joint_gap=math.dist(tip, socket),
                length_error=abs(math.dist(grip, tip) - rest_length),
                angle_error=abs(math.remainder(rotation - rest_angle, math.tau)))


def front_clearance(marks, plane, outward, *, margin=0):
    """Minimum signed world-space clearance from the front of a support."""
    length = math.hypot(*outward)
    if not length or margin < 0:
        raise ValueError("Invalid approach plane or margin")
    return min(sum((p-q)*n for p, q, n in zip(mark, plane, outward, strict=True))
               / length for mark in marks) - margin


def support_errors(point, anchor, *, rest_offset, contact_distance):
    """Use support-local coordinates for rotating hooks or moving platforms."""
    delta = tuple(p-q for p, q in zip(point, anchor, strict=True))
    return dict(contact_error=abs(math.hypot(*delta) - contact_distance),
                anchor_drift=math.dist(delta, rest_offset))


def digest(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for buf in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(buf)
    return h.hexdigest()


def fingerprint(value):
    data = json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(",", ":"))
    return hashlib.sha256(data.encode()).hexdigest()


def record(folder, board, plan, movie, signals, *, frames, fps):
    """Renderer handoff. Call only with readback of the actual cut's scene.

    Each channel has one value per zero-based frame (None outside its windows).
    This does not infer anything from the MP4 or run scripts from a project.
    """
    root = Path(folder)
    data = dict(version=1, board_sha256=fingerprint(board), plan_sha256=fingerprint(plan),
                movie_sha256=digest(movie), frames=frames, fps=fps, signals=signals)
    raw = json.dumps(data, allow_nan=False, ensure_ascii=False, separators=(",", ":"))
    build = root / "build"
    build.mkdir(exist_ok=True)
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=build, delete=False) as tmp:
        tmp.write(raw + "\n")
    Path(tmp.name).replace(build / "motion_samples.json")

