"""Reusable visitor-shot configuration and S01E02 cross-episode acceptance."""

from __future__ import annotations

import json
from pathlib import Path

from .audio import mix
from .cache import HERE, digest, save
from .checks import identity, review, rig
from .editable import export
from .experiments import preset, preview
from .jobs import draw
from .media import encode
from .presentation import sheet
from .rhythm import load_yaml
from .story import direct
from .timing import compile_sequence

NAME = "animation_v2_episode02"


def timeline(root):
    recipe = load_yaml(root, "guest.yaml")
    if recipe["format"] != "vagent.curly-guest/2":
        raise ValueError("Unknown visitor staging")
    plan = compile_sequence(recipe)
    beats = plan["beats"]
    m = {x["id"]: x["start"] for x in beats}
    stages = ["crop", "ready", "raise", "wait", "discover", "realize", "bow", "together"]
    if any(k not in m for k in stages) or [m[k] for k in stages] != sorted(m[k] for k in stages):
        raise ValueError("Missing or unordered visitor cues")
    if len(recipe["cast"]["extension_m"]) != sum(x["action"] == "raise_tripod" for x in beats):
        raise ValueError("Specify one extension per camera move")
    if plan["cameras"][0]["frame"] != 0 or any(c["camera"] not in recipe["cameras"] for c in plan["cameras"]):
        raise ValueError("Camera cue lacks a preset")
    if sum(x["sound"] == "shutter" for x in plan["audio"]) != 1:
        raise ValueError("A portrait needs a shutter cue")
    shutter = next(x["frame"] for x in plan["audio"] if x["sound"] == "shutter")
    if shutter < m["together"] or shutter + 4 >= plan["frames"]:
        raise ValueError("Shutter must lie within portrait shot")
    starts = [m[x[0]] for x in recipe["story"]]
    if starts[:1] != [0] or sorted(set(starts)) != starts:
        raise ValueError("Expected chronological story events")
    shots = []
    for i, (key, label, visual, role, emotion) in enumerate(recipe["story"]):
        end = starts[i + 1] if i + 1 < len(starts) else plan["frames"]
        shots.append(
            dict(
                id=i + 1,
                visual=visual,
                lead=role,
                emotion=emotion,
                paragraphs=[i],
                start=m[key] / 30,
                end=end / 30,
                label=label,
            )
        )
    text = "\n".join(x["visual"] for x in shots)
    library = preset(root, "performance.json")
    report = direct(text, shots, preset(root, "direction.json"), library)
    cues = {
        entry[0]: s["directed_emotion"] for entry, s in zip(recipe["story"], report["shots"], strict=True)
    }
    spec = dict(
        adapter="guest",
        frames=plan["frames"],
        requires=recipe["requires"],
        performance=library,
        physics=preset(root, "physics.json"),
        plan=plan,
        shutter=shutter,
        intents=cues,
        cast=recipe["cast"],
        cameras=recipe["cameras"],
        lighting=recipe.get("lighting", {}),
    )
    base = root / "build/guest"
    save(base / "script-analysis.json", report)
    save(base / "scene.json", spec)
    save(base / "board.json", dict(title=recipe["title"], id=recipe["id"], shots=shots, plan=plan))
    (base / "script_zh.txt").write_text(text + "\n", encoding="utf-8")
    return recipe, spec, [[f, s["label"], s["visual"]] for f, s in zip(starts, shots, strict=True)]


