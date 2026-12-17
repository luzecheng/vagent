"""Exercise the independent contact check on the actual episode four stool."""

from pathlib import Path
import shutil
import subprocess
import sys

def run_blender(action):
    if not shutil.which("blender"):
        import pytest

        pytest.skip("Seat geometry requires Blender")
    subprocess.run(
        [
            "blender", "-b", "--factory-startup", "--disable-autoexec", "-t", "2",
            "--python-exit-code", "1", "-P", str(Path(__file__).resolve()), "--", action,
        ],
        check=True,
        timeout=60,
    )


def test_rolling_stool_in_blender():
    run_blender("contacts")


def test_seated_ankle_and_knee_in_blender():
    run_blender("push")


def check_contacts():
    import bpy

    from cinema_ep4.furniture import _chair
    from cinema_ep4.seat_check import SeatCheck
    from kit import make_capsule, make_sphere

    mat = bpy.data.materials.new("Test")
    stool, wheels = _chair(mat, mat, mat, mat)
    away = (1, 2, 3)
    names = ["Curly_Torso", "Curly_Belly"]
    for side in "LR":
        make_capsule("Curly_Leg_" + side, mat, loc=away, length=0.18, radius=0.013)
        names.append("Curly_FootPad_" + side)
        names.extend(f"Curly_Toe_{side}_{i}" for i in range(3))
    for name in names:
        make_sphere(name, mat, loc=away, scale=(0.01,) * 3, segs=12, rings=8)
    obs = bpy.context.scene.objects
    check = SeatCheck()

    def sample(n):
        bpy.context.view_layer.update()
        check.sample(n)

    # Neither end of this long calf is in the cushion, but the shaft clips it.
    leg = obs["Curly_Leg_L"]
    leg.location = (0.10, 0, 0.14)
    sample(12)
    assert check.report()["max_penetration_mm"] > 20
    assert check.report()["worst"]["part"] == "Upholstered seat"
    leg.location = away
    # A toe can fit completely inside the cushion without crossing a triangle.
    toe = obs["Curly_Toe_R_2"]
    toe.location = (0, 0, 0.216)
    sample(13)
    assert check.report()["ranges"] == [[12, 13]]
    toe.location = away
    for side in "LR":
        make_capsule("Curly_Thigh_" + side, mat, loc=away, length=0.08, radius=0.03)
    check = SeatCheck()
    thigh = obs["Curly_Thigh_R"]
    thigh.location = (0, 0, 0.274)
    sample(100)
    assert check.report()["warning_frames"] == 0
    assert 0.9 < check.report()["max_penetration_mm"] < 1.1
    thigh.location.z -= 0.004
    sample(101)
    assert check.report()["worst"]["actor"] == thigh.name
    thigh.location = away
    stool.location.x = -1.2
    wheels[0].rotation_euler.y = 1.7
    sample(102)
    obs["Curly_FootPad_L"].location = wheels[0].matrix_world.translation
    sample(103)
    result = check.report()
    assert result["ranges"] == [[101, 101], [103, 103]]
    assert result["examples"][-1]["part"] in {"Rubber wheel", "Brass hub"}


def check_push():
    """Use the production cast to catch gaps under a compressed knee or ankle."""
    import bpy
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
    from cast import CurlySquirrel
    from cinema_ep4 import acting, block, story
    from cinema_ep4.furniture import _chair
    from cinema_ep4.seat_check import SeatCheck

    obs = bpy.context.scene.objects
    c = CurlySquirrel(yaw=0.09)
    for side in "LR":
        obs["Curly_Leg_" + side].parent = None
    scene = dict(curly=c)
    acting.build_legs(scene)
    stool, _ = _chair(*([c.m_fur] * 4))
    contact = SeatCheck()

    def surface(name):
        ob = obs[name]
        return BVHTree.FromPolygons(
            [ob.matrix_world @ v.co for v in ob.data.vertices],
            [list(p.vertices) for p in ob.data.polygons],
        )

    for n in range(630, 645):
        t = n / 24
        a = block.actions(t, story.plan()["action"])
        stool.location = (a["chair"], block.LANE, 0)
        c.root.location = (a["x"], a["y"], a["z"])
        bpy.context.view_layer.update()
        speed = (block.chair(t + 0.034) - block.chair(t - 0.034)) / 0.068
        acting.legs(scene, a, t, [Vector(), Vector()], 0, speed)
        bpy.context.view_layer.update()
        contact.sample(n)
        for side in "LR":
            calf = surface("Curly_Leg_" + side)
            assert calf.overlap(surface("Curly_Thigh_" + side)), (n, side, "knee")
            assert calf.overlap(surface("Curly_FootPad_" + side)), (n, side, "ankle")
    assert contact.report()["warning_frames"] == 0


if __name__ == "__main__":
    base = Path(__file__).resolve().parents[1] / "src/vagent/animation"
    sys.path[:0] = [str(base), str(base / "curly")]
    {"contacts": check_contacts, "push": check_push}[sys.argv[-1]]()
