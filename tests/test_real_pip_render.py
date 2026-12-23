"""Render behavior with deterministic camera colors and fixed caption boundaries."""
import json
from pathlib import Path
import shutil
import subprocess
from types import SimpleNamespace

import numpy as np
import pytest
from PIL import Image
import soundfile as sf

from robotfilm import real_pip as pip
from robotfilm import real_pip_match as match
from robotfilm.robot_story import _resolve_actor


def test_explicit_presenter_does_not_fall_through_to_blender():
    assert _resolve_actor("auto", SimpleNamespace(ACTOR="real_pip")) == "real_pip"


def test_foreign_timeline_and_burned_subtitle_rejected(tmp_path):
    manifest = dict(pack_id="presenter_46s_v1", fps=25, resolution=[1080, 1920],
                    total_frames=1168, segments=[dict(start_frame=790, end_frame=1168, segment_id=4)])
    (tmp_path/"manifest.json").write_text(json.dumps(manifest))
    crops = np.tile([76, 393, 853, 4], (1168, 1))
    np.save(tmp_path/"circle_crops_25fps.npy", crops)
    assert pip.check_pack(tmp_path)[1] == (790, 1168)
    crops[1167, 1] = 600
    np.save(tmp_path/"circle_crops_25fps.npy", crops)
    with pytest.raises(ValueError, match="Unsafe"):
        pip.check_pack(tmp_path)
    manifest["segments"][0]["start_frame"] = 793
    (tmp_path/"manifest.json").write_text(json.dumps(manifest))
    np.save(tmp_path/"circle_crops_25fps.npy", np.tile([76, 393, 853, 4], (1168, 1)))
    with pytest.raises(ValueError, match="Unexpected"):
        pip.check_pack(tmp_path)


def test_subtitle_ids_stay_local_to_language():
    timeline = dict(shots=[dict(id=2, subs=[dict(text="前",start=0.,end=1.),
                                           dict(text="后",start=1.,end=2.)])])
    cues = pip.cue_list(timeline)
    assert pip.selected_ids([2], "en", cues) == ["2.1", "2.2"]
    assert pip.selected_ids(dict(zh=["2.2"]), "zh", cues) == ["2.2"]
    assert pip.selected_ids(dict(zh=["2.2"]), "en", cues) == []
    with pytest.raises(ValueError, match="Unknown"):
        pip.selected_ids(["3.1"], "zh", cues)


def test_obvious_open_mouth_across_bilabial_cuts_to_content(monkeypatch, tmp_path):
    # Exactly matching loudness cannot rescue a conspicuously open mouth across the 'b' onset.
    monkeypatch.setattr(match, "_segment", lambda pack: (790, 1168, 25))
    monkeypatch.setattr(match, "_aperture", lambda *args: np.full(378, .8))
    monkeypatch.setattr(match, "_energy", lambda *args: np.full(250, .8))
    data = dict(shots=[dict(id=1, subs=[dict(text="有时候比坚持",start=0.,end=1.)])],
                sentences=[dict(start_sample=2400, units=[dict(text="比", start=.45)])])
    cues = pip.cue_list(data)
    result = match.plan_presenter(tmp_path, tmp_path/"voice.wav", cues, fps=25, total_frames=250)
    assert result["frames"][13] == -1 and result["frames"].count(-1) <= 25
    assert result["spans"][0]["reason"] == "missed_closure"
    data["sentences"][0]["units"][0]["text"] = "高"
    result = match.plan_presenter(tmp_path, tmp_path/"voice.wav", pip.cue_list(data), fps=25, total_frames=250)
    assert min(result["frames"]) >= 790


def test_no_musetalk_process_when_no_repairs(monkeypatch, tmp_path):
    monkeypatch.setattr(pip.subprocess, "run", lambda *a, **k: pytest.fail("unexpected repair call"))
    assert pip.run_repairs(tmp_path, [], tmp_path/"voice.wav", tmp_path) == {}


