"""Command surface for Animation Studio. Keep GPU and TTS imports off the help path."""

import json
import subprocess
import sys
from pathlib import Path


def register(sub):
    studio = sub.add_parser("animation", help="VAgent Animation Studio | full-screen 3D story films")
    actions = studio.add_subparsers(dest="operation", required=True)
    actions.add_parser("assets", help="list characters, worlds, actions and shot choices")
    gallery = actions.add_parser("library", help="build an offline index of animation projects")
    gallery.add_argument("root", type=Path, nargs="?", default=Path("output/Animation-Studio"))
    for name in ("scaffold", "preview", "render"):
        p = actions.add_parser(
            name,
            help={
                "scaffold": "turn an English or Chinese story into an editable project",
                "preview": "synthesize speech and inspect the actual 3D shots",
                "render": "run preflight, then export the full 1080×1920 film",
            }[name],
        )
        if name == "scaffold":
            from .board import ASSETS

            p.add_argument("script", type=Path)
            p.add_argument("--out", type=Path, required=True, help="new episode folder")
            p.add_argument("--title")
            p.add_argument("--animal", choices=ASSETS["animal"])
            p.add_argument("--lang", choices=ASSETS["lang"], help="source language, no translation")
            p.add_argument("--world", choices=ASSETS["world"], default="forest")
            p.add_argument("--auto", action="store_true", help="also preview and render")
        else:
            p.add_argument("folder", type=Path)
            p.add_argument("--board", type=Path, help="use an edited board exported by the preview page")
        if name != "preview":
            p.add_argument("--workers", type=int, choices=range(1, 7), default=3)


def scaffold(script, folder, **options):
    from .board import plan_story

    text = script.read_text(encoding="utf-8-sig")
    board = plan_story(text, **options)
    if folder.exists() and (not folder.is_dir() or any(folder.iterdir())):
        raise ValueError(f"{folder} is not empty. Use a fresh folder or render an existing project.")
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"script_{board.lang}.txt").write_text(text, encoding="utf-8")
    (folder / "animation.json").write_text(board.model_dump_json(indent=2), encoding="utf-8")
    return board


def run(args):
    from .board import ASSETS
    from .family import read_board

    try:
        if args.operation == "library":
            from .viewer import library

            print(library(args.root.resolve()))
            return 0
        if args.operation == "assets":
            print(json.dumps(ASSETS, indent=2))
            return 0
        if args.operation == "scaffold":
            folder = args.out.resolve()
            board = scaffold(
                args.script,
                folder,
                lang=args.lang,
                title=args.title,
                animal=args.animal,
                default_world=args.world,
            )
            print(f"{len(board.shots)} shots | {folder/'animation.json'}")
        else:
            folder = args.folder.resolve()
            default = folder / "animation.json"
            if not default.is_file():
                raise ValueError(f"Missing Animation Studio project {default}")
            board = read_board((args.board or default).read_text(encoding="utf-8"))
        for note in board.notes:
            print(note, file=sys.stderr)
        if args.operation == "scaffold" and not args.auto:
            return 0
        from .render import produce

        print(
            produce(
                board, folder, preview=args.operation == "preview", workers=getattr(args, "workers", 1)
            )
        )
        return 0
    except (ValueError, RuntimeError, OSError, subprocess.CalledProcessError) as exc:
        print(f"Animation Studio: {exc}", file=sys.stderr)
        return 1
