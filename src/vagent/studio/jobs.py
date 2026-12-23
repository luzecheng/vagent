"""Studio shot jobs. Only the explicit CLI may opt in to external providers.

Budget units are creator-supplied estimates, not provider invoices. Every paid
submission reserves its estimate permanently. A failed or interrupted remote
request can be queried by key but never submitted twice.
"""
from __future__ import annotations

from contextlib import contextmanager
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from time import time

from ..animation.v2.cache import fingerprint, save
from ..config import PROJECT

# The editable console script starts from .venv/bin. robotfilm lives next
# to src/ and is intentionally loaded only from this checkout, never a project.
if (PROJECT / "robotfilm/__init__.py").is_file() and str(PROJECT) not in sys.path:
    sys.path.insert(0, str(PROJECT))

_MEDIA = {".mp4", ".m4v", ".mov", ".webm", ".mkv"}
_FORMATS = "mov,matroska,webm"
_LOCAL = {"local_clip", "blender", "blender_physics", "procedural", "metal"}
_UNITS = 10**9
_TASKS = {
    "blender": ("Blender · 分镜预演", ["previs"]),
    "metal": ("Metal · 分镜预演", ["previs"]),
    "local_clip": ("本地补镜", ["import", "hybrid"]),
    "procedural": ("本地氛围底图", ["broll"]),
    "blender_physics": ("Blender · 物理补镜", ["broll"]),
    "veo3": ("Veo", ["broll"]), "kling3": ("Kling", ["broll"]),
    "seedance": ("Seedance", ["broll"]), "wan_local": ("Wan HTTP", ["broll"]),
    "reference": ("参考视频适配器", ["hybrid"]),
}


def _adapter() -> Path | None:
    path = Path(os.environ.get("VAGENT_REFERENCE_ADAPTER", ""))
    if path.is_absolute() and path.is_file() and os.access(path, os.X_OK):
        return path
    return None


def _blender() -> str | None:
    from robotfilm.blender_physics_broll import resolve_blender_bin
    return resolve_blender_bin()


def models() -> list[dict]:
    """Discover installed binaries and configured adapters locally. Never ping providers."""
    ff = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))
    blender = bool(_blender())
    configured = {
        "blender": blender, "blender_physics": blender,
        "metal": sys.platform == "darwin" and os.access("/usr/bin/clang++", os.X_OK),
        "local_clip": True, "procedural": True, "reference": bool(_adapter()),
        "veo3": "VEO_API_KEY" in os.environ or "GOOGLE_API_KEY" in os.environ,
        "kling3": "KLING_API_KEY" in os.environ,
        "seedance": "SEEDANCE_API_KEY" in os.environ or "ARK_API_KEY" in os.environ,
        "wan_local": "WAN_LOCAL_URL" in os.environ,
    }
    return [dict(id=key, name=name, tasks=tasks, available=ff and configured[key],
                 remote=key not in _LOCAL) for key, (name, tasks) in _TASKS.items()]


def _digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _inside(project: Path, name: str) -> Path:
    if not isinstance(name, str) or not name or Path(name).is_absolute():
        raise ValueError("Expected a project-relative path")
    path = project
    for part in Path(name).parts:
        if part == ".." or (part.startswith(".") and part != ".vagent-studio"):
            raise ValueError("Invalid project path")
        path /= part
        if path.is_symlink():
            raise ValueError("Symbolic links are not supported in job paths")
    return path


def _file(project, name, extensions):
    path = _inside(project, name)
    if path.suffix.lower() not in extensions or not path.is_file():
        raise ValueError("Missing or unsupported project file")
    return path


