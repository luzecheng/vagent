"""An incremental conform of Curly S01E01. All source choices are recorded per frame."""

from __future__ import annotations

from pathlib import Path
import json
import shutil

import numpy as np
import soundfile as sf

from .cache import digest, save, fingerprint
from .checks import review, rig
from .editable import export
from .experiments import preset, preview
from .jobs import draw
from .media import encode, SPF, SR
from .presentation import sheet
from .project import read
from .rhythm import load_yaml, rebound


def read_json(path):
    return json.loads(path.read_text())


def compile_edit(recipe, hero, performance, physics, intents):
    """Fill gaps with unmodified source blocking. Every scene owns a local frame clock."""
    n = recipe["frames"]
    cut = recipe["print_start"]
    a, z = recipe["hero"]
    if (
        recipe["format"] != "vagent.curly-cut/2"
        or n != 1800
        or cut != 1634
        or [a, z] != [210, 480]
        or z - a != hero["frames"]
    ):
        raise ValueError("Unexpected baseline, hero or paper clock")
    intervals = [(a, z, "hero", hero)]
    seen = {"hero", "original", "print"}
    for src in recipe["shots"]:
        key = src["id"]
        if not key.isidentifier() or key in seen:
            raise ValueError("Need one unique identifier per insert")
        seen.add(key)
        lo, hi = src["range"]
        if not src["preview"] or any(not lo <= tick < hi for tick in src["preview"]):
            raise ValueError(f"Preview out of range for {key}")
        motion = {k: v for k, v in src.items() if k not in {"id", "range", "preview"}}
        for role, steps in motion.get("steps", {}).items():
            if role not in {"squirrel", "duck"}:
                raise ValueError(f"Unregistered support role {role}")
            prev = None
            for step in steps:
                if (
                    not 0 < step["height"] <= 0.1
                    or len(step["from"]) != 4
                    or len(step["to"]) != 4
                    or (prev and step["from"] != prev["to"])
                ):
                    raise ValueError(f"Invalid step endpoints in {key}")
                for foot in ("L", "R"):
                    begin, end = step[foot]
                    if not lo <= begin < end < hi or (prev and prev[foot][1] > begin):
                        raise ValueError(f"Overlapping swings in {key}")
                prev = step
        if "acting" in motion:
            motion["acting"] = [
                r | dict(intent=intents[r["shot"] - 1]["actors"][r["character"]]) for r in motion["acting"]
            ]
            for r in motion["acting"]:
                if not lo <= r["start"] < hi or r["emotion"] not in performance["presets"]:
                    raise ValueError(f"Invalid performance in {key}")
        spec = dict(
            adapter="polish",
            start_frame=lo,
            frames=hi - lo,
            physics=physics,
            motion=motion,
            requires=["character.squirrel", "character.duck", "environment.studio", "prop.stool"],
            performance=performance if motion.get("acting") else {},
            lighting=src.get("lighting", {}),
        )
        intervals.append((lo, hi, key, spec))
    result = []
    pos = 0
    for lo, hi, key, scene in sorted(intervals, key=lambda item: item[0]) + [
        (cut, n, "print", dict(adapter="print"))
    ]:
        if not (type(lo) == type(hi) == int and pos <= lo < hi <= n) or (key != "print" and hi > cut):
            raise ValueError("Overlapping or out of range insert")
        if pos < lo:
            result.append(
                dict(
                    id="original",
                    start=pos,
                    end=lo,
                    scene=dict(adapter="studio_pose", start=pos, frames=lo - pos),
                )
            )
        result.append(dict(id=key, start=lo, end=hi, scene=scene))
        pos = hi
    return result


def edit(root):
    board = read(root)
    recipe = load_yaml(root, board.recipe)
    if board.frames != recipe["frames"] or board.movie != "animation_v2_optimized_60s.mp4":
        raise ValueError("Unexpected first episode delivery target")
    intents = read_json(root / "build/script-analysis.json")["shots"]
    parts = compile_edit(
        recipe, rebound(root), preset(root, "performance.json"), preset(root, "physics.json"), intents
    )
    save(root / "build/film/edit.json", parts)
    return board, recipe, parts


