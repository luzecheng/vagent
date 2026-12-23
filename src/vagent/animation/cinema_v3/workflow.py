"""Local-only Cinema V3 workflow, with independent bake, render and finishing caches."""
from __future__ import annotations

from contextlib import contextmanager
import fcntl
import json
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from time import time_ns

from ..v2.assets import verify as verify_assets
from ..v2.cache import digest, fingerprint, save
from .project import DEFAULT_LIBRARY, HERE, PHASES, REPO, TEMPLATE, Recipe, read
from .quality import check_movie, check_rig


def _json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def _engine(log, script, args, *, blend=None):
    command = ["blender", "-b", "--factory-startup", "--disable-autoexec"]
    if blend:
        command.append(str(blend))
    command.extend(["-t", "8", "--python-exit-code", "1", "-P", str(HERE/script), "--"])
    with log.open("ab") as stream:
        job = subprocess.run([*command, *map(str,args)], cwd=REPO, stdout=stream, stderr=subprocess.STDOUT)
    if job.returncode:
        raise RuntimeError(f"Blender exited with {job.returncode}. See {log}")


def _remember(root, board):
    """Only called after a successful new bake and a read-back of the saved rig."""
    q = check_rig(root, board)
    receipt = dict(scene_key=board.scene_key(), blend=digest(root/"AfterRain.blend"),
                   contacts=digest(root/"build/contacts.json"), **q)
    save(root/"build/bake.json", receipt)
    return receipt


def _current(root, board):
    path = root/"build/bake.json"
    blend = root/"AfterRain.blend"
    if not path.exists() or not blend.exists():
        return None
    log = _json(path)
    if digest(blend) != log["blend"]:
        raise ValueError("The .blend was edited. Keep that edition and bake into a new folder.")
    if log["scene_key"] != board.scene_key():
        return None
    if digest(root/"build/contacts.json") != log["contacts"]:
        raise ValueError("Contact evidence changed. Run cinema --phase bake to regenerate.")
    return log


def _bake(root, board, library):
    verify_assets(library,board.asset_lock)
    build = root/"build"
    blend = root/"AfterRain.blend"
    if blend.exists():
        meta = build/"bake.json"
        if not meta.exists() or _json(meta)["blend"] != digest(blend):
            raise ValueError("Preserve the unregistered Blender file and use a fresh Cinema folder")
    with TemporaryDirectory(dir=build, prefix=".scene-") as tmp:
        stage = Path(tmp)
        save(stage/"animation.json", board.model_dump())
        poses = stage/"build/poses"
        _engine(build/"bake.log","blender_job.py",
                [stage,library,poses,board.width,board.samples,"bake"])
        _engine(build/"measure.log","measure.py",[stage/"build/contacts.json"],
                blend=stage/"AfterRain.blend")
        checked = _remember(stage, board)
        if blend.exists():
            archive = build/"archive"/str(time_ns())
            archive.mkdir(parents=True)
            for old in (blend, build/"poses", build/"contacts.json", build/"bake.json"):
                if old.exists():
                    old.rename(archive/old.name)
        if (build/"poses").exists():
            raise ValueError("Unregistered poses found, use a new folder")
        for item in ("build/poses","build/contacts.json","AfterRain.blend","build/bake.json"):
            (stage/item).replace(root/item)
    return checked


def _render_key(board, receipt, preview):
    width,samples = (384,1) if preview else (board.width,board.samples)
    return dict(blend=receipt["blend"], width=width, samples=samples, count=board.frames,
                shutter=0 if preview else board.camera.shutter, playback=digest(HERE/"playback.py"))


def _frames(root, board, receipt, preview=False, *, allow_render=True):
    build = root/"build"
    frames = build/("preview_frames" if preview else "frames")
    key = _render_key(board, receipt, preview)
    record = frames/"manifest.json"
    if not record.exists() or _json(record)!=key:
        if not allow_render:
            raise ValueError("No matching frame cache for this scene. Run render first.")
        if frames.exists():
            archive = build/"archive"/str(time_ns())
            archive.mkdir(parents=True)
            frames.rename(archive/frames.name)
        save(record,key)
    def valid(i):
        file = frames/f"f{i:04}.jpg"
        sha = file.with_suffix(".sha256")
        return (not file.is_symlink() and file.is_file() and sha.is_file()
                and sha.read_text().strip()==digest(file))
    if not all(valid(i) for i in range(board.frames)):
        if not allow_render:
            raise ValueError("Incomplete or modified frame cache. Run render to repair it.")
        _engine(build/("preview.log" if preview else "production.log"),"playback.py",
                [frames,key["width"],key["samples"],"still" if preview else "blur"],
                blend=root/"AfterRain.blend")
        if not all(valid(i) for i in range(board.frames)):
            raise RuntimeError("Frame cache still incomplete after rendering")
    return frames


