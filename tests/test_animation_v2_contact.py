"""Exercise the real Cycles comb/duck assets and the independent geometry sampler."""
import json
from math import dist
from pathlib import Path
import shutil
import subprocess

import pytest

from vagent.animation.v2 import assets


@pytest.fixture(scope="module")
def observed(tmp_path_factory):
    library = Path("output/Animation-Studio/Curly-V2/library")
    if not shutil.which("blender") or not (library / "assets.lock.json").exists():
        pytest.skip("Contact integration requires the registered Curly library and Blender")
    path = tmp_path_factory.mktemp("contact") / "probe.json"
    script = Path(assets.__file__).with_name("contact_probe.py")
    subprocess.run(["blender", "-b", "--factory-startup", "--disable-autoexec", "-t", "3",
                    "--python-exit-code", "3", "-P", str(script), "--", str(library), str(path)],
                   check=True, timeout=240)
    return json.loads(path.read_text())


def test_actual_geometry_on_every_stroke_frame(observed):
    trials = observed["trials"]
    assert set(trials) == {"full", "first", "second", "lean_left", "lean_right", "neutral"}
    assert len(trials["first"]) == 33 and len(trials["second"]) == 36
    assert (trials["first"][0]["amount"], trials["first"][-1]["amount"]) == (1., .38)
    assert (trials["second"][0]["amount"], trials["second"][-1]["amount"]) == (.5, .05)
    for name, rows in trials.items():
        assert len(rows) >= 30
        for row in rows:
            assert row["head_teeth"] == 0, (name, row)
            assert row["vane_teeth"] >= 1, (name, row)
            assert row["feather_teeth"] >= 1, (name, row)
            assert row["tooth_axis_mm"] < 1.5, (name, row)
            assert row["wrist_mm"] < .001, (name, row)


def test_palm_reaches_without_teleporting(observed):
    rows = observed["trials"]["full"]
    start = rows[0]["target"]
    end = rows[-1]["target"]
    assert start[2] - end[2] > .090
    assert end[0] - start[0] > .030
    for a, b in zip(rows, rows[1:]):
        assert dist(a["target"], b["target"]) < .010
        assert dist(a["angles"], b["angles"]) < .025
    assert observed["repeat_frames"] == 3


def test_reject_nonfinite_and_out_of_range_targets(observed):
    assert observed["invalid_inputs"] == 5
