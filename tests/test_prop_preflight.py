"""Plan, geometry, evidence and production ordering. Never invoke a frame renderer."""
from copy import deepcopy
import json
from pathlib import Path
import shutil
from unittest.mock import Mock

import pytest

from vagent import cli
from vagent.animation.cinema_ep3 import story, workflow
from vagent.animation.cinema_v3 import workflow as cinema
from vagent.animation.v2.cache import save
from vagent.qa import motion_review
from vagent.qa.motion import digest
from vagent.qa.v2 import prop_preflight as check
from vagent.qa.v2.project import read
from vagent.qa.v2.prop_checks import evaluate
from vagent.qa.v2.prop_plan import Plan


def mark(x, *, up=True, z=0):
    return dict(position=[x,0,z], origin=[x,0,z], axis=[0,0,1 if up else -1],
                enabled=True, in_frame=True)


def fixture():
    # A different cast hands over a key and then throws it. No episode-specific evaluator.
    phases = [
        dict(shot="give", state="held", start=0, stop=2, hands=["fox"], direction=[0,0,1],
             angle_deg=10, in_frame=True, require_intersection=True),
        dict(shot="give", state="handoff", start=2, stop=3, hands=["fox", "owl"]),
        dict(shot="give", state="held", start=3, stop=4, hands=["owl"]),
        dict(shot="give", state="flight", start=4, stop=6, min_travel=.2),
        dict(shot="land", state="rest", start=6, stop=8, floor_z=0, max_drift=.01, floor_tolerance=.02),
    ]
    spec = dict(version=1, scene="Key.blend", fps=8, frames=8,
                marks={k: dict(object=k, mesh=k+".mesh") for k in ("key","fox","owl")},
                tracks=[dict(prop="key", candidates=["fox", "owl"], grip_tolerance=.04, max_step=.5, phases=phases)])
    samples = []
    for i, x in enumerate([0,.1,.2,.3,.6,.9,1,1]):
        row = dict(frame=i, contacts={"key": {"fox": True}},
                   marks={"key":mark(x), "fox":mark(x if i<=2 else -1),
                          "owl":mark(x if 2<=i<=3 else -2)})
        samples.append(row)
    return spec, dict(fps=8, frames=8, samples=samples)


def board():
    return dict(fps=8, duration=1, shots=[dict(start=0, id="give", text="狐狸把钥匙递给猫头鹰"),
                                         dict(start=.75, id="land", text="钥匙落地")])


def test_handoff_release_and_rest():
    raw, data = fixture()
    plan = Plan.model_validate(raw)
    assert plan.check_board(board()) == {"give":(0,6), "land":(6,8)}
    request = plan.request()
    assert request["contacts"] == [dict(prop="key", hand="fox", start=0, stop=2)]
    assert "direction" not in json.dumps(request)
    phases, defects = evaluate(plan, data)
    assert not defects and len(phases) == 5


@pytest.mark.parametrize("fault", ["owner", "order", "gap", "overlap", "shot", "camera_clock",
                                    "alias", "double_booking", "zero_axis", "nan", "scene_escape"])
def test_invalid_story_before_blender(fault):
    raw, _ = fixture()
    p = raw["tracks"][0]["phases"]
    if fault=="owner":
        p.pop(1)
        p[0]["stop"]=3
    if fault=="order":
        p[1]["hands"].reverse()
    if fault=="gap":
        p[0]["stop"]=1
    if fault=="overlap":
        p[0]["stop"]=3
    if fault=="shot":
        p[2]["shot"]="land"
    if fault=="camera_clock":
        raw["fps"]=10
    if fault=="alias":
        raw["marks"]["owl"]["object"]="fox"
    if fault=="double_booking":
        raw["marks"]["box"]={"object":"box", "mesh":"body"}
        raw["tracks"].append(dict(raw["tracks"][0],prop="box"))
    if fault=="zero_axis":
        raw["marks"]["key"]["axis"]=[0,0,0]
    if fault=="nan":
        p[0]["angle_deg"]=float("nan")
    if fault=="scene_escape":
        raw["scene"]="../other.blend"
    with pytest.raises(ValueError):
        Plan.model_validate(raw).check_board(board())


