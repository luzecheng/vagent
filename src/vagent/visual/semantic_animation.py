"""Renderer-agnostic semantic state-change rules."""
from __future__ import annotations
from typing import Any

INTENTS = {"constraint_transition", "iteration_loop", "agency_split"}

def make_plan(intent: str, entities: list[str], relations: list[str], states: list[dict[str, Any]],
              labels: list[str]) -> dict[str, Any]:
    if intent not in INTENTS:
        raise ValueError(f"unsupported semantic animation intent: {intent}")
    if len(states) < 2:
        raise ValueError("semantic animation needs at least two states")
    return {"intent": intent, "entities": entities, "relations": relations,
            "states": states, "labels": labels, "rule_version": 1}

def validate_plan(plan: dict[str, Any]) -> list[str]:
    errors = []
    if plan.get("intent") not in INTENTS: errors.append("unsupported intent")
    for key in ("entities", "relations", "states", "labels"):
        if not isinstance(plan.get(key), list) or not plan[key]: errors.append(f"{key} must be non-empty")
    if len(plan.get("states", [])) < 2: errors.append("states must contain a transition")
    return errors
