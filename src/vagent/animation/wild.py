"""Animal adventures. Shared cast, connected performances and editable shot timing."""

from __future__ import annotations

import json
from typing import Literal

from pydantic import Field
from .board import Spec

World = Literal["sunset", "overcast", "storm", "flood", "after", "memory", "dusk"]
Action = Literal[
    "drink",
    "watch",
    "chase",
    "listen",
    "surge",
    "warn",
    "run",
    "fall",
    "climb",
    "howl",
    "nuzzle",
    "wipe",
    "walk",
    "reveal",
]
Mood = Literal["joy", "alert", "fear", "warm", "sad", "brave"]
Camera = Literal[
    "portrait", "close", "profile", "track", "wide", "behind", "pair", "river", "ridge", "vista", "bush"
]
Speaker = Literal["narrator", "mother", "ash", "ink", "timber", "snow"]
class WildShot(Spec):
    text: str = Field(min_length=1, max_length=120)
    speaker: Speaker = "narrator"
    take_end: bool = False
    world: World
    action: Action
    mood: Mood
    camera: Camera
    pause: float = Field(default=0.55, ge=0, le=8)


class WildBoard(Spec):
    format: Literal["vagent.wild/1"]
    lang: Literal["zh"] = "zh"
    title: str = Field(min_length=1, max_length=40)
    series: str = Field(min_length=1, max_length=30)
    season: int = Field(ge=1)
    arc: str = "寻找新家园"
    episode: int = Field(ge=1)
    hook: str
    theme: str
    question: str
    shots: list[WildShot] = Field(min_length=1)
    notes: list[str] = Field(default_factory=list)


def start_episode(manifest, number, folder, *, legacy_portrait=False):
    """Instantiate a storyboard only where an artist has supplied shot direction."""
    import shutil

    season = json.loads(manifest.read_text(encoding="utf-8"))
    if (
        not isinstance(season, dict)
        or not {"episodes", "characters", "world", "season", "series", "arc"} <= season.keys()
    ):
        raise ValueError("Missing season, cast, world or episodes")
    episodes = season["episodes"]
    previous = None
    for i, item in enumerate(episodes, 1):
        if (
            not isinstance(item, dict)
            or not {"id", "party", "title", "theme", "question", "hook", "from", "to", "turn", "handoff"}
            <= item.keys()
        ):
            raise ValueError(f"Incomplete continuity record at episode {i}")
        if item["id"] != i or (previous and previous["to"] != item["from"]):
            raise ValueError(f"Check continuity at episode {i}")
        if not set(item["party"]).issubset(season["characters"]):
            raise ValueError(f"Unknown member of the party at episode {i}")
        previous = item
    if not 1 <= number <= len(episodes):
        raise ValueError("Episode number outside the season")
    item = episodes[number - 1]
    path = manifest.with_name(f"{number:02d}.json")
    if not path.is_file():
        raise ValueError(
            f"Episode {number} is still in development. Supply the shot board {path.name} first."
        )
    board = WildBoard.model_validate_json(path.read_text(encoding="utf-8"))
    if (
        board.episode != number
        or any(getattr(board, k) != season[k] for k in ("series", "season", "arc"))
        or any(getattr(board, k) != item[k] for k in ("title", "question", "theme", "hook"))
    ):
        raise ValueError("Season metadata differs from the shot board")
    if folder.exists() and (not folder.is_dir() or any(folder.iterdir())):
        raise ValueError(f"Use a fresh project folder instead of {folder}")
    folder.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(path, folder / "animation.json")
    story = "\n\n".join(s.text if s.speaker == "narrator" else f"「{s.text}」" for s in board.shots)
    (folder / "script_zh.txt").write_text(story + "\n", encoding="utf-8")
    prev = episodes[number - 2] if number > 1 else None
    state = dict(world=season["world"], previous=prev, current=item, characters=season["characters"])
    from ..qa.motion_review import review as review_motion

    state["motion_brief"] = review_motion(folder, board.model_dump(mode="json"))
    if board.series == "荒野之心" and not legacy_portrait:
        from .series import PRODUCTION, create

        # Retain the dialogue board for the editor and TTS. Cut the action independently.
        state["production"] = PRODUCTION
        create(folder, "wildheart", number, title=board.title, adventure=True)
    (folder / "continuity.json").write_text(
        json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return folder / "animation.json"
