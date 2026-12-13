"""Portrait (1080x1920) Dual-Role Dialogue Video Engine for Vagent.

Supports both pure full-screen Manim mode and Route B Hybrid mode
(Three.js 3D Storybook + Manim Explanation auto-stitched with crossfade).

Uses lazy attribute exports so Manim's separate virtualenv can import `vagent.dialogue.manim_stage`
without requiring `pyyaml`, `soundfile`, or other vagent host dependencies.
"""
from __future__ import annotations

__all__ = [
    "CAST_PRESETS",
    "build_cast",
    "resolve_speaker_id",
    "parse_dialogue_script",
    "scaffold_dialogue_episode",
    "render_dialogue_episode",
    "STORYBOOK_ASSETS_DIR",
    "STORYBOOK_TEMPLATES",
    "list_storybook_assets",
    "list_storybook_templates",
    "resolve_storybook_html",
    "default_storybook_spec",
]


def __getattr__(name: str):
    if name in {"CAST_PRESETS", "build_cast", "resolve_speaker_id"}:
        from . import presets
        return getattr(presets, name)
    if name in {"parse_dialogue_script", "scaffold_dialogue_episode"}:
        from . import parser
        return getattr(parser, name)
    if name == "render_dialogue_episode":
        from . import render
        return render.render_dialogue_episode
    if name in {
        "STORYBOOK_ASSETS_DIR",
        "STORYBOOK_TEMPLATES",
        "list_storybook_assets",
        "list_storybook_templates",
        "resolve_storybook_html",
        "default_storybook_spec",
    }:
        from . import storybook
        return getattr(storybook, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
