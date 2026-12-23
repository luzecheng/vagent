"""Local action episode production with scene-locked plates and independent regrading."""

from __future__ import annotations
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_STORED
from math import isfinite
import hashlib
import subprocess
from ..cinema_v3.workflow import _lock, DEFAULT_LIBRARY
from ..cinema_ep2.publish import read, film_key
from ..cinema_ep2.screening import ScreenBoard
from ..v2.cache import digest, save, fingerprint
from ..cinema_v31.motion import Stride
from .story import plan
from .checks import check, performance
from .publish import publish

HERE = Path(__file__).resolve().parent
WORKER = HERE.parent / "cinema_ep2/play.py"
MASTER = "Quickstep.blend"


def board_at(root):
    doc = read(root / "animation.json")
    ScreenBoard.model_validate(doc)
    base = plan()
    if film_key({**doc, "action": base["action"]}) != film_key(base):
        raise ValueError("Use the original episode cut and format")
    action = doc.get("action", {})
    if not isinstance(action, dict) or set(action) != set(base["action"]):
        raise ValueError("Incomplete action settings")
    for group in ("stride", "bounce"):
        if not isinstance(action[group], dict) or set(action[group]) != set(base["action"][group]):
            raise ValueError("Invalid controls for " + group)
    limits = dict(
        shake=(0, 2),
        follow=(0, 0.4),
        scatter=(0, 200),
        restitution=(0.82, 1.02),
        friction=(0, 0.1),
        gravity=(3, 3.35),
        lag=(0, 0.4),
        step=(0.18, 0.25),
        lift=(0.035, 0.155),
        stance=(0.52, 0.9),
        period=(1 / 6, 1 / 6),
    )
    flat = {**action, **action["stride"], **action["bounce"]}
    for key, (lo, hi) in limits.items():
        val = flat[key]
        if type(val) not in (int, float) or not isfinite(val) or not lo <= val <= hi:
            raise ValueError(f"{key} must be in [{lo}, {hi}]")
    if type(flat["scatter"]) is not int:
        raise ValueError("Expected integer scatter")
    Stride(**action["stride"])
    grade = doc.get("grade")
    if not isinstance(grade, dict) or not set(grade) <= set(base["grade"]) | {"tracking", "enabled"}:
        raise ValueError("Unexpected colour controls")
    for key, value in grade.items():
        if key == "enabled" and isinstance(value, bool):
            continue
        if (
            type(value) not in (int, float)
            or not isfinite(value)
            or value < 0
            or value > (2147483647 if key == "seed" else 60 if key == "fps" else 2)
        ):
            raise ValueError("Invalid grade setting " + key)
        if key == "seed" and type(value) is not int:
            raise ValueError("Expected an integer grade seed")
    return doc


def take(root, board):
    return {k: digest(root / k) for k in (MASTER, "build/poses.json", "build/readback.json")} | {
        "worker": digest(WORKER),
        "scene_key": film_key(board),
    }


def validate(root, board):
    if read(root / "build/take.json") != take(root, board):
        raise ValueError("The baked scene, action parameters or worker changed. Use a fresh project.")


def blender(log, script, args, blend=None):
    cmd = ["blender", "-b", "--factory-startup", "--disable-autoexec"]
    if blend:
        cmd.append(str(blend))
    cmd += ["-t", "8", "--python-exit-code", "1", "-P", str(script), "--", *map(str, args)]
    with log.open("ab") as stream:
        subprocess.run(cmd, stdout=stream, stderr=subprocess.STDOUT, check=True)


def bake(root, board, library):
    build = root / "build"
    if (root / MASTER).exists():
        validate(root, board)
        return root / MASTER
    if any((build / key).exists() for key in ("take.json", "frames", "rush")):
        raise ValueError("Use a new folder or restore the original blend")
    with TemporaryDirectory(dir=build) as name:
        stage = Path(name)
        save(stage / "animation.json", board)
        (stage / "build").mkdir()
        blender(
            build / "bake.log",
            HERE / "unit.py",
            [stage, library or DEFAULT_LIBRARY, "bake", root / "library/Mo"],
        )
        blender(build / "check.log", HERE / "readback.py", [stage], stage / MASTER)
        performance(read(stage / "build/poses.json"), read(stage / "build/readback.json"))
        blender(
            build / "floor.log",
            HERE.parent / "cinema_v31/support.py",
            [stage / "build/support.json"],
            stage / MASTER,
        )
        if read(stage / "build/support.json"):
            save(build / "floor_warnings.json", read(stage / "build/support.json"))
            raise ValueError("Mesh below the ground. Review build/floor_warnings.json before rendering.")
        save(stage / "build/take.json", take(stage, board))
        for key in (
            "build/poses.json",
            "build/readback.json",
            "build/support.json",
            "build/take.json",
            MASTER,
        ):
            (stage / key).replace(root / key)
    return root / MASTER