def test_exact_repair_job_only(monkeypatch, tmp_path):
    def worker(command, **opts):
        job = json.loads(Path(command[-1]).read_text())
        assert job["repairs"] == [dict(start_frame=4,source_frames=[790,792,793])]
        for idx in [4,5,6]:
            Image.new("RGB",(10,10),"orange").save(tmp_path/f"{idx}.png")
    monkeypatch.setattr(pip.subprocess,"run",worker)
    indices = pip.run_repairs(tmp_path,[dict(start_frame=4,source_frames=[790,792,793])],
                              tmp_path/"voice.wav",tmp_path)
    assert set(indices) == {4,5,6}


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="requires FFmpeg")
def test_real_pixels_then_content_and_same_continuous_audio(tmp_path, monkeypatch):
    source = tmp_path/"content.mp4"
    subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","color=blue:s=180x200:d=1:r=25",
                    "-c:v","libx264",str(source)],check=True)
    voice = tmp_path/"voice.wav"
    sf.write(voice,.18*np.sin(np.arange(24000)*.2),24000)
    cam = tmp_path/"frames_25fps"
    cam.mkdir()
    Image.new("RGB",(120,120),"red").save(cam/"00791.jpg")
    work = tmp_path/"build"
    work.mkdir()
    crops = np.tile([0,0,120,4],(1168,1))
    plan = dict(frames=[790]*23+[-1]*2, visible_frames=23, segment=[790,1168], pack="test",
                cues=[dict(start=0.,end=1.,text="Test")], spans=[dict(start_frame=0,end_frame=25,mode="real")])
    monkeypatch.setattr(pip,"prepare",lambda *a, **k:(plan,crops,tmp_path,[],work))
    out=tmp_path/"result.mp4"
    info=pip.render_real_pip_episode(tmp_path,dict(duration=1.),None,"en",270,480,voice,voice,
                                     out,tmp_path/"cover.png",sky_overlay=dict(video=source))
    assert info["frames"]==25 and info["repaired_frames"]==0
    video=np.frombuffer(subprocess.check_output(["ffmpeg","-v","error","-i",str(out),"-an",
        "-pix_fmt","rgb24","-f","rawvideo","-"]),np.uint8).reshape(-1,480,270,3)
    assert len(video)==25 and np.all(video[:,170,135,2]>200)  # blue stage always on
    assert np.all(video[:23,370,55,0]>200) and np.all(video[23:,370,55,0]<65)
    pcm=np.frombuffer(subprocess.check_output(["ffmpeg","-v","error","-i",str(out),"-vn","-ac","1",
                                              "-ar","24000","-f","f32le","-"]),np.float32)
    assert min(np.std(chunk) for chunk in np.split(pcm[:24000],10))>.08


def test_clipped_pause_keeps_inset_without_phantom_subtitles():
    from robotfilm.robot_story import clip_timeline
    data = dict(duration=4., shots=[dict(id=1, start=0., end=4., narration="AB",
                subs=[dict(text="A", start=0., end=1.), dict(text="B", start=2., end=4.)])])
    assert pip.cue_list(clip_timeline(data, 1.2, 1.8)) == []


def test_stale_english_clone_is_rejected_before_composition(tmp_path):
    timeline = dict(duration=1., tts_engine=dict(provider="personal_clone"), shots=[])
    with pytest.raises(ValueError, match="Kokoro"):
        pip.prepare(tmp_path, timeline, SimpleNamespace(), "en", tmp_path / "absent.wav")


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="requires FFmpeg")
@pytest.mark.parametrize("lang", ["zh","en"])
@pytest.mark.parametrize("musetalk", [False, True])
def test_per_language_presence_in_encoded_frames_and_cover(tmp_path, monkeypatch, lang, musetalk):
    # The last frame used to fade to black. English must work with no camera assets installed.
    source=tmp_path/"content.mp4"
    subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","color=blue:s=180x320:d=2:r=25",
                    "-c:v","libx264",str(source)],check=True)
    voice=tmp_path/"voice.wav"
    sf.write(voice,.1*np.sin(np.arange(48000)*.17),24000)
    cam=tmp_path/"frames_25fps"
    cam.mkdir()
    Image.new("RGB",(120,120),"red").save(cam/"00791.jpg")
    beats=SimpleNamespace(REAL_PIP={"presence":{"zh":"always","en":"off"},"hide":["1.1"],"caption_shade":False})
    if musetalk:
        beats.REAL_PIP["lip_sync"] = {"zh": "musetalk", "en": "off"}
    tl=dict(duration=2.,shots=[dict(id=1,subs=[dict(text="Topic",start=.32,end=.84),
                                              dict(text="Second",start=1.16,end=1.68)])])
    generate = lang == "zh" and musetalk
    def worker(pack, jobs, audio, dest):
        assert generate, "unexpected MuseTalk inference"
        assert audio == voice and pack == tmp_path
        assert jobs == [dict(start_frame=0, source_frames=list(range(790,840)))]
        # Simulate green model output. Any uncovered frame uses the red camera or fails.
        Image.new("RGB",(120,120),"lime").save(dest/"generated.png")
        return {i: dest/"generated.png" for i in range(50)}
    monkeypatch.setattr(pip,"run_repairs",worker)
    if lang=="zh":
        monkeypatch.setattr(pip,"resolve_lab_dir",lambda:tmp_path)
        monkeypatch.setattr(pip,"resolve_pack_dir",lambda *args:(tmp_path,"test"))
        monkeypatch.setattr(pip,"check_pack",lambda *_:(np.tile([0,0,120,4],(1168,1)),(790,1168)))
        def planner(*args, **kwargs):
            assert kwargs["continuous"] and not kwargs.get("hide_ids")
            return dict(frames=list(range(790,840)) if generate else [790]*50,
                        spans=[dict(start_frame=8,end_frame=21,mode="real")])
        monkeypatch.setattr(match,"plan_presenter",planner)
    else:
        monkeypatch.setattr(pip,"resolve_lab_dir",lambda:pytest.fail("English touched camera assets"))
    out=tmp_path/"result.mp4"
    cover=tmp_path/"cover.png"
    report=pip.render_real_pip_episode(tmp_path,tl,beats,lang,270,480,voice,voice,out,cover,
                                      sky_overlay=dict(video=source))
    assert report["visible_frames"]==(50 if lang=="zh" else 0)
    assert report["lip_sync"] == ("musetalk" if generate else "off")
    assert report["repaired_frames"] == (50 if generate else 0)
    frames=np.frombuffer(subprocess.check_output(["ffmpeg","-v","error","-i",str(out),"-an",
            "-f","rawvideo","-pix_fmt","rgb24","-"]),np.uint8).reshape(-1,480,270,3)
    assert len(frames)==50
    assert frames[25,440,140,2]>220  # preserve the water below the baked-in gradient
    all_images=np.concatenate([frames,np.asarray(Image.open(cover))[None]])
    if lang=="zh":
        assert np.all(all_images[:,370,55,1 if generate else 0]>200)
    else:
        assert np.all(all_images[:,370,55,0]<65)
        y,x=np.where(frames[14,344:396,:,0]>175)
        assert len(x)>0 and abs((x.min()+x.max())/2-135)<8


