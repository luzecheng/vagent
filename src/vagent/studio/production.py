"""Observe completed local renders without changing approval or delivery decisions."""

from __future__ import annotations

import os
from pathlib import Path
import sys


def observe(p: Path, movie: Path, lang: str, *, allow_model: bool = True) -> dict | None:
    """Screen only the exact rendered master on a known shot clock, after normal QA."""
    mode = os.environ.get("VAGENT_EVOLUTION", "auto").strip().lower()
    if mode == "off":
        return None
    try:
        from .projects import Versions, safe, videos

        p, movie = Path(p).absolute(), Path(movie).absolute()
        if p.is_symlink() or p.parent.is_symlink() or not movie.is_relative_to(p):
            return None
        name = movie.relative_to(p).as_posix()
        if lang not in ("zh", "en") or name == "preview.mp4" or name not in videos(lang):
            return None
        if not safe(p, name).is_file():
            return None
        # These renderers write ISO BMFF. Ignore placeholders before probing media.
        with movie.open("rb") as handle:
            if handle.read(8)[4:] != b"ftyp":
                return None

        v = Versions(p, lang)
        if v.base["video"] != name or v.base["estimated"] or v.base.get("unbound"):
            print(f"[自动审片 {lang}] 未找到与成片对应的可靠时间轴，已跳过", file=sys.stderr)
            return None
        from .evolution import run

        root = p.parent.parent if p.parent.name == "Animation-Studio" else p.parent
        mode = "auto" if allow_model and mode == "auto" else "rules"
        result = run(root, v, "base", mode=mode, goal="", shot="", movie=movie)
        summary = {key: result[key] for key in ("run", "decision", "mode")}
        decision = summary["decision"]
        status = decision["status"] if isinstance(decision, dict) else decision
        print(f"[自动审片 {lang}] {summary['mode']} · {status} · {summary['run']}", file=sys.stderr)
        return summary
    except Exception as exc:
        # Model/provider exceptions may contain private text. Keep logs minimal.
        print(f"[自动审片 {lang}] 未完成（{type(exc).__name__}），可在工作台重试", file=sys.stderr)
        return None
