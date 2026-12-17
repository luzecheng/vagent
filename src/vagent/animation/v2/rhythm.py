"""Curly episode one's beat experiment, each version evaluated on its own clock."""

import json
from pathlib import Path
import sys
import yaml

from .experiments import preset, preview, reel
from .jobs import draw
from .timing import compile_sequence
from .checks import rig
from .cache import save
from .project import EXAMPLES


def load_yaml(root, name):
    path = root / "config" / name
    return yaml.safe_load((path if path.is_file() else EXAMPLES / name).read_text(encoding="utf-8"))


def rebound(root, variant=None):
    direction = load_yaml(root, "rebound.yaml")
    plan = compile_sequence(direction, variant)
    project = root / "animation.json"
    intent = preset(root, "intents.json")[3]["emotion"]
    if project.is_file():
        from .project import Board

        board = Board.model_validate_json(project.read_bytes())
        intent = board.shots[3].emotion or intent
    return dict(
        adapter="rebound",
        frames=plan["frames"],
        plan=plan,
        physics=preset(root, "physics.json"),
        performance=preset(root, "performance.json"),
        requires=["prop.comb", "character.duck", "character.squirrel"],
        start_frame=210,
        brush=direction.get("brush", {}),
        intent=intent,
    )


def cues_for(plan):
    # Gate a brushing take at the end of the stroke even in the shortest cut.
    cues = []
    for item in plan["audio"]:
        beat = next(b for b in plan["beats"] if b["id"] == item["beat"])
        if item["sound"].startswith("stroke_"):
            item = item | dict(length=beat["end"] - beat["start"])
        cues.append(item)
    return cues


def solve(root, spec):
    key = "solve-" + (spec["plan"]["variant"] or "master")
    _, rows, meta = draw(root, spec, width=180, measure_only=True)
    r = rig(rows)
    save(root / "build" / key / "check.json", dict(rig=r, measurements=rows, job=meta))
    print(
        key,
        {
            k: str(r[k])[:85]
            for k in (
                "tooth_axis_mm",
                "head_intersections",
                "no_tooth_overlap",
                "eye_out_of_frame",
                "head_acceleration_over_14mm",
                "gaze_deg",
            )
        },
        "max wrist mm",
        max(row["signals"]["wrist_mm"] for row in rows),
        flush=True,
    )
    return rows


def timing(root, mode):
    key = "animation_v2_timing"
    scenes = []
    cues = []
    labels = []
    marks = []
    offset = 0
    for version, title in [("brisk", "紧凑"), ("classic", "舒展"), ("suspense", "长停顿")]:
        scene = rebound(root, version)
        plan = scene["plan"]
        beats = {x["id"]: x["start"] for x in plan["beats"]}
        hold = beats["pop"] - beats["wait"]
        indices = [
            beats["second"] + 3,
            beats["wait"] + 1,
            beats["pop"] + 3,
            beats["pop"] + 12,
            beats["finish"] + 10,
        ]
        if mode == "solve":
            solve(root, scene)
        if mode == "preview":
            print(preview(root, key + "-" + version, scene, indices))
        scenes.append(scene)
        labels.append(
            (offset, title + f"   ·   停顿 {hold} 帧", f"{version.upper()}     /     {hold/30:.2f} s")
        )
        marks.extend(offset + f for f in indices)
        for cue in cues_for(plan):
            cues.append(cue | dict(frame=cue["frame"] + offset, sample=cue["sample"] + offset * 1600))
        offset += scene["frames"]
    save(root / "build" / key / "plans.json", [s["plan"] for s in scenes])
    if mode == "render":
        return reel(root, key, scenes, labels, cues, marks, width=360)


if __name__ == "__main__":
    print(timing(Path(sys.argv[1]), sys.argv[2]))
