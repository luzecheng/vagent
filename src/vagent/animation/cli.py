"""Command surface for Animation Studio. Keep GPU and TTS imports off the help path."""

import json
import subprocess
import sys
from pathlib import Path


def register(sub):
    studio = sub.add_parser("animation", help="VAgent Animation Studio | full-screen 3D story films")
    actions = studio.add_subparsers(dest="operation", required=True)
    from .cinema_v3.project import PHASES as cinema_phases
    cinema = actions.add_parser("cinema", help="produce local widescreen Cinema V3 projects")
    cinema.add_argument("folders", nargs="+", type=Path, metavar="PROJECT")
    cinema.add_argument("--phase", choices=cinema_phases, required=True)
    cinema.add_argument("--library", type=Path, help="verified Curly V2 library for new bakes")
    from .v2 import PHASES
    release = actions.add_parser("v2", help="produce or review a silent Blender animation release")
    release.add_argument("folder", type=Path)
    release.add_argument("--phase", choices=PHASES, required=True)
    release.add_argument("--source", type=Path, help="V1 project for init or all")
    release.add_argument("--preview", action="store_true", help="render selected small frames")
    batch = actions.add_parser("batch", help="run a YAML queue of V2 projects")
    batch.add_argument("manifest", type=Path)
    batch.add_argument("--preview", action="store_true")
    notes = actions.add_parser("notes", help="prepare offline social posts for Curly episodes")
    notes.add_argument("folders", nargs="+", type=Path, metavar="PROJECT")
    notes.add_argument("--draft", action="store_true", help="write separate copy for preview.mp4")
    actions.add_parser("assets", help="list characters, worlds, actions and shot choices")
    gallery = actions.add_parser("library", help="build an offline index of animation projects")
    gallery.add_argument("root", type=Path, nargs="?", default=Path("output/Animation-Studio"))
    for name in ("scaffold", "preview", "render", "pilot"):
        p = actions.add_parser(
            name,
            help={
                "scaffold": "turn an English or Chinese story into an editable project",
                "pilot": "render the silent Curly S01E01 pilot",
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
        if args.operation == "notes":
            from .publishing import write_notes

            for folder in args.folders:
                print(write_notes(folder, draft=args.draft))
            return 0
        if args.operation == "cinema":
            from .cinema_v3.workflow import run as cinema
            failed = False
            for folder in args.folders:
                try:
                    print(cinema(folder, args.phase, library=args.library))
                except (ValueError, RuntimeError, OSError, subprocess.CalledProcessError) as exc:
                    print(f"Cinema V3 [{folder}]: {exc}", file=sys.stderr)
                    failed = True
            return int(failed)
        if args.operation in ("v2", "batch"):
            from .v2 import workflow
            if args.operation == "batch":
                print(workflow.batch(args.manifest, quick=args.preview))
            else:
                print(workflow.run(args.folder, args.phase, quick=args.preview, source=args.source))
            return 0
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
            raw = default.read_text(encoding="utf-8")
            doc = json.loads(raw)
            if isinstance(doc, dict) and doc.get("format") in ("vagent.cinema/3", "vagent.cinema.episode/1"):
                if args.board or args.operation not in ("preview", "render"):
                    raise ValueError("Edit animation.json and use animation preview/render or cinema")
                from .cinema_v3.workflow import run as cinema
                print(cinema(folder, args.operation))
                return 0
            if isinstance(doc, dict) and doc.get("format") == "vagent.animation/2":
                if args.board or args.operation not in ("preview", "render"):
                    raise ValueError("Use animation preview/render with the project’s config/ files")
                from .v2.workflow import run as produce_v2
                print(produce_v2(folder, "film", quick=args.operation == "preview"))
                return 0
            if isinstance(doc, dict) and doc.get("format") == "vagent.curly.episode/1":
                if args.board:
                    raise ValueError("本集的 --board 不能用于渲染。请在 studio.html 导入审片备注。")
                if args.operation != "render":
                    raise ValueError("Use animation render <folder> for the full Curly S01E01 episode")
                from .curly.full_project import CurlyEpisode
                from .curly.full_production import render

                CurlyEpisode.model_validate(doc)
                print(render(folder))
                return 0
            if args.board:
                raw = args.board.read_text(encoding="utf-8")
                doc = json.loads(raw)
            if isinstance(doc, dict) and doc.get("format") == "vagent.curly/1":
                if args.operation != "pilot" or args.board:
                    raise ValueError("Use animation pilot <folder> for the fixed Curly S01E01 scene")
                from .curly.production import pilot as render_curly

                print(render_curly(folder))
                return 0
            board = read_board(raw)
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
