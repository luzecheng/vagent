"""Build low-resolution checks and then a full-rate reel for each capability."""

from __future__ import annotations

import json
from pathlib import Path
import sys
from PIL import Image

from .audio import mix
from .cache import save
from .checks import review
from .jobs import draw
from .presentation import demo, sheet
from .project import EXAMPLES


def preset(root, file):
    user = root / "config" / file
    return json.loads((user if user.is_file() else EXAMPLES / file).read_text(encoding="utf8"))


def preview(root, key, spec, ticks, cols=5, width=225):
    images, rows, report = draw(root, spec, width=width, samples=3, indices=ticks)
    path = root / "build" / key
    path.mkdir(exist_ok=True)
    save(path / "preview.json", dict(report=report, measurements=rows))
    h = width * 16 // 9
    contact = Image.new("RGB", (cols * width, h * ((len(images) + cols - 1) // cols)), "#0c2731")
    for i, img in enumerate(images):
        with Image.open(img) as im:
            contact.paste(im, (i % cols * width, i // cols * h))
    contact.save(path / "preview.jpg", quality=95)
    return path / "preview.jpg"


def reel(root, key, scenes, labels, cues, markers, *, width=432, cols=5):
    frames = []
    history = []
    samples = []
    for scene in scenes:
        files, rows, job = draw(root, scene, width=width)
        frames.extend(files)
        history.append(job)
        samples.extend(rows)
    path = root / "build" / key
    save(path / "measurements.json", samples)
    save(path / "jobs.json", history)
    wav = mix(root, key, len(frames), cues)
    target = root / (key + ".mp4")
    report = demo(frames, wav, target, labels, [e["frame"] for e in cues])
    sheet(target, markers, root / (key + "_frames.jpg"), cols)
    save(root / "logs" / (key + ".json"), dict(verified=report, jobs=history))
    cuts = {f for f, _, _ in labels}
    start = 0
    for scene in scenes:
        cuts.update(start + c["frame"] for c in scene.get("plan", {}).get("cameras", []))
        start += scene["frames"]
    save(path / "qa.json", review(target, samples, history, key, sorted(cuts)))
    return target


def emotions(root, quick):
    key = "animation_v2_emotions"
    library = preset(root, "performance.json")
    names = library["order"]
    span = library["demo"]["frames_each"]
    marks = [span * i + round(span * (0.80 if name == "surprised" else 0.60)) for i, name in enumerate(names)]
    scene = dict(adapter="performance_demo", frames=span * len(names), performance=library)
    if quick:
        return preview(root, key, scene, marks)
    sounds = [
        "pickup",
        "smile",
        "smug",
        "head_tilt",
        "mimic_squint",
        "lift",
        "brow",
        "accent_2",
        "sigh",
        "glance_back",
        "check_tail",
        "soften",
        "glance_up",
        "ready",
        "answer",
    ]
    default = preset(Path(__file__).resolve().parent, "performance.json")
    sound_for = dict(zip(default["order"], sounds, strict=True))
    labels = [
        (i * span, library["presets"][name]["label"], name.upper().replace("_", " "))
        for i, name in enumerate(names)
    ]
    cues = [
        dict(
            frame=i * span + min(4, span - 1),
            sound=sound_for.get(name, "pickup"),
            pan=0.18 * (-1) ** i,
            gain=0.25,
        )
        for i, name in enumerate(names)
    ]
    return reel(root, key, [scene], labels, cues, marks)


def physics(root, quick):
    motion = preset(root, "motion-demo.json")
    spec = dict(
        adapter="physics_demo", frames=motion["frames"], motion=motion, physics=preset(root, "physics.json")
    )
    key = "animation_v2_physics"
    land = motion["takeoff"] + motion["flight_frames"]
    marks = [
        max(0, min(f, motion["frames"] - 1))
        for f in (
            motion["takeoff"] - 5,
            land - 5,
            land + 2,
            motion["windup"] + 8,
            motion["contact"] - 4,
            motion["contact"] + 3,
            motion["pressed"] - 9,
            motion["pressed"],
            motion["withdraw"] - 1,
            motion["pop"] + 2,
            motion["pop"] + 4,
            motion["turn"] - 5,
            motion["stop"] - 12,
            motion["stop"] + 2,
            motion["stop"] + 10,
        )
    ]
    if quick:
        return preview(root, key, spec, marks)
    labels = [
        (0, "落地与挤压", "01    SQUASH  /  STRETCH"),
        (motion["windup"], "梳齿接触与回弹", "02    CONTACT  /  REBOUND"),
        (motion["turn"], "重心与惯性", "03    WEIGHT  /  FOLLOW THROUGH"),
    ]
    sounds = [
        ("takeoff", "lift"),
        ("contact", "stroke_1"),
        ("pressed", "release"),
        ("pop", "curl_pop"),
        ("turn", "turn"),
        ("stop", "tail_swoop"),
    ]
    cues = [dict(frame=motion[k], sound=s, gain=0.34) for k, s in sounds]
    cues.append(dict(frame=motion["takeoff"] + motion["flight_frames"], sound="pat_head", gain=0.42))
    return reel(root, key, [spec], labels, cues, marks)


if __name__ == "__main__":
    fn = physics if "--physics" in sys.argv else emotions
    print(fn(Path(sys.argv[1]), "--preview" in sys.argv))
