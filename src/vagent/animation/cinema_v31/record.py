"""Portable, seekable baking. Store only changing object / morph / optics channels."""

import bpy
import numpy as np
import json
from bpy_extras.object_utils import world_to_camera_view


class Capture:
    def __init__(self, ctx):
        self.objects = []
        self.sc = bpy.context.scene
        self.cam = self.sc.camera
        self.rows = []
        self.vec = []
        self.morph = []
        for ob in self.sc.objects:
            if ob.hide_render or ob.type in {"CURVES", "LIGHT"}:
                continue
            for attr in (
                "location",
                "rotation_quaternion" if ob.rotation_mode == "QUATERNION" else "rotation_euler",
                "scale",
            ):
                self.vec.append(
                    (ob, attr, ob, attr, np.empty((self.sc.frame_end, len(getattr(ob, attr))), "f"))
                )
            if ob.type == "MESH" and ob.data.shape_keys:
                for k in list(ob.data.shape_keys.key_blocks)[1:]:
                    self.morph.append(
                        (
                            k.id_data,
                            k.path_from_id("value"),
                            k,
                            "value",
                            np.empty((self.sc.frame_end, 1), "f"),
                        )
                    )
        for path in ("lens", "dof.aperture_fstop", "dof.focus_distance"):
            d = self.cam.data
            self.morph.append(
                (
                    d,
                    path,
                    d.dof if "." in path else d,
                    path.split(".")[-1],
                    np.empty((self.sc.frame_end, 1), "f"),
                )
            )

    def channels(self, n):
        for _, _, ob, attr, buf in self.vec:
            buf[n] = getattr(ob, attr)
        for _, _, ob, attr, buf in self.morph:
            buf[n, 0] = getattr(ob, attr)

    def add(self, n, name, a):
        self.channels(n)
        points = {
            k: [round(x, 6) for x in world_to_camera_view(self.sc, self.cam, a[k])]
            for k in ("head", "body", "duck", "mo", "skin")
        }
        self.rows.append(
            dict(
                frame=n,
                id=name,
                **points,
                feet=a["feet"],
                stretch=a["stretch"],
                tether=a["tether"],
                contact=a["contact"],
                eye=list(self.cam.location),
                lead=list(a["body"]),
                guest=list(a["mo"]),
            )
        )

    def save(self, root, board, filename="Quickstep.blend"):
        frames = np.arange(1, len(self.rows) + 1)
        if len(frames) != self.sc.frame_end:
            raise ValueError("Incomplete bake")
        linear = bpy.types.Keyframe.bl_rna.properties["interpolation"].enum_items["LINEAR"].value
        for owner, path, ob, attr, buf in self.vec + self.morph:
            if not np.isfinite(buf).all():
                raise ValueError(owner.name)
            for j, col in enumerate(buf.T):
                if np.all(col == col[0]):
                    continue
                diff = np.diff(col) != 0
                take = np.r_[True, diff] | np.r_[diff, True]
                anim = owner.animation_data_create()
                if not anim.action:
                    anim.action = bpy.data.actions.new(owner.name + " · action")
                fc = anim.action.fcurve_ensure_for_datablock(owner, path, index=j)
                pts = fc.keyframe_points
                pts.add(int(take.sum()))
                pts.foreach_set("co", np.column_stack((frames[take], col[take])).astype("f").ravel())
                pts.foreach_set("interpolation", np.full(len(pts), linear, "i"))
                fc.update()
        for row in board["shots"]:
            self.sc.timeline_markers.new(
                row["id"] + " · " + row["text"], frame=1 + round(row["start"] * board["fps"])
            )
        self.sc.frame_set(1)
        self.sc.render.filepath = "//build/manual/"
        (root / "build/poses.json").write_text(json.dumps(self.rows))
        bpy.context.preferences.filepaths.save_version = 0
        bpy.ops.wm.save_as_mainfile(filepath=str(root / filename), compress=True)
