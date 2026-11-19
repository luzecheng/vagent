"""Semantic-first visual strategy selection for experiments.

The selector consumes structured semantics, not narration keywords. It is
deliberately advisory and is not wired into the production planner.
"""
from __future__ import annotations
from typing import Any
from typing import Literal
from pydantic import BaseModel, Field

STRATEGIES = {"informational_diagram", "object_state", "contextual_demonstration"}


class DirectorSelection(BaseModel):
    strategy: Literal["informational_diagram", "object_state", "contextual_demonstration"]
    rationale: str = Field(min_length=20, max_length=800)
    tradeoffs: list[str] = Field(min_length=1, max_length=4)
    confidence: float = Field(ge=0, le=1)

def select_strategy(spec: dict[str, Any]) -> dict[str, Any]:
    concrete = len(spec.get("concrete_entities", []))
    relations = set(spec.get("relations", []))
    states = len(spec.get("state_transitions", []))
    emotion = bool(spec.get("emotion"))
    context = bool(spec.get("setting"))
    if context and concrete >= 2 and (emotion or spec.get("action")):
        strategy = "contextual_demonstration"
        rationale = "concrete actors/objects plus setting or action benefit from a scaled scene"
    elif states >= 3 and concrete >= 2:
        strategy = "object_state"
        rationale = "multiple state transitions require the same artifact to move and change"
    else:
        strategy = "informational_diagram"
        rationale = "the dominant meaning is a relation or comparison with few concrete state changes"
    return {"strategy": strategy, "rationale": rationale,
            "signals": {"concrete_entities": concrete, "relations": sorted(relations),
                        "state_transitions": states, "emotion": emotion, "setting": context}}
