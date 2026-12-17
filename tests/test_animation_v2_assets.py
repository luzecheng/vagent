"""Asset release integrity checks without external files or Blender in unit tests."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import wave

import pytest

from vagent.animation.v2 import assets


def dump(path, doc):
    path.write_text(json.dumps(doc), encoding="utf8")


@pytest.fixture
def studio(tmp_path):
    root = tmp_path / "snapshot"
    library = tmp_path / "library"
    config = tmp_path / "config.json"
    spec = json.loads(assets.DEFAULT_CONFIG.read_text(encoding="utf8"))
    (root / "assets/sounds").mkdir(parents=True)
    (root / "build").mkdir()
    model = root / "assets/CurlyStudio.blend"
    model.write_bytes(b"fake-model-for-integrity-tests-only")
    spec["model_sha256"] = hashlib.sha256(model.read_bytes()).hexdigest()
    dump(config, spec)
    groups = {rec["collection"]: dict(roots=[rec["root"]], objects=rec["objects"])
              for rec in spec["assets"].values() if "collection" in rec}
    dump(root / "assets/collections.json", groups)
    cues = []
    for i, cue in enumerate(("lift", "lift", "lift", "accent", "accent", "wave")):
        filename = f"assets/sounds/{i:02d}_{cue}.wav"
        with wave.open(str(root / filename), "wb") as sound:
            sound.setparams((1, 3, 48000, 0, "NONE", "not compressed"))
            sound.writeframes(b"\x12\x01\x35" * (12+i))
        cues.append(dict(name=cue, asset=filename, samples=12+i, kind="foley", label=cue))
    dump(root / "build/sound.json", dict(rate=48000, cues=cues))
    checks = {str(path.relative_to(root)): hashlib.sha256(path.read_bytes()).hexdigest()
              for path in root.rglob("*") if path.is_file()}
    dump(root / "manifest.json", dict(files=checks))
    return root, library, config


def test_install_relocate_and_resolve(studio, tmp_path):
    root, dest, config = studio
    report = assets.register(*studio)
    assert assets.register(*studio) == report
    assert report["characters"] == {"squirrel": "character.squirrel", "duck": "character.duck"}
    assert set(report["sounds"]) == {"lift", "lift_2", "lift_3", "accent", "accent_2", "wave"}
    target = tmp_path / "episode-two"
    dest.rename(target)
    assert assets.verify(target, report["digest"]) == report
    light = assets.resolve(target, "lighting.studio", version="1.0.0")
    assert light["path"].is_file() and len(light["lights"]) == 6
    prop = assets.resolve(target, "prop.comb", version="1.0.0")
    assert prop["collection"] == "Comb" and prop["teeth"] == 13
    for role in report["characters"].values():
        record = assets.resolve(target, role, version="1.0.0")
        assert record["rig"]["type"] == "joint_hierarchy"
        assert record["colors"] and record["wool"] and record["actions"] and record["expressions"]
    assert assets.resolve(target, "sound.lift_3", version="1.0.0")["samples"] == 14
    with pytest.raises(ValueError, match="Unknown"):
        assets.resolve(target, "character.squirrel", version="2.0.0")
    with pytest.raises(ValueError, match="Unknown"):
        assets.resolve(target, "character.mouse", version="1.0.0")


def test_versions_publish_to_new_locations(studio, tmp_path):
    root, dest, config = studio
    old = assets.register(*studio)
    spec = json.loads(config.read_text())
    spec["version"] = "1.1.0"
    dump(config, spec)
    with pytest.raises(ValueError, match="digest"):
        assets.register(*studio)
    assert assets.verify(dest) == old
    new = assets.register(root, tmp_path / "v1.1.0", config)
    assert new["digest"] != old["digest"]
    with pytest.raises(ValueError, match="digest"):
        assets.verify(dest, new["digest"])


@pytest.mark.parametrize("item", ["registry.json", "models/CurlyStudio.blend",
                                  "sounds/02_lift.wav", "assets.lock.json"])
def test_drift_rejected(studio, item):
    _, dest, _ = studio
    release = assets.register(*studio)
    path = dest / item
    if item.endswith(".json"):
        doc = json.loads(path.read_text())
        doc["version" if item == "registry.json" else "digest"] = "1.2.0"
        dump(path, doc)
    else:
        path.write_bytes(b"edited")
    with pytest.raises(ValueError):
        assets.verify(dest, release["digest"])


def test_missing_or_redirected_rejected(studio):
    root, dest, _ = studio
    release = assets.register(*studio)
    file = dest / release["model"]
    renamed = file.with_suffix(".copy")
    file.rename(renamed)
    with pytest.raises(ValueError, match="Missing"):
        assets.verify(dest)
    file.symlink_to(root / "assets/CurlyStudio.blend")
    with pytest.raises(ValueError, match="redirected"):
        assets.verify(dest)


def test_bad_snapshot_cannot_publish(studio):
    root, dest, _ = studio
    (root / "assets/sounds/03_accent.wav").write_bytes(b"bad")
    with pytest.raises(ValueError, match="Baseline mismatch"):
        assets.register(*studio)
    assert not dest.exists()


def test_ambiguous_identity_rejected(studio):
    _, _, config = studio
    spec = json.loads(config.read_text())
    spec["characters"]["squirrel"] = "character.duck"
    dump(config, spec)
    with pytest.raises(ValueError, match="Duplicate character"):
        assets.register(*studio)
    config.write_text('{"format":"a","format":"b"}')
    with pytest.raises(ValueError, match="Duplicate"):
        assets.register(*studio)


def test_real_rebind_offline_when_blender_and_library_available(tmp_path):
    """CI without the original binary library still runs all registry tests."""
    out = Path("output/Animation-Studio/Curly-V2")
    model = out / "baseline/Curly-S01E01.blend"
    library = out / "library"
    if not (shutil.which("blender") and model.exists() and library.exists()):
        pytest.skip("Optional integration needs the archived episode and local Blender")
    script = Path(assets.__file__).with_name("asset_probe.py")
    reference = tmp_path / "reference.json"
    report = tmp_path / "probe.json"
    command = ["blender", "-b", "--factory-startup", "--disable-autoexec", "-t", "2"]
    probe = ["--python-exit-code", "3", "-P", str(script), "--"]
    subprocess.run([*command, str(model), *probe, "--output", str(reference)], check=True, timeout=180)
    subprocess.run([*command, *probe, "--output", str(report), "--library", str(library),
                    "--reference", str(reference)], check=True, timeout=180)
    result = json.loads(report.read_text())
    assert result["digest"] == assets.verify(library)["digest"]
    assert result["reference_samples"] >= 20 and result["frames_tested"] >= 270
    assert result["wool_strands"] == 130600 and sum(result["groups"].values()) == 292
    assert max(result["matrix_deltas"].values()) < 1.e-4
    assert result["rejected_edits"] == ["mesh", "material", "wool"]
