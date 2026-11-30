"""Keep a CosyVoice interpreter warm across local CLI calls, then exit on idle.

The client holds the turn lock until it has its own reply. The server inherits
the owner lock at launch, including during model import. No network is used.
"""
from __future__ import annotations

import fcntl
import hashlib
import json
import os
from pathlib import Path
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


def exchange(python, worker, log, model, payload, timeout, idle):
    key = hashlib.sha256(repr((str(python), str(worker), worker.stat().st_mtime_ns,
                               str(log.resolve()), model, os.getenv("VAGENT_COSYVOICE_DEVICE"),
                               idle, Path(__file__).stat().st_mtime_ns)).encode()).hexdigest()[:24]
    root = worker.parent.parent / ".cache" / "voice-workers" / key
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
                                             str(owner.fileno()), str(idle)], pass_fds=(owner.fileno(),),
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


def serve(worker, root, owner_fd, idle):
    sys.path.insert(0, str(worker.parent))
    from importlib import import_module
    engine = import_module(worker.stem)
    engine.torch.set_num_threads(4)
    last = time.monotonic()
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
            last = time.monotonic()
        if time.monotonic() - last >= idle:
            with (root / "turn").open("a") as turn:
                if claim(turn):
                    os.close(owner_fd)
                    return
        time.sleep(0.08)


if __name__ == "__main__":
    serve(Path(sys.argv[1]), Path(sys.argv[2]), int(sys.argv[3]), float(sys.argv[4]))
