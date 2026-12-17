"""Build from the versioned assets in a clean Blender, or inspect selected frames."""

from pathlib import Path
import json, sys
import bpy
from bpy_extras.object_utils import world_to_camera_view

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from v2 import asset_loader
from cinema_v3 import players, blender_job
from cinema_v31 import rig
from cinema_ep3 import salon
from cinema_ep4 import story, owl, stage, acting, lens


def main():
    args = sys.argv[sys.argv.index("--") + 1 :]
    root, library = (Path(v).resolve() for v in args[:2])
    board = json.loads((root / "animation.json").read_text())
    scene = asset_loader.load(library, board["asset_lock"])
    players.setup(scene, board)
    sc = blender_job.configure(board, board["width"], board["samples"])
    sc.render.use_persistent_data = False
    rig.coat(scene)
    acting.build_legs(scene)
    owl.build(scene)
    salon.build(scene, board)
    stage.build(scene)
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
        lens.shoot(cam, name, u, t, a, board["action"]["shake"])
        bpy.context.view_layer.update()
        if bake:
            rec.channels(n)
            points = {
                key: [round(v, 6) for v in world_to_camera_view(sc, cam, a[key])]
                for key in ("head", "body", "owl", "duck", "tail", "bulb")
            }
            rec.rows.append(
                dict(
                    frame=n,
                    id=name,
                    **points,
                    eye=list(cam.location),
                    lead=list(a["head"]),
                    guest=list(a["owl"]),
                    **{
                        k: a[k]
                        for k in ("lids", "owl_eyes", "owl_wings", "hands", "feet", "z", "owl_z", "grip")
                    },
                )
            )
            if n % 72 == 0:
                print("BAKE", n, name, flush=True)
        else:
            print("FRAME", n, name, flush=True)
            sc.render.filepath = str(dest / f"f{n:04}.jpg")
            bpy.ops.render.render(write_still=True)
    asset_loader.check(scene)
    if bake:
        rec.save(root, board, "Wink.blend")


if __name__ == "__main__":
    main()
