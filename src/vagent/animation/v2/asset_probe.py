"""Independent Blender probes for the unkeyed Curly release and its V1 reference."""
import argparse
import json
from pathlib import Path
import sys

import bpy as b
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

# Frame numbers are zero based. The print insert has an independent desk set.
POSES = (0, 88, 198, 210, 265, 304, 351, 375, 479, 529, 713, 876, 997, 1106, 1122, 1215,
         1243, 1277, 1377, 1448, 1551, 1615, 1633)
NODES = ("Curly_Head_Pivot", "Curly_Brow_R", "Curly_EyePivot_L", "Curly_Paw_R",
         "Curly_UpperArm_R", "Curly_Forearm_R", "Curly_Comb_Socket", "Curly_Tail_Pivot",
         "Pip_Head_Pivot", "Pip_Bill_Lower_Piv", "Pip_Curl_Root", "Pip_WingPivot_R",
         "Comb_Tooth_07", "Dust_06", "Cam_Shutter", "Cinema_Camera")


def capture():
    return {key: [list(row) for row in b.data.objects[key].matrix_world] for key in NODES}


def reference():
    scene = b.context.window.scene = b.data.scenes["01 • Studio"]
    matrices = {}
    for frame in POSES:
        scene.frame_set(frame+1)
        matrices[str(frame)] = capture()
    return matrices


def measure(library, reference_path):
    import asset_loader as loader
    ctx = loader.load(library)
    c, p = ctx["curly"], ctx["pip"]
    assert not ctx["comb"].parent and not c.paw_r.parent
    assert [k.name for k in p.feather.keys] == ["Yield", "Smooth"]
    assert not b.data.actions and len(ctx["studio"]["motes"]) == 64
    assert len(b.data.hair_curves) == 15
    snapshots, wrist_mm, grip_mm = {}, [], []
    for f in sorted(set(POSES) | set(range(210,480))):
        loader.film_stage.pose(ctx, f / 30)
        if f in POSES:
            snapshots[str(f)] = capture()
        if 210 <= f < 480:
            wrist_mm.append(ctx["ik_error_mm"])
            grip_mm.append(1000 * (ctx["comb"].matrix_world.translation -
                                   c.comb_socket.matrix_world.translation).length)
    assert max(wrist_mm) < 0.1 and max(grip_mm) < .001
    identity = loader.check(ctx)
    # Exercise the reusable per-character controls outside of the episode.
    for role, actor in (("squirrel", c), ("duck", p)):
        record = ctx["asset_records"][ctx["assets"]["characters"][role]]
        for defaults in (record["expressions"], record["actions"]):
            for params in defaults.values():
                actor.pose(**params)
    loader.check(ctx)
    rejected = []
    for label, values in (("mesh", c.torso.data.vertices[0].co),
                          ("material", c.m_fur.diffuse_color),
                          ("wool", b.data.hair_curves[0].attributes["position"].data[0].vector)):
        old = values[0]
        values[0] += .1
        try:
            loader.check(ctx)
        except ValueError:
            rejected.append(label)
        finally:
            values[0] = old
    assert rejected == ["mesh", "material", "wool"]
    loader.check(ctx)
    info = dict(digest=ctx["assets"]["digest"], appearance=identity,
                groups=ctx["assets"]["collections"], frames_tested=len(set(POSES) | set(range(210,480))),
                wrist_max_mm=max(wrist_mm), comb_socket_max_mm=max(grip_mm), rejected_edits=rejected,
                wool_strands=sum(len(x.curves) for x in b.data.hair_curves))
    if reference_path:
        ref = json.loads(reference_path.read_text())
        errors = {name: max(float(np.max(np.abs(np.array(data[name]) - np.array(ref[frame][name]))))
                            for frame, data in snapshots.items()) for name in NODES}
        info.update(matrix_deltas=errors, reference_samples=len(snapshots))
        if max(errors.values()) > 0.0001:
            raise ValueError(f"Pose differs from the archived performance: {errors}")
    return info


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--library", type=Path)
    parser.add_argument("--reference", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(sys.argv[sys.argv.index("--")+1:])
    report = measure(args.library, args.reference) if args.library else reference()
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    print("P1 verified", args.output)
