"""Save the animated cast, lights, cameras and two relative point caches as a Blender project."""

from kit import *
import struct
from pathlib import Path
import math
from contextlib import ExitStack


def install_curves(channels, frames):
    # Bulk loading is important for the 28-bone performances, with cuts on exact frames.
    for (owner, path), values in channels.items():
        data = np.asarray(values, dtype="f").reshape(len(frames), -1)
        for j, column in enumerate(data.T):
            if np.all(column == column[0]):
                continue
            anim = owner.animation_data_create()
            if not anim.action:
                anim.action = D.actions.new(owner.name + " · take")
            fc = anim.action.fcurve_ensure_for_datablock(owner, path, index=j)
            fc.keyframe_points.add(len(frames))
            fc.keyframe_points.foreach_set("co", np.column_stack((frames, column)).astype("f").ravel())
            fc.keyframe_points.foreach_set(
                "interpolation",
                np.full(
                    len(frames),
                    b.types.Keyframe.bl_rna.properties["interpolation"].enum_items["CONSTANT"].value,
                    "i",
                ),
            )
            fc.update()


def bake(g):
    root, plan, steps, build, water = [g[k] for k in ("root", "plan", "steps", "build", "water")]
    S.frame_start = 1
    S.frame_end = plan["frames"]
    for j, line in enumerate(plan["lines"]):
        S.timeline_markers.new(
            f"{j+1:02} · {line['action']} · {line['text'][:9]}",
            frame=1 + math.ceil(30 * line["start"]) if j else 1,
        )
    movers = [
        g[k]
        for k in (
            "cam",
            "main",
            "rim",
            "bounce",
            "fly",
            "tree",
            "ink",
            "hedge",
            "bank",
            "grass",
            "flowers",
            "ledge",
            "disk",
        )
    ]
    movers += list(g["wings"]) + [item[0] for item in g["sprigs"]] + [water.river, *water.logs]
    movers += [g["floodplain"], *g["ferns"], *(m for m, z in g["canopy"])]
    channels = {}

    def record(m, prop):
        owner = m.id_data
        path = m.path_from_id(prop) if m != owner else prop
        v = getattr(m, prop)
        channels.setdefault((owner, path), []).append(tuple(v) if hasattr(v, "__len__") else v)

    geometry = [(water.river, "river"), (water.spray, "spray")]
    with ExitStack() as files:
        outputs = []
        for mesh, name in geometry:
            target = files.enter_context((build / (name + ".pc2")).open("wb"))
            count = len(mesh.data.vertices)
            target.write(struct.pack("<12siiffi", b"POINTCACHE2", 1, count, 0.0, 1.0, len(steps)))
            outputs.append((target, mesh, np.empty(count * 3, "f")))
        for j, (frame, span) in enumerate(steps):
            g["move"](frame / 30)
            for m in movers:
                record(m, "location")
                record(m, "rotation_euler")
            for w in (g["ash"], g["mum"]):
                record(w.rig, "location")
                record(w.rig, "rotation_euler")
                for ctrl in w.controls:
                    record(ctrl, "location")
                    record(ctrl, "rotation_euler")
                    if ctrl.name.startswith("Eye"):
                        record(ctrl, "scale")
                for pupil in w.pupils:
                    record(pupil, "location")
            for h in g["hues"]:
                record(h, "color")
            for m in (g["main"], g["rim"]):
                record(m.data, "energy")
                record(m.data, "color")
            record(g["rim"].data, "size")
            record(g["cam"].data, "lens")
            record(g["cam"].data.dof, "focus_distance")
            record(g["bg"].inputs[1], "default_value")
            record(water.tint, "default_value")
            for target, mesh, arr in outputs:
                mesh.data.vertices.foreach_get("co", arr)
                arr.tofile(target)
            if j % 200 == 0:
                print("BAKE", j, flush=True)
    for mesh, name in geometry:
        mod = mesh.modifiers.new("Flood · " + name, "MESH_CACHE")
        mod.cache_format = "PC2"
        mod.filepath = "//build/" + name + ".pc2"
        mod.play_mode = "CUSTOM"
        mod.time_mode = "FRAME"
        channels[mesh, mod.path_from_id("eval_frame")] = list(range(len(steps)))
    install_curves(channels, [i + 1 for i, _ in steps])
    for file in ("kit", "valley", "river", "cast", "scene", "frames", "editor", "finish"):
        code = D.texts.new(file + ".py")
        code.write(Path(__file__).with_name(file + ".py").read_text())
    D.texts.new("timeline.json").write((build / "timeline.json").read_text())
    S.render.resolution_x = 1080
    S.render.resolution_y = 1920
    S.render.resolution_percentage = 100
    S.cycles.samples = 32
    S.render.filepath = "//build/edit/"
    S.render.use_sequencer = False
    S.frame_set(1)
    for area in b.context.screen.areas:
        if area.type == "VIEW_3D":
            area.spaces.active.region_3d.view_perspective = "CAMERA"
            area.spaces.active.overlay.show_overlays = False
    b.ops.wm.save_as_mainfile(
        filepath=str(root / "WildHeart.blend"), compress=True, relative_remap=False
    )
