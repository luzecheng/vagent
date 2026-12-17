"""Separate decoded-media checks, rig measurements and visual review."""

from math import dist
from ..cinema_v3.delivery import _verify
from ..v2.media import soundtrack_check
from ..v2.cache import digest, fingerprint
from ..v2.checks import pixels
from ..cinema_ep2.publish import read
from .story import cut, FLASHES
from .rhythm import cue_sheet


def performance(rows, measured):
    if len(rows) != 1440 or any(r["frame"] != i or r["id"] != cut(i / 24)[0] for i, r in enumerate(rows)):
        raise ValueError("Rig does not match shooting board")
    if measured["frames"] != 1440 or measured["max_position_error_mm"] > 0.1:
        raise ValueError("Unexpected positional change after reopening scene")

    def in_frame(row, key):
        x, y, d = row[key]
        return d > 0 and 0.005 < x < 0.995 and 0.005 < y < 0.995

    flight = [r for r in rows if r["id"] in ("dash", "vault", "release", "dent", "rebound", "somersault")]
    if any(not in_frame(r, "head") for r in flight):
        raise ValueError("Tracking missed an airborne or running head")
    if not all(in_frame(rows[1403], k) for k in ("head", "mo", "duck")):
        raise ValueError("Missed a guest in the group photo")
    spans = [r["tether"] for r in rows if r["tether"] is not None]
    joins = [r["contact"] for r in rows if r["id"] in ("help", "strain") and r["contact"] is not None]
    if len(spans) != 126 or len(joins) < 40 or max(spans + joins + [rows[378]["contact"]]) > 0.0001:
        raise ValueError("A contact target failed")
    # Count consecutive grounded foot samples during the full-stride section only.
    planted = []
    for i in range(436, 465):
        for a, b in zip(rows[i - 1]["feet"], rows[i]["feet"]):
            if abs(a[2] - 0.002) < 0.00001 and abs(b[2] - 0.002) < 0.00001:
                planted.append(dist(a, b))
    if not planted or max(planted) > 0.001:
        raise ValueError("Running foot moved in stance")
    return dict(
        readback=measured,
        head_in_frame=len(flight),
        tether_frames=len(spans),
        wing_paw_frames=len(joins),
        max_tether_mm=max(spans) * 1000,
        max_wing_paw_mm=max(joins) * 1000,
        shutter_mm=rows[378]["contact"] * 1000,
        peak_tail_stretch=max(r["stretch"] for r in rows),
        stance_samples=len(planted),
        max_planted_displacement_mm=max(planted) * 1000,
    )


def check(root, board, movie, preview):
    size = (384, 216) if preview else (1280, 720)
    info = _verify(movie, size, 1440, 24)
    build = root / "build"
    data = read(build / "sound.json")
    if read(build / "timing.json") != cue_sheet(board, data):
        raise ValueError("Timing track changed")
    if [c["frame"] for c in data["cues"] if c["sound"].startswith("shutter_")] != list(FLASHES):
        raise ValueError("Shutter track disagrees with the cut")
    sync = soundtrack_check(movie, build / "mix.wav", [c["frame"] for c in data["cues"]], fps=24)
    if any(v is None for v in sync.values()):
        raise ValueError("Silent sync marker")
    cuts = [round(r["start"] * 24) for r in board["shots"][1:]]
    motion = pixels(
        movie, 1440, cuts=cuts, flashes=[n + i for n in FLASHES for i in range(7)], size=(128, 72)
    )
    rig = performance(read(build / "poses.json"), read(build / "readback.json"))
    if read(build / "support.json"):
        raise ValueError("Unresolved floor penetration warnings")
    rig["support_check"] = dict(
        frames=rig["readback"]["frames"],
        threshold_mm=3,
        warning_frames=0,
        scope="Character basis meshes in floor band, excluding hair curves and deformed shape-key offsets",
    )
    dims = f"{size[0]}x{size[1]}"
    return dict(
        info,
        frames=1440,
        fps=24,
        preview=preview,
        file=movie.name,
        dialogue=False,
        shots=len(board["shots"]),
        resolution=dims,
        internal_render_resolution=dims,
        internal_animation_cadence_fps=8 if preview else 24,
        renderer="Blender Cycles CPU",
        samples=1 if preview else board["samples"],
        motion=motion,
        exposure_frames=list(FLASHES),
        photo_sources=[n - (3 if preview else 1) for n in FLASHES],
        source_sha256=digest(root / "Quickstep.blend"),
        board_key=fingerprint(board),
        rig=rig,
        sound=data,
        audio_hash=digest(build / "mix.wav"),
        aac_shift_samples=sync,
        max_abs_aac_shift_ms=max(abs(v) for v in sync.values()) / 48,
        manual_review=["飞扑、过杆、弹射方向和节奏", "脚底、毛发与道具边缘穿插", "面部遮挡及拟音的主观听感"],
    )
