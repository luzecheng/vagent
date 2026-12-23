"""Discover actions and print a BEATS-compatible JSON block without rendering."""

import json
import sys
from pathlib import Path

from . import BEATS, BPM, LABELS, ORIGINAL, Dance


def register(sub):
    motion = sub.add_parser("motion", help="preview speech gestures and sequence shared robot moves")
    commands = motion.add_subparsers(dest="motion_command", required=True)
    preview = commands.add_parser(
        "preview", help="preview the Cycles speech gestures without rendering"
    )
    preview.add_argument("folder", type=Path)
    preview.add_argument("--lang", choices=("zh", "en"), default="zh")
    preview.add_argument("--json", action="store_true")
    catalog = commands.add_parser("list", help="list the Pulse Steps eight-count moves")
    catalog.add_argument("--json", action="store_true")
    plan = commands.add_parser("plan", help="print a shot's actions as JSON for robot2/beats.py")
    plan.add_argument("moves", nargs="*", metavar="pulse_NAME", help="ordered move IDs")
    plan.add_argument(
        "--original", action="store_true", help="use the complete Pulse Steps choreography"
    )
    plan.add_argument("--bpm", type=float, default=BPM, help="tempo in beats per minute (default 101)")


def _preview(args):
    from ..episode.beats_ast import parse
    from ..episode.check import _repo_on_path

    suffix = "_en" if args.lang == "en" else ""
    folder = args.folder
    timeline = json.loads((folder / f"timeline{suffix}.json").read_text(encoding="utf-8"))
    wav = folder / "build" / f"voice{suffix}.wav"
    beat_file = folder / "robot2" / "beats.py"
    cfg, beats = {}, {}
    if beat_file.is_file():
        parsed = parse(beat_file)
        if parsed.error:
            raise ValueError(parsed.error)
        if parsed.beats_dynamic:
            raise ValueError("动态 BEATS 请查看实际渲染生成的 motion_plan 文件。")
        beats = parsed.beats
        cfg = parsed.flags.get("CYCLES_LAKESIDE") or {}
    with _repo_on_path():
        from robotfilm.blender_cycles_episode import plan_presenter

        plan = plan_presenter(
            timeline,
            beats,
            wav,
            hook_duration=float(cfg.get("hook_duration", 4.5)),
            enabled=cfg.get("auto_motion", True),
        )
    if args.json:
        print(json.dumps(plan, ensure_ascii=False, indent=2))
    else:
        for c in plan["gesture_cues"]:
            accent = c.get("accent", c["start"])
            move = c.get("motion", {}).get("pose", "")
            print(f"{accent:6.2f}s  {c['gesture']:<22} {move:<14} {c['text']}")
        for c in plan["dance_cues"]:
            print(f"{c['start']:6.2f}s  {c['pose']}  手动编排")
    return 0


def run(args):
    if args.motion_command == "preview":
        try:
            return _preview(args)
        except (ValueError, OSError, KeyError, TypeError, AttributeError) as exc:
            print(f"无法预览动作。{exc}", file=sys.stderr)
            return 2
    if args.motion_command == "list":
        entries = [{"pose": key, "label": label, "beats": BEATS} for key, label in LABELS.items()]
        if args.json:
            print(json.dumps(entries, ensure_ascii=False, indent=2))
        else:
            for item in entries:
                print(f"{item['pose']:<18} {item['label']}  {item['beats']} 拍")
        return 0

    if bool(args.moves) == args.original:
        print("请选择一组 pulse_* 动作或单独使用 --original", file=sys.stderr)
        return 2
    try:
        dance = Dance(ORIGINAL if args.original else tuple(args.moves), args.bpm)
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return 2
    print(json.dumps({"walk": 0, "actions": dance.actions()}, indent=2))
    return 0
