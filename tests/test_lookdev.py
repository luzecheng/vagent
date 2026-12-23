"""Tests for Look-Dev mood reference lighting & DOF workflow (offline + real Blender)."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

if __name__ != "__main__":
    import pytest
    from PIL import Image, ImageDraw

    from vagent import cli
    from vagent.animation import lookdev, series, series_render


def _make_mood_image(path: Path) -> Path:
    """Create a synthetic warm-left / cool-right lighting reference image."""
    img = Image.new("RGB", (320, 180), (40, 65, 110))
    draw = ImageDraw.Draw(img)
    # Bright warm golden key on upper-left
    draw.rectangle((0, 0, 150, 110), fill=(245, 180, 95))
    # Crisp subject edges in center
    draw.rectangle((120, 50, 200, 140), outline=(255, 240, 210), width=4)
    img.save(path)
    return path


def test_kelvin_to_linear_rgb_warm_vs_cool():
    warm = lookdev.kelvin_to_linear_rgb(3000)
    cool = lookdev.kelvin_to_linear_rgb(9000)
    assert warm[0] > warm[2]  # warm has more red than blue
    assert cool[2] > cool[0]  # cool has more blue than red
    assert all(0.0 <= c <= 1.0 for c in warm + cool)


def test_normalize_clamps_bounds_and_locks_never_texture_guard(tmp_path):
    ref = _make_mood_image(tmp_path / "ref.png")
    raw = {
        "key_light": {"azimuth_deg": -999, "elevation_deg": 200, "kelvin": 500, "energy": 999999, "size": 0.01},
        "camera_dof": {"use_dof": True, "aperture_fstop": 0.05, "aperture_blades": 30, "focus_distance": 5.0},
        "color_management": {"exposure": 99.0},
    }
    spec = lookdev.normalize_lighting_spec(raw, ref_path=ref, project=tmp_path, mood_prompt="sunset", provider="json", activated=True)
    assert spec["usage"] == lookdev.USAGE_GUARD
    assert spec["key_light"]["azimuth_deg"] == -180.0
    assert spec["key_light"]["elevation_deg"] == 85.0
    assert spec["key_light"]["kelvin"] == 1800
    assert spec["key_light"]["energy"] == 3000.0
    assert spec["key_light"]["size"] == 0.2
    assert spec["camera_dof"]["aperture_fstop"] == 1.2
    assert spec["camera_dof"]["aperture_blades"] == 12
    assert spec["color_management"]["exposure"] == 2.0


def test_series_create_with_mood_ref_and_lookdev_cli(tmp_path, monkeypatch):
    monkeypatch.setattr(cli, "load_env_file", lambda: None)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr(lookdev.shutil, "which", lambda name: None)

    ref = _make_mood_image(tmp_path / "sunset.png")
    proj = tmp_path / "Curly-S01E11"
    code = cli.main([
        "animation", "series", "curly",
        "--episode", "11", "--title", "窗边光",
        "--out", str(proj),
        "--mood-ref", str(ref),
    ])
    assert code == 0
    assert (proj / "animation.json").is_file()
    assert (proj / "build/lookdev/mood_ref.png").is_file()
    spec_path = proj / "build/lookdev/lighting_spec.json"
    assert spec_path.is_file()
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    assert spec["usage"] == lookdev.USAGE_GUARD
    assert spec["activated"] is False
    assert lookdev.load_active_lookdev(proj) is None

    # Activate via `vagent animation lookdev --activate`
    code = cli.main(["animation", "lookdev", str(proj), "--provider", "pixel", "--activate"])
    assert code == 0
    active = lookdev.load_active_lookdev(proj)
    assert active is not None and active["activated"] is True
    assert active["key_light"]["azimuth_deg"] < 0  # warm bright left -> negative azimuth


def test_active_lookdev_affects_series_source_fingerprint(tmp_path):
    proj = tmp_path / "ep"
    series.create(proj, "curly", 6, title="光影")
    board = series.read(proj / "animation.json")
    board.update(premise="测试定调", duration=1)
    for n, shot in enumerate(board["shots"]):
        shot.update(start=(n * 3) / 24, bridge="接前镜", text="动作", result="结果")
    (proj / "animation.json").write_text(json.dumps(board), encoding="utf-8")
    (proj / "scene.blend").write_bytes(b"blend")

    fp_before = series_render._source(proj, board)
    ref = _make_mood_image(tmp_path / "mood.png")
    lookdev.run_lookdev(proj, ref=ref, analyze_provider="pixel", activate=True)
    fp_after = series_render._source(proj, board)
    assert fp_after != fp_before


def test_blender_apply_lookdev_and_side_by_side_compare(tmp_path):
    if not shutil.which("blender"):
        pytest.skip("Blender is unavailable")
    proj = tmp_path / "LookDevDemo"
    series.create(proj, "wildheart", 2, title="晨雾")
    ref = _make_mood_image(tmp_path / "mood_src.png")

    res = lookdev.run_lookdev(
        proj,
        mood="warm morning sun from left, cool forest sky fill, f/2.0 shallow depth of field",
        ref=ref,
        analyze_provider="pixel",
        render_compare=True,
        rounds=1,
        samples=2,
        activate=True,
    )
    assert Path(res["render_path"]).is_file()
    assert Path(res["compare_path"]).is_file()
    with Image.open(res["compare_path"]) as cmp_img:
        assert cmp_img.size == (1280, 412)
    # Verify Blender never binds mood_ref.png as a texture by checking apply_lookdev directly
    args = [
        shutil.which("blender"), "-b", "--factory-startup", "--python-exit-code", "3",
        "-P", str(Path(__file__).resolve()), "--", json.dumps({"profile": series.profile("wildheart"), "spec": res["spec"]}),
    ]
    run = subprocess.run(args, capture_output=True, text=True, timeout=60)
    assert run.returncode == 0 and "LookDev Blender OK" in run.stdout, run.stdout + run.stderr


if __name__ == "__main__":
    import bpy

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src/vagent/animation"))
    from series_blender import apply_lookdev, configure, install_stage

    payload = json.loads(sys.argv[-1])
    p, spec = payload["profile"], payload["spec"]
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    configure(scene, p)
    cam = install_stage(scene, p)
    apply_lookdev(scene, spec)
    assert len(bpy.data.images) == 0, "Reference image must NEVER be loaded as a Blender texture"
    assert abs(cam.data.dof.aperture_fstop - spec["camera_dof"]["aperture_fstop"]) < 1e-3
    assert abs(scene.view_settings.exposure - spec["color_management"]["exposure"]) < 1e-3
    print("LookDev Blender OK")
