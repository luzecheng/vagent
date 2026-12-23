"""Animation Studio route for the local episode. Preview and master share one take."""

from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_STORED
from math import isfinite
import hashlib
from ..cinema_v3.workflow import _lock, DEFAULT_LIBRARY
from ..cinema_ep2.publish import read, film_key
from ..cinema_ep2.screening import ScreenBoard
from ..cinema_ep3.workflow import blender
from ..v2.cache import save, digest, fingerprint
from .story import plan
from .checks import check, performance
from .publish import publish

HERE = Path(__file__).resolve().parent
WORKER = HERE.parent / "cinema_ep2/play.py"
MASTER = "Wink.blend"


def board_at(root):
    doc = read(root / "animation.json")
    ScreenBoard.model_validate(doc)
    base = plan()
    if film_key(doc) != film_key(base):
        raise ValueError("The camera and cast use a fixed cut. Restore the original shot clock.")
    grade = doc.get("grade")
    if not isinstance(grade, dict) or set(grade) - set(base["grade"]) - {"tracking", "enabled"}:
        raise ValueError("Unexpected grade settings")
    for key, value in grade.items():
        if key == "enabled" and isinstance(value, bool):
            continue
        hi = 2147483647 if key == "seed" else 60 if key == "fps" else 2
        if type(value) not in (float, int) or not isfinite(value) or not 0 <= value <= hi:
            raise ValueError("Invalid grade setting " + key)
        if key == "seed" and type(value) is not int:
            raise ValueError("Invalid grain seed")
    return doc


def take(root, board):
    return {
        key: digest(root / key)
        for key in [MASTER, "build/poses.json", "build/readback.json", "build/support.json"]
    } | dict(worker=digest(WORKER), pickup=digest(HERE / "pickup.py"), scene_key=film_key(board))


def validate(root, board):
    if read(root / "build/take.json") != take(root, board):
        raise ValueError("Scene, measurements or render worker changed. Use a fresh project for a new take.")


def bake(root, board, library):
    build = root / "build"
    if (root / MASTER).exists():
        validate(root, board)
        return root / MASTER
    if any((build / key).exists() for key in ("take.json", "frames", "rush")):
        raise ValueError("Use a new project or restore the original scene")
    with TemporaryDirectory(dir=build) as name:
        stage = Path(name)
        save(stage / "animation.json", board)
        (stage / "build").mkdir()
        blender(build / "bake.log", HERE / "unit.py", [stage, library or DEFAULT_LIBRARY, "bake"])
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
            raise ValueError("Inspect floor_warnings.json before rendering")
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


def require_preview(root, board):
    review = read(root / "build/preview_review.json")
    if not review.get("preview") or review.get("video_sha256") != digest(root / "preview.mp4"):
        raise ValueError("Missing or stale animatic. Run the preview phase.")
    if review["source_sha256"] != digest(root / MASTER) or review["audio_hash"] != digest(
        root / "build/mix.wav"
    ):
        raise ValueError("Preview this scene and track together before rendering.")
    if film_key(read(root / "build/preview_board.json")) != film_key(board):
        raise ValueError("Timing changed after preview")


def verify(root, board):
    validate(root, board)
    require_preview(root, board)
    report = read(root / "review.json")
    if board != read(root / "rendered.json") or report["board_key"] != fingerprint(board):
        raise ValueError("Recompose the current board before verification")
    if check(root, board, root / "animation_zh.mp4", False) != report:
        raise ValueError("Edited deliverable or stale evidence")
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
        "left.jpg",
        "right.jpg",
        "portrait.jpg",
        "flight.jpg",
        "preview.html",
        "preview.mp4",
        "build/preview_board.json",
        "build/preview_shots.jpg",
        "build/preview_cover.jpg",
        "build/preview_review.json",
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
        k
        for k in [
            "制作说明.md",
            "finale_11s.mp4",
            "build/tests.txt",
            "节奏复核.md",
            "build/preview_finale.jpg",
            "build/master_finale.jpg",
            "build/master_motion.jpg",
            "build/ending-sync.json",
            "build/finale_11s.json",
            "build/retake.json",
            "library/Hulu/Hulu.blend",
            "library/Hulu/character.json",
        ]
        if (root / k).is_file()
    ]
    if (root / "finale_11s.mp4").is_file():
        clip = read(root / "build/finale_11s.json")
        if clip["sha256"] != digest(root / "finale_11s.mp4") or clip["board"] != fingerprint(board):
            raise ValueError("Rebuild the excerpt before packing the current edit")
    from ...qa.v2.prop_preflight import archive_files
    files.extend(archive_files(root))
    paths = {key: root / key for key in files}
    for module in [HERE, HERE.parent / "cinema_v31"]:
        for file in sorted(module.glob("*.py")):
            paths["source/" + module.name + "/" + file.name] = file
    for name in [
        "cinema_ep3/salon",
        "cinema_ep3/music",
        "cinema_ep3/finish",
        "cinema_ep2/play",
        "cinema_ep2/finish2",
        "cinema_ep2/screening",
        "cinema_ep2/music",
        "cinema_ep2/publish",
    ]:
        paths["source/" + name + ".py"] = HERE.parent / (name + ".py")
    target = root / "Curly-S01E04-Cinema.zip"
    with TemporaryDirectory(dir=root / "build") as tmp:
        archive = Path(tmp) / "film.zip"
        hashes = {}
        with ZipFile(archive, "w", ZIP_STORED) as z:
            for key, file in paths.items():
                if file.resolve() != file or not file.is_file():
                    raise ValueError("Unexpected path " + key)
                hashes[key] = digest(file)
                z.write(file, "Wink/" + key)
            z.writestr("Wink/SHA256SUMS", "".join(v + "  " + k + "\n" for k, v in hashes.items()))
        with ZipFile(archive) as z:
            for key, value in hashes.items():
                if hashlib.sha256(z.read("Wink/" + key)).hexdigest() != value:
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
            raise ValueError("Unsupported episode phase")
        if phase != "compose":
            blend = bake(root, board, library)
            if phase == "bake":
                gate(root, board, MASTER)
                return blend
        validate(root, board)
        gate(root, board, MASTER, preview=phase == "preview")
        build = root / "build"
        if not (build / "mix.wav").exists() or not (build / "sound.json").exists():
            from .music import build as mix

            mix(root)
        preview = phase == "preview"
        if not preview:
            require_preview(root, board)
        if phase != "compose":
            width, samples = (384, 1) if preview else (1280, board["samples"])
            cache = build / ("rush" if preview else "frames")
            blender(
                cache.with_suffix(".log"),
                WORKER,
                [cache, width, samples, "cpu", "1176:1440", "0:1176:3" if preview else "0:1176"],
                root / MASTER,
            )
            insert = cache.with_name(cache.name + "_insert")
            blender(
                insert.with_suffix(".log"),
                HERE / "pickup.py",
                [insert, width, samples, "cpu", "1365:1383"],
                root / MASTER,
            )
        return publish(root, board, preview)
