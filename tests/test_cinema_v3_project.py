"""The local Cinema workflow never needs speech or model credentials."""

import pytest

from vagent import cli
from vagent.animation import viewer
from vagent.animation.cinema_v3 import movement, project, quality, screening, workflow
from vagent.animation.v2.cache import digest, save


def template():
    return project.read(project.TEMPLATE)


def test_published_timeline_hash_survives_readback(tmp_path):
    for name in ("after-rain.json","winter.json"):
        board = project.read(project.TEMPLATE.with_name(name))
        save(tmp_path/"rendered.json",board.model_dump())
        loaded = project.read(tmp_path/"rendered.json")
        assert workflow.fingerprint(board.model_dump()) == workflow.fingerprint(loaded.model_dump())
        assert type(board.grade.refraction) is float


def test_no_env_or_network_for_batch_init(tmp_path, monkeypatch):
    first = tmp_path / "first"
    second = tmp_path / "second"
    monkeypatch.setattr(cli, "load_env_file", lambda: pytest.fail("accessed .env"))
    monkeypatch.setattr(workflow, "_engine", lambda *a: pytest.fail("started renderer"))
    assert cli.main(["animation", "cinema", str(first), "--phase", "init"]) == 0
    file = first / "animation.json"
    assert file.read_bytes() == project.TEMPLATE.read_bytes()
    file.write_text("personal edit")
    assert cli.main(["animation","cinema",str(first),str(second),"--phase","init"]) == 1
    assert file.read_text() == "personal edit"
    assert project.read(second / "animation.json").frames == 192


@pytest.mark.parametrize("section,key,value", [
    ("weather","smoke",-2), ("gait","steps",0), ("events","stop",5.4),
    ("camera","aperture",0), ("grade","warmth",float("nan")), ("grade","drop_center", [1.1,0.]),
    ("events","click",8.), ("light","sky", -1.), ("groom","density",87.),
])
def test_invalid_render_skipped_before_starting_blender(section,key,value):
    cfg=template().model_dump()
    cfg[section][key]=value
    with pytest.raises(ValueError):
        project.Recipe.model_validate(cfg)


def test_color_and_text_edits_do_not_dirty_animation():
    cfg=template()
    before=cfg.scene_key()
    cfg.grade.warmth=.15
    cfg.title="rename"
    cfg.shots[0].text="retitle"
    assert cfg.scene_key()==before
    cfg.camera.lens_mm+=.5
    assert cfg.scene_key()!=before


def test_world_space_support_and_final_stop():
    cfg=template().model_dump()
    events=movement.clock(cfg)
    assert events["steps"][-1]==events["stop"]
    for i,t in enumerate(events["steps"]):
        at=movement.walk(t,cfg)["feet"][i%2]
        later=movement.walk(t+.075,cfg)["feet"][i%2]
        assert at==pytest.approx(later,abs=1e-7)
        assert at[2]==pytest.approx(0,abs=1e-8)
    assert movement.walk(4.,cfg)["feet"]==movement.walk(7.95,cfg)["feet"]
    assert movement.walk(.35,cfg)["x"] < movement.walk(1.4,cfg)["x"]
    assert movement.walk(4.,cfg)["x"]==0.
    assert movement.flight((0,0,0),(1,2,3),6/9.81)[2]==pytest.approx(0)
    assert movement.ring(1,2)==0 and abs(movement.ring(5,2))<1e-6


def test_pose_evidence_and_bad_contacts():
    board=template()
    rows=[dict(frame=n,feet=[[0,0,0],[.1,0,0]],pads=[0.,0.],calves=[.009,.009],
               grip=0.,head=[.5,.5,2],duck=[.65,.4,2],tail=.0 if n==109 else .1)
          for n in range(board.frames)]
    assert quality.metrics(board,rows)["lowest_tail_frame"]==109
    for key,bad in (("calves",[-.02,.01]),("grip",.029),("feet",[[.2,0,0],[.1,0,0]]),
                    ("head",[2,.3,2]),("tail",-.1),("duck",[0.,.5,-1.])):
        sample=rows.copy()
        i=180 if key=="duck" else 1
        sample[i]={**sample[i],key:bad}
        with pytest.raises(ValueError):
            quality.metrics(board,sample)