def _probe(path: Path) -> dict:
    if path.is_symlink() or not path.is_file():
        raise ValueError("Missing video")
    try:
        raw = subprocess.check_output([
            "ffprobe", "-v", "error", "-protocol_whitelist", "file",
            "-format_whitelist", _FORMATS, "-select_streams", "V:0",
            "-show_entries", "stream=width,height,avg_frame_rate,nb_frames,duration:format=duration",
            "-of", "json", str(path),
        ], timeout=30, stderr=subprocess.DEVNULL)
        info = json.loads(raw)
        track = info["streams"][0]
        num, den = map(int, track["avg_frame_rate"].split("/"))
        duration = float(track.get("duration") or info["format"]["duration"])
        if not 0 < duration <= 86400 or den <= 0 or num <= 0:
            raise ValueError
        return dict(width=track["width"], height=track["height"], fps=num/den,
                    frames=int(track.get("nb_frames") or round(duration*num/den)),
                    duration=duration)
    except (subprocess.SubprocessError, KeyError, ValueError, IndexError, ZeroDivisionError) as exc:
        raise ValueError("Expected a valid local movie with a video stream") from exc


def _integer(n, low, high, label):
    if type(n) is not int or not low <= n <= high:
        raise ValueError(f"{label} must be an integer in {low}–{high}")
    return n


