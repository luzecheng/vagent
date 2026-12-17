"""Deterministic checks for the saved rig, contacts, media and local review evidence."""
from __future__ import annotations

import json
import math
from pathlib import Path

from ..v2.cache import digest
from ..v2.checks import pixels
from ..v2.media import soundtrack_check
from .movement import clock
from .project import Recipe


def metrics(board: Recipe, rows: list[dict]) -> dict:
    if [r["frame"] for r in rows] != list(range(board.frames)):
        raise ValueError("Missing or unordered evaluated poses")
    for row in rows:
        json.dumps(row, allow_nan=False)
    minimum = min(min(r["pads"] + r["calves"]) for r in rows)
    if minimum < -.001:
        raise ValueError(f"Leg geometry below the paving by {-minimum*1000:.2f} mm")
    grip = max(r["grip"] for r in rows)
    if grip > .001:
        raise ValueError(f"Paw slipped off camera handle by {grip*1000:.2f} mm")
    # Evaluate horizontal travel only during the support phase. Brief flight is intentional.
    shifts = [math.dist(a["feet"][i][:2], b["feet"][i][:2])
              for a, b in zip(rows, rows[1:]) for i in range(2)
              if max(a["pads"][i], b["pads"][i]) <= .00001]
    if not shifts or max(shifts) > .001:
        raise ValueError("No locked stance or more than 1 mm of drift")
    impacts = []
    for i, t in enumerate(clock(board.model_dump())["steps"]):
        frame = round(t * board.fps)
        nearest = min(rows[max(0, frame-1):frame+2], key=lambda r: (r["pads"][i%2], abs(r["frame"]-frame)))
        if nearest["pads"][i%2] > .001:
            raise ValueError(f"Foot {i%2} not planted at {t:g} s")
        impacts.append(nearest["frame"])
    trough = min(rows, key=lambda r: r["tail"])
    if not (-.008 < trough["tail"] < .004 and
            abs(trough["frame"]-round(board.events.splash*board.fps)) <= 2):
        raise ValueError("Tail misses the pool or splash beat")
    def visible(pt):
        x, y, depth = pt
        return 0 < x < 1 and 0 < y < 1 and depth > 0
    first = round((board.events.splash+.28)*board.fps)
    last = round((board.events.peek+.5)*board.fps)
    if not all(visible(row["head"]) for row in rows[:first]):
        raise ValueError("Photographer outside the intended framing during the run")
    if not all(visible(row["duck"]) for row in rows[last:]):
        raise ValueError("Duck outside the frame after reveal")
    return {
        "measured_frames": len(rows), "min_leg_or_pad_mm": minimum*1000,
        "min_calf_mm": min(min(r["calves"]) for r in rows)*1000,
        "support_pairs": len(shifts), "max_planted_drift_mm": max(shifts)*1000,
        "max_grip_target_error_mm": grip*1000, "landings": impacts,
        "lowest_tail_frame": trough["frame"], "lowest_tail_mm": trough["tail"]*1000,
        "framing_checks": {"curly_until": first-1, "pip_from": last},
    }


def check_rig(root: Path, board: Recipe):
    build = root / "build"
    scene = json.loads((build/"poses/scene.json").read_text())
    if scene["digest"] != board.asset_lock or set(scene["appearance"]) != {"character.squirrel", "character.duck"}:
        raise ValueError("Unexpected source asset release or incomplete cast")
    return {"scene": scene, "rig": metrics(board, json.loads((build/"contacts.json").read_text()))}


def check_movie(root: Path, board: Recipe, movie: Path, wav: Path, sha: str):
    if digest(movie) != sha:
        raise ValueError("Movie changed after delivery")
    flash = round(board.events.click * board.fps)
    flash_window = range(flash, min(board.frames, flash+round(.25*board.fps)))
    image = pixels(movie, board.frames, flashes=flash_window, size=(128, 72))
    cues = clock(board.model_dump())
    markers = [*cues.pop("steps"), *cues.values()]
    sync = soundtrack_check(movie, wav, [round(t*board.fps) for t in markers], fps=board.fps)
    if not all(offset is not None for offset in sync.values()):
        raise ValueError("Silent cue in the soundtrack")
    return {
        **check_rig(root, board),
        "motion": image,
        "aac_shift_samples": sync,
        "max_abs_aac_shift_ms": max(abs(lag) for lag in sync.values())/48,
        "manual_review": [
            "肢体自然度、毛绒边缘与手指是否穿插，握点距离只反映绑定。",
            "水滴滑落、倒影清晰度、景深转换、亮度变化和拟音听感。",
            "故事因果与表演是否清楚，角色反应和笑点是否合拍。",
        ],
    }
