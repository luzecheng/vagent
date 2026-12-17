"""Build from the versioned assets in a clean Blender, or inspect selected frames."""

from pathlib import Path
import json, sys
import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from v2 import asset_loader
from cinema_v3 import players, blender_job
from cinema_v31 import rig, scatter
from cinema_ep3 import story, mo, salon, props, acting, lens


def main():
    args = sys.argv[sys.argv.index("--") + 1 :]
    root, library = (Path(v).resolve() for v in args[:2])
    board = json.loads((root / "animation.json").read_text())
    scene = asset_loader.load(library, board["asset_lock"])
    players.setup(scene, board)
    sc = blender_job.configure(board, board["width"], board["samples"])
    sc.render.use_persistent_data = False
    rig.coat(scene)
    visitor = Path(args[3]) if args[2] == "bake" and len(args) > 3 else root / "library/Mo"
    if visitor.is_dir():
        from cinema_ep3 import mo_asset

        mo_asset.append(scene, visitor)
    else:
        mo.build(scene)
    salon.build(scene, board)
    props.build(scene)
    debris = scatter.Scatter(board["seed"], board["action"]["scatter"])
    cam = scene["cam"] = lens.camera()
    bpy.context.view_layer.update()
    bake = args[2] == "bake"
    if bake:
        from cinema_v31.record import Capture

        rec = Capture(scene)
        ns = range(sc.frame_end)
    else:
        dest = root / "build" / args[2]
        dest.mkdir(parents=True, exist_ok=True)
        sc.render.resolution_x = int(args[3])
        sc.render.resolution_y = int(args[3]) * 9 // 16
        sc.cycles.samples = int(args[4])
        ns = [round(float(v) * 24) for v in args[5:]] or [
            round((r[0] + s[0]) * 12) for r, s in zip(story.SHOTS, story.SHOTS[1:] + [(60,)])
        ]
    for n in ns:
        t = n / 24
        name, u = story.cut(t)
        a = acting.pose(scene, t, board["action"])
        if t < 20:
            debris.pulse(t, 10.125, (-0.32, -0.08, 0.02), 0.39)
        elif t < 34.125:
            debris.pulse(t, 22.5, (-0.73, 0, 0.021), 0.39)
        elif t < 40.44:
            debris.pulse(t, 34.25, (1.164, -0.19, 0.958), 1.03, 1.7)
        elif t < 55:
            debris.pulse(t, 40.5, (-0.41, -0.37, 0.19), 0.94, 2.83)
        else:
            debris.pulse(t, 57.25, (-0.01, -0.018, 1.016), 1.0, 0.72)
        lens.shoot(cam, name, u, t, a, board["action"]["shake"])
        bpy.context.view_layer.update()
        if bake:
            rec.add(n, name, a)
            if n % 72 == 0:
                print("BAKE", n, name, flush=True)
        else:
            print("FRAME", n, name, flush=True)
            sc.render.filepath = str(dest / f"f{n:04}.jpg")
            bpy.ops.render.render(write_still=True)
    asset_loader.check(scene)
    if bake:
        rec.save(root, board)


if __name__ == "__main__":
    main()