@pytest.fixture
def camera(tmp_path, monkeypatch):
    monkeypatch.setattr(pip, "resolve_lab_dir", lambda: tmp_path)
    monkeypatch.setattr(pip, "resolve_pack_dir", lambda *args: (tmp_path, "test"))
    monkeypatch.setattr(pip, "check_pack", lambda *_: (np.tile([0, 0, 120, 4], (1168, 1)), (790, 1168)))
    monkeypatch.setattr(match, "_segment", lambda *_: (790, 1168, 25))
    monkeypatch.setattr(match, "_energy", lambda *args: np.zeros(50))
    monkeypatch.setattr(match, "_aperture", lambda *args: np.zeros(378))
    monkeypatch.setattr(match, "_camera_distances", lambda *args: np.zeros((378, 378)))
    return dict(duration=2., shots=[dict(id=1, subs=[dict(text="One", start=.32, end=.84),
                                                     dict(text="Two", start=1.16, end=1.68)])])


@pytest.mark.parametrize("mode", [None, "repair", "off", "musetalk"])
def test_musetalk_scope_and_legacy_repairs(tmp_path, camera, mode):
    config = dict(presence="always", repair=["1.2"])
    if mode is not None:
        config["lip_sync"] = mode
    plan, _, _, jobs, _ = pip.prepare(tmp_path, camera, SimpleNamespace(REAL_PIP=config), "zh", tmp_path/"voice.wav")
    assert plan["lip_sync"] == (mode or "repair")
    if mode == "musetalk":
        assert jobs == [dict(start_frame=0, source_frames=plan["frames"])]
        assert len(jobs[0]["source_frames"]) == 50
    elif mode == "off":
        assert jobs == []
    else:
        assert jobs == [dict(start_frame=29, source_frames=plan["frames"][29:42])]


@pytest.mark.parametrize("presence,mode", [("cutaways", "musetalk"), ("always", "typo")])
def test_incompatible_lip_sync_fails_before_camera_lookup(tmp_path, monkeypatch, presence, mode):
    monkeypatch.setattr(pip, "resolve_lab_dir", lambda: pytest.fail("unexpected camera lookup"))
    beats = SimpleNamespace(REAL_PIP=dict(presence=presence, lip_sync=mode))
    with pytest.raises(ValueError, match="lip_sync"):
        pip.prepare(tmp_path, dict(duration=1., shots=[]), beats, "zh", tmp_path/"voice.wav")


def test_absent_presenter_overrides_global_musetalk(tmp_path, monkeypatch):
    monkeypatch.setattr(pip, "resolve_lab_dir", lambda: pytest.fail("unexpected camera lookup"))
    beats = SimpleNamespace(REAL_PIP=dict(presence={"en": "off"}, lip_sync="musetalk", repair=[99]))
    plan, _, pack, jobs, _ = pip.prepare(tmp_path, dict(duration=1., shots=[]), beats, "en", tmp_path/"voice.wav")
    assert plan["lip_sync"] == "off" and plan["visible_frames"] == 0 and pack is None and jobs == []