def test_render_cache_repair_and_failure_recovery(tmp_path,monkeypatch):
    board=template()
    receipt={"blend":"test"}
    calls=[]
    def render(log,script,args,**kwargs):
        dest=args[0]
        calls.append(dest)
        for i in range(board.frames):
            path=dest/f"f{i:04d}.jpg"
            path.write_bytes(str(i).encode())
            path.with_suffix(".sha256").write_text(digest(path))
    monkeypatch.setattr(workflow,"_engine",render)
    frames=workflow._frames(tmp_path,board,receipt)
    assert len(calls)==1
    assert workflow._frames(tmp_path,board,receipt)==frames and len(calls)==1
    (frames/"f0052.jpg").write_bytes(b"broken")
    with pytest.raises(ValueError):
        workflow._frames(tmp_path,board,receipt,allow_render=False)
    workflow._frames(tmp_path,board,receipt)
    assert len(calls)==2
    workflow._frames(tmp_path,board,{"blend":"different"})
    assert len(calls)==3 and list((tmp_path/"build/archive").glob("*/frames/manifest.json"))


def test_review_and_gallery_can_show_widescreen_without_loading_edit_as_code(tmp_path):
    board=template()
    board.title='</script><script>throw "bad"</script>'
    folder=tmp_path/"rain"
    save(folder/"animation.json",board.model_dump())
    save(folder/"build/board.json",board.model_dump())
    save(folder/"rendered.json",board.model_dump())
    (folder/"animation_zh.mp4").touch()
    report=dict(file="animation_zh.mp4",frames=192,preview=False,
                internal_render_resolution="1280x720",rig={},max_abs_aac_shift_ms=0.)
    screening.write_page(folder,board,report)
    page=(folder/"studio.html").read_text()
    assert page.count("<script>")==1 and board.title not in page
    html=viewer.library(tmp_path).read_text()
    assert 'rain/animation_zh.mp4' in html and '16/9' in html and board.title not in html
    assert '4 个节拍' in html


def test_lock_and_unregistered_edits(tmp_path):
    with workflow._lock(tmp_path):
        with pytest.raises(RuntimeError):
            with workflow._lock(tmp_path):
                pass
    (tmp_path/"AfterRain.blend").write_bytes(b"local user's file")
    save(tmp_path/"build/bake.json",{"blend":"original"})
    with pytest.raises(ValueError,match="edited"):
        workflow._current(tmp_path,template())


def test_winter_uses_same_assets_and_changes_render():
    rain = template()
    snow = project.read(project.TEMPLATE.with_name("winter.json"))
    assert snow.asset_lock == rain.asset_lock and snow.seed == rain.seed
    assert snow.weather.snow > 0 and snow.weather.rain == 0
    assert snow.scene_key() != rain.scene_key()


def test_archive_whitelist_and_relocation(tmp_path, monkeypatch):
    import hashlib
    from zipfile import ZipFile
    from vagent.animation.cinema_v3 import archive

    root = tmp_path / "movie"
    root.mkdir()
    library = tmp_path / "library"
    save(library/"assets.lock.json", {"files": {"registry.json": "test"}})
    save(library/"registry.json", {})
    monkeypatch.setattr(archive, "verify_assets", lambda *args: None)
    board = template()
    board.duration = 1 / board.fps
    for folder, name, group in archive._files(root, board, library):
        if group == "project":
            (folder/name).parent.mkdir(exist_ok=True, parents=True)
            (folder/name).write_bytes(b"archived")
    (root/"personal_notes").write_bytes(b"do not publish")
    with ZipFile(archive.package(root, board, library)) as z:
        assert z.testzip() is None
        assert z.read("project/AfterRain.blend") == b"archived"
        assert "library/registry.json" in z.namelist()
        assert all("personal_notes" not in name for name in z.namelist())
        for line in z.read("SHA256SUMS").decode().splitlines():
            sha, name = line.split("  ")
            assert sha == hashlib.sha256(z.read(name)).hexdigest()
    path = root/"animation.json"
    path.unlink()
    path.symlink_to(root/"personal_notes")
    with pytest.raises(ValueError,match="Unexpected"):
        archive.package(root, board, library)
