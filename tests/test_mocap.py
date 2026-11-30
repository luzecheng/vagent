"""Tests for Level 2 Human MoCap (.bvh) parsing, 3D->2D retargeting, and bundled clips."""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from robotfilm import mocap, robot_story
from robotfilm.poses import POSES, resolve
from robotfilm.walker import KEYS

_MINIMAL_BVH = """HIERARCHY
ROOT Hips
{
    OFFSET 0.0 0.0 0.0
    CHANNELS 6 Xposition Yposition Zposition Zrotation Yrotation Xrotation
    JOINT LeftUpLeg
    {
        OFFSET 2.0 -1.0 0.0
        CHANNELS 3 Zrotation Yrotation Xrotation
        JOINT LeftLeg
        {
            OFFSET 0.0 -5.0 0.0
            CHANNELS 3 Zrotation Yrotation Xrotation
            JOINT LeftFoot
            {
                OFFSET 0.0 -5.0 0.0
                CHANNELS 3 Zrotation Yrotation Xrotation
                JOINT LeftToeBase
                {
                    OFFSET 0.0 0.0 2.0
                    CHANNELS 3 Zrotation Yrotation Xrotation
                    End Site { OFFSET 0.0 0.0 1.0 }
                }
            }
        }
    }
    JOINT RightUpLeg
    {
        OFFSET -2.0 -1.0 0.0
        CHANNELS 3 Zrotation Yrotation Xrotation
        JOINT RightLeg
        {
            OFFSET 0.0 -5.0 0.0
            CHANNELS 3 Zrotation Yrotation Xrotation
            JOINT RightFoot
            {
                OFFSET 0.0 -5.0 0.0
                CHANNELS 3 Zrotation Yrotation Xrotation
                JOINT RightToeBase
                {
                    OFFSET 0.0 0.0 2.0
                    CHANNELS 3 Zrotation Yrotation Xrotation
                    End Site { OFFSET 0.0 0.0 1.0 }
                }
            }
        }
    }
    JOINT Neck
    {
        OFFSET 0.0 7.0 0.0
        CHANNELS 3 Zrotation Yrotation Xrotation
        JOINT Head
        {
            OFFSET 0.0 2.0 0.0
            CHANNELS 3 Zrotation Yrotation Xrotation
            End Site { OFFSET 0.0 2.0 0.0 }
        }
        JOINT LeftArm
        {
            OFFSET 3.0 0.0 0.0
            CHANNELS 3 Zrotation Yrotation Xrotation
            JOINT LeftForeArm
            {
                OFFSET 0.0 -4.0 0.0
                CHANNELS 3 Zrotation Yrotation Xrotation
                JOINT LeftHand
                {
                    OFFSET 0.0 -4.0 0.0
                    CHANNELS 3 Zrotation Yrotation Xrotation
                    End Site { OFFSET 0.0 -1.0 0.0 }
                }
            }
        }
        JOINT RightArm
        {
            OFFSET -3.0 0.0 0.0
            CHANNELS 3 Zrotation Yrotation Xrotation
            JOINT RightForeArm
            {
                OFFSET 0.0 -4.0 0.0
                CHANNELS 3 Zrotation Yrotation Xrotation
                JOINT RightHand
                {
                    OFFSET 0.0 -4.0 0.0
                    CHANNELS 3 Zrotation Yrotation Xrotation
                    End Site { OFFSET 0.0 -1.0 0.0 }
                }
            }
        }
    }
}
MOTION
Frames: 4
Frame Time: 0.0333333
0 11 0 0 0 0   0 0 0  0 0 0  0 0 0  0 0 0   0 0 0  0 0 0  0 0 0  0 0 0   0 0 0  0 0 0   0 0 0  0 0 0  0 0 0   0 0 0  0 0 0  0 0 0
0 11 0 0 0 0   0 0 0  0 0 0  0 0 0  0 0 0   0 0 0  0 0 0  0 0 0  0 0 0   0 0 0  0 0 0   0 0 0  0 0 0  0 0 0   0 0 -90  0 0 0  0 0 0
0 17 0 0 0 0   0 0 0  0 0 0  0 0 0  0 0 0   0 0 0  0 0 0  0 0 0  0 0 0   0 0 0  0 0 0   0 0 0  0 0 0  0 0 0   0 0 -90  0 0 0  0 0 0
0 11 0 0 0 0   0 0 0  0 0 0  0 0 0  0 0 0   0 0 0  0 0 0  0 0 0  0 0 0   0 0 0  0 0 0   0 0 0  0 0 0  0 0 0   0 0 0  0 0 0  0 0 0
"""


def test_parse_and_retarget_synthetic_bvh_arm_forward_and_jump(tmp_path):
    bvh_path = tmp_path / "sample.bvh"
    bvh_path.write_text(_MINIMAL_BVH, encoding="utf-8")

    clip = mocap.retarget_bvh_to_walker(bvh_path, target_fps=30.0, smooth_sigma=0.0, lateral_hint=0.0)
    assert len(clip["poses"]) == 4

    # Frame 0: neutral standing -> arms near 0 deg, jump = 0
    f0 = clip["poses"][0]
    assert abs(f0["ua_f"]) < 2.0
    assert abs(f0["lean"]) < 2.0
    assert f0["jump"] == 0.0

    # Frame 1: RightArm rotated -90 deg about X -> points straight forward (+90 deg in walker convention)
    f1 = clip["poses"][1]
    assert f1["ua_f"] == pytest.approx(90.0, abs=2.0)

    # Frame 2: Hips lifted +6 units -> real airborne jump > 0.2
    f2 = clip["poses"][2]
    assert f2["jump"] > 0.20

    # Dynamic bvh:<path> resolver works end-to-end
    fn = resolve(f"bvh:{bvh_path}")
    q = fn(1.0 / 30.0, 1.0)
    assert all(k in q for k in KEYS)
    assert q["ua_f"] == pytest.approx(90.0, abs=5.0)


def test_all_bundled_cmu_mocap_clips_load_and_render_cleanly(tmp_path):
    for name in mocap.BUNDLED_CLIPS:
        assert name in POSES
        fn = resolve(name)
        q0 = fn(0.0, 3.0)
        q1 = fn(1.5, 3.0)
        assert all(k in q0 for k in KEYS)
        assert "jump" in q0
        # Real human motion varies meaningfully across time
        delta = sum(abs(q1[k] - q0[k]) for k in ("ua_f", "la_f", "ua_b", "th_f"))
        assert delta > 5.0, f"{name} looks frozen (delta={delta})"

    # Verify bundled MoCap clips drive Film.draw cleanly with zero false road travel
    tl = {
        "duration": 4.0,
        "shots": [{"id": 1, "start": 0.0, "end": 4.0, "voice_end": 3.5, "narration": "动捕测试。", "subs": []}],
    }
    beats = SimpleNamespace(
        PROPS=[], MACHINE=None, MANIM_AUTO=False,
        BEATS={1: {"walk": 0.0, "still_open": True, "actions": [{"pose": "mocap_dance", "duration": 2.0}, {"pose": "mocap_bboy", "duration": 2.0}]}},
    )
    film = robot_story.Film(tmp_path, tl, 1080, 1920, beats, "zh", world="color")
    assert film.trav(3.9) == 0.0
    assert film._robot_expression(0, 1.0) == "warm"
