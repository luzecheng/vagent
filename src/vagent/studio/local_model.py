"""Reuse Ollama or temporarily serve the installed local vision model for one review."""

from contextlib import contextmanager
import os
from pathlib import Path
import shutil
import subprocess
import threading
import time
from tempfile import TemporaryDirectory

from . import crew

_lock = threading.Lock()


def _installed():
    name, tag = crew._MODEL.split(":")
    models = Path.home() / ".ollama/models"
    manifest = models / "manifests/registry.ollama.ai/library" / name / tag
    if not manifest.is_file() or manifest.is_symlink():
        return None
    return shutil.which("ollama")


@contextmanager
def vision(mode):
    if mode == "rules":
        yield False
        return
    if "VAGENT_CREW_ADAPTER" in os.environ or os.environ.get("VAGENT_CREW_START") == "off":
        yield crew.available()
        return
    # Serialize the startup and stop only the process owned by this review.
    if not _lock.acquire(timeout=crew._timeout(threading.TIMEOUT_MAX)):
        raise TimeoutError("等待本机审片模型超出预算")
    try:
        if crew.available():
            yield True
            return
        binary = _installed()
        if not binary:
            yield False
            return
        with TemporaryDirectory(prefix="vagent-vision-") as temp:
            with _serve(binary, temp) as ready:
                yield ready
    finally:
        _lock.release()


@contextmanager
def _serve(binary, temp):
    env = dict(
        HOME=temp,
        TMPDIR=temp,
        PATH=os.environ.get("PATH", "/usr/bin:/bin"),
        OLLAMA_MODELS=str(Path.home() / ".ollama/models"),
        OLLAMA_HOST="127.0.0.1:11434",
        OLLAMA_NO_CLOUD="1",
        OLLAMA_NOPRUNE="1",
        OLLAMA_NUM_PARALLEL="1",
        OLLAMA_MAX_LOADED_MODELS="1",
    )
    try:
        server = subprocess.Popen(
            [binary, "serve"],
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except OSError:
        yield False
        return
    try:
        deadline = time.monotonic() + crew._timeout(8)
        while server.poll() is None and time.monotonic() < deadline:
            if crew.available():
                yield True
                return
            time.sleep(crew._timeout(0.2))
        yield False
    finally:
        if server.poll() is None:
            server.terminate()
            try:
                server.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait()
