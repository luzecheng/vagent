"""Reusable 3D Storybook Asset Library & Template Registry for `vagent dialogue` (Route B).

Discovers reusable `.glb` props in `three_robot/storybook_assets/` and built-in
declarative Three.js 3D Storybook templates in `three_robot/storybook_templates/`.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from vagent.config import PROJECT

STORYBOOK_ASSETS_DIR = PROJECT / "three_robot" / "storybook_assets"
STORYBOOK_TEMPLATES_DIR = PROJECT / "three_robot" / "storybook_templates"
DEFAULT_STAGE_HTML = STORYBOOK_TEMPLATES_DIR / "storybook_stage.html"

STORYBOOK_TEMPLATES: dict[str, dict[str, Any]] = {
    "bedroom_shadow": {
        "title": "暖光卧室与台灯投影 (Cozy Bedroom Shadow Stage)",
        "description": "Warm oak desk, plaster wall, moon poster, floating bookshelf, articulated desk lamp & real-time 3D shadow projection of any hero `.glb` prop.",
        "default_props": ["toy_dino.glb", "desk_lamp.glb"],
        "html": "storybook_stage.html",
    },
    "night_walk": {
        "title": "月夜散步与视差小路 (Moonlit Walk Parallax Stage)",
        "description": "Moonlit evening footpath, glowing full moon, stylized 3D pine trees, and smooth walking camera with real-time parallax motion.",
        "default_props": [],
        "html": "storybook_stage.html",
    },
    "study_desk": {
        "title": "书桌科普微缩舞台 (Warm Study Desk Showcase)",
        "description": "Clean warm wooden study table with key/rim lighting and turntable/focus showcase for any custom `.glb` prop from `storybook_assets/`.",
        "default_props": ["toy_dino.glb"],
        "html": "storybook_stage.html",
    },
}


def list_storybook_assets() -> list[dict[str, Any]]:
    """Return metadata for every `.glb` / `.gltf` prop in `three_robot/storybook_assets/`."""
    if not STORYBOOK_ASSETS_DIR.is_dir():
        return []
    out: list[dict[str, Any]] = []
    for p in sorted(STORYBOOK_ASSETS_DIR.iterdir()):
        if p.is_file() and p.suffix.lower() in {".glb", ".gltf"}:
            out.append({
                "name": p.name,
                "stem": p.stem,
                "size_kb": round(p.stat().st_size / 1024.0, 1),
                "url": f"/storybook_assets/{p.name}",
                "path": str(p),
            })
    return out


def list_storybook_templates() -> dict[str, dict[str, Any]]:
    return {k: dict(v) for k, v in STORYBOOK_TEMPLATES.items()}


def resolve_storybook_html(folder: Path, storyboard: dict[str, Any]) -> Path | None:
    """Resolve episode-local `storybook_3d.html` first, else built-in declarative template HTML."""
    local_html = folder / "storybook_3d.html"
    if local_html.is_file():
        return local_html
    spec = storyboard.get("storybook_3d")
    if isinstance(spec, dict) and spec.get("enabled", True) is not False:
        custom = spec.get("html")
        if custom:
            cand = Path(custom)
            if not cand.is_absolute():
                cand = folder / cand
            if cand.is_file():
                return cand
        tpl_name = str(spec.get("template") or "bedroom_shadow")
        tpl = STORYBOOK_TEMPLATES.get(tpl_name)
        if tpl:
            p = STORYBOOK_TEMPLATES_DIR / tpl["html"]
            if p.is_file():
                return p
        if DEFAULT_STAGE_HTML.is_file():
            return DEFAULT_STAGE_HTML
    return None


def default_storybook_spec(
    template: str = "bedroom_shadow",
    *,
    hero_prop: str = "toy_dino.glb",
    lamp_prop: str = "desk_lamp.glb",
    split_shot: int | None = None,
) -> dict[str, Any]:
    """Generate a clean declarative `storybook_3d` config block for `storyboard.json`."""
    tpl = template if template in STORYBOOK_TEMPLATES else "bedroom_shadow"
    spec: dict[str, Any] = {
        "enabled": True,
        "template": tpl,
        "workers": 3,
        "xfade_s": 0.65,
        "props": {
            "hero": hero_prop,
            "lamp": lamp_prop,
        },
        "callouts": [],
    }
    if split_shot is not None:
        spec["split_shot"] = int(split_shot)
    return spec