def evaluate(rows, scene):
    def visible(v):
        return 0.02 < v[0] < 0.98 and 0.02 < v[1] < 0.98 and v[2] > 0

    kicks = [x["signals"] for x in rows]
    pair = [r for r in kicks if r["camera"] == "pair"]
    close = [r for r in kicks if r["camera"] == "tiny"]
    wrist = [x["button_error_mm"] for x in kicks if x["button_error_mm"] is not None]
    count = sum(visible(r["guest"]) and visible(r["snail"]) for r in pair)
    gates = dict(
        both_in_portrait=bool(pair) and count == len(pair),
        reveal_snail=bool(close) and all(visible(r["snail"]) for r in close),
        button_reached=bool(wrist) and max(wrist) < 0.5,
        shutter_sync=kicks[scene["shutter"]]["shutter"] > 0.99,
        extension=max(r["extension"] for r in kicks) > 0.1,
        bend=kicks[-1]["bend"] == 1,
    )
    return dict(
        gates=gates,
        portrait_frames=len(pair),
        both_visible=count,
        button_error_mm=max(wrist, default=None),
        button_frames=len(wrist),
        sound_frames={"shutter": scene["shutter"]},
        hold_frames=sum(x["end"] - x["start"] for x in scene["plan"]["beats"] if x["type"] == "hold"),
    )


def produce(root: Path, quick=False):
    recipe, scene, labels = timeline(root)
    path = root / "build/guest"
    ticks = recipe["preview"]
    _, poses, _ = draw(root, scene, width=180, measure_only=True)
    test = evaluate(poses, scene)
    save(path / "preflight.json", dict(rig=rig(poses), checks=test))
    save(path / "solve.json", poses)
    thumb = preview(root, "guest", scene, ticks, cols=5, width=225)
    check = json.loads((path / "preview.json").read_text())
    if any(poses[i] != r for i, r in zip(ticks, check["measurements"], strict=True)):
        raise ValueError("Visitor shot depends on previous frame")
    if quick:
        return thumb
    first = path.parent / "film/jobs.json"
    if not first.exists():
        raise ValueError("Render S01E01 first to obtain the cross-episode identity reference")
    if not all(test["gates"].values()):
        raise ValueError(str(test["gates"]))
    frames, rows, job = draw(root, scene, width=recipe["width"], samples=recipe["samples"])
    if poses != rows:
        raise ValueError("Final visitor poses differ from rehearsal")
    save(path / "measurements.json", rows)
    save(path / "job.json", job)
    previous = json.loads(first.read_text())
    match = identity([*previous, job])
    shared = set.intersection(*(set(x["binding"]["assets"]) for x in [*previous, job]))
    if not set(recipe["requires"]) <= shared:
        raise ValueError("Missing registered prop or performer")
    _, _, hit = draw(root, scene, width=recipe["width"], samples=recipe["samples"])
    if hit["requested"]:
        raise ValueError("Cache reuse failed")
    proof = dict(
        source="S01E01",
        target=recipe["id"],
        identity=match,
        reused=recipe["requires"],
        shared_ids=len(shared),
        new_guests=recipe["visitors"],
        guest_source=digest(HERE / "visitors.py"),
        cache=dict(key=hit["key"], reused=len(frames), recomputed=hit["requested"]),
    )
    save(path / "reuse.json", proof)
    audio = scene["plan"]["audio"]
    wav = mix(root, "guest", len(rows), audio)
    export(
        root,
        "Curly-V2-S01E02",
        [dict(start=0, end=len(frames), scene=scene)],
        wav,
        [[f, title] for f, title, _ in labels],
    )
    target = root / (NAME + ".mp4")
    shutter = scene["shutter"]
    meta = encode(frames, wav, target, cover_frame=shutter - 3, cues=[item["frame"] for item in audio])
    meta.update(labels=labels, title=recipe["title"], shots=len(labels))
    save(target.with_suffix(".json"), meta)
    cuts = [x["frame"] for x in scene["plan"]["cameras"]]
    qa = review(target, rows, [job], recipe["title"], cuts, range(shutter - 1, shutter + 4))
    qa.update(
        spec=meta,
        mix_sha256=digest(wav),
        source="build/guest/board.json",
        acceptance=test,
        reuse=proof,
        internal=[recipe["width"], recipe["width"] * 16 // 9],
    )
    save(root / "animation_v2_episode02_qa.json", qa)
    sheet(target, ticks, root / (NAME + "_frames.jpg"))
    return target
