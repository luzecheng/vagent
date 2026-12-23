"""Exercise the real Blender math and rig adapter without tracing any frames."""

from pathlib import Path
import subprocess

import pytest

from robotfilm.blender_physics_broll import resolve_blender_bin


def test_blender_dance_uses_local_rig_space(tmp_path):
    blender = resolve_blender_bin()
    if not blender:
        pytest.skip("Blender is not installed")
    source = Path(__file__).resolve().parents[1] / "src"
    script = tmp_path / "check_dance.py"
    script.write_text(
        """import sys
from types import SimpleNamespace
import bpy
sys.path.insert(0, sys.argv[-1])
from vagent.motions import Dance
from vagent.motions.blender import apply

def bone(name):
    return bpy.data.objects.new(name, None)

rig = {s:bone(s) for s in ("root", "hips", "spine", "head")}
for group,parts in [("arms",("shoulder","elbow","hand")),("legs",("hip","knee","foot"))]:
    rig[group] = {s:{p:bone(p) for p in parts} for s in ("right","left")}

rig["root"].location=(0,1,2)
rig["root"].rotation_euler.z=.35
rig["arms"]["left"]["elbow"].rotation_mode="QUATERNION"
visor=SimpleNamespace(image="talk_2")
core=SimpleNamespace(default_value=3.2)
node=SimpleNamespace(inputs={"Emission Strength":core})
glow=SimpleNamespace(node_tree=SimpleNamespace(nodes={"Principled BSDF":node}))
mats=dict(visor_tex_node=visor,visor_imgs={"happy_cam":"smile"},glow=glow)
plan=Dance(("pulse_spin", "pulse_spring", "pulse_finish"),120)
for t in (1.9,7.125,1.9,11.6):
    sample=plan.sample(t)
    solved=apply(rig,sample,mats=mats,speaking=True)
    assert visor.image=="talk_2"
    assert abs(rig["root"].rotation_euler.z-.35)<1e-5
    assert tuple(rig["root"].location)==(0,1,2)
    assert (rig["hips"].location-solved["center"]).length < 1e-5
    root,hips,spine,head=solved["rotations"]
    assert abs(rig["hips"].rotation_euler.to_quaternion().dot(root@hips))>.99999
    assert abs(rig["arms"]["left"]["elbow"].rotation_quaternion.dot(solved["arms"][1][1]))>.99999
    assert rig["head"].rotation_mode=="XYZ"
apply(rig,plan.sample(11.6),mats=mats)
assert visor.image=="smile"
print("PULSE_RIG_OK")
""",
        encoding="utf-8",
    )
    run = subprocess.run(
        [
            blender,
            "-b",
            "--factory-startup",
            "--python-exit-code",
            "9",
            "-P",
            str(script),
            "--",
            str(source),
        ],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert run.returncode == 0 and "PULSE_RIG_OK" in run.stdout, run.stdout + run.stderr
