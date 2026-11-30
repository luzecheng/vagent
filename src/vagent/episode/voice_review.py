"""Bind Chinese narration approval to the reviewed track and timeline."""
from contextlib import contextmanager
import fcntl
import json
from pathlib import Path

from ..run_manifest import sha256_file


@contextmanager
def audio_lock(folder: Path, *, writing: bool):
    build = folder / "build"
    build.mkdir(exist_ok=True)
    with (build / ".voice-zh.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX if writing else fcntl.LOCK_SH)
        yield


def mark(folder: Path, status: str) -> None:
    marker = folder / "build/voice_review_zh.json"
    result = {"status": status}
    if status == "passed":
        result["voice"] = sha256_file(folder / "build/voice.wav")
        result["timeline"] = sha256_file(folder / "timeline.json")
    tmp = marker.with_suffix(".tmp")
    tmp.write_text(json.dumps(result), encoding="utf-8")
    tmp.replace(marker)


def check(folder: Path) -> None:
    marker = folder / "build/voice_review_zh.json"
    if marker.exists():
        result = json.loads(marker.read_text(encoding="utf-8"))
        if (result.get("status") == "passed" and result.get("voice")
                and result["voice"] == sha256_file(folder / "build/voice.wav")
                and result.get("timeline") == sha256_file(folder / "timeline.json")):
            return
    else:
        # Legacy working episodes predate the approval marker. Accept their
        # successful listening report only when it postdates both inputs.
        report = folder / "qa.md"
        inputs = [folder / "build/voice.wav", folder / "timeline.json"]
        if report.is_file() and all(f.is_file() for f in inputs):
            body = report.read_text(encoding="utf-8")
            if ("✅" in body and "🟡" not in body and
                    report.stat().st_mtime_ns >= max(f.stat().st_mtime_ns for f in inputs)):
                return
    raise ValueError("中文旁白尚未通过当前音轨的回听。请检查 qa.md，修正后运行 story.render --lang zh --stills。")
