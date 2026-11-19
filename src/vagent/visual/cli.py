"""`vagent visual`: plan a script, write JSON, and render a 20-30 second sample."""
from __future__ import annotations

import copy
import sys
from pathlib import Path

from ..llm.client import LLMError
from ..log import RunLog
from ..script import parse
from .planner import plan as plan_visual
from .render import render_sample
from .schema import write_plan


def run(script_path: Path, out: Path, config: dict, seconds: float = 25.0,
        plan_only: bool = False, tts: str = "config") -> int:
    text = script_path.read_text(encoding="utf-8")
    script = parse.split(text)
    if not script.sentences:
        print("脚本为空", file=sys.stderr)
        return 2
    if tts == "kokoro":
        config = copy.deepcopy(config)
        config["tts"]["zh"] = {"provider": "kokoro", "model": "v1.1-zh", "voice": "zm_010", "speed": 1.0}
    out.mkdir(parents=True, exist_ok=True)
    log = RunLog(out / "run.log.jsonl")

    try:
        plan = plan_visual(script, config, log)
    except LLMError as exc:
        print(f"画面规划失败：{exc}", file=sys.stderr)
        return 1
    plan_path = out / "visual_plan.json"
    write_plan(plan_path, plan, script)
    print(f"plan: {plan_path}（{len(plan.shots)} 个镜头）")
    if plan_only:
        return 0

    result = render_sample(plan, script, out, config, seconds, log)
    print(f"sample: {result['sample']}（{result['duration']:.1f} 秒，{result['shots']} 个镜头）")
    if result["duration"] < 20 or result["duration"] > 30:
        print(f"注意：样片 {result['duration']:.1f} 秒，不在 20–30 秒范围", file=sys.stderr)
    return 0
