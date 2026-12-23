"""Find the shared MuseTalk runtime and real camera assets without loading a model."""
from __future__ import annotations

import os
from pathlib import Path

DEFAULT_PACK_NAME = "presenter_46s_v1"


def resolve_lab_dir() -> Path:
    override = os.environ.get("VAGENT_MUSETALK_LAB_DIR", "").strip()
    return (Path(override).expanduser() if override else Path.home() / "musetalk-lab").resolve()


def resolve_pack_dir(pack: str | Path, lab_dir: Path) -> tuple[Path, str]:
    raw = str(pack or DEFAULT_PACK_NAME).strip() or DEFAULT_PACK_NAME
    p = Path(raw).expanduser()
    if p.is_absolute() or (p / "manifest.json").is_file():
        resolved = p.resolve()
        return resolved, resolved.name
    resolved = (lab_dir / "avatar_packs" / raw).resolve()
    return resolved, raw
