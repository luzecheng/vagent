"""Bounded, real local CosyVoice zero-shot smoke test for a prompt voice."""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import soundfile as sf

from vagent.tts.cosyvoice import CosyVoiceProvider, PROJECT


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--voice", default="cv2:me")
    ap.add_argument("--text", default="这是一个使用自有音色的本地测试。人工智能团队正在工作。")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--timeout", type=float, default=60.0)
    args = ap.parse_args()
    name = args.voice.split(":", 1)[1] if ":" in args.voice else ""
    prompt_dir = PROJECT / "engines/prompts"
    prompt = prompt_dir / f"{name}.wav"
    prompt_text = prompt_dir / f"{name}.txt"
    report = {
        "voice": args.voice,
        "text": args.text,
        "prompt_wav": str(prompt),
        "prompt_text": str(prompt_text),
        "prompt_wav_exists": prompt.exists(),
        "prompt_text_exists": prompt_text.exists(),
        "timeout_s": args.timeout,
        "status": "blocked",
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    report_path = args.out.with_suffix(".json")
    if not prompt.exists() or not prompt_text.exists():
        report["error"] = "prompt validation failed"
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 2
    provider = CosyVoiceProvider("cosyvoice2", timeout_s=args.timeout,
                                log_path=args.out.with_suffix(".worker.stderr.log"))
    started = time.monotonic()
    try:
        speech = provider.synth(args.text, "zh", args.voice, 1.0)
        sf.write(args.out, speech.audio, 24000)
        report.update(status="ok", duration_s=round(speech.duration, 3), elapsed_s=round(time.monotonic() - started, 3),
                      engine=speech.engine, audio=str(args.out))
        code = 0
    except Exception as exc:
        report.update(status="error", elapsed_s=round(time.monotonic() - started, 3),
                      error_type=type(exc).__name__, error=str(exc))
        code = 1
    finally:
        provider.close()
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
