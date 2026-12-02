"""Keep a CosyVoice interpreter warm across local CLI calls, then exit on idle.

The client holds the turn lock until it has its own reply. The server inherits
the owner lock at launch, including during model import. No network is used.
"""
from __future__ import annotations

from datetime import datetime
import fcntl
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import threading
import time


def claim(handle):
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except BlockingIOError:
        return False


def write_json(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def worker_root(python: Path | str, worker: Path | str, model: str) -> Path:
    worker = Path(worker)
    key = hashlib.sha256(repr((
        str(Path(python)),
        str(worker),
        worker.stat().st_mtime_ns,
        model,
        os.getenv("VAGENT_COSYVOICE_DEVICE", "cpu"),
        os.getenv("VAGENT_COSYVOICE_THREADS", "4"),
        Path(__file__).stat().st_mtime_ns,
    )).encode()).hexdigest()[:24]
    return worker.parent.parent / ".cache" / "voice-workers" / key


def status(python: Path | str, worker: Path | str, model: str = "cosyvoice2") -> dict:
    """Return live status of the resident warm worker without starting a new one."""
    root = worker_root(python, worker, model)
    meta_path = root / "worker.json"
    owner_path = root / "owner"
    running = False
    if owner_path.exists():
        with owner_path.open("a") as live:
            running = not claim(live)
    meta: dict = {}
    if meta_path.exists():
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            meta = {}
    return {
        "running": running,
        "root": str(root),
        "model": model,
        "device": os.getenv("VAGENT_COSYVOICE_DEVICE", "cpu"),
        **meta,
    }


def stop(python: Path | str, worker: Path | str, model: str = "cosyvoice2", timeout: float = 5.0) -> bool:
    """Stop the resident warm worker if running. Returns True if a running worker was stopped."""
    info = status(python, worker, model)
    if not info.get("running"):
        return False
    pid = info.get("pid")
    if not isinstance(pid, int) or pid <= 0:
        return False
    try:
        os.kill(pid, signal.SIGTERM)
    except ProcessLookupError:
        return False
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if not status(python, worker, model).get("running"):
            return True
        time.sleep(0.05)
    try:
        os.kill(pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    return True


def exchange(python, worker, log, model, payload, timeout, idle):
    worker = Path(worker)
    log = Path(log)
    root = worker_root(python, worker, model)
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    log.parent.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + timeout
    with (root / "turn").open("a") as turn, (root / "owner").open("a") as owner:
        while not claim(turn):
            if time.monotonic() >= deadline:
                raise TimeoutError("Timed out waiting for the active CosyVoice request")
            time.sleep(0.05)
        with tempfile.TemporaryDirectory(prefix="job-", dir=root) as tmp:
            job = Path(tmp)
            # Each client gets its full synthesis budget after acquiring the queue.
            deadline = time.monotonic() + timeout
            write_json(job / "request", {"deadline": deadline, "payload": payload})
            proc = None
            if claim(owner):
                with log.open("a") as err:
                    proc = subprocess.Popen([str(python), __file__, str(worker), str(root),
                                             str(owner.fileno()), str(idle), str(model)],
                                            pass_fds=(owner.fileno(),),
                                            stdin=subprocess.DEVNULL, stdout=err, stderr=err,
                                            start_new_session=True)
                # The child is now the only holder of this open-file description.
                owner.close()
            reply = job / "reply"
            while not reply.exists():
                with (root / "owner").open("a") as live:
                    if claim(live):
                        raise RuntimeError(f"CosyVoice worker exited; see {log}")
                if time.monotonic() >= deadline:
                    if proc is not None and proc.poll() is None:
                        proc.kill()
                        proc.wait()
                    raise TimeoutError(f"CosyVoice request exceeded {timeout:g}s; see {log}")
                time.sleep(0.05)
            return json.loads(reply.read_text(encoding="utf-8"))


def _write_meta(root: Path, model: str, idle: float, started_iso: str, requests: int) -> None:
    try:
        write_json(root / "worker.json", {
            "pid": os.getpid(),
            "model": model,
            "device": os.getenv("VAGENT_COSYVOICE_DEVICE", "cpu"),
            "threads": int(os.getenv("VAGENT_COSYVOICE_THREADS", "4")),
            "idle_s": idle,
            "started_at": started_iso,
            "last_active_at": datetime.now().isoformat(timespec="seconds"),
            "requests_served": requests,
        })
    except OSError:
        pass


def serve(worker, root, owner_fd, idle, model="cosyvoice2"):
    sys.path.insert(0, str(worker.parent))
    from importlib import import_module
    engine = import_module(worker.stem)
    engine.torch.set_num_threads(int(getattr(engine, "NUM_THREADS", 4)))
    started_iso = datetime.now().isoformat(timespec="seconds")
    requests = 0
    _write_meta(root, model, idle, started_iso, requests)
    last = time.monotonic()
    try:
        while True:
            for path in root.glob("job-*/request"):
                try:
                    data = json.loads(path.read_text())
                    path.unlink()
                except FileNotFoundError:
                    continue
                remaining = data["deadline"] - time.monotonic()
                if remaining <= 0:
                    continue
                watchdog = threading.Timer(remaining, os._exit, args=(124,))
                watchdog.daemon = True
                watchdog.start()
                try:
                    reply = engine.synth(data["payload"])
                    if path.parent.is_dir():
                        try:
                            write_json(path.parent / "reply", reply)
                        except FileNotFoundError:
                            pass  # caller cancelled
                finally:
                    watchdog.cancel()
                requests += 1
                last = time.monotonic()
                _write_meta(root, model, idle, started_iso, requests)
            if time.monotonic() - last >= idle:
                with (root / "turn").open("a") as turn:
                    if claim(turn):
                        return
            time.sleep(0.08)
    finally:
        (root / "worker.json").unlink(missing_ok=True)
        try:
            os.close(owner_fd)
        except OSError:
            pass


if __name__ == "__main__":
    serve(
        Path(sys.argv[1]),
        Path(sys.argv[2]),
        int(sys.argv[3]),
        float(sys.argv[4]),
        sys.argv[5] if len(sys.argv) > 5 else "cosyvoice2",
    )
