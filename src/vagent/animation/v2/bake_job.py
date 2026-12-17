"""Bake scheduled V2 adapters to native Blender curves using Curly's V1 sampler."""
import importlib
import json
from pathlib import Path
import sys

import bpy
import numpy as np

here = Path(__file__).resolve().parent
sys.path[:0] = [str(here), str(here.parent), str(here.parent / "curly")]
import asset_loader
import film_edit
import kit
from reunion import touch_crown
from v2.acting import _mouth_shapes
from v2.bake_check import sample


def _samples(segments, markers):
    frames = {m[0] for m in markers}
    for part in segments:
        a, z, source = part["start"], part["end"], part["scene"]
        frames.update((a, (a+z)//2, z-1))
        frames.update(range(a, z, 30))
        plan = source.get("plan", {})
        for beat in plan.get("beats", []):
            frames.update((a+beat["start"], a+beat["end"]-1))
        for cue in plan.get("tracks", []):
            frames.update(a+cue["start"]+d for d in cue.get("delays", {}).values())
    return frames


def _keys(owner, field, values, first):
    """Key changes and both endpoints of each constant run."""
    for i, value in enumerate(values):
        if i and i < len(values)-1 and values[i-1] == value == values[i+1]:
            continue
        setattr(owner, field, value)
        owner.id_data.keyframe_insert(data_path=owner.path_from_id(field), frame=first+i)


def _studio(ctx, segments):
    # Allocate lazy facial and wing keys before V1 enumerates editable channels.
    _mouth_shapes(ctx)
    touch_crown(ctx, 0., 0.)
    scene = bpy.context.scene
    lights = [obj.data for obj in scene.objects if obj.type == "LIGHT"]
    energies = {light.name: light.energy for light in lights}
    defaults = []
    for owner, field in film_edit.tracks(scene):
        value = getattr(owner, field)
        defaults.append((owner, field, tuple(value) if hasattr(value, "__len__") else value))
    performers = []
    for seg in segments:
        spec = seg["scene"]
        module = importlib.import_module("v2." + spec["adapter"])
        local = ctx.copy()
        if hasattr(module, "setup"):
            module.setup(local, spec)
        performers.append((seg, module, local))
    # Reset any previous clip's IK, planted feet, neck, shape weights and lenses.
    def pose(unused, t):
        frame = round(t*30)
        segment, module, local = next(row for row in performers if frame < row[0]["end"])
        scene_spec = segment["scene"]
        if frame == segment["start"]:
            if frame:
                for owner, field, value in defaults:
                    setattr(owner, field, value)
            for light in lights:
                light.energy = energies[light.name]
            for node, scale in scene_spec.get("lighting", {}).items():
                if not 0 < scale <= 4 or bpy.data.objects[node].type != "LIGHT":
                    raise ValueError("Invalid lighting")
                bpy.data.objects[node].data.energy *= scale
            bpy.context.view_layer.update()
        module.pose(local, scene_spec, frame-segment["start"])
    return pose


def main(work):
    job = json.loads((work / "job.json").read_text())
    segments = job["segments"]
    paper = segments.pop() if segments[-1]["scene"]["adapter"] == "print" else None
    cut = segments[-1]["end"]
    ctx = asset_loader.load(Path(job["library"]), job["digest"])
    scene = bpy.context.scene
    scene.name = "01 • Studio"
    film_edit.timeline(scene, 0, cut)
    markers = job["markers"]
    scenes, expected, exposure = [], {}, []
    info = dict(scenes={}, appearance=ctx["assets"]["appearance"])
    chosen = _samples(job["segments"] + ([paper] if paper else []), markers)

    def bake(part, actors, pose):
        picks = sorted(f for f in chosen if part.frame_start-1 <= f < part.frame_end)
        lights = {o.data: [] for o in part.objects if o.type == "LIGHT"}
        index = len(scenes)

        def record(handles, t):
            f = round(t*30)
            pose(handles, t)
            exposure.append(part.view_settings.exposure)
            for lamp, levels in lights.items():
                levels.append(lamp.energy)
            if f in chosen:
                expected[f"{index}_{f}"] = sample(part)

        stats = film_edit.bake(part, actors, record)
        for lamp, levels in lights.items():
            if min(levels) != max(levels):
                _keys(lamp, "energy", levels, part.frame_start)
        info["scenes"][part.name] = dict(stats, samples=picks)
        scenes.append(part)

    studio = _studio(ctx, segments)
    bake(scene, ctx, studio)
    asset_loader.check(ctx)
    if paper:
        desk = kit.S = bpy.data.scenes.new("02 • Instant print")
        bpy.context.window.scene = desk
        import print_gag
        insert = print_gag.setup(Path(job["portrait"]))
        film_edit.timeline(desk, cut, paper["end"])
        offset = paper["scene"].get("start", cut)-cut
        bake(desk, insert, lambda actors, t: print_gag.pose(actors, t+offset/30.))
    master = bpy.data.scenes.new("00 • Vagent")
    bpy.context.window.scene = master
    film_edit.timeline(master, 0, job["frames"])
    master.render.use_sequencer = True
    master.sequencer_colorspace_settings.name = "Linear Rec.709"
    master.view_settings.view_transform = scene.view_settings.view_transform
    master.view_settings.look = scene.view_settings.look
    _keys(master.view_settings, "exposure", exposure, 1)
    strips = master.sequence_editor_create().strips
    for part in scenes:
        strip = strips.new_scene(part.name, part, 1, part.frame_start)
        strip.scene_input = "CAMERA"
    sound = strips.new_sound("Music + Foley", job["wav"], 2, 1)
    sound.sound.pack()
    for part in [master, *scenes]:
        for f, name in markers:
            if part.frame_start <= f+1 <= part.frame_end:
                part.timeline_markers.new(name, frame=f+1)
        part.frame_set(part.frame_start)
    for area in bpy.context.screen.areas:
        if area.type == "VIEW_3D":
            area.type = "SEQUENCE_EDITOR"
            area.spaces.active.view_type = "SEQUENCER_PREVIEW"
    bpy.context.view_layer.update()
    bpy.context.preferences.filepaths.save_version = 0
    np.savez(work / "samples.npz", **expected)
    (work / "baked.json").write_text(json.dumps(info, ensure_ascii=False, indent=2))
    bpy.ops.wm.save_as_mainfile(filepath=str(work / "candidate.blend"), compress=True)


if __name__ == "__main__":
    main(Path(sys.argv[-1]))
