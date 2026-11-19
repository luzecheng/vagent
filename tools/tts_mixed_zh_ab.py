"""Generate local A/B evidence for mixed Chinese/English pronunciation.

The displayed text is kept unchanged.  Only the text passed to TTS is changed by
the temporary pronunciation rules, so this tool cannot silently alter subtitles.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import soundfile as sf

from vagent.script import parse
from vagent.tts.kokoro import KokoroProvider


PASSAGES = {
    "terms": "有的负责规划，有的负责执行，还有的负责管理其他 Agent。AI 团队需要先把任务说清楚。",
    "long_phrase": "如果发现视频质量不稳定，就增加视觉审查，让真实的问题决定团队怎么进化。",
    "numbers": "十个 Agent 忙了一整天，可能还不如两个 Agent 一小时完成的工作多。",
}

RULES = {
    # Spoken-only aliases.  Subtitles remain the original script text.
    "AI": "人工智能",
    "Agent": "智能体",
}


def _spoken(text: str, rules_path: Path | None) -> str:
    old = parse.SPOKEN_FILE
    parse.SPOKEN_FILE = rules_path or Path("/nonexistent/zh_spoken.yaml")
    parse._spoken_cache.clear()
    try:
        return parse.spoken_text(text, "zh")
    finally:
        parse.SPOKEN_FILE = old
        parse._spoken_cache.clear()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--voice", default="zm_010")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    rules_path = args.out / "spoken_rules_ab.yaml"
    rules_path.write_text("AI: 人工智能\nAgent: 智能体\n", encoding="utf-8")
    provider = KokoroProvider(Path("models"), "v1.1-zh", Path("config/zh_pronunciation.yaml"))
    manifest = {"engine": "kokoro-v1.1-zh", "voice": args.voice, "display_text_unchanged": True, "samples": []}
    for name, display in PASSAGES.items():
        for variant, rules in (("raw", None), ("normalized", rules_path)):
            spoken = _spoken(display, rules)
            speech = provider.synth(spoken, "zh", args.voice, 1.0)
            path = args.out / f"{name}_{variant}.wav"
            sf.write(path, speech.audio, 24000)
            manifest["samples"].append({
                "name": name,
                "variant": variant,
                "display_text": display,
                "tts_text": spoken,
                "path": str(path),
                "duration_s": round(speech.duration, 3),
                "engine": speech.engine,
                "timing_exact": speech.exact,
            })
    (args.out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
