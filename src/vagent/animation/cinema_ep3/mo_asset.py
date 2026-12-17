"""Release a neutral, appendable Mo library and bind it again without remodelling."""

from hashlib import sha256
import json
from pathlib import Path
import sys

import bpy

ASSET = "character.sloth"
VERSION = "1.0.0"
NAME = "Mo.blend"


def signature(collection):
    return {
        "id": collection["asset_id"],
        "version": collection["version"],
        "objects": len(collection.objects),
        "fibres": sum(len(o.data.curves) for o in collection.objects if o.type == "CURVES"),
        "nodes": sorted(o.name for o in collection.objects),
    }


def export(directory):
    from cinema_ep3 import mo

    directory.mkdir(parents=True, exist_ok=False)
    if bpy.data.filepath or ASSET in bpy.data.collections:
        raise ValueError("Start a clean factory scene")
    for obj in list(bpy.context.scene.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    rig = mo.build({})
    collection = bpy.data.collections[ASSET]
    model = directory / NAME
    bpy.data.libraries.write(str(model), {bpy.context.scene}, compress=True)
    meta = signature(collection)
    meta.update(
        sha256=sha256(model.read_bytes()).hexdigest(),
        joints={key: rig[key].name for key in ("root", "body", "head", "hand", "tuft", "ends")},
    )
    for key in ("arms", "eyes"):
        meta[key] = [[node.name for node in group] for group in rig[key]]
    (directory / "character.json").write_text(json.dumps(meta, indent=2))
    return meta


def append(ctx, directory):
    """Call before keyframing. Repeated calls reuse the same actor in the context."""
    if "mo" in ctx:
        return ctx["mo"]
    directory = Path(directory)
    meta = json.loads((directory / "character.json").read_text())
    model = directory / NAME
    if (
        meta.get("id") != ASSET
        or meta.get("version") != VERSION
        or sha256(model.read_bytes()).hexdigest() != meta.get("sha256")
    ):
        raise ValueError("Unexpected Mo release")
    if ASSET in bpy.data.collections or any(name in bpy.data.objects for name in meta["nodes"]):
        raise ValueError("Mo is already present in the scene")
    with bpy.data.libraries.load(str(model.resolve()), link=False) as (_, dst):
        dst.collections = [ASSET]
    collection = dst.collections[0]
    if not collection or any(meta[key] != value for key, value in signature(collection).items()):
        raise ValueError("Incomplete Mo collection")
    ob = collection.objects
    rig = {k: ob[v] for k, v in meta["joints"].items()}
    for k in ("eyes", "arms"):
        rig[k] = [tuple(ob[v] for v in nodes) for nodes in meta[k]]
    rig["keys"] = [
        ob[part].data.shape_keys.key_blocks[f"Smile_{n}"]
        for part in ("Mo_Grin", "Mo_Tongue")
        for n in (1, 2, 3)
    ]
    bpy.context.scene.collection.children.link(collection)
    bpy.context.view_layer.update()
    ctx["mo"] = rig
    return rig


if __name__ == "__main__":
    base = Path(__file__).resolve().parents[1]
    sys.path[:0] = [str(base), str(base / "curly")]
    operation, path = sys.argv[sys.argv.index("--") + 1 :]
    directory = Path(path).resolve()
    if operation == "export":
        print("Neutral fibres", export(directory)["fibres"])
    elif operation == "check":
        from cinema_ep3 import mo
        from mathutils import Vector

        ctx = {}
        r = append(ctx, directory)
        assert append(ctx, directory) is r
        assert not any(ob.animation_data for ob in bpy.data.collections[ASSET].objects)
        for n in range(25):
            u = n / 24
            mo.pose(r, (0, 0, 0), reach=1, lean=0.85, smile=u, blink=u, t=u)
            assert (r["hand"].matrix_world.translation - Vector((0.165, -0.245, 0.011))).length < 1e-5
            assert abs(sum(j * k.value for j, k in enumerate(r["keys"][:3], 1)) / 3 - u) < 1e-6
        print("Mo release verified", len(r["keys"]))
    else:
        raise ValueError("Expected export or check")
