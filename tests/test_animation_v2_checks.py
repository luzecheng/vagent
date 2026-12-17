import pytest
from vagent.animation.v2.checks import identity, rig


def test_drift_rejected_without_false_pass():
    job = {"binding": {"digest": "a", "appearance": {"squirrel": "s"}}}
    assert identity([job, job])["jobs_compared"] == 2
    with pytest.raises(ValueError):
        identity([job, {"binding": {"digest": "a", "appearance": {"squirrel": "different"}}}])
    with pytest.raises(ValueError):
        identity([])


def test_detect_foot_slide_pose_and_direction_evidence():
    a = dict(
        signals={"visible": ["duck"], "expected": "sad", "emotion": "happy"},
        feet_mm={"duck_R": [0, 0, 0.1]},
        eyes={"duck": [{"screen": [1.3, 0.6, 1], "error_deg": 64}]},
        head=[0, 0, 0],
        tooth_axis_mm=7.0,
        head_teeth=1,
        feather_teeth=0,
        grip_mm=3,
    )
    b = a | dict(feet_mm={"duck_R": [4, 0, 0.3]})
    c = b | dict(signals={"airborne": ["duck"]}, feet_mm={"duck_R": [8, 0, 0.1]})
    r = rig([None, a, b, c])
    assert r["unmeasured_frames"] == 1 and r["planted_slips"] == [[2, "duck_R", 4.0]]
    assert r["annotation_mismatches"] == [1, 2] and r["tooth_axes_over_5mm"] == 3
    assert len(r["eye_out_of_frame"]) == 2 and len(r["gaze_over_45"]) == 3
