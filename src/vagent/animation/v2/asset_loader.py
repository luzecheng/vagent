"""Blender adapter for Curly's existing unkeyed joint-and-mesh asset library."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys

import bpy
from mathutils import Vector
import numpy as np

if __package__:
    from .assets import verify
else:
    from assets import verify

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "curly"))
import film_stage
from cast import CurlySquirrel, PipDuckling
from feather import Feather
from kit import D, S, TAU, configure_cycles_metal, rgb
from studio import RedComb


def _near(observed, expected, label):
    if abs(observed - expected) > 1.e-5:
        raise ValueError(f"{label}: {observed} differs from {expected}")


def _bind(actor_type, asset):
    # The V1 constructors build new meshes. Only restore the handles pose() uses.
    actor = actor_type.__new__(actor_type)
    actor.root = D.objects[asset["root"]]
    actor.base_loc, actor.base_yaw = actor.root.location.copy(), actor.root.rotation_euler.z
    rig, dims = asset["rig"], asset["proportions"]
    for key, name in rig["nodes"].items():
        setattr(actor, key, D.objects[name])
    for key, prefix in rig["pairs"].items():
        setattr(actor, key, {side: D.objects[prefix + side] for side in "LR"})
    for attr, name in asset["materials"].items():
        setattr(actor, attr, D.materials[name])
    for attr, color in asset["colors"].items():
        for actual, target in zip(getattr(actor, attr).diffuse_color, rgb(color)):
            _near(actual, target, attr)
    _near(actor.head_pivot.location.z, dims["head_pivot_z"], "head anchor")
    _near((actor.eyes["L"].parent.location - actor.eyes["R"].parent.location).length,
          dims["eye_spacing"], "eye spacing")
    for name, (count, _) in asset["wool"]["count_length"].items():
        hairs = D.objects[name + " • wool"]
        if hairs.parent != D.objects[name] or len(hairs.data.curves) != count:
            raise ValueError(f"Wool mismatch on {name}")
    if actor_type is CurlySquirrel:
        actor.l_arm_len1, actor.l_arm_len2 = dims["arms_l"]
        actor.r_arm_len1, actor.r_arm_len2 = dims["arms_r"]
        actor.brows = {k: (o, o.location.copy()) for k, o in actor.brows.items()}
        # The standalone .blend collection is portable under one parent. V1 IK
        # deliberately writes absolute positions and orientations to these nodes.
        for key in rig["world_ik"]:
            ob = getattr(actor, key)
            matrix = ob.matrix_world.copy()
            ob.parent = None
            ob.matrix_world = matrix
    else:
        actor.feather = Feather.__new__(Feather)
        actor.feather.obj = D.objects[rig["feather"]]
        keys = actor.feather.obj.data.shape_keys.key_blocks
        if list(keys.keys()) != rig["shape_keys"]:
            raise ValueError("Missing or reordered feather poses")
        actor.feather.keys = list(keys)[1:]
        actor.snap_motes = [D.objects[f"Pip_SnapSparkle_{i}"] for i in range(3)]
        _near(actor.curl_root.location.z, dims["crown_offset_z"], "feather root")
    return actor


def _studio(records):
    def root(key):
        return D.objects[records[key]["root"]]

    shape = records["prop.comb"]
    comb = RedComb.__new__(RedComb)
    comb.root = root("prop.comb")
    comb.mat = D.objects["Comb_Spine"].active_material
    comb.tip_marker = D.objects[shape["marker"]]
    comb.teeth = [D.objects[f"Comb_Tooth_{i:02d}"] for i in range(shape["teeth"])]
    scene = records["environment.studio"]
    # Dust positions and meshes are baked. Only phase/speed are transient in V1.
    rng = np.random.default_rng(scene["dust_seed"])
    motes = []
    for i in range(scene["dust_count"]):
        ob = D.objects[f"Dust_{i:02d}"]
        rng.random(4)
        motes.append((ob, ob.location.copy(), float(rng.uniform(0, TAU)), float(rng.uniform(.35, .85))))
    lights = {}
    for name, (node, watts) in records["lighting.studio"]["lights"].items():
        lights[name] = D.objects[node]
        _near(lights[name].data.energy, watts, node)
    camera = records["camera.portrait"]
    S.camera = root("camera.portrait")
    _near(S.camera.data.sensor_height, camera["sensor_height_mm"], "sensor")
    _near(S.camera.data.lens, camera["lens_mm"], "lens")
    _near(S.camera.data.dof.aperture_fstop, camera["aperture"], "aperture")
    height = max(v.co.z for v in D.objects["Stool_Seat"].data.vertices)
    _near(height, records["prop.stool"]["seat_z"], "stool height")
    return dict(root=root("environment.studio"), backdrop=D.objects["Studio_Cyclorama"],
                floor=D.objects["Studio_Floor"], stool=root("prop.stool"), stool_top_z=height,
                camera_prop=root("prop.camera"), softbox_prop=D.objects["BG_Studio_Softbox"],
                comb=comb, lights=lights, motes=motes)


def _appearance(asset):
    """Hash basis geometry, filament positions, palette and shader parameters, excluding animation."""
    h = hashlib.sha256()
    materials = set()
    for obj in sorted(D.collections[asset["collection"]].objects, key=lambda x: x.name):
        h.update(obj.name.encode())
        if obj.type == "MESH":
            data, attr = obj.data.vertices, "co"
        elif obj.type == "CURVES":
            data, attr = obj.data.attributes["position"].data, "vector"
        else:
            continue
        coords = np.empty(3*len(data), dtype="f")
        data.foreach_get(attr, coords)
        h.update(coords.tobytes())
        for mat in obj.data.materials:
            h.update(mat.name.encode())
            materials.add(mat.name)
    for name in sorted(materials):
        mat = D.materials[name]
        h.update(np.array(mat.diffuse_color, "f").tobytes())
        for node in mat.node_tree.nodes:
            h.update(node.bl_idname.encode())
            if node.type == "VALTORGB":
                for stop in node.color_ramp.elements:
                    h.update(np.array([stop.position, *stop.color], "f").tobytes())
            for socket in node.inputs:
                value = getattr(socket, "default_value", None)
                if isinstance(value, (float, int)) or socket.type in {"RGBA", "VECTOR"}:
                    h.update(np.array(value, "f").tobytes())
    return h.hexdigest()


def check(ctx) -> dict:
    """Reject accidental model edits after the frame batch. Poses may differ."""
    actual = {key: _appearance(ctx["asset_records"][key]) for key in ctx["assets"]["characters"].values()}
    if actual != ctx["assets"]["appearance"]:
        raise ValueError("Character geometry, wool or materials changed in the active scene")
    return actual


def load(library: Path, expected_digest: str | None = None):
    """Load the pinned edition into a fresh background Blender scene and bind pose handles."""
    library = Path(library)
    release = verify(library, expected_digest)
    records = json.loads((library / "registry.json").read_text())["assets"]
    groups = [v for v in records.values() if "collection" in v]
    if S != bpy.context.scene or D.filepath or set(D.objects.keys()) - {"Cube", "Camera", "Light"}:
        raise ValueError("Start a fresh Blender process with --factory-startup for this set")
    for ob in list(S.objects):
        D.objects.remove(ob, do_unlink=True)
    configure_cycles_metal(samples=3, native_1080=True, fps=30)
    S.cycles.device = "CPU"
    S.cycles.denoising_use_gpu = False
    S.cycles.use_animated_seed = False
    with D.libraries.load(str((library / release["model"]).resolve()), link=False) as (_, dest):
        dest.collections = [r["collection"] for r in groups]
        dest.worlds = [records["lighting.studio"]["world"]]
    S.world = dest.worlds[0]
    if S.world is None:
        raise ValueError("The studio world is missing")
    for data, collection in zip(groups, dest.collections):
        if (not collection or collection.name != data["collection"] or len(collection.objects) != data["objects"]
                or data["root"] not in collection.objects or any(o.animation_data for o in collection.objects)):
            raise ValueError(f"Unusable unkeyed collection {data['collection']}")
        S.collection.children.link(collection)
    bpy.context.view_layer.update()
    characters = release["characters"]
    squirrel = _bind(CurlySquirrel, records[characters["squirrel"]])
    duck = _bind(PipDuckling, records[characters["duck"]])
    studio = _studio(records)
    release.update(appearance={key: _appearance(records[key]) for key in characters.values()},
                   collections={x["collection"]: x["objects"] for x in groups})
    # Only the insert props (sprayer, water, viewfinder and facial accents) are
    # created by this layer. All seven registered sets are appended unchanged.
    ctx = film_stage.props(dict(curly=squirrel, pip=duck, studio=studio, cam=S.camera,
                                assets=release, asset_records=records))
    film_stage.reset(ctx, 0.)
    bpy.context.view_layer.update()
    return ctx
