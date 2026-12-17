"""Single-threaded Blender checks. No render device, network or external assets required."""

from pathlib import Path
import shutil
import subprocess
import sys


def test_guest_rigs_in_blender():
    if not shutil.which("blender"):
        import pytest

        pytest.skip("Guest rig checks require Blender")
    subprocess.run(
        [
            "blender",
            "-b",
            "--factory-startup",
            "--disable-autoexec",
            "-t",
            "1",
            "--python-exit-code",
            "3",
            "-P",
            str(Path(__file__).resolve()),
        ],
        check=True,
        timeout=180,
    )


def _check():
    import bpy
    import numpy as np
    from mathutils import Vector

    repo = Path(__file__).resolve().parents[1]
    animation = repo / "src/vagent/animation"
    sys.path[:0] = [str(animation), str(animation / "v2"), str(animation / "curly")]
    import film_edit
    from v2 import visitors

    library = repo / "output/Animation-Studio/Curly-V2/library"
    ctx = {}
    if (library / "assets.lock.json").exists():
        import asset_loader

        ctx = asset_loader.load(library)
    rig = visitors.setup(ctx)
    count = len(bpy.data.objects)
    assert visitors.setup(ctx) is rig and len(bpy.data.objects) == count
    for role in ("giraffe", "snail"):
        actor = rig[role]
        group = bpy.data.collections["character." + role]
        assert group["version"] == actor["version"] == "1.0.0"
        assert set(group.objects) == {actor, *actor.children_recursive}
        assert any(o.type == "CURVES" for o in group.objects)

    def pose(value):
        return visitors.pose(
            ctx,
            value,
            1 - abs(2 * value - 1),
            (0.02, -0.6, 0.16),
            value,
            -0.035 + 0.058 * value,
            value,
            1.15,
        )

    # Sample both shape targets and the interpolated poses between them.
    poses = []
    for u in np.linspace(0.0, 1.0, 49):
        large, small = pose(float(u))
        poses.append((rig["head"].matrix_world.translation.copy(), large, small))
        for foot in (*rig["hooves"], rig["sole"]):
            assert abs(min((foot.matrix_world @ v.co).z for v in foot.data.vertices)) < 1e-6
        neck = rig["neck"].evaluated_get(bpy.context.evaluated_depsgraph_get())
        surface = np.array([v.co for v in neck.data.vertices]).reshape(49, 28, 3)
        length = np.linalg.norm(np.diff(surface.mean(axis=1), axis=0), axis=1).sum()
        assert 0.620 < length < 0.624, (u, length)
        # Beyond the sewn-in shoulder, the visible neck must not re-enter the torso.
        outside = (surface[13:] - [0.0, 0.0, 0.284]) / [0.113, 0.147, 0.121]
        assert np.linalg.norm(outside, axis=2).min() > 1.0
        assert sum(key.value > 0 for key in rig["bends"]) <= 2
        if u == 0.5:
            for top, bottom in rig["lids"]:
                assert top.rotation_euler.x > 0 > bottom.rotation_euler.x
    assert len(bpy.data.objects) == count
    high, low = poses[0], poses[-1]
    assert (high[0] - Vector((0.18, 0.014, 0.938))).length < 0.003
    assert (low[0] - Vector((0.18, -0.247, 0.199))).length < 0.003
    assert 0.95 < high[1].z < 0.98 and 0.22 < low[1].z < 0.24
    assert low[2].z - high[2].z > 0.018
    assert 0.055 < low[2].x < 0.06
    assert all(a[0].z > b[0].z for a, b in zip(poses, poses[1:]))
    assert max((a[0] - b[0]).length for a, b in zip(poses, poses[1:])) < 0.028
    assert all((a - b).length < 1e-6 for a, b in zip(pose(0.0), high[1:]))
    try:
        pose(float("nan"))
    except ValueError:
        pass
    else:
        raise AssertionError("Nonfinite guest controls must fail")

    # Bake five sharp pose changes through the production sampler, then scrub out of order.
    scene = bpy.context.scene
    film_edit.timeline(scene, 0, 5)
    result = film_edit.bake(scene, ctx, lambda _, t: pose(round(t * 30) / 4))
    assert result["animated_properties"] > 10
    for i in (4, 1, 3, 0, 2):
        scene.frame_set(i + 1)
        pos = rig["head"].matrix_world.translation
        assert (pos - poses[i * 12][0]).length < 1e-6
        assert abs(rig["smile"].value - i / 4) < 1e-6
        assert abs(sum(j * k.value for j, k in enumerate(rig["bends"], 1)) - i * 6) < 1e-6
    if "assets" in ctx:
        asset_loader.check(ctx)


if __name__ == "__main__":
    _check()