def mix_release(root, recipe, hero):
    """Replace exactly the selected audio interval; soften the boundary within the new take."""
    out = root / "build/film"
    base = root / "baseline/build"
    main, sr = sf.read(base / "mix.wav", dtype="float64")
    secondary, hz = sf.read(root / "build/slice/mix.wav", dtype="float64")
    a, z = recipe["hero"]
    if (
        sr != SR
        or hz != sr
        or main.shape != (recipe["frames"] * SPF, 2)
        or secondary.shape != ((z - a) * SPF, 2)
    ):
        raise ValueError("Clock drift in source mixes")
    start = a * SPF
    stop = z * SPF
    fade = np.linspace(0.0, 1.0, 240)[:, None]
    for dest, src, env in [
        (secondary[:240], main[start : start + 240], fade),
        (secondary[-240:], main[stop - 240 : stop], 1.0 - fade),
    ]:
        dest[:] = env * dest + (1.0 - env) * src
    main[start:stop] = secondary
    track = out / "mix.wav"
    sf.write(track, main, sr, subtype="PCM_24")
    raw = read_json(base / "sound.json")["cues"]
    cues = [
        dict(frame=x["frame_0based"], sample=x["sample"], sound=x["name"], archived=True, source=x["asset"])
        for x in raw
        if not start <= x["sample"] < stop
    ]
    inserted = read_json(root / "build/slice/sound.json")["cues"]
    if [(x["sound"], x["frame"]) for x in inserted] != [
        (x["sound"], x["frame"]) for x in hero["plan"]["audio"]
    ]:
        raise ValueError("Shot sound clock differs from film")
    cues.extend(dict(x, frame=x["frame"] + a, sample=x["sample"] + start) for x in inserted)
    cues.sort(key=lambda item: item["sample"])
    save(
        out / "sound.json",
        dict(
            fps=30,
            sample_rate=SR,
            samples=len(main),
            cues=cues,
            replaced_samples=[start, stop],
            crossfade_samples=240,
        ),
    )
    return track, [x["frame"] for x in cues]


def rehearse(root, recipe, parts):
    """Compute the rig on every insert and render only the requested thumbnails."""
    directory = root / "build/film"
    checks = {}
    for item in parts:
        spec = item["scene"]
        if spec["adapter"] != "polish":
            continue
        key = item["id"]
        ticks = next(s["preview"] for s in recipe["shots"] if s["id"] == key)
        ticks = [n - item["start"] for n in ticks]
        _, rows, job = draw(root, spec, width=180, measure_only=True)
        summary = rig(rows)
        contacts = [r["signals"] for r in rows if r["signals"].get("contact")]
        checks[key] = dict(
            rig=summary,
            main_surface_contacts=sum(bool(r["vane_teeth"]) for r in contacts),
            expected_contacts=len(contacts),
            wrist_max_mm=max([r.get("wrist_mm", 0) for r in contacts] or [0]),
        )
        save(directory / (key + "-solve.json"), dict(job=job, rows=rows))
        preview(root, "film/" + key, spec, ticks, cols=4 if len(ticks) > 6 else 3, width=225)
        out = read_json(directory / key / "preview.json")
        if any(rows[f] != row for f, row in zip(ticks, out["measurements"], strict=True)):
            raise ValueError(f"Random seek and consecutive poses disagree in {key}")
        save(directory / "preflight.json", checks)
    return directory / "preflight.json"


def validate_measures(results):
    for key, report in results.items():
        r = report["rig"]
        if (
            r["head_intersections"]
            or r["no_tooth_overlap"]
            or r["planted_slips"]
            or report["main_surface_contacts"] != report["expected_contacts"]
            or report["wrist_max_mm"] > 0.8
            or r["annotation_mismatches"]
        ):
            raise ValueError(f"Check {key} in build/film/preflight.json")


def approved_hero(root, scene):
    folder = root / "build/slice"
    try:
        report = read_json(root / "animation_v2_qa_report.json")
        return (
            scene == read_json(folder / "scene.json")
            and scene["plan"] == read_json(folder / "plan.json")["plan"]
            and report["job_key"] == read_json(folder / "job.json")["key"]
            and report["measurements_sha256"] == digest(folder / "measurements.json")
            and report["mix_sha256"] == digest(folder / "mix.wav")
            and report["spec"]["sha256"] == digest(root / "animation_v2_optimized_9s.mp4")
            and report["acceptance"]["gates"]
            and all(report["acceptance"]["gates"].values())
        )
    except (ValueError, KeyError, OSError, TypeError):
        return False


