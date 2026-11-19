"""Resumable, bounded VAgent Studio workflow."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import tempfile
from typing import Any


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
            return StudioTask(**{k: data.get(k, v) for k, v in asdict(StudioTask(task_id)).items()})
        return StudioTask(task_id=task_id, updated_at=_now())

    def _save(self, task: StudioTask) -> None:
        task.updated_at = _now()
        _atomic_json(self.state_path, asdict(task))

    def _record_artifacts(self, task: StudioTask) -> None:
        task.artifacts = sorted(str(p.relative_to(self.out)) for p in self.out.rglob("*") if p.is_file()
                                and p.name not in {"studio_state.json"})

    def run(self, text: str, producer, critic) -> StudioTask:
        task_id = hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]
        task = self._load(task_id)
        if task.task_id != task_id:
            task = StudioTask(task_id=task_id)
        self.out.mkdir(parents=True, exist_ok=True)
        (self.out / "script_source.txt").write_text(text, encoding="utf-8")
        self._record_artifacts(task)
        task.status = "running"
        self._save(task)
        for stage in STAGES[1:]:
            if stage == "produce" and (stage in task.completed or sorted(self.out.rglob("*.mp4"))):
                if stage not in task.completed:
                    task.completed.append(stage)
                continue
            if stage == "critic" and (stage in task.completed or list(self.out.glob("quality_critic*.json"))):
                if stage not in task.completed:
                    task.completed.append(stage)
                continue
            task.current_stage = stage
            attempts = task.attempts.get(stage, 0)
            if attempts > self.max_retries:
                raise RuntimeError(f"stage {stage} exhausted retries; inspect state/errors before resuming")
            while attempts <= self.max_retries:
                task.attempts[stage] = attempts + 1
                self._save(task)
                try:
                    if stage == "produce":
                        producer(text, self.out)
                    else:
                        videos = sorted(self.out.rglob("*.mp4"))
                        if not videos:
                            raise FileNotFoundError("produce stage created no MP4")
                        critic(self.out, videos)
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
