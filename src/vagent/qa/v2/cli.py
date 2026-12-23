"""Offline, additive command. No environment files, provider dispatch or promotion."""
from __future__ import annotations

from pathlib import Path
import subprocess
import sys
from uuid import uuid4


def register(sub):
    parser = sub.add_parser("critic-v2", help="audit a delivered MP4 with local scene evidence")
    parser.add_argument("folder", type=Path, help="source episode or storyboard project")
    parser.add_argument("--video", type=Path, help="override the delivered MP4")
    parser.add_argument("--intent", type=Path, help="event rules (default PROJECT/critic_intent.json if present)")
    parser.add_argument("--lang", choices=("zh", "en"))
    parser.add_argument("--asr", choices=("base", "small", "large-v3-turbo"), help="cached Whisper model only")
    parser.add_argument("--reference", type=Path, help="known-good master of this exact cut")
    parser.add_argument("--out", type=Path, help="new run directory, never overwritten")
    parser.add_argument("--strict", action="store_true", help="exit 1 on unresolved or blocked checks")
    parser.add_argument("--repair", action="store_true", help="restore localized frame damage in an isolated candidate")
    parser.add_argument("--max-attempts", type=int, choices=(1, 2), default=1)


def run(args):
    from ...animation.v2.cache import save
    from .engine import audit, write_report
    from .project import read
    from .repair import plan, repair

    try:
        root = args.folder.resolve()
        dest = (args.out or (root.parent / "Critic-V2" / f"{root.name}-{uuid4().hex[:12]}")).resolve()
        if dest.exists():
            raise ValueError("Use a new --out directory to preserve previous evidence")
        reference = args.reference
        if args.repair:
            master = (root / "animation_zh.mp4").resolve()
            if dest.is_relative_to(root) or args.video is None or args.video.resolve() == master:
                raise ValueError("--repair needs a separate --video and an output outside the project")
            if reference and reference.resolve() != master:
                raise ValueError("Repairs require the reviewed master in PROJECT")
            reference = master
        intent = read(args.intent) if args.intent else None
        report = audit(root, args.video, intent, lang=args.lang, asr=args.asr, reference=reference)
        dest.mkdir(parents=True)
        print(write_report(report, dest / "before" if args.repair else dest), flush=True)
        save(dest / "plan.json", plan(report))
        status = report["status"]
        if args.repair:
            log = repair(root, dest, report, max_attempts=args.max_attempts, asr=args.asr)
            print(dest / "attempts.json")
            if log["status"] != "verified":
                print("Candidate was not verified", file=sys.stderr)
                return 1
            status = log["attempts"][-1]["comparison"]["candidate_status"]
            print("Localized repair verified. Production master unchanged.")
        print(status)
        return int(args.strict and status != "measured")
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, subprocess.SubprocessError) as exc:
        print(f"critic-v2 failed: {exc}", file=sys.stderr)
        return 2
