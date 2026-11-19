"""Replaceable adapters used by the Studio coordinator.

The first implementation intentionally keeps the five contracts as Python
interfaces.  The default adapters delegate to existing vagent/story tools;
they are not independent autonomous agents.
"""
from __future__ import annotations

from pathlib import Path
import subprocess
import sys
from typing import Protocol


class ScriptAdapter(Protocol):
    def materialize(self, text: str, out: Path) -> Path: ...


class VoiceAdapter(Protocol):
    def run(self, out: Path) -> None: ...


class VisualAdapter(Protocol):
    def run(self, out: Path) -> None: ...


class MotionAdapter(Protocol):
    def run(self, out: Path) -> list[Path]: ...


class CriticAdapter(Protocol):
    def run(self, out: Path, videos: list[Path]) -> list[Path]: ...


class ExistingPipelineAdapter:
    """One adapter for the current `vagent run` pipeline.

    The pipeline internally performs voice, visual planning and motion.  This
    class exposes the contracts without duplicating or replacing those stages.
    """

    def __init__(self, config: dict, allow_llm: bool = False):
        self.config = config
        self.allow_llm = allow_llm

    def run(self, text: str, out: Path) -> list[Path]:
        if not self.allow_llm:
            raise PermissionError("existing pipeline may call the configured LLM; pass --allow-llm explicitly")
        from ..pipeline import run_script

        code = run_script(text, "studio", self.config, out_dir=out)
        if code != 0:
            raise RuntimeError(f"existing vagent pipeline returned {code}")
        return sorted(out.rglob("*.mp4"))


class OfflineStoryAdapter:
    """Local/free demo path using the existing procedural story renderer."""

    def run(self, text: str, out: Path) -> list[Path]:
        from ..script.parse import split
        sentences = split(text).sentences
        if not sentences:
            raise ValueError("the script is empty")
        script_path = out / "script_zh.txt"
        script_path.write_text(text, encoding="utf-8")
        shots = []
        scenes = ("writing", "walk", "question")
        for index, sentence in enumerate(sentences, 1):
            scene = scenes[(index - 1) % len(scenes)]
            shots.append({"id": index, "narration": sentence.text, "scene": scene,
                          "params": {"path": True} if scene == "walk" else {}})
        board = {"title": "VAgent Studio 离线试运行", "cover_title": "VAgent Studio",
                 "cover_subtitle": "local procedural test", "script": str(script_path),
                 "scenery": True, "shots": shots}
        (out / "storyboard.json").write_text(__import__("json").dumps(board, ensure_ascii=False, indent=2), encoding="utf-8")
        subprocess.run([sys.executable, "-m", "story.render", str(out), "--lang", "zh"],
                       cwd=Path(__file__).resolve().parents[3], check=True)
        return sorted(out.glob("story*.mp4"))
