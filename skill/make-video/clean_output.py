"""Finish one reviewed local project. Without --go this is a read-only plan.

The archive retains editable sources including robot2/motion_plan_zh.json and
robot2/motion_plan_en.json, voice tracks, timelines and derivative metadata.
"""
import argparse
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from vagent.delivery import MOVIES, finalize, promote_robot, repair_metadata, _trash as _trash_paths


def is_episode(d: Path) -> bool:
    """Legacy Robot folder detection for metadata repair only."""
    return not (d / "animation.json").is_file() and any(
        (d / item).is_file() for paths in MOVIES.values() for item in paths
    )


def clean(d: Path, go: bool, *, keep_audio: bool = False, keep_source: bool = False) -> None:
    """Legacy Python API. Keep Studio projects out of Robot-only promotion."""
    if not is_episode(d):
        return
    if keep_source and not any(d.glob("publish_notes*.md")):
        if go:
            films = {lang: d / rel for lang, paths in MOVIES.items() for rel in paths
                     if rel.startswith("robot2/") and (d / rel).is_file()}
            if films:
                promote_robot(d, films)
        return
    finalize(d, dry_run=not go)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("project", type=Path, help="单集工程目录")
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--go", action="store_true", help="归档工程，交付成片与文案，再清理明确的临时文件")
    action.add_argument("--repair-metadata", action="store_true", help="只修复旧版衍生视频的相对路径")
    parser.add_argument("--keep-audio", action="store_true", help="兼容旧命令，声音和时间轴始终保留")
    parser.add_argument("--no-clean", action="store_true", help="归档和交付，保留所有原文件")
    parser.add_argument("--zh", type=Path, help="本集中文成片，相对于工程目录")
    parser.add_argument("--en", type=Path, help="本集英文成片，相对于工程目录")
    parser.add_argument("--label", help="可选的独立版本名")
    args = parser.parse_args(argv)
    try:
        if args.repair_metadata:
            root = args.project
            if not root.is_dir() or root.is_symlink():
                raise ValueError("需要真实的工程目录")
            projects = [root] if is_episode(root) else [
                p for p in root.iterdir() if not p.is_symlink() and p.is_dir() and is_episode(p)
            ]
            for project in projects:
                print(project.name, repair_metadata(project))
            return 0
        movies = {lang: getattr(args, lang) for lang in ("zh", "en") if getattr(args, lang)}
        finalize(args.project, movies=movies or None, label=args.label,
                 dry_run=not args.go, cleanup=not args.no_clean)
        return 0
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        print(f"交付未完成，请检查工程和已生成的副本。{exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