def _publish(root, board, frames, preview):
    from .delivery import deliver
    from .screening import write_page
    from ..viewer import library as refresh
    build = root/"build"
    # Stage the *whole* delivery. An invalid audio sync, freeze or frame count
    # must not overwrite a playable episode or its poster.
    with TemporaryDirectory(dir=build, prefix=".cut-") as tmp:
        stage = Path(tmp)
        report = deliver(stage, frames, board.model_dump(), preview=preview)
        wave = stage/"build"/("preview_mix.wav" if preview else "mix.wav")
        result = check_movie(root,board,stage/report["file"],wave,report["sha256"])
        report.update(result, renderer="Blender Cycles CPU", samples=1 if preview else board.samples,
                      mix_sha256=digest(wave), timeline=fingerprint(board.model_dump()),
                      project_sha256=digest(root/"AfterRain.blend"))
        if not preview:
            from ...qa.motion_review import write_checks

            write_checks(root, board.model_dump(mode="json"), movie=stage/report["file"], candidate=report["file"])
        save(stage/("build/preview_review.json" if preview else "review.json"),report)
        for path in list((stage/"build").iterdir())+[stage/"shots.jpg",stage/"review.json",stage/report["file"]]:
            if path.is_file():
                path.replace(root/path.relative_to(stage))
    if preview:
        write_page(root,board,report,filename="preview.html")
    # Rechecking a preview must leave a published screening room and poster intact.
    if not preview or not (root/"rendered.json").is_file():
        save(build/"board.json",board.model_dump())
        if preview:
            shutil.copyfile(build/"preview_frame-0001.jpg",build/"frame-0001.jpg")
        else:
            save(root/"rendered.json",board.model_dump())
        write_page(root,board,report)
    if root.parent.name=="Animation-Studio":
        refresh(root.parent)
    return root/report["file"]


def verify(root: Path):
    """Re-check a shipped MP4 independently of the Blender executable or render cache."""
    from .delivery import _verify
    delivered = _json(root/"rendered.json")
    board = Recipe.model_validate(delivered)
    report = _json(root/"review.json")
    movie, wave = root/"animation_zh.mp4", root/"build/mix.wav"
    if report["timeline"]!=fingerprint(delivered) or digest(wave)!=report["mix_sha256"]:
        raise ValueError("Timeline or audio mix differs from the verified delivery")
    if digest(root/"AfterRain.blend")!=report["project_sha256"]:
        raise ValueError("The current .blend no longer matches this export")
    _verify(movie,(board.width,board.height),board.frames,board.fps)
    evidence = check_movie(root,board,movie,wave,report["sha256"])
    if evidence["rig"] != report["rig"] or evidence["scene"] != report["scene"]:
        raise ValueError("Rig evidence changed since delivery")
    return root/"review.json"


@contextmanager
def _lock(root):
    path = root/"build"
    path.mkdir(parents=True,exist_ok=True)
    with (path/".cinema.lock").open("a") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RuntimeError(f"Another process is producing {root}") from exc
        yield


def run(folder, phase, *, library=None):
    if phase not in PHASES:
        raise ValueError(f"Unknown Cinema phase {phase}")
    root = Path(folder).resolve()
    from ...qa.motion_review import prepare, check_project

    path = root/"animation.json"
    if phase != "init" and path.is_file():
        settings = _json(path)
        from ..series import FORMAT, PRODUCTION, cinema_edit

        if not isinstance(settings, dict):
            raise ValueError("Expected a Cinema storyboard")
        edit = cinema_edit(root, settings)
        fixed = None
        if edit.get("format") == FORMAT:
            if edit.get("production") == PRODUCTION:
                if phase not in ("preview", "render"):
                    raise ValueError("Use animation direction / preview / render for a series project")
                from ..series_render import produce

                return produce(root, edit, preview=phase == "preview")
            # The fixed episodes have their own rig, timeline and publishing logic.
            # Early E02 boards predate the episode field.
            if edit is not settings or edit.get("series") not in (None, "卷卷照相馆"):
                raise ValueError("独立导演工程，请使用本集制作说明，不能调用卷卷的固定剧集。")
            ep, production = edit.get("episode"), edit.get("production")
            if production is None and ep in (None, 2):
                from ..cinema_ep2.story import plan
                from ..cinema_ep2.workflow import run as fixed
            elif production == "cinema-3.1" and ep == 3:
                from ..cinema_ep3.story import plan
                from ..cinema_ep3.workflow import run as fixed
            elif production == "cinema-3.1" and ep == 4:
                from ..cinema_ep4.story import plan
                from ..cinema_ep4.workflow import run as fixed
            else:
                raise ValueError("独立导演工程，请按本集制作说明操作。新集请用 animation series。")
            rows = edit.get("shots")
            if (not isinstance(rows, list) or not all(isinstance(s, dict) for s in rows)
                    or [s.get("id") for s in rows] != [s["id"] for s in plan()["shots"]]):
                raise ValueError("Unknown Cinema episode. Use animation series for a new project.")
        if phase in ("verify", "pack") and (root / "motion_plan.json").is_file():
            check_project(root, strict=True)
        elif phase not in ("verify", "pack"):
            prepare(root, settings)
        if fixed:
            return fixed(root, phase, library=library) if production else fixed(root, phase)
    if phase=="init":
        if root.exists() and any(root.iterdir()):
            raise ValueError("Use an empty directory for a new project")
        root.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(TEMPLATE, path)
        prepare(root)
        return path
    if phase=="verify":
        with _lock(root):
            return verify(root)
    board = read(path)
    with _lock(root):
        if phase=="pack":
            from .archive import package
            verify(root)
            if board != read(root/"rendered.json"):
                raise ValueError("Unpublished edits. Render or compose before packing.")
            receipt = _current(root,board)
            if not receipt:
                raise ValueError("Scene changed since delivery. Render before packing.")
            _frames(root,board,receipt,allow_render=False)
            return package(root, board, Path(library).resolve() if library else DEFAULT_LIBRARY)
        current = _current(root,board) if phase!="bake" else None
        if not current:
            if phase=="compose":
                raise ValueError("Scene changed. Render before composing.")
            source = Path(library).resolve() if library else DEFAULT_LIBRARY
            current = _bake(root,board,source)
        from ...qa.v2.prop_preflight import gate
        gate(root, _json(path), "AfterRain.blend", preview=phase == "preview")
        if phase=="bake":
            return root/"AfterRain.blend"
        preview = phase=="preview"
        frames = _frames(root, board, current, preview, allow_render=phase!="compose")
        return _publish(root,board,frames,preview)
