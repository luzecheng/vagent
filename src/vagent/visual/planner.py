"""LLM planner: full script + numbered narration -> a general visual plan.

The planner only decides intent, grouping, component and trigger sentences.  It
never sees the narration timing: the binder attaches real times after TTS.
"""
from __future__ import annotations

import json

from .. import cache as cachemod
from ..llm.client import structured
from .schema import COMPONENTS, VisualPlan, problems

PROMPT_VERSION = 1

PURPOSE = {
    "narrator": "the narrator states the thesis, a transition, or one idea; a large kinetic text card",
    "dialogue": "a Q&A, two voices, an inner monologue, or a quoted exchange; 2-4 short lines",
    "compare_cards": "two contrasting options, views, or before/after states",
    "timeline": "2-5 ordered steps, stages, a short history, or review points",
}


SYSTEM = """You are the visual planner for a short Chinese vertical video. The voice-over and full
subtitles already carry every word; your visuals must add meaning, not repeat the subtitle.

Read the full script and the numbered narration. Group adjacent sentences that serve one expressive
intent into one shot. A shot may cover one to four consecutive sentences.

Choose one component for each shot:
- narrator: the narrator states the thesis, a transition, or one idea; content is a large text card
  {"text": "...", "highlight": "..."} (highlight is a substring of text).
- dialogue: a Q&A, two voices, an inner monologue, or a quoted exchange; 2-4 lines
  {"lines": [{"who": "me" | "other", "text": "..."}, ...]}. "me" is the narrator / inner voice
  (right bubble); "other" is the other side (left bubble).
- compare_cards: two contrasting options, views, or before/after states;
  {"left": {"title": "...", "text": "...", "mark": "check" | "warn"}, "right": {...}}.
- timeline: 2-5 ordered steps, stages, a short history, or review points;
  {"items": [{"label": "...", "text": "..."}, ...]}.
- continue: the previous visual still expresses the next sentence; set "continues" to the id of the
  current visual shot, leave "content" empty, and do not start a new visual.

Rules:
- Every sentence id appears exactly once, in order; each shot covers consecutive ids.
- Merge adjacent sentences by intent; do not create a new shot for every sentence.
- Prefer continue over a weak new visual: one visual can carry several sentences.
- Triggers say when each part appears. Give one trigger per line/item/pane, in spoken order, with
  the sentence_id where that part is said. Targets: dialogue "line:0", "line:1" ...; compare_cards
  "left", "right"; timeline "item:0", "item:1" ...; narrator "text".
- Visual text is short (titles and labels, not full sentences), in Chinese, and uses only words and
  numbers stated in that shot's narration. Never add facts, numbers, promises or a verdict the script
  does not make.
- intent is a 2-8 character Chinese phrase.
- title is a short Chinese title; summary is one sentence.
- Return JSON only."""


def catalog() -> str:
    rows = []
    for name in ("narrator", "dialogue", "compare_cards", "timeline"):
        schema = json.dumps(COMPONENTS[name].model_json_schema(), ensure_ascii=False)
        rows.append(f"## {name}: {PURPOSE[name]}\ncontent JSON schema: {schema}")
    rows.append("## continue: no content; set continues to the current visual shot id")
    return "\n\n".join(rows)


def plan(script, config: dict, log=None) -> VisualPlan:
    """Plan the whole script before TTS.  Cached by script + model."""
    sentences = {s.id: s.text for s in script.sentences}
    numbered = "\n".join(f"{s.id}. {s.text}" for s in script.sentences)
    user = (f"# Full script\n\n{script.text}\n\n"
            f"# Numbered narration\n\n{numbered}\n\n"
            f"# Components\n\n{catalog()}")
    store = cachemod.Cache(config["paths"]["cache"], "llm/visual_plan")
    digest = cachemod.key(PROMPT_VERSION, SYSTEM, user, config["llm"].get("provider", "claude_cli"),
                          config["llm"].get("codex_model", config["llm"].get("model", "")))
    cached = store.get_json(digest)
    if cached is not None:
        try:
            cached_plan = VisualPlan.model_validate(cached)
        except Exception:  # noqa: BLE001 - a stale cache entry is simply replanned
            cached_plan = None
        if cached_plan is not None and not problems(cached_plan, sentences):
            if log:
                log.event("visual", "plan from cache")
            return cached_plan
    result = structured(VisualPlan, SYSTEM, user, config, log,
                        validate=lambda value: problems(value, sentences))
    store.put_json(digest, result.model_dump())
    if log:
        log.event("visual", f"{len(result.shots)} shots, {len(script.sentences)} sentences")
    return result
