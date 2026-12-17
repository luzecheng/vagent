"""Exercise Mo's baked expression, footing and pickup marker in local Blender."""
from pathlib import Path
import shutil
import subprocess
import sys


def test_mo_in_blender():
    if not shutil.which("blender"):
        import pytest
        pytest.skip("Blender required for Mo's puppet test")
    subprocess.run(
        ["blender", "-b", "--factory-startup", "--disable-autoexec", "-t", "1",
         "--python-exit-code", "1", "-P", str(Path(__file__).resolve())],
        check=True, timeout=120,
    )


def check_rig():
    import bpy
    from mathutils import Vector as V

    animation = Path(__file__).resolve().parents[1] / "src/vagent/animation"
    sys.path[:0] = [str(animation), str(animation / "curly")]
    from cinema_ep3 import mo

    ctx = {}
    rig = mo.build(ctx)
    root = rig["root"]
    group = bpy.data.collections["character.sloth"]
    assert group["version"] == root["version"] == "1.0.0"
    assert set(group.objects) == {root, *root.children_recursive}
    assert sum(len(ob.data.curves) for ob in group.objects if ob.type == "CURVES") > 60000
    count = len(bpy.data.objects)
    assert mo.build(ctx) is rig and len(bpy.data.objects) == count
    assert (mo.pose(rig, (0, 0, 0)) - V((0, -.011, .470))).length < 1e-6

    keys = rig["keys"]
    assert len(keys) == 6
    for frame in range(25):
        u = frame / 24
        mo.pose(rig, (.6, -.2, 0), yaw=2*u-1, reach=1, lean=.85, smile=u, blink=u, t=u)
        grip = rig["hand"].matrix_world.translation
        assert (grip - root.matrix_world @ V((.165, -.245, .011))).length < 1e-6
        for side in "LR":
            foot = bpy.data.objects["Mo_Foot" + side]
            assert abs(min((foot.matrix_world @ v.co).z for v in foot.data.vertices)) < 1e-6
        for offset in (0, 3):
            weights = [key.value for key in keys[offset:offset+3]]
            assert abs(sum(i*w for i, w in enumerate(weights, 1))/3 - u) < 1e-6
        for key in keys:
            key.keyframe_insert("value", frame=frame + 1)

    # Closed lids must hide both highlights at any gaze angle.
    for look, top, bottom, _ in rig["eyes"]:
        assert top.rotation_euler.x > 0 > bottom.rotation_euler.x
        for ob in look.children:
            if ob.name.startswith("Mo_Glint"):
                assert max((ob.matrix_local @ v.co).length for v in ob.data.vertices) < .0395

    mo.pose(rig, (0, 0, 0), reach=.5)
    finger = rig["hand"].matrix_world.translation
    assert finger.y < -.31 and .20 < finger.z < .22
    mo.pose(rig, (0, 0, 0), tilt=1.1, spread=1, smile=1)
    opposite = rig["arms"][0][2].matrix_world @ rig["hand"].location
    assert (rig["hand"].matrix_world.translation - opposite).length > .90
    for i in (25, 1, 9, 4, 13):
        bpy.context.scene.frame_set(i)
        assert abs(sum(j*k.value for j, k in enumerate(keys[:3], 1))/3 - (i-1)/24) < 1e-6

    try:
        mo.pose(rig, (0,0,0), lean=float("nan"))
    except ValueError:
        pass
    else:
        raise AssertionError("Invalid controls must be rejected")
    assert len(bpy.data.objects) == count


if __name__ == "__main__":
    check_rig()


def test_neutral_mo_library_roundtrip(tmp_path):
    import pytest
    if not shutil.which("blender"):
        pytest.skip("Blender required for neutral model")
    script = Path(__file__).parents[1] / "src/vagent/animation/cinema_ep3/mo_asset.py"
    target = tmp_path / "Mo"
    base = ["blender", "-b", "--factory-startup", "--disable-autoexec", "-t", "2",
            "--python-exit-code", "1", "-P", str(script), "--"]
    for phase in ("export", "check"):
        subprocess.run([*base, phase, str(target)], check=True, timeout=120)
    with (target / "Mo.blend").open("ab") as stream:
        stream.write(b"unexpected")
    failed = subprocess.run([*base, "check", str(target)], timeout=120, text=True, capture_output=True)
    assert failed.returncode == 1
    assert "Unexpected Mo release" in failed.stdout + failed.stderr
