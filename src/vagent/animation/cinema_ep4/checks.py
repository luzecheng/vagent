"""Check the baked cast, the decoded mix, and real frames used for the pictures."""

from ..cinema_v3.delivery import _verify
from ..v2.media import soundtrack_check
from ..v2.cache import digest, fingerprint
from ..v2.checks import pixels
from ..cinema_ep2.publish import read
from .story import cut, FLASHES, MIRRORS
from .rhythm import cue_sheet, step_at


def performance(rows, measured):
    if len(rows) != 1440 or any(r["frame"] != i or r["id"] != cut(i / 24)[0] for i, r in enumerate(rows)):
        raise ValueError("Incomplete or mistimed performance")
    if measured["frames"] != 1440 or measured["max_position_error_mm"] > 0.1:
        raise ValueError("Blender readback failed")
    contact = measured.get("rolling_stool")
    if contact is None or contact["frames"] != len(rows) or contact["warning_frames"]:
        raise ValueError(f"Missing or failed rolling stool contact check: {contact}")

    def inside(f, role):
        x, y, d = rows[f][role]
        return 0 < x < 1 and 0 < y < 1 and d > 0

    times = []
    for n, (cue, reply, k) in zip(
        MIRRORS, [("owl_eyes", "lids", 0), ("owl_wings", "hands", 0), ("owl_wings", "hands", 1)]
    ):
        if rows[n][cue][k] < 0.99 or rows[n][reply][k] > 0.05 or rows[n + 9][reply][k] < 0.99:
            raise ValueError(f"Missed echo at {n}")
        times.append([n, n + 9])
    for i in range(1176, 1353):
        if not inside(i, "head") or not inside(i, "owl"):
            raise ValueError(f"Missed double act at {i}")
    for n, expected in zip(FLASHES[:3], [(True, False), (False, True), (False, False)]):
        for idx in (n - 3, n - 1):
            eyes = tuple(v > 0.75 for v in rows[idx]["owl_eyes"])
            if eyes != expected or not inside(idx, "owl"):
                raise ValueError(f"Missed portrait at {idx}")
    if not inside(1370, "tail") or inside(1370, "head") or not inside(1370, "owl"):
        raise ValueError("Last print must show the curl and the owl")
    if min(r["z"] for r in rows[1341:1354]) < 0.74 or abs(rows[1365]["z"]) > 0.0001:
        raise ValueError("Lost the hover or missed the impact")
    gap = max(r["grip"] for r in rows[447:]) * 1000
    if gap > 0.1:
        raise ValueError("Shutter escaped Pip's wings")
    return dict(
        readback=measured,
        echoes=times,
        uninterrupted_mirror_frames=72,
        hover_hold_frames=12,
        fall_frames=12,
        impact_frame=1365,
        shutter_frame=1371,
        insert_frames=18,
        print_frames=33,
        final_tilt_frames=24,
        max_wing_target_mm=gap,
        scope="Head centres, targeted wing tips and rolling stool mesh contact. Inspect fur and occlusion visually.",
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
    cuts.append(1383)
    motion = pixels(
        movie, 1440, cuts=cuts, flashes=[n + i for n in FLASHES for i in range(7)], size=(128, 72)
    )
    rig = performance(read(build / "poses.json"), read(build / "readback.json"))
    if read(build / "support.json"):
        raise ValueError("Unresolved floor penetration warnings")
    rig["support_check"] = dict(
        frames=1440,
        threshold_mm=3,
        warning_frames=0,
        scope="Named character basis meshes in floor band. Excludes fibre curves and deformed shape-key offsets.",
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
        internal_animation_cadence_fps={"0-49": 8 if preview else 24, "49-60": 24},
        renderer="Blender Cycles CPU",
        samples=1 if preview else board["samples"],
        motion=motion,
        exposure_frames=list(FLASHES),
        photo_sources=[n - step_at(n - 1, preview) for n in FLASHES],
        source_sha256=digest(root / "Wink.blend"),
        video_sha256=digest(movie),
        board_key=fingerprint(board),
        rig=rig,
        sound=data,
        audio_hash=digest(build / "mix.wav"),
        aac_shift_samples=sync,
        max_abs_aac_shift_ms=max(abs(v) for v in sync.values()) / 48,
        manual_review=[
            "左右眨眼与模仿顺序",
            "气囊交接、软管、脚底与篮沿遮挡",
            "飞行和悬停的节奏、彩蛋是否看得清",
        ],
    )
