import json
from pathlib import Path

import pytest

from vagent.studio import catalog


def _save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data))


def test_cross_project_assets_and_bounded_media(tmp_path):
    studio = tmp_path/"Animation-Studio"
    a, b = studio/"A", tmp_path/"B"
    for directory in (a,b):
        _save(directory/"animation.json",
              dict(title="冒险", animal="bear", voices={"bear": {"voice":"af_heart"}},
                   shots=[dict(id="look", world="meadow", action="jump", camera="follow")]))
    _save(a/"continuity.json", dict(characters={"灰风":{"look":"灰毛"}},current={"from":"雪地", "to":"河岸"}))
    reg = a/"library"/"registry.json"
    _save(reg,dict(format="vagent.assets/2", version="2.0.0", assets={
        "prop.pear":{"collection":"梨子"}, "sound.wind":{"file":"sounds/wind.wav"},
        "sound.bad":{"file":"../outside.wav"}, "sound.link":{"file":"link.wav"},
        "sound.hidden":{"file":".scratch/test.wav"}}))
    _save(a/"build"/"animation.json",dict(shots=[dict(action="hidden_action")]))
    sounds = reg.parent/"sounds"
    sounds.mkdir()
    (sounds/"wind.wav").touch()
    (a/"shots.jpg").touch()
    (reg.parent/"link.wav").symlink_to(sounds/"wind.wav")
    (a/"outside.wav").touch()
    (reg.parent/".scratch").mkdir()
    (reg.parent/".scratch"/"test.wav").touch()
    (tmp_path/"alias").symlink_to(a, target_is_directory=True)
    rows = catalog.collect(tmp_path)
    assert rows == catalog.collect(tmp_path)
    assert len(rows) == len({x["id"] for x in rows})
    by_name = {x["name"]:x for x in rows}
    assert {"梨子","灰风","af_heart","jump","follow","河岸","meadow","bear","横向滑步"} <= set(by_name)
    assert not {"hidden_action","alias"} & set(by_name)
    assert len(by_name["jump"]["sources"]) == 2
    assert by_name["jump"]["patch"] == dict(action="jump")
    assert by_name["灰风"]["preview_kind"] == "image"
    assert by_name["灰风"]["preview"].endswith("shots.jpg")
    assert by_name["wind"]["preview_kind"] == "audio"
    assert by_name["梨子"]["version"] == "2.0.0"
    assert by_name["wind"]["preview"] == "Animation-Studio/A/library/sounds/wind.wav"
    assert not any(by_name[k]["preview"] for k in ("bad", "link", "hidden"))
    assert all(not Path(x["source"]).is_absolute() for x in rows)
    board = dict(shots=[dict(id="s",text="灰风在河岸跳跃。")])
    assert by_name["灰风"]["id"] in catalog.recommend(board, rows)["s"]


def test_signals_are_not_physical_passes(tmp_path):
    assets = catalog.collect(tmp_path)
    board = dict(shots=[dict(id="A", text="爬梯子，握住球拍。", assets=["missing"])])
    recs = catalog.recommend(board, assets)
    issues = catalog.checks(board, assets)
    assert any(i["level"] == "info" and "梯" in i["message"] and i["asset_id"] in recs["A"] for i in issues)
    assert any(i["level"] == "warning" and i["asset_id"]=="missing" for i in issues)
    assert all(i["level"] != "passed" for i in issues)


def test_record_and_execute_corrections(tmp_path):
    raw = dict(name="停顿", description="留 3 到 6 帧。", terms="显影,Print, (.+)", field="hold", min=3, max=6)
    rule = catalog.record(tmp_path, raw)
    assert catalog.record(tmp_path, raw) == rule
    assert (tmp_path/rule["source"]).is_file()
    gaze = catalog.record(tmp_path, dict(name="动作", description="给出眼神落点", terms=["转向"], field="gaze"))
    assets = catalog.collect(tmp_path)
    assert rule in assets and gaze in assets
    board = {"shots":[dict(id="a",text="显影",hold=2), dict(id="b",text="print",hold=9),
                      dict(id="c",text="print",hold=4), dict(id="d",text="转向",gaze=""),
                      dict(id="e",text="回头",hold=1)]}
    issues = catalog.checks(board, assets)
    assert {i["id"] for i in issues if i["asset_id"]==rule["id"]} == {"a","b"}
    assert {i["id"] for i in issues if i["asset_id"]==gaze["id"]} == {"d"}
    assert rule["id"] in catalog.recommend(board, assets)["c"]


@pytest.mark.parametrize("bad", [dict(field="zoom",min=3,max=2),dict(min=2),dict(terms=[]),
                                 dict(field="gaze",min=2),dict(field="hold",min=float("nan"))])
def test_invalid_corrections(tmp_path, bad):
    data = dict(name="抛",description="确认脱手",terms=["抛物"])
    data.update(bad)
    with pytest.raises(ValueError):
        catalog.record(tmp_path,data)
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("sub",[".vagent-studio",".vagent-studio/lessons"])
def test_symlink_cannot_redirect_lessons(tmp_path,sub):
    out = tmp_path/"other"
    out.mkdir()
    link = tmp_path/sub
    link.parent.mkdir(exist_ok=True)
    link.symlink_to(out,target_is_directory=True)
    with pytest.raises((ValueError,OSError)):
        catalog.record(tmp_path,dict(name="抛",description="确认脱手",terms=["抛物"]))
    assert not list(out.iterdir())


def test_merged_ids_survive_new_project_and_field_matches_are_specific(tmp_path):
    board = dict(shots=[dict(id="s", text="Take the stairs.", action="walk")])
    _save(tmp_path/"B"/"animation.json", board)
    ref = next(a for a in catalog.collect(tmp_path) if a["kind"]=="action" and a["name"]=="walk")
    _save(tmp_path/"A"/"animation.json", dict(shots=[dict(id="z", text="Check", action="walk", scene="walk")]))
    assets = catalog.collect(tmp_path)
    scene = next(a for a in assets if a["kind"]=="scene" and a["name"]=="walk")
    recs = catalog.recommend(board, assets)["s"]
    assert ref["id"] in recs and scene["id"] not in recs
