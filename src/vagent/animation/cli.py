"""Command surface for Animation Studio. Keep GPU and TTS imports off the help path."""

import json
import os
import subprocess
import sys
from pathlib import Path


def register(sub):
    studio = sub.add_parser("animation", help="VAgent Animation Studio | full-screen 3D story films")
    actions = studio.add_subparsers(dest="operation", required=True)
    from .refine import register as register_refine
    register_refine(actions)
    from .series import ARCS, LOOKS
    series = actions.add_parser("series", help="create an editable widescreen series shot board")
    series.add_argument("key", choices=LOOKS)
    series.add_argument("--episode", required=True, type=int)
    series.add_argument("--title", help="episode title without series name or number")
    series.add_argument("--mode", choices=ARCS, help="default Curly gag / WildHeart story")
    series.add_argument("--short-request", help="仅限用户明确要求制作短篇，记录本集要求原文")
    series.add_argument("--out", required=True, type=Path)
    editorial = actions.add_parser("editorial", help="卷卷整集剧本、静音预演与成片评审")
    editorial.add_argument("folder", type=Path)
    editorial.add_argument("--stage", choices=("script", "preview", "final"), default="script")
    editorial.add_argument("--json", action="store_true")
    operation = editorial.add_mutually_exclusive_group()
    operation.add_argument("--ai", action="store_true", help="本地编剧和首看观众分别评议完整剧本")
    operation.add_argument("--template", action="store_true", help="输出与当前版本绑定的评审表")
    operation.add_argument("--submit", type=Path, help="提交独立审稿或审片记录 JSON")
    direction = actions.add_parser("direction", help="check story beats, transitions and shot timing offline")
    direction.add_argument("folder", type=Path)
    direction.add_argument("--review", help="record a specific observation after watching the current silent preview")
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
    adventure = actions.add_parser(
        "adventure", help="create one editable animal adventure from a season and shot board"
    )
    adventure.add_argument("manifest", type=Path)
    adventure.add_argument("--episode", type=int, required=True)
    adventure.add_argument("--out", type=Path, required=True)
    adventure.add_argument("--legacy-portrait", action="store_true", help="explicitly rebuild the old vertical edition")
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


def _deliver(folder: Path, movie: Path | None = None):
    """Only CLI release actions may finalize, never a gallery scan or an internal render stage."""
    if os.environ.get("VAGENT_REVIEW_RENDER_ONLY") == "1":
        return

    from ..delivery import finalize, read_notes, wildheart_partner

    if folder.is_symlink():
        raise ValueError(f"请使用实际的工程目录 {folder}")
    folder = folder.resolve()
    # A series render returns build/series/candidate.mp4, even if a previous cut exists.
    if movie is not None and Path(movie).absolute().parent != folder:
        print(f"候选片 {movie} 保留在工程中，暂不归档。", file=sys.stderr)
        return
    board_path, review_path = folder / "rendered.json", folder / "review.json"
    if not all(p.is_file() and not p.is_symlink() for p in (board_path, review_path)):
        print(f"{folder} 缺少正式成片验收记录，保留工程，暂不归档。", file=sys.stderr)
        return
    board = json.loads(board_path.read_bytes())
    review = json.loads(review_path.read_bytes())
    if not isinstance(board, dict) or not board or not isinstance(review, dict) or not review:
        raise ValueError(f"无效的成片验收记录 {folder}")
    if board.get("production") == "animatic" or review.get("preview"):
        print(f"{folder} 为预演或动态分镜，暂不归档。", file=sys.stderr)
        return
    name = board.get("movie") or review.get("file")
    lang = board.get("lang") or review.get("lang") or ("en" if name == "animation_en.mp4" else "zh")
    if lang not in ("zh", "en"):
        raise ValueError(f"无法识别成片语言 {board_path}")
    name = name or f"animation_{lang}.mp4"
    if not isinstance(name, str) or Path(name).name != name or name == "preview.mp4":
        raise ValueError(f"无效的成片文件名 {board_path}")
    film = folder / name
    if movie is not None and Path(movie).absolute() != film:
        raise ValueError(f"成片与渲染记录不符 {board_path}")
    if not film.is_file() or film.is_symlink():
        raise ValueError(f"缺少正式成片 {film}")
    try:
        read_notes(folder, lang)
    except ValueError as exc:
        print(f"{exc}。请先补写或审校发布文案，保留工程，暂不归档。", file=sys.stderr)
        return
    from ..qa.review_evidence import report_paths, review_options
    from ..qa.video_review import ensure_video_review

    vrep = ensure_video_review(
        folder, film, lang,
        auto_fix=os.environ.get("VAGENT_VIDEO_REVIEW_AUTO_FIX") == "1",
        agent_fix=os.environ.get("VAGENT_VIDEO_REVIEW_AGENT_FIX") == "1",
        **review_options(),
    )
    print(
        f"[原生视频审片 {lang}] {vrep['status']} · 连续通过 "
        f"{vrep['consecutive_clean_passes']}/{vrep['clean_passes_required']} · {vrep['md_path']}",
        file=sys.stderr,
    )
    partner = wildheart_partner(folder, board)
    if partner is not None:
        other_lang = "en" if lang == "zh" else "zh"
        if not report_paths(partner, other_lang)[0].is_file():
            print("本版已审片，待同集另一语言审片后一起交付。", file=sys.stderr)
            return
    finalize(folder, movies={lang: film})


def run(args):
    from .board import ASSETS
    from .family import read_board

    try:
        if args.operation == "refine":
            from .refine import command

            return command(args)
        if args.operation == "series":
            from .series import create

            print(create(args.out.resolve(), args.key, args.episode, title=args.title, mode=args.mode,
                         short_request=args.short_request))
            return 0
        if args.operation == "editorial":
            from .editorial import evaluate, summary

            report = evaluate(args.folder.resolve(), args.stage, ai=args.ai, submit=args.submit,
                              template=args.template)
            print(json.dumps(report, ensure_ascii=False, indent=2)
                  if args.json or args.template else summary(report))
            return 0 if args.template or report["status"] == "advance" else 1
        if args.operation == "direction":
            from .series import cinema_edit, needs_editorial, plan, read

            root = args.folder.resolve()
            board = cinema_edit(root, read(root / "animation.json"))
            job = plan(board)
            if args.review is not None:
                from .series_render import record_review

                record_review(root, board, args.review)
                print(root / "build/series/review.json")
                return 0
            print(f"{board['title']} · {board['mode']} · {len(board['shots'])} 镜 · "
                  f"{job['frames']} 帧 · {len(job['samples'])} 张底片 · 分镜结构通过，表演和笑点需静音审看")
            if needs_editorial(board):
                from .editorial import evaluate, summary
                print(summary(evaluate(root)))
            return 0
        if args.operation == "notes":
            from .publishing import write_notes

            for folder in args.folders:
                print(write_notes(folder, draft=args.draft))
                if not args.draft:
                    _deliver(folder)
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
        if args.operation == "adventure":
            from .wild import start_episode

            out_dir = args.out.resolve()
            print(start_episode(args.manifest.resolve(), args.episode, out_dir,
                                legacy_portrait=args.legacy_portrait))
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
