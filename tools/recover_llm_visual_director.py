#!/usr/bin/env python3
"""Recover only the two Codex strategy decisions; never rerender candidates."""
from __future__ import annotations

import json
import resource
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from vagent import config as configmod
from vagent.llm.client import structured
from vagent.visual.director import DirectorSelection, select_strategy

OUT = ROOT / "output/2026-11-18-visual-director-llm-validation"
DECISIONS = OUT / "decisions_and_outputs.json"
CASES = [
    {"id": "segment_1", "narration": "男孩的红纸船被石头卡住，女孩拿起长棍移开石头，两只纸船终于继续向前。",
     "semantic_analysis": {"concrete_entities": ["red paper boat", "blue paper boat", "girl", "stick", "rocks"], "relations": ["boats blocked", "girl removes obstacle", "boats continue"], "state_transitions": ["floating", "stuck", "obstacle removed", "moving together"], "emotion": "cooperation", "setting": "stream beside a bridge", "action": "rescue and continue"}},
    {"id": "segment_2", "narration": "价格的短期波动会遮住长期价值，但真实需求、稀缺性和持续产出仍在决定它能走多远。",
     "semantic_analysis": {"concrete_entities": ["price", "demand", "scarcity", "ongoing output"], "relations": ["short-term noise obscures value", "factors support long-term value"], "state_transitions": ["factors coexist"], "emotion": "uncertainty", "setting": "", "action": ""}},
]
STRATEGIES = {"informational_diagram": "relations/comparisons with compact symbolic layout", "object_state": "same artifact visibly changes state through motion", "contextual_demonstration": "large scene with actors/objects performing an action"}


def choose(case: dict, config: dict) -> dict:
    system = ("You are a visual director. Select exactly one strategy from the supplied allowed list. "
              "Use only the semantic analysis and narration. Do not discuss candidate labels, human reviews, "
              "or any preferred answer not present in the input. Do not invent unsupported rendering capabilities.")
    user = json.dumps({"narration": case["narration"], "semantic_analysis": case["semantic_analysis"],
                       "allowed_strategies": STRATEGIES}, ensure_ascii=False, indent=2)
    raw_outputs = []
    began = time.perf_counter()
    result = structured(DirectorSelection, system, user, config, capture=raw_outputs.append)
    return {"status": "ok", "strategy": result.strategy, "rationale": result.rationale,
            "tradeoffs": result.tradeoffs, "confidence": result.confidence,
            "latency_s": round(time.perf_counter() - began, 3), "input": json.loads(user),
            "original_model_output": raw_outputs[-1] if raw_outputs else result.model_dump()}


def main() -> int:
    existing = json.loads(DECISIONS.read_text(encoding="utf-8"))
    config = configmod.load({"llm": {"provider": "codex_cli", "retries": 1, "timeout_s": 180,
                                      "codex_ignore_user_config": True}})
    results = []
    for case in CASES:
        rule = select_strategy(case["semantic_analysis"])
        try:
            llm = choose(case, config)
        except Exception as exc:
            llm = {"status": "unavailable", "error": str(exc), "latency_s": None}
        results.append({"id": case["id"], "rule_based": rule, "llm": llm})
    output = {"provider": "codex_cli", "codex_cli_version": subprocess.check_output(["codex", "--version"], text=True).strip(),
              "config_used": {"timeout_s": 180, "retries": 1, "codex_ignore_user_config": True},
              "decisions": results, "independent_review": "intentionally excluded from prompts",
              "max_rss_bytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
              "candidate_videos_preserved": True}
    (OUT / "llm_recovery.json").write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    existing["llm_recovery"] = str(OUT / "llm_recovery.json")
    DECISIONS.write_text(json.dumps(existing, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0 if all(x["llm"].get("status") == "ok" for x in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
