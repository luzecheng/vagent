"""Rebuild the hero shot at native resolution, with an independent acceptance record."""

from __future__ import annotations

import json
from pathlib import Path
import sys
from statistics import median
from .audio import mix
from .cache import save, digest
from .checks import review
from .experiments import preview
from .jobs import draw
from .media import baseline, encode
from .presentation import sheet
from .rhythm import rebound, cues_for
from .timing import place

NAME = "animation_v2_optimized_9s"
STILLS = [0, 9, 32, 44, 66, 77, 91, 118, 129, 146, 153, 154, 157, 159, 162, 166, 178, 208, 236, 267]


def evaluate(rows, plan):
    pop = next(b["start"] for b in plan["beats"] if b["type"] == "surprise")
    reaction = next(t for t in plan["tracks"] if t["beat"] == "pop" and t["character"] == "squirrel")
    # Actual raw joint channel, not merely a check of the requested delay.
    actual = {}
    for name, prop in dict(eyes="eyelid", brows="brow_mm", mouth="jaw", body="lean", tail="tail").items():
        actual[name] = next(
            (i - pop for i in range(pop, len(rows)) if rows[i][prop] != rows[pop - 1][prop]), None
        )
    wanted = {k: reaction["start"] - pop + reaction["delays"].get(k, 0) for k in actual}
    contact = [x for x in rows if "tooth_axis_mm" in x]
    head = [
        i
        for i, x in enumerate(rows)
        if x.get("head_teeth") or (x["signals"].get("incidental") or {}).get("head_teeth")
    ]
    curl = [x["signals"]["curl"] for x in rows]
    hold = next(x for x in plan["beats"] if x["type"] == "hold")
    sound = {c["sound"]: c["frame"] for c in plan["audio"]}
    wrist = max(r["signals"]["wrist_mm"] for r in rows)
    gates = dict(
        reaction_order=actual == wanted,
        head_clear=not head,
        wrist=wrist < 0.8,
        grip=max(x["grip_mm"] for x in rows) < 0.2,
        tooth_contact=bool(contact) and all(x["feather_teeth"] and x["tooth_axis_mm"] < 3 for x in contact),
        solid_contact=bool(contact) and all(x["signals"]["vane_teeth"] for x in contact),
        smooth=rows[hold["start"]]["curl"] > 0.93,
        overshoot=max(curl[pop : pop + 10]) > 1.03 and abs(curl[pop + 33] - 1) < 0.05,
        rebound_sound=pop == sound["curl_pop"],
        brow_sound=pop + actual["brows"] == sound["brow"] if actual["brows"] is not None else False,
    )
    return dict(
        gates=gates,
        cue_frame=pop,
        requested_delays=wanted,
        measured_delays=actual,
        scalp_contacts=head,
        max_wrist_error_mm=wrist,
        hold_frames=hold["end"] - hold["start"],
        solid_contact_frames=sum(bool(x["signals"]["vane_teeth"]) for x in contact),
        contact_frames=len(contact),
        median_tooth_axis_mm=median(x["tooth_axis_mm"] for x in contact),
        curl_peak=max(curl),
        curl_after_33_frames=curl[pop + 33],
        sound_frames=sound,
    )


def produce(root: Path, quick=False):
    scene = rebound(root)
    if scene["frames"] != 270:
        raise ValueError("The replacement must be exactly 270 frames")
    plan = scene["plan"]
    if quick:
        return preview(root, "slice", scene, STILLS, width=270)
    src = root / "baseline"
    board = json.loads((src / "timeline.json").read_text())["shots"]
    path = root / "build/slice"
    save(path / "plan.json", dict(plan=plan, placement=place(plan, board[2:4], 210)))
    if not (root / "animation_v1_baseline_9s.mp4").exists():
        baseline(root)
    frames, rows, job = draw(root, scene, width=1080)
    save(path / "measurements.json", rows)
    save(path / "job.json", job)
    check = evaluate(rows, plan)
    save(path / "acceptance.json", check)
    if not all(check["gates"].values()):
        raise ValueError(f"Action gates: {check}")
    cues = cues_for(plan)
    track = mix(root, "slice", len(rows), cues)
    movie = root / (NAME + ".mp4")
    meta = encode(frames, track, movie, cover_frame=166, cues=[x["frame"] for x in cues])
    report = review(movie, rows, [job], NAME, [x["frame"] for x in plan["cameras"]])
    report.update(spec=meta, acceptance=check, source="build/slice/plan.json", internal=[1080, 1920])
    old = root / "build/v1_contact.json"
    if old.exists():
        distances = [x[1] for x in json.loads(old.read_text())]
        report["baseline"] = dict(
            frames=len(distances),
            median_tooth_axis_mm=median(distances),
            over_5mm=sum(x > 5 for x in distances),
        )
    sheet(movie, STILLS, root / (NAME + "_frames.jpg"))
    report.update(
        mix_sha256=digest(track), job_key=job["key"], measurements_sha256=digest(path / "measurements.json")
    )
    save(root / "animation_v2_qa_report.json", report)
    save(path / "scene.json", scene)
    return movie


if __name__ == "__main__":
    print(produce(Path(sys.argv[1]), "--preview" in sys.argv))
