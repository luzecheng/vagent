"""Exercise Hulu's authored poses in the same Blender runtime that bakes the film."""

from math import pi
from pathlib import Path
import shutil
import subprocess
import sys


def test_hulu_in_blender():
    if not shutil.which("blender"):
        import pytest

        pytest.skip("The owl asset requires Blender")
    subprocess.run(
        [
            "blender",
            "-b",
            "--factory-startup",
            "--disable-autoexec",
            "-t",
            "2",
            "--python-exit-code",
            "1",
            "-P",
            str(Path(__file__).resolve()),
        ],
        check=True,
        timeout=120,
    )


def check_rig():
    import bpy
    from mathutils import Vector as V

    base = Path(__file__).resolve().parents[1] / "src/vagent/animation"
    sys.path[:0] = [str(base), str(base / "curly")]
    from cinema_ep4 import owl

    ctx = {}
    rig = owl.build(ctx)
    root, head = rig["root"], rig["head"]
    group = bpy.data.collections["character.owl"]
    assert group["version"] == root["version"] == "1.0.0"
    assert set(group.objects) == {root, *root.children_recursive}
    assert sum(len(o.data.curves) for o in group.objects if o.type == "CURVES") > 80_000
    total = len(bpy.data.objects)
    assert owl.build(ctx) is rig
    zero = (0, 0, 0)
    centre = owl.pose(rig, zero)
    assert (centre - V((0, -0.011, 0.45))).length < 1.0e-6
    upright = rig["body"].matrix_world.copy()
    neutral = {o: o.matrix_world.copy() for o in group.objects}
    left, right = rig["eyes"]
    for side, closed, opened in [("left", left, right), ("right", right, left)]:
        # The forward arcs overlap on closure. Even a glint at grazing incidence
        # stays inside the smaller of the two lids as the gaze moves.
        for gaze in [-1, 0, 1]:
            owl.pose(rig, zero, gaze=gaze, **{side: 1})
            look, top, bottom, _ = closed
            assert top.rotation_euler.x > bottom.rotation_euler.x
            assert opened[1].rotation_euler.x < -1 < 1 < opened[2].rotation_euler.x
            inner = min(v.co.length for v in bottom.data.vertices)
            for ob in look.children:
                assert max((ob.matrix_local @ v.co).length for v in ob.data.vertices) < inner
    # An upside-down imitation rolls the face around its centre without
    # twisting the tie or rotating the torso.
    assert (owl.pose(rig, zero, tilt=pi, tongue=1) - centre).length < 1.0e-6
    assert upright == rig["body"].matrix_world
    assert (head.matrix_world.to_3x3() @ V((0, 0, 1))).z < -0.99
    assert rig["tongue"].matrix_world.translation.z > centre.z
    assert rig["Bill"].rotation_euler.x < 0 < rig["Jaw"].rotation_euler.x

    def wing_vertices(wing):
        return [
            o.matrix_world @ v.co
            for o in wing.children_recursive
            if o.type == "MESH"
            for v in o.data.vertices
        ]

    wing_l, wing_r = rig["wings"]
    owl.pose(rig, zero, wing_l=1)
    assert abs(min(p.x for p in wing_vertices(wing_l)) + 0.486) < 0.001
    assert max(p.x for p in wing_vertices(wing_r)) < 0.225
    owl.pose(rig, zero, wing_l=1, wing_r=1)
    span = max(p.x for p in wing_vertices(wing_r)) - min(p.x for p in wing_vertices(wing_l))
    assert 0.96 < span < 0.98
    for frame in range(21):
        u = frame / 20
        owl.pose(rig, (0.14, -0.22, 0.3), yaw=u * pi, turn=-u, bow=u, flap=-1, wing_l=u, wing_r=1 - u, t=u)
        for side in "LR":
            foot = bpy.data.objects["Hulu_Heel" + side]
            assert abs(min((foot.matrix_world @ v.co).z for v in foot.data.vertices) - 0.3) < 1.0e-6
        for wing in rig["wings"]:
            assert min(p.z for p in wing_vertices(wing)) > 0.3
    # Random access must recover every initial transform without allocating.
    owl.pose(rig, zero)
    assert all(o.matrix_world == matrix for o, matrix in neutral.items())
    assert len(bpy.data.objects) == total
    for kwargs in ({"tilt": float("inf")}, {"wing_l": float("nan")}):
        try:
            owl.pose(rig, zero, **kwargs)
        except ValueError:
            pass
        else:
            raise AssertionError("Nonfinite controls must be rejected before posing")


if __name__ == "__main__":
    check_rig()