def verify(root, board):
    validate(root, board)
    report = read(root / "review.json")
    if board != read(root / "rendered.json") or report["board_key"] != fingerprint(board):
        raise ValueError("Recompose the current board before verification")
    fresh = check(root, board, root / "animation_zh.mp4", False)
    if fresh != report:
        raise ValueError("Delivery evidence changed")
    return root / "review.json"


def package(root, board):
    from ..publishing import write_notes

    files = [
        "animation_zh.mp4",
        write_notes(root).name,
        "animation.json",
        "rendered.json",
        "script_zh.txt",
        MASTER,
        "studio.html",
        "shots.jpg",
        "review.json",
        "strongman.jpg",
        "smile.jpg",
        "portrait.jpg",
        "build/cover.jpg",
        "build/frame-0001.jpg",
        "build/board.json",
        "build/poses.json",
        "build/readback.json",
        "build/take.json",
        "build/mix.wav",
        "build/sound.json",
        "build/support.json",
        "build/timing.json",
    ]
    files += ["build/thumbs/" + shot["id"] + ".jpg" for shot in board["shots"]]
    files += [
        f
        for f in ("制作说明.md", "action_23s.mp4", "build/tests.txt", "build/retake.json")
        if (root / f).is_file()
    ]
    if (root / "library/Mo").is_dir():
        files.extend(["library/Mo/Mo.blend", "library/Mo/character.json"])
    if (root / "action_23s.mp4").is_file():
        clip = read(root / "build/action_23s.json")
        if clip["sha256"] != digest(root / "action_23s.mp4") or clip["board"] != fingerprint(board):
            raise ValueError("Rebuild the excerpt before packing the current edit")
        files.append("build/action_23s.json")
    from ...qa.v2.prop_preflight import archive_files
    files.extend(archive_files(root))
    paths = {key: root / key for key in files}
    if "build/interaction_preflight.json" in paths and "interaction_plan.json" not in paths:
        paths["interaction_plan.json"] = HERE / "interaction_plan.json"
    for module in [HERE, HERE.parent / "cinema_v31"]:
        for file in sorted(module.glob("*.py")):
            paths["source/" + module.name + "/" + file.name] = file
    for item in ("play", "music", "screening", "finish2", "publish"):
        paths["source/cinema_ep2/" + item + ".py"] = WORKER.with_name(item + ".py")
    target = root / "Curly-S01E03-Cinema.zip"
    with TemporaryDirectory(dir=root / "build") as tmp:
        archive = Path(tmp) / "deliver.zip"
        hashes = {}
        with ZipFile(archive, "w", ZIP_STORED) as z:
            for key, file in paths.items():
                if file.resolve() != file or not file.is_file():
                    raise ValueError("Unexpected path " + key)
                hashes[key] = digest(file)
                z.write(file, "Quickstep/" + key)
            z.writestr("Quickstep/SHA256SUMS", "".join(v + "  " + k + "\n" for k, v in hashes.items()))
        with ZipFile(archive) as z:
            for key, value in hashes.items():
                if hashlib.sha256(z.read("Quickstep/" + key)).hexdigest() != value:
                    raise ValueError(key)
        archive.replace(target)
    return target


def run(folder, phase, library=None):
    from ...qa.v2.prop_preflight import gate

    root = Path(folder).resolve()
    with _lock(root):
        board = board_at(root)
        if phase in ("verify", "pack"):
            checked = verify(root, board)
            return package(root, board) if phase == "pack" else checked
        if phase not in ("bake", "preview", "render", "compose"):
            raise ValueError("Unsupported action episode phase")
        if phase != "compose":
            blend = bake(root, board, library)
            if phase == "bake":
                gate(root, board, MASTER)
                return blend
        validate(root, board)
        gate(root, board, MASTER, preview=phase == "preview")
        build = root / "build"
        if not (build / "mix.wav").exists() or not (build / "sound.json").exists():
            from .music import build as compose_audio

            compose_audio(root)
        preview = phase == "preview"
        if phase != "compose":
            width, samples, step = (384, 1, 3) if preview else (1280, board["samples"], 1)
            cache = build / ("rush" if preview else "frames")
            blender(
                cache.with_suffix(".log"),
                WORKER,
                [cache, width, samples, "cpu", f"0:1440:{step}"],
                root / MASTER,
            )
        return publish(root, board, preview)
