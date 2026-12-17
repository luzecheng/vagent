"""A neutral guest. Save the rig keys with the collection so another episode can pose it."""

from hashlib import sha256
import sys, json
from pathlib import Path
import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cinema_ep3.mo_asset import signature

ASSET = "character.owl"
VERSION = "1.0.0"
MODEL = "Hulu.blend"


def export(directory):
    from cinema_ep4 import owl

    if bpy.data.filepath or ASSET in bpy.data.collections:
        raise ValueError("Start in a clean factory scene")
    directory.mkdir(parents=True, exist_ok=False)
    for ob in list(bpy.context.scene.objects):
        bpy.data.objects.remove(ob, do_unlink=True)
    rig = owl.build({})
    group = bpy.data.collections[ASSET]
    model = directory / MODEL
    bpy.data.libraries.write(str(model), {bpy.context.scene}, compress=True)
    meta = signature(group)
    meta.update(
        sha256=sha256(model.read_bytes()).hexdigest(),
        model=MODEL,
        joints={k: v.name for k, v in rig.items() if isinstance(v, bpy.types.Object)},
        eyes=[[o.name for o in item] for item in rig["eyes"]],
        wings=[o.name for o in rig["wings"]],
        wrists=[o.name for o in rig["wrists"]],
        feathers=[(o.name, s, k) for o, s, k in rig["feathers"]],
    )
    (directory / "character.json").write_text(json.dumps(meta, indent=2))
    return meta


def append(ctx, directory):
    if "owl" in ctx:
        return ctx["owl"]
    directory = Path(directory)
    meta = json.loads((directory / "character.json").read_text())
    model = directory / MODEL
    if (
        meta.get("id") != ASSET
        or meta.get("version") != VERSION
        or sha256(model.read_bytes()).hexdigest() != meta.get("sha256")
    ):
        raise ValueError("Unexpected Hulu release")
    if ASSET in bpy.data.collections or any(name in bpy.data.objects for name in meta["nodes"]):
        raise ValueError("An owl is already present")
    with bpy.data.libraries.load(str(model.resolve()), link=False) as (_, dst):
        dst.collections = [ASSET]
    group = dst.collections[0]
    if not group or any(meta.get(k) != v for k, v in signature(group).items()):
        raise ValueError("Incomplete owl")
    ob = group.objects
    rig = {k: ob[v] for k, v in meta["joints"].items()}
    rig.update(
        keys=[],
        eyes=[[ob[name] for name in eye] for eye in meta["eyes"]],
        feathers=[(ob[name], s, k) for name, s, k in meta["feathers"]],
    )
    for key in ("wings", "wrists"):
        rig[key] = [ob[name] for name in meta[key]]
    bpy.context.scene.collection.children.link(group)
    bpy.context.view_layer.update()
    ctx["owl"] = rig
    return rig


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "curly"))
    mode, path = sys.argv[sys.argv.index("--") + 1 :]
    if mode == "export":
        print("Exported", export(Path(path).resolve())["fibres"], "fibres")
    elif mode == "check":
        from cinema_ep4 import owl

        ctx = {}
        rig = append(ctx, path)
        assert append(ctx, path) is rig
        assert not any(ob.animation_data for ob in bpy.data.collections[ASSET].objects)
        for n in range(25):
            w = n / 24
            head = owl.pose(
                rig, (0, 0, w), left=w, right=1 - w, wing_l=w, wing_r=w, tilt=w * 3.14, tongue=w, t=w
            )
            assert abs(head.z - w - 0.45) < 0.003
        print("Verified neutral guest and 25 new poses")
    else:
        raise ValueError(mode)