def test_preflight_uses_camera_and_incomplete_inference_fails_closed(tmp_path, monkeypatch, camera):
    beats = SimpleNamespace(REAL_PIP=dict(presence="always", lip_sync="musetalk"))
    voice = tmp_path/"voice.wav"
    monkeypatch.setattr(pip, "content_info", lambda *_: dict(width=270, height=480))
    monkeypatch.setattr(pip.Layout, "decode", lambda *_: iter([Image.new("RGBA", (270,480), "blue")]))
    monkeypatch.setattr(pip, "run_repairs", lambda *_: pytest.fail("preflight must not run MuseTalk"))
    (tmp_path/"frames_25fps").mkdir()
    for frame in range(790, 840):
        Image.new("RGB", (120,120), "red").save(tmp_path/f"frames_25fps/{frame+1:05d}.jpg")
    qa = pip.render_real_pip_qa_frames(tmp_path, camera, beats, "zh", 270, 480, driving_voice=voice,
                                       qa_samples=[], sky_overlay={"video": "fake"})
    assert qa["ok"] and qa["lip_sync"] == "musetalk" and qa["planned_musetalk_frames"] == 50
    assert any(w["code"] == "REPAIR_PREVIEW" and "MuseTalk" in w["message"] for w in qa["warnings"])
    assert Image.open(qa["frames"][0]["path"]).getpixel((55,370))[0] > 200
    monkeypatch.setattr(pip, "run_repairs", lambda *_: {i: tmp_path/f"{i}.png" for i in range(49)})
    out = tmp_path/"original.mp4"
    out.write_bytes(b"original")
    with pytest.raises(RuntimeError, match="Incomplete MuseTalk"):
        pip.render_real_pip_episode(tmp_path, camera, beats, "zh", 270, 480, voice, voice, out, tmp_path/"cover.png",
                                    sky_overlay={"video": "fake"})
    assert out.read_bytes() == b"original"


def test_presenter_import_and_asset_paths_without_old_renderer(tmp_path):
    import sys

    # Simulate removing the old actor in a fresh interpreter, even if already imported in this process.
    subprocess.run([sys.executable, "-B", "-c", """
import os, sys
sys.modules["robotfilm.musetalk_pip"] = None
from pathlib import Path
from robotfilm import real_pip
lab = Path(sys.argv[1])
os.environ["VAGENT_MUSETALK_LAB_DIR"] = str(lab)
assert real_pip.resolve_lab_dir() == lab
assert real_pip.resolve_pack_dir("", lab) == (lab / "avatar_packs/presenter_46s_v1", "presenter_46s_v1")
assert real_pip.resolve_pack_dir(lab / "custom", lab) == (lab / "custom", "custom")
assert "torch" not in sys.modules
""", str(tmp_path)], check=True, cwd=Path(__file__).resolve().parents[1])


def test_new_lesson_moves_lake_behind_wide_artwork_only(tmp_path, monkeypatch):
    from PIL import ImageChops
    monkeypatch.setattr(pip, "content_info", lambda overlay: overlay)
    settings = dict(presence="off", background="alpine_lake")
    beats = SimpleNamespace(REAL_PIP=settings)
    tl = dict(duration=3., shots=[], cover={"title": "Two hours"})
    plan, _, _, _, _ = pip.prepare(tmp_path, tl, beats, "en", tmp_path/"voice.wav")
    assert plan["background"] == "alpine_lake"
    def layout(width, height, plan):
        return pip.Layout(270, 480, tl, plan, None, None, dict(video="test", width=width, height=height), 0)
    wide = layout(160, 90, plan)
    art = Image.new("RGBA", (wide.sw, wide.sh), (0, 255, 0, 255))
    a, b = [wide.compose(i, art, {}) for i in (0, 50)]
    assert a.getpixel((135, 170)) == b.getpixel((135, 170)) == (0, 255, 0)
    assert ImageChops.difference(a, b).crop((0, 0, 270, wide.y)).getbbox()
    assert np.all(np.asarray(b)[:wide.y] == [252, 98, 65], axis=2).sum() > 40
    # A supplied full portrait and projects with no selected backdrop must stay unchanged.
    portrait = layout(1080, 1920, plan)
    transparent = Image.new("RGBA", (270, 480))
    assert portrait.compose(0, transparent, {}).getpixel((0, 0)) == (15, 36, 54)
    old = layout(160, 90, {k:v for k,v in plan.items() if k != "background"})
    assert old.compose(0, art, {}).getpixel((0, 0)) == (15, 36, 54)