@pytest.mark.parametrize("frame,kind", [
    (0,"orientation"),(0,"off_camera"),(0,"grip_gap"),(0,"wrong_holder"),(1,"extra_holder"),
    (0,"missing_contact"),(1,"mesh_gap"),(1,"missing_mark"),(1,"disabled"),(2,"grip_gap"),
    (4,"no_release"),(4,"no_travel"),(6,"jump"),(6,"support_height"),(7,"support_drift")
])
def test_each_injected_fault_localizes(frame, kind):
    raw, data = fixture()
    row = data["samples"][frame]
    marks = row["marks"]
    if kind=="orientation":
        marks["key"]["axis"]=[0,0,-1]
    if kind=="off_camera":
        marks["key"]["in_frame"]=False
    if kind in ("grip_gap","wrong_holder"):
        marks["fox"]=mark(-1)
    if kind in ("wrong_holder","extra_holder","no_release"):
        marks["owl"]=deepcopy(marks["key"])
    if kind=="missing_contact":
        del row["contacts"]
    if kind=="mesh_gap":
        row["contacts"]["key"]["fox"]=False
    if kind=="missing_mark":
        marks["key"]=None
    if kind=="disabled":
        marks["key"]["enabled"]=False
    if kind=="no_travel":
        data["samples"][5]["marks"]["key"]=mark(.6)
    if kind=="jump":
        marks["key"]=mark(1.9)
    if kind=="support_height":
        marks["key"]=mark(1,z=-.03)
    if kind=="support_drift":
        marks["key"]=mark(1.05)
    _, issues=evaluate(Plan.model_validate(raw),data)
    result=next(x for x in issues if x["type"]==kind)
    assert result["start_frame"]==frame and result["start_time"]==frame/8
    assert result["confidence"] is None and result["repair_suggestion"]
    assert result["verdict"]==("unknown" if kind.startswith("missing") else "fail")


def test_missing_or_duplicate_measurements_block(tmp_path, monkeypatch):
    raw,data=fixture()
    setup(tmp_path,raw)
    monkeypatch.setattr(check,"capture",lambda *args:data)
    data["samples"][1]["frame"]=0
    with pytest.raises(ValueError,match="交互未通过"):
        check.gate(tmp_path,board(),"Key.blend")
    report=read(tmp_path/"build"/check.REPORT)
    assert report["status"]=="blocked" and "duplicated" in report["error"]


def setup(root,raw):
    save(root/"animation.json",board())
    save(root/check.PLAN,raw)
    (root/"Key.blend").write_bytes(b"scene")


@pytest.mark.parametrize("tamper", ["plan","board","scene","samples","source","probe"])
def test_evidence_bound_to_scene_board_plan_and_probe(tamper,tmp_path,monkeypatch):
    raw,data=fixture()
    setup(tmp_path,raw)
    monkeypatch.setattr(check,"capture",lambda *args:data)
    result=check.gate(tmp_path,board(),"Key.blend")
    sha=digest(tmp_path/"Key.blend")
    assert result["status"]=="pass" and not check.bound_checks(tmp_path,board(),sha)[1]
    b=board()
    if tamper=="plan":
        raw["tracks"][0]["max_step"]=3
        save(tmp_path/check.PLAN,raw)
    if tamper=="board":
        b["shots"][1]["text"]="new"
    if tamper=="scene":
        (tmp_path/"Key.blend").write_bytes(b"changed")
    if tamper=="samples":
        save(tmp_path/"build"/check.SAMPLES,{})
    if tamper=="source":
        sha="wrong"
    if tamper=="probe":
        save(tmp_path/"build"/check.REPORT,dict(result, probe_sha256="previous"))
    with pytest.raises(ValueError):
        check.bound_checks(tmp_path,b,sha)


