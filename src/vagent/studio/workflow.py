"""Resumable, bounded VAgent Studio workflow."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import tempfile
from typing import Any

from ..run_manifest import sha256_file


STAGES = ("script", "produce", "critic")


@dataclass
class StudioTask:
    task_id: str
    status: str = "pending"
    current_stage: str = "script"
    attempts: dict[str, int] = field(default_factory=dict)
    completed: list[str] = field(default_factory=list)
    artifacts: list[str] = field(default_factory=list)
    errors: list[dict[str, Any]] = field(default_factory=list)
    updated_at: str = ""
    stage_outputs: dict[str, dict[str, str]] = field(default_factory=dict)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _atomic_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
        temp = Path(handle.name)
    temp.replace(path)


class StudioRunner:
    def __init__(self, out: Path, max_retries: int = 1):
        if max_retries < 0 or max_retries > 1:
            raise ValueError("max_retries must be 0 or 1")
        self.out = Path(out).resolve()
        self.state_path = self.out / "studio_state.json"
        self.max_retries = max_retries

    def _load(self, task_id: str) -> StudioTask:
        if self.state_path.exists():
            data = json.loads(self.state_path.read_text(encoding="utf-8"))
            if data.get("task_id") == task_id:
                return StudioTask(**{k: data.get(k, v) for k, v in asdict(StudioTask(task_id)).items()})
        return StudioTask(task_id=task_id, updated_at=_now())

    def _save(self, task: StudioTask) -> None:
        task.updated_at = _now()
        _atomic_json(self.state_path, asdict(task))

    def _files(self, pattern: str):
        # Drafts and review cuts cannot satisfy the production stage.
        return (p for p in self.out.rglob(pattern) if ".vagent-studio" not in p.relative_to(self.out).parts
                and p.is_file() and p.name != "studio_state.json")

    def _record_artifacts(self, task: StudioTask) -> None:
        outputs = {name for files in task.stage_outputs.values() for name in files}
        artifacts = []
        for path in self._files("*"):
            name = str(path.relative_to(self.out))
            if path.suffix == ".mp4" or path.match("quality_critic*.json") or path.match("quality_critic*.md"):
                if name not in outputs:
                    continue
            artifacts.append(name)
        task.artifacts = sorted(artifacts)

    def _snapshot(self, stage: str) -> dict[str, tuple[int, ...]]:
        # The pipeline writes finals to the task directory or part1/, part2/, ...
        # File identity and timestamps distinguish a fresh write of identical bytes.
        folders = [self.out]
        folders.extend(p for p in self.out.glob("part*")
                       if re.fullmatch(r"part[1-9]\d*", p.name) and not p.is_symlink() and p.is_dir())
        pattern = "*.mp4" if stage == "produce" else "quality_critic*"
        files = {}
        for folder in folders:
            for path in folder.glob(pattern):
                if stage == "critic" and path.suffix not in {".json", ".md"}:
                    continue
                if path.is_symlink() or not path.is_file():
                    continue
                stat = path.stat()
                if stat.st_size:
                    name = str(path.relative_to(self.out))
                    files[name] = (stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns)
        return files

    def _reusable(self, task: StudioTask, stage: str) -> bool:
        saved = task.stage_outputs.get(stage)
        if stage not in task.completed or not saved:
            return False
        present = self._snapshot(stage)
        return all(name in present and sha256_file(self.out / name) == digest for name, digest in saved.items())

    def _review(self, task: StudioTask, critic) -> None:
        groups: dict[Path, list[Path]] = {}
        for name in sorted(task.stage_outputs["produce"]):
            video = self.out / name
            groups.setdefault(video.parent, []).append(video)
        for folder, videos in groups.items():
            critic(folder, videos)

    def _check_reports(self, task: StudioTask, written: set[str]) -> None:
        videos = [Path(name) for name in task.stage_outputs["produce"]]
        for video in videos:
            report = video.with_name(f"quality_critic_{video.stem}.json")
            if str(report) not in written and sum(v.parent == video.parent for v in videos) == 1:
                report = video.with_name("quality_critic.json")
            if str(report) not in written:
                raise FileNotFoundError(f"critic stage created no report for {video}")
            if not isinstance(json.loads((self.out / report).read_text(encoding="utf-8")), dict):
                raise ValueError(f"invalid critic report for {video}")

    def _run_stage(self, task: StudioTask, stage: str, text: str, producer, critic) -> None:
        before = self._snapshot(stage)
        if stage == "produce":
            producer(text, self.out)
        else:
            self._review(task, critic)

        written = {name for name, stamp in self._snapshot(stage).items() if before.get(name) != stamp}
        if stage == "produce" and not written:
            raise FileNotFoundError("produce stage created no final MP4")
        if stage == "critic":
            self._check_reports(task, written)

        hashes = {}
        for name in sorted(written):
            digest = sha256_file(self.out / name)
            if digest is None:
                raise FileNotFoundError(name)
            hashes[name] = digest
        task.stage_outputs[stage] = hashes

    def run(self, text: str, producer, critic) -> StudioTask:
        task_id = hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]
        task = self._load(task_id)
        self.out.mkdir(parents=True, exist_ok=True)
        (self.out / "script_source.txt").write_text(text, encoding="utf-8")
        self._record_artifacts(task)
        task.status = "running"
        self._save(task)
        for index, stage in enumerate(STAGES[1:], start=1):
            if self._reusable(task, stage):
                continue
            # Repairing a previously successful stage starts a new retry budget.
            # A failed attempt still counts even if it left a partial file.
            for invalid in STAGES[index:]:
                if invalid in task.completed or invalid != stage:
                    task.attempts.pop(invalid, None)
                if invalid in task.completed:
                    task.completed.remove(invalid)
                task.stage_outputs.pop(invalid, None)
            task.current_stage = stage
            attempts = task.attempts.get(stage, 0)
            if attempts > self.max_retries:
                task.status = "failed"
                self._save(task)
                raise RuntimeError(f"stage {stage} exhausted retries; inspect state/errors before resuming")
            while attempts <= self.max_retries:
                task.attempts[stage] = attempts + 1
                self._save(task)
                try:
                    self._run_stage(task, stage, text, producer, critic)
                    self._record_artifacts(task)
                    task.completed.append(stage)
                    self._save(task)
                    break
                except Exception as exc:
                    task.errors.append({"stage": stage, "attempt": attempts + 1,
                                        "type": type(exc).__name__, "message": str(exc)})
                    task.status = "failed" if attempts >= self.max_retries else "retrying"
                    self._save(task)
                    if attempts >= self.max_retries:
                        raise
                    attempts += 1
            task.status = "running"
        task.status = "complete"
        task.current_stage = "complete"
        self._record_artifacts(task)
        self._save(task)
        return task


def run(text: str, out: Path, producer, critic, max_retries: int = 1) -> StudioTask:
    return StudioRunner(out, max_retries=max_retries).run(text, producer, critic)