def produce(root: Path, quick=False):
    from .workflow import check_baseline, run

    board, recipe, parts = edit(root)
    directory = root / "build/film"
    check_baseline(root)
    if quick:
        run(root, "slice", quick=True)
        return rehearse(root, recipe, parts)
    hero = next(x["scene"] for x in parts if x["id"] == "hero")
    hero_report = root / "animation_v2_qa_report.json"
    if not approved_hero(root, hero):
        run(root, "slice")
    target = root / board.movie
    validate_measures(read_json(rehearse(root, recipe, parts)))
    original = read_json(root / "baseline/manifest.json")["frames"]
    files = []
    rows = []
    jobs = []
    conform = []
    for part in parts:
        start, end, key = part["start"], part["end"], part["id"]
        if key in ("original", "print"):
            for f in range(start, end):
                p = root / f"baseline/build/frames/f{f:04d}.jpg"
                if digest(p) != original[f]:
                    raise ValueError(f"Archived frame differs at {f}")
                files.append(p)
                rows.append(None)
                conform.append(dict(frame=f, source="V1", sha256=original[f]))
        else:
            spec = part["scene"]
            images, measurements, job = draw(
                root,
                spec,
                width=1080 if key == "hero" else recipe["width"],
                samples=3 if key == "hero" else recipe["samples"],
            )
            if key == "hero":
                if read_json(root / "build/slice/job.json")["key"] != job["key"]:
                    run(root, "slice")
                if measurements != read_json(root / "build/slice/measurements.json"):
                    raise ValueError("Selected hero differs from standalone release")
            else:
                if measurements != read_json(directory / (key + "-solve.json"))["rows"]:
                    raise ValueError(f"Pose changed after preflight in {key}")
            files.extend(images)
            rows.extend(measurements)
            jobs.append(job)
            conform.extend(
                dict(frame=start + i, source=key, sha256=digest(p), job=job["key"])
                for i, p in enumerate(images)
            )
            save(directory / "jobs.json", jobs)
    if len(files) != board.frames or [r["frame"] for r in conform] != list(range(board.frames)):
        raise ValueError("Conform contains a gap or duplicate")
    save(directory / "conform.json", conform)
    save(directory / "measurements.json", rows)
    track, cues = mix_release(root, recipe, hero)
    marks = [[round(s.start * 30), f"{s.id:02d} · {s.visual}"] for s in board.shots]
    marks.extend([[recipe["hero"][0] + b["start"], b["id"]] for b in hero["plan"]["beats"]])
    export(root, "Curly-V2-S01E01", parts, track, marks)
    meta = encode(files, track, target, cover_frame=recipe["cover"], cues=cues)
    edits = sum(r is not None for r in rows)
    cuts = sorted(set(recipe["cuts"] + [recipe["hero"][0] + x["frame"] for x in hero["plan"]["cameras"]]))
    report = review(target, rows, jobs, target.stem, cuts, range(*recipe["flash"]))
    take = read_json(hero_report)["acceptance"]
    offset = recipe["hero"][0]
    report.update(
        spec=meta,
        mix_sha256=digest(track),
        source="build/film/conform.json",
        config_hash=fingerprint(parts),
        acceptance=dict(
            hold_frames=take["hold_frames"],
            cue_frame=offset + take["cue_frame"],
            sound_frames={k: v + offset for k, v in take["sound_frames"].items()},
            gates=take["gates"],
        ),
        master=dict(
            changed=edits,
            archived=board.frames - edits,
            hero_native=hero["frames"],
            polish_width=recipe["width"],
            archived_width=720,
            sample_clock=board.frames * SPF,
        ),
    )
    sheet(target, recipe["moments"], target.with_name(target.stem + "_frames.jpg"))
    save(root / "animation_v2_full_qa.json", report)
    save(root / "review.json", report)
    save(root / "rendered.json", board.model_dump())
    shutil.copyfile(target.with_suffix(".jpg"), root / "build/cover.jpg")
    return target