def test_planning_does_not_start_blender_or_claim_success(tmp_path,monkeypatch):
    monkeypatch.setattr(cli,"load_env_file",lambda:pytest.fail("offline"))
    monkeypatch.setattr(check,"capture",lambda *args:pytest.fail("too early"))
    save(tmp_path/"animation.json",board())
    motion_review.prepare(tmp_path)
    assert read(tmp_path/"build/interaction_brief.json")["unplanned_shots"]==["give"]
    setup(tmp_path,fixture()[0])
    assert cli.main(["animation","interactions",str(tmp_path),"--plan-only"])==0
    report=read(tmp_path/"build/interaction_brief.json")
    assert report["status"]=="planned" and report["frames_read"]==0
    assert not (tmp_path/"build"/check.REPORT).exists()


@pytest.mark.parametrize("stage", ["planned", "failed", "passed"])
def test_no_silent_fallback_after_plan_removed(tmp_path, monkeypatch, stage):
    raw, data = fixture()
    setup(tmp_path, raw)
    if stage == "planned":
        check.brief(tmp_path, board())
    else:
        probe = Mock(return_value=data) if stage == "passed" else Mock(side_effect=ValueError("readback"))
        monkeypatch.setattr(check, "capture", probe)
        check.inspect(tmp_path, board())
    (tmp_path/check.PLAN).unlink()
    with pytest.raises(ValueError, match="Missing interaction_plan"):
        check.gate(tmp_path, board(), "Key.blend")
    with pytest.raises(ValueError, match="Missing interaction_plan"):
        check.archive_files(tmp_path)


def test_archive_retains_verified_measurements(tmp_path, monkeypatch):
    assert check.archive_files(tmp_path) == []
    raw, data = fixture()
    setup(tmp_path, raw)
    monkeypatch.setattr(check, "capture", lambda *args: data)
    save(tmp_path/"review.json", dict(source_sha256=digest(tmp_path/"Key.blend")))
    check.gate(tmp_path, board(), "Key.blend")
    assert set(check.archive_files(tmp_path)) == {check.PLAN, "build/"+check.REPORT, "build/"+check.SAMPLES}
    data["samples"][0]["marks"]["key"]["axis"] = [0,0,-1]
    check.inspect(tmp_path, board())
    with pytest.raises(ValueError, match="unresolved"):
        check.archive_files(tmp_path)


@pytest.mark.parametrize("phase", ["bake","render","compose"])
def test_cinema_stops_before_mix_or_worker_on_missing_evidence(tmp_path,monkeypatch,phase):
    root=tmp_path.resolve()
    story.init(root)
    assert (root/check.PLAN).is_file()
    (root/workflow.MASTER).write_bytes(b"local take")
    for file in ("poses","readback"):
        save(root/f"build/{file}.json",[])
    save(root/"build/take.json",workflow.take(root,story.plan()))
    monkeypatch.setattr(check,"capture",Mock(side_effect=ValueError("clock mismatch")))
    worker=Mock(side_effect=AssertionError("render unexpectedly attempted"))
    monkeypatch.setattr(workflow,"blender",worker)
    with pytest.raises(ValueError,match="交互未通过"):
        cinema.run(root,phase)
    worker.assert_not_called()
    assert not (root/"build/mix.wav").exists()


def test_real_cinema_readback_without_render(tmp_path):
    root=Path(__file__).resolve().parents[1]/"output/Animation-Studio/Curly-Cinema-E03"
    if not (root/workflow.MASTER).exists() or not shutil.which("blender"):
        pytest.skip("Needs the local archived Blender project")
    source_hash=digest(root/workflow.MASTER)
    report=check.inspect(root,read(root/"animation.json"),out=tmp_path,explicit=True)
    assert report["frames_read"]==198 and source_hash==digest(root/workflow.MASTER)
    assert report["status"]=="blocked"
    assert [(r["type"],r["start_frame"],r["end_frame_exclusive"]) for r in report["findings"]
            if r["scene_id"]=="snack"]==[("grip_gap",156,162),("orientation",156,162)]
    assert all(p["verdict"]=="pass" for p in report["phases"] if p["state"]!="held")
    assert not (tmp_path/"frames").exists()