def _metal_plan(project, spec, args, sources):
    from ..animation.metal import driver, scene

    if "blend" in spec or "clay" in spec:
        raise ValueError("Metal 区间预演仅接受本工程 animation.json 分镜")
    path = _file(project, "animation.json", {".json"})
    if path.stat().st_size > 32 * 1024**2:
        raise ValueError("Metal 分镜文件过大")
    raw = path.read_bytes()
    board = scene.validate(json.loads(raw))
    sources.update({"animation.json": hashlib.sha256(raw).hexdigest(), "engine": driver.identity()})
    total = sum(s["frames"] for s in board["shots"])
    first = _integer(spec.get("first", 0), 0, total - 1, "first")
    stop = _integer(spec.get("stop"), first + 1, min(total, first + 3600), "stop")
    fps = _integer(spec.get("fps", board["fps"]), board["fps"], board["fps"], "fps")
    args.update(first=first, stop=stop, fps=fps)
    for key in ("width", "height"):
        args[key] = _integer(spec.get(key, board[key] // 2), 64, 4096, key)


def plan(project: Path, spec: dict) -> dict:
    """Validate and fingerprint an explicit request without creating any files."""
    project = Path(project).resolve(strict=True)
    if not project.is_dir() or not isinstance(spec, dict):
        raise ValueError("Expected a project folder and a job object")
    task = spec.get("task", "broll")
    fields = {"import": {"clip"}, "hybrid": {"reference", "clip", "prompt"},
              "previs": {"blend", "first", "stop", "clay"},
              "broll": {"prompt", "duration", "world_theme"}}
    if not isinstance(task, str) or task not in fields:
        raise ValueError("Expected task import, broll, previs or hybrid")
    if spec.keys() - fields[task] - {"task", "model", "width", "height", "fps", "cost", "async"}:
        raise ValueError("Unsupported job fields")
    if type(spec.get("async", False)) is not bool:
        raise ValueError("async must be boolean")
    model = spec.get("model", "auto")
    if model == "auto":
        model = {"previs": "blender", "import": "local_clip", "broll": "procedural",
                 "hybrid": "local_clip" if spec.get("clip") else "reference"}[task]
    route = next((m for m in models() if m["id"] == model and task in m["tasks"]), None)
    if not route:
        raise ValueError("This model does not support the requested task")
    cost = _integer(spec.get("cost", 0), 0, _UNITS if route["remote"] else 0, "cost")
    args = dict(task=task, model=model)
    sources, media = {}, {}
    if model == "metal":
        _metal_plan(project, spec, args, sources)
    for key in ("clip", "reference", "blend"):
        if key not in spec:
            continue
        path = _file(project, spec[key], {".blend"} if key == "blend" else _MEDIA)
        args[key] = path.relative_to(project).as_posix()
        sources[key] = _digest(path)
        if key != "blend":
            media[key] = _probe(path)
    if ("clip" in spec) != (model == "local_clip"):
        raise ValueError("Use local_clip with a local clip file")
    if task == "hybrid" and "reference" not in media:
        raise ValueError("A hybrid shot needs a reference video")
    if task == "hybrid" and args.get("clip") and sources["reference"] == sources["clip"]:
        raise ValueError("The reference itself cannot be used as its generated result")
    src = media.get("reference") or media.get("clip") or {}
    for key, default, lo, hi in (("fps", 24, 1, 60), ("width", 640, 32, 3840), ("height", 360, 32, 3840)):
        if key in args:
            continue
        value = spec.get(key, round(src.get(key, default)))
        args[key] = _integer(value, lo, hi, key)
    if args["width"] % 2 or args["height"] % 2:
        raise ValueError("Video dimensions must be even")
    if task in ("hybrid", "broll"):
        prompt = spec.get("prompt", "")
        if not isinstance(prompt, str) or len(prompt) > 4000:
            raise ValueError("Expected a short prompt")
        args["prompt"] = prompt.strip()
        if route["remote"] and not args["prompt"]:
            raise ValueError("A prompt is required for external generation")
    if model == "metal":
        frames = args["stop"] - args["first"]
    elif task == "previs":
        if not args.get("blend") or type(spec.get("clay", True)) is not bool:
            raise ValueError("Expected a baked blend file and boolean clay flag")
        first = _integer(spec.get("first", 0), 0, 1_000_000, "first")
        stop = _integer(spec.get("stop"), first + 1, first + 3600, "stop")
        args.update(first=first, stop=stop, clay=spec.get("clay", True))
        frames = stop - first
        for path in sorted(_inside(project, "build").glob("*.pc2")):
            sources[f"build/{path.name}"] = _digest(_file(project, f"build/{path.name}", {".pc2"}))
    elif task == "broll":
        duration = spec.get("duration", 4)
        if type(duration) not in (float, int) or not 2.5 <= duration <= 5:
            raise ValueError("Hero B-roll must be 2.5–5 seconds")
        theme = spec.get("world_theme", "quantum_vault")
        if not isinstance(theme, str) or not re.fullmatch("[a-z_0-9]{1,64}", theme):
            raise ValueError("Invalid world_theme")
        args.update(duration=float(duration), world_theme=theme)
        frames = round(args["fps"] * duration)
    else:
        frames = round(args["fps"] * src["duration"])
    if not 1 <= frames <= 3600 or frames * args["width"] * args["height"] > 2_000_000_000:
        raise ValueError("Use a shorter shot or lower resolution")
    key = fingerprint({"version": 1, "spec": args, "sources": sources})
    return dict(id=key, state="planned", model=model, remote=route["remote"], cost=cost,
                available=route["available"], spec=args, sources=sources, progress=0,
                duration=frames / args["fps"], frames=frames)


def _root(project):
    return _inside(project, ".vagent-studio/jobs")


def _folder(project, key):
    if not isinstance(key, str) or not re.fullmatch("[a-f0-9]{64}", key):
        raise ValueError("Invalid job id")
    return _inside(project, ".vagent-studio/jobs/" + key)


def _load(path):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 8 * 1024**2:
        raise ValueError("Invalid or missing job metadata")
    row = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(row, dict):
        raise ValueError("Invalid job metadata")
    return row


@contextmanager
def _lock(folder, wait=True):
    """The inherited open file description stays locked until the worker exits."""
    folder.mkdir(parents=True, exist_ok=True)
    fd = os.open(folder/"lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | (0 if wait else fcntl.LOCK_NB))
        except BlockingIOError:
            yield None
        else:
            yield fd
    finally:
        os.close(fd)


def _reservations(project: Path) -> dict:
    """Keep accounting independent of optional job history and result files."""
    root = _root(project)
    path = root / "budget.json"
    rows = _load(path) if path.exists() or path.is_symlink() else {}
    total = sum(_integer(v, 1, _UNITS, "cost") for v in rows.values())
    return dict(reserved=total, jobs=rows, unit="estimated credits")


def ledger(project: Path) -> dict:
    """Return project charges and the most recent 50 tasks, including offline jobs."""
    project = Path(project).resolve(strict=True)
    candidates = []
    root = _root(project)
    for folder in root.glob("*"):
        if folder.is_symlink() or not re.fullmatch("[a-f0-9]{64}", folder.name):
            continue
        try:
            row = _load(folder / "job.json")
            if row["id"] == folder.name:
                candidates.append((float(row["updated"]), folder.name))
        except (OSError, KeyError, TypeError, ValueError):
            continue

    # Check worker leases and output digests only for jobs shown in the ledger.
    recent = []
    for _, key in sorted(candidates, reverse=True):
        if len(recent) == 50:
            break
        try:
            row = status(project, key)
            summary = {k: row[k] for k in ("id", "state", "progress", "model", "cost", "updated")}
            summary["updated"] = float(summary["updated"])
            if row["state"] == "done":
                summary["clip"] = row["clip"]
            recent.append(summary)
        except (OSError, KeyError, TypeError, ValueError):
            continue
    return dict(_reservations(project), recent=recent)


def _claim(project, job, budget):
    root = _root(project)
    with _lock(root):
        entries = _reservations(project)
        if job["id"] in entries["jobs"]:
            raise ValueError("This request is already reserved. Do not submit it again")
        if entries["reserved"] + job["cost"] > budget:
            raise ValueError("Project budget would be exceeded")
        entries["jobs"][job["id"]] = job["cost"]
        save(root / "budget.json", entries["jobs"])


def status(project: Path, job_id: str) -> dict:
    project = Path(project).resolve(strict=True)
    folder = _folder(project, job_id)
    row = _load(folder / "job.json")
    if row["id"] != job_id:
        raise ValueError("Job record mismatch")
    if row["state"] == "running":
        with _lock(folder, wait=False) as lock:
            if lock is not None:
                row = _load(folder / "job.json")
                if row["state"] == "running":
                    row["state"] = "uncertain" if row["remote"] else "interrupted"
            elif row["model"] == "metal" and row.get("work"):
                plates = _inside(folder, row["work"] + "/plates")
                completed = sum(1 for _ in plates.glob("??????.json"))
                row["progress"] = max(1, min(95, completed * 95 // row["frames"]))
            elif row["model"] == "blender" and row.get("work"):
                progress = _inside(folder, row["work"] + "/progress")
                try:
                    value = progress.read_text().strip()
                except FileNotFoundError:
                    value = ""
                if value.isdigit():
                    row["progress"] = min(95, int(value) * 95 // row["frames"])
    if row["state"] == "done":
        movie = _inside(folder, "clip.mp4")
        if not movie.is_file() or _digest(movie) != row.get("sha256"):
            row.update(state="failed", error="Output missing or changed")
        else:
            row.update(path=str(movie), clip=movie.relative_to(project).as_posix())
    return row


def _previs(project, args, work, raw):
    save(work / "request.json", args)
    blender = _blender()
    if not blender:
        raise ValueError("Blender unavailable")
    subprocess.run([
        blender, "-b", "--factory-startup", "--offline-mode", "--disable-autoexec",
        str(_file(project, args["blend"], {".blend"})), "-t", "4", "--python-exit-code", "3",
        "-P", str(Path(__file__).with_name("jobs_blender.py")), "--", str(work)
    ], check=True, cwd=work, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL, timeout=1800)
    subprocess.run([
        "ffmpeg", "-v", "error", "-nostdin", "-framerate", str(args["fps"]),
        "-i", str(work/"%06d.jpg"), "-an", "-pix_fmt", "yuv420p", "-c:v", "libx264",
        "-preset", "veryfast", "-movflags", "+faststart", str(raw),
    ], check=True, timeout=180)


def _reference(project, job, raw, recover):
    """A locally installed, trusted adapter must implement keyed submit and read-only status."""
    args = job["spec"]
    adapter = _adapter()
    if not adapter:
        raise ValueError("No reference adapter installed")
    data = dict(operation="status" if recover else "submit", id=job["id"], output=str(raw),
                cost=job["cost"], reference=str(_file(project, args["reference"], _MEDIA)),
                prompt=args["prompt"], width=args["width"], height=args["height"], fps=args["fps"])
    result = subprocess.run([str(adapter)], cwd=raw.parent, input=json.dumps(data).encode(),
                            stderr=subprocess.DEVNULL, stdout=subprocess.DEVNULL, timeout=900)
    if result.returncode == 75:
        return False
    result.check_returncode()
    return True


def _broll(args, raw):
    from robotfilm import broll

    width, height = args["width"], args["height"]
    divisor = math.gcd(width, height)
    req = broll.HeroBrollRequest(
        args["prompt"], broll.HERO_NEGATIVE_PROMPT, args["duration"], width=width,
        height=height, fps=args["fps"], world_theme=args["world_theme"],
        aspect_ratio=f"{width//divisor}:{height//divisor}",
    )
    options = {"use_ffmpeg_fallback": True} if args["model"] == "procedural" else {}
    broll.get_hero_broll_provider(args["model"], **options).generate(req, raw)


def _normalize(source, out, job):
    args = job["spec"]
    w, h = args["width"], args["height"]
    incoming = _probe(source)
    if incoming["duration"] + 1 / incoming["fps"] + 1e-4 < job["duration"]:
        raise ValueError("The supplied result is shorter than the shot")
    vf = (f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},"
          f"setsar=1,fps={args['fps']},tpad=stop_mode=clone:stop_duration=1")
    subprocess.run([
        "ffmpeg", "-v", "error", "-xerror", "-nostdin", "-protocol_whitelist", "file",
        "-format_whitelist", _FORMATS, "-i", str(source), "-map", "0:V:0", "-map", "0:a:0?",
        "-vf", vf, "-t", str(job["duration"]), "-c:v", "libx264", "-pix_fmt", "yuv420p",
        "-preset", "veryfast", "-crf", "18", "-c:a", "aac", "-map_metadata", "-1",
        "-movflags", "+faststart", str(out),
    ], check=True, timeout=300, stderr=subprocess.DEVNULL)


def _run(project, job, recover):
    folder = _folder(project, job["id"])
    args = job["spec"]
    try:
        if plan(project, args)["id"] != job["id"]:
            raise ValueError("Source changed after planning")
        # Never overwrite or delete a previous worker's interrupted files.
        with tempfile.TemporaryDirectory(prefix="render-", dir=folder) as tmp:
            work = Path(tmp)
            raw = work / "source.mp4"
            out = work / "candidate.mp4"
            if job["model"] == "metal":
                from ..animation.metal.pipeline import previs

                save(folder / "job.json", dict(job, work=work.name))
                previs(project, work, out, **{k: args[k] for k in ("first", "stop", "width", "height", "fps")})
            elif job["model"] == "blender":
                save(folder / "job.json", dict(job, work=work.name))
                _previs(project, args, work, out)
            else:
                if job["model"] == "local_clip":
                    raw = _file(project, args["clip"], _MEDIA)
                elif job["model"] == "reference":
                    if not _reference(project, job, raw, recover):
                        job.update(state="pending", progress=30)
                        save(folder / "job.json", job)
                        return job
                    if raw.is_symlink() or _digest(raw) == job["sources"]["reference"]:
                        raise ValueError("The adapter returned the input reference unchanged")
                else:
                    _broll(args, raw)
                job.update(progress=80)
                save(folder / "job.json", job)
                _normalize(raw, out, job)
            info = _probe(out)
            if (info["frames"] != job["frames"] or info["fps"] != args["fps"]
                    or (info["width"], info["height"]) != (args["width"], args["height"])):
                raise ValueError("Unexpected video dimensions or timing")
            if plan(project, args)["id"] != job["id"]:
                raise ValueError("Input changed during rendering")
            job.update(sha256=_digest(out), progress=100, state="done", media=info)
            out.replace(folder / "clip.mp4")
    except Exception as exc:
        # Remote exceptions can contain credentials, signed URLs or provider responses.
        detail = str(exc) if isinstance(exc, ValueError) and not job["remote"] else type(exc).__name__
        if job["model"] == "metal" and isinstance(exc, RuntimeError):
            detail = str(exc)[:400]
        job.update(state="uncertain" if job["remote"] else "failed", error=detail)
    job.update(updated=time())
    save(folder / "job.json", job)
    return status(project, job["id"])


def _dispatch(project, job, lock, asynchronous, recover=False):
    folder = _folder(project, job["id"])
    job.update(state="running", progress=1, updated=time())
    save(folder / "job.json", job)
    if not asynchronous:
        return _run(project, job, recover)
    # Hold the per-job lease across process startup, including after a CLI exits.
    worker = subprocess.Popen(
        [sys.executable, "-B", "-m", __name__, str(lock)], cwd=PROJECT,
        stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        start_new_session=True, pass_fds=(lock,))
    worker.stdin.write(json.dumps([str(project), job["id"]]).encode())
    worker.stdin.close()
    threading.Thread(target=worker.wait, daemon=True).start()
    return job


def _authorize(job, allow_remote, budget):
    if not job["available"]:
        if job["model"] == "metal":
            raise ValueError("本地 Metal 预演需要 macOS、Metal GPU、Xcode 命令行工具和 FFmpeg")
        raise ValueError("Model not configured or required executable unavailable")
    if job["remote"]:
        if allow_remote is not True or job["cost"] < 1:
            raise ValueError("External jobs need explicit CLI approval, positive cost and budget")
        _integer(budget, 1, _UNITS, "budget")


def submit(project: Path, spec: dict, *, allow_remote=False, budget=0) -> dict:
    project = Path(project).resolve(strict=True)
    job = plan(project, spec)
    folder = _folder(project, job["id"])
    _authorize(job, allow_remote, budget)
    if spec.get("async") and (folder / "job.json").is_file():
        return status(project, job["id"])
    with _lock(folder) as lock:
        if not (folder / "job.json").exists():
            if job["remote"]:
                _claim(project, job, budget)
            return _dispatch(project, job, lock, spec.get("async", False))
    # A duplicate submitter's own lock must not look like an active worker.
    return status(project, job["id"])


def resume(project: Path, job_id: str, *, allow_remote=False, budget=0) -> dict:
    """Recompute interrupted local jobs. Only query the external reference provider."""
    project = Path(project).resolve(strict=True)
    current = status(project, job_id)
    if current["state"] in ("running", "done"):
        return current
    folder = _folder(project, job_id)
    with _lock(folder) as lock:
        row = _load(folder / "job.json")
        if row["state"] == "done" and status(project, job_id)["state"] == "done":
            return status(project, job_id)
        job = plan(project, {**row["spec"], "cost": row["cost"]})
        if job["id"] != job_id:
            raise ValueError("Job inputs have changed")
        _authorize(job, allow_remote, budget)
        if job["remote"]:
            billed = _reservations(project)
            if job["model"] != "reference":
                raise ValueError("Check the provider and import the result. Resubmission is blocked")
            if billed["jobs"].get(job_id) != job["cost"] or billed["reserved"] > budget:
                raise ValueError("Missing reservation or insufficient project budget")
        return _dispatch(project, job, lock, False, recover=True)


def _worker():
    # Only a submitter that already holds the inherited lease can launch this worker.
    if len(sys.argv) != 2:
        raise SystemExit("Use the studio submit command")
    project, key = json.load(sys.stdin)
    root = Path(project).resolve(strict=True)
    folder = _folder(root, key)
    if not os.path.samestat(os.fstat(int(sys.argv[1])), (folder / "lock").lstat()):
        raise ValueError("Worker lease does not match this job")
    item = _load(folder / "job.json")
    expected = plan(root, {**item["spec"], "cost": item["cost"]})
    if (item["id"] != key or item["state"] != "running" or
            any(item[k] != expected[k] for k in ("id", "model", "remote", "spec", "sources", "frames"))):
        raise ValueError("Invalid queued job")
    if item["remote"] and _reservations(root)["jobs"].get(key) != item["cost"]:
        raise ValueError("Missing budget reservation")
    _run(root, item, False)


if __name__ == "__main__":
    _worker()
