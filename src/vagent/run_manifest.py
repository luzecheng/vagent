"""Reproducibility manifest for a video run.

The manifest is descriptive only: it never changes source artifacts.  It makes
the inputs, renderer settings and output hashes visible for later comparison
between Codex, Claude Code, and repeated runs.
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from typing import Any, Iterable


MANIFEST_VERSION = 1


def sha256_file(path: Path) -> str | None:
    if not path.is_file():
        return None
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _files(paths: Iterable[Path]) -> dict[str, str | None]:
    return {str(Path(path)): sha256_file(Path(path)) for path in paths}


def _safe_config(config: dict[str, Any] | None) -> dict[str, Any]:
    if not config:
        return {}
    # Paths can reveal machine layout and are not useful for reproducibility.
    keep = ("duration", "audio", "video", "tts", "subtitles", "llm")
    return {key: config.get(key) for key in keep if key in config}


def update(folder: Path, *, phase: str, source_text: str = "", origin: str = "",
           config: dict[str, Any] | None = None, renderer: dict[str, Any] | None = None,
           artifacts: Iterable[Path] = (), outputs: Iterable[Path] = ()) -> dict[str, Any]:
    folder = Path(folder)
    path = folder / "run_manifest.json"
    old: dict[str, Any] = {}
    if path.is_file():
        try:
            old = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            old = {}
    data = {
        "manifest_version": MANIFEST_VERSION,
        "phase": phase,
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "origin": origin or old.get("origin", ""),
        "source_sha256": hashlib.sha256(source_text.encode("utf-8")).hexdigest() if source_text else old.get("source_sha256"),
        "config": _safe_config(config) if config else old.get("config", {}),
        "renderer": renderer or old.get("renderer", {}),
        "artifacts": {**old.get("artifacts", {}), **_files(artifacts)},
        "outputs": {**old.get("outputs", {}), **_files(outputs)},
    }
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return data
