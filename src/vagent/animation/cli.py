"""Command surface for Animation Studio. Keep GPU and TTS imports off the help path."""

import json
import os
import subprocess
import sys
from pathlib import Path


def register(sub):
    studio = sub.add_parser("animation", help="VAgent Animation Studio | full-screen 3D story films")
    actions = studio.add_subparsers(dest="operation", required=True)
    cache = actions.add_parser("cache", help="查看系列底片缓存、作品库限额与磁盘余量")
    cache.add_argument("folder", type=Path, help="单集工程目录")
    cache.add_argument("--trim", action="store_true", help="在作品库空闲时将旧底片缓存缩减至配置上限")
    cache.add_argument("--json", action="store_true")
    scene = actions.add_parser("shot-scene", help="为指定镜头绑定或撤回本集的独立修订场景")
    scene.add_argument("folder", type=Path, help="单集工程目录")
    scene.add_argument("--shot", action="append", required=True, metavar="ID", help="镜号，可重复指定")
    binding = scene.add_mutually_exclusive_group(required=True)
    binding.add_argument("--file", help="与 scene.blend 同目录、同时间线的修订版 .blend 文件名")
    binding.add_argument("--clear", action="store_true", help="改回主场景，保留修订文件")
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
    series.add_argument("--mood", help="可选：开集同步生成氛围参考图并提取 Blender 光向/色温/景深定调")
    series.add_argument("--mood-ref", type=Path, help="可选：复用已有氛围参考图定调（绝不当贴图）")
    lookdev = actions.add_parser("lookdev", help="生成/导入氛围参考图并在 Blender 中对照光向、色温、景深调光")
    lookdev.add_argument("folder", type=Path, help="工程目录")
    lookdev.add_argument("--mood", default="", help="氛围/光影描述（用于生成 build/lookdev/mood_ref.png）")
    lookdev.add_argument("--ref", type=Path, help="已有氛围参考图路径（绝不当贴图使用）")
    lookdev.add_argument("--image-provider", default="auto", choices=["auto", "gemini", "openai", "agy"],
                         help="生成氛围参考图后端（默认 auto）")
    lookdev.add_argument("--provider", default="auto", choices=["auto", "gemini", "openai", "agy", "pixel"],
                         help="分析参考图提取光向/色温/景深后端（默认 auto）")
    lookdev.add_argument("--model", help="可选模型名覆盖")
    lookdev.add_argument("--spec-json", type=Path, help="离线灯光规格 JSON（跳过模型分析）")
    lookdev.add_argument("--render-compare", action="store_true", help="用 Blender 渲染对照图并拼出 compare.jpg")
    lookdev.add_argument("--rounds", type=int, default=1, help="对照调光轮次（默认 1，配合 --render-compare 可设 2）")
    lookdev.add_argument("--frame", type=int, default=1, help="Blender 试拍帧号（默认 1）")
    lookdev.add_argument("--samples", type=int, default=4, help="Blender 试拍采样数（默认 4）")
    lookdev.add_argument("--activate", action="store_true", help="激活此定调，后续预览与成片渲染自动套用")
    lookdev.add_argument("--write-blend", action="store_true", help="将调好的灯光与景深直接写回 scene.blend（自动备份）")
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
    adventure.add_argument("--mood", help="可选：开集同步生成氛围参考图并提取 Blender 光向/色温/景深定调")
    adventure.add_argument("--mood-ref", type=Path, help="可选：复用已有氛围参考图定调（绝不当贴图）")
    checks = actions.add_parser("checks", help="list reusable production lessons or check one local edit")
    checks.add_argument("folder", type=Path, nargs="?")
    checks.add_argument("--video", type=Path, help="check this MP4 instead of the project's named cut")
    checks.add_argument("--board", type=Path, help="use this board instead of the delivered board")
    checks.add_argument("--strict", action="store_true", help="require measured, passing motion checks")
    props = actions.add_parser("interactions", help="check a storyboard and baked prop contacts before rendering")
    props.add_argument("folder", type=Path)
    props.add_argument("--plan-only", action="store_true", help="validate roles, shot windows and handoffs only")
    props.add_argument("--out", type=Path, help="store evidence outside the production folder")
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
                "pilot": "render an adventure action test or the silent Curly S01E01 pilot",
                "preview": "synthesize speech and inspect the actual 3D shots",
                "render": "run preflight and render using the project's production profile",
            }[name],
        )
        if name in ("scaffold", "preview", "render"):
            p.add_argument("--engine", choices=("auto", "metal"), default="auto",
                           help="默认沿用工程引擎。metal 使用本地原生程序化 3D 分镜，不转换 Blender 场景")
        if name == "scaffold":
            from .board import ASSETS

            p.add_argument("script", type=Path, nargs="?", help="故事文本，或 Metal JSON 分镜（省略生成 Metal 示例）")
            p.add_argument("--mix", type=Path, help="Metal 分镜的 48 kHz 双声道 WAV 混音")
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
        if name in ("preview", "render"):
            p.add_argument("--rerender-shot", dest="force_shots", action="append", metavar="ID",
                           help="强制重绘系列分镜中的指定镜头，可重复。其余镜头仍校验版本并补齐缺帧")


def scaffold(script, folder, **options):
    from .board import plan_story

    text = script.read_text(encoding="utf-8-sig")
    board = plan_story(text, **options)
    if folder.exists() and (not folder.is_dir() or any(folder.iterdir())):
        raise ValueError(f"{folder} is not empty. Use a fresh folder or render an existing project.")
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"script_{board.lang}.txt").write_text(text, encoding="utf-8")
    (folder / "animation.json").write_text(board.model_dump_json(indent=2), encoding="utf-8")
    from ..qa.motion_review import prepare

    prepare(folder)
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


def _report_render(folder, output, *, final):
    print(output)
    if final:
        _deliver(folder, output)


def run(args):
    from .board import ASSETS
    from .family import read_board

    try:
        if args.operation == "shot-scene":
            from .series_cache import bind_shots

            bind_shots(args.folder, args.shot, args.file)
            print(f"镜头 {'、'.join(args.shot)} 使用 {args.file or 'scene.blend'}，请重新预演并审看。")
            return 0
        if args.operation == "cache":
            from . import refine, series_space

            project = refine._validate_project(args.folder)
            if not (project / "animation.json").is_file():
                raise ValueError("请指定含 animation.json 的单集工程目录")
            if args.trim:
                with refine.production_slot(project):
                    report = series_space.enforce(project, "preview", keep=set())
            else:
                report = series_space.inspect_cache(project)
            if args.json:
                print(json.dumps(report, ensure_ascii=False, indent=2))
            else:
                print(f"本集预演 {report['preview_frames']} 张，高清 {report['candidate_frames']} 张。"
                      f"作品库缓存 {report['cache_bytes']/2**20:.1f}/{report['limit_bytes']/2**20:.0f} MiB，"
                      f"磁盘可用 {report['free_bytes']/2**30:.2f} GiB。")
                if args.trim:
                    print(f"回收 {report['evicted_frames']} 张旧底片。")
            return 0
        if args.operation == "refine":
            from .refine import command

            return command(args)
        if args.operation == "series":
            from .series import create

            out_dir = args.out.resolve()
            board_path = create(out_dir, args.key, args.episode, title=args.title, mode=args.mode,
                                short_request=args.short_request)
            print(board_path)
            if args.mood or args.mood_ref:
                from .lookdev import run_lookdev

                ld = run_lookdev(out_dir, mood=args.mood or "", ref=args.mood_ref)
                print(f"Look-dev ready: {ld['spec_path']} (ref={ld['reference_image']}, provider={ld['provider']})")
            return 0
        if args.operation == "lookdev":
            from .lookdev import run_lookdev

            res = run_lookdev(
                args.folder.resolve(),
                mood=args.mood,
                ref=args.ref,
                image_provider=args.image_provider,
                analyze_provider=args.provider,
                model=args.model,
                spec_json=args.spec_json,
                render_compare=args.render_compare,
                rounds=args.rounds,
                frame=args.frame,
                samples=args.samples,
                activate=args.activate,
                write_blend=args.write_blend,
            )
            kl = res["spec"]["key_light"]
            dof = res["spec"]["camera_dof"]
            print(
                f"✅ Look-Dev ({res['provider']}, activated={res['activated']})\n"
                f"   氛围参考图（仅作布光参考，绝不当贴图）: {res['reference_image']}\n"
                f"   灯光与景深规格: {res['spec_path']}\n"
                f"   主光: az={kl['azimuth_deg']}° el={kl['elevation_deg']}° {kl['kelvin']}K E={kl['energy']} | "
                f"景深: f/{dof['aperture_fstop']} | 曝光: {res['spec']['color_management']['exposure']}"
            )
            if res.get("compare_path"):
                print(f"   左右对照图: {res['compare_path']}")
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
            from .metal import selected as is_metal
            if is_metal(board):
                from .metal.scene import validate
                board = validate(board)
            job = plan(board)
            if args.review is not None:
                from .series_render import record_review

                record_review(root, board, args.review)
                print(root / "build/series/review.json")
                return 0
            tail = "请静音核对运动和转场" if is_metal(board) else "表演和笑点需静音审看"
            print(f"{board['title']} · {board.get('mode', 'Metal')} · {len(board['shots'])} 镜 · "
                  f"{job['frames']} 帧 · {len(job['samples'])} 张底片 · 分镜结构通过，{tail}")
            if needs_editorial(board):
                from .editorial import evaluate, summary
                print(summary(evaluate(root)))
            return 0
        if args.operation == "interactions":
            from ..qa.v2.project import read
            from ..qa.v2.prop_preflight import inspect

            root = args.folder.resolve()
            out = args.out or root/"build"
            from .series import cinema_edit

            report = inspect(root, cinema_edit(root, read(root/"animation.json")),
                             out=out, plan_only=args.plan_only, explicit=True)
            name = "interaction_brief.json" if args.plan_only else "interaction_preflight.md"
            print(f"{report['status']} · {report['frames_read']} frames · {out / name}")
            if args.plan_only:
                if report["unplanned_shots"]:
                    print("请核对尚未编排交互的镜头 " + "、".join(report["unplanned_shots"]))
                return int(report["status"] != "planned")
            if report.get("error"):
                print(report["error"], file=sys.stderr)
            for issue in report["findings"]:
                print(f"{issue['scene_id']} · F{issue['start_frame']}–{issue['end_frame_exclusive']-1}"
                      f" · {issue['prop']} · {issue['type']}")
            return int(report["status"] == "blocked")
        if args.operation == "checks":
            from ..qa.lessons import catalog
            from ..qa.motion_review import LABELS, check_project

            if not args.folder:
                if args.video or args.board or args.strict:
                    raise ValueError("Specify a project folder")
                for key, item in catalog().items():
                    print(f"{key} · {item.title} · {item.reuse}\n  {item.prevention}")
                return 0
            report = check_project(args.folder, video=args.video, board_path=args.board, strict=args.strict)
            print(f"{LABELS[report['status']]} | {args.folder / report['file']}")
            for item in report["checks"]:
                print(f"  {LABELS[item['status']]} · {item['title']} · {', '.join(item['shots'])}")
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
                    result = cinema(folder, args.phase, library=args.library)
                    _report_render(folder, result, final=args.phase in ("render", "compose"))
                except (ValueError, RuntimeError, OSError, subprocess.CalledProcessError) as exc:
                    print(f"Cinema V3 [{folder}]: {exc}", file=sys.stderr)
                    failed = True
            return int(failed)
        if args.operation in ("v2", "batch"):
            from .v2 import workflow
            if args.operation == "batch":
                print(workflow.batch(args.manifest, quick=args.preview, on_release=_deliver))
            else:
                print(workflow.run(args.folder, args.phase, quick=args.preview, source=args.source))
                if not args.preview and args.phase in ("film", "all"):
                    _deliver(args.folder)
            return 0
        if args.operation == "adventure":
            from .wild import start_episode

            out_dir = args.out.resolve()
            print(start_episode(args.manifest.resolve(), args.episode, out_dir,
                                legacy_portrait=args.legacy_portrait))
            if args.mood or args.mood_ref:
                from .lookdev import run_lookdev

                ld = run_lookdev(out_dir, mood=args.mood or "", ref=args.mood_ref)
                print(f"Look-dev ready: {ld['spec_path']} (ref={ld['reference_image']}, provider={ld['provider']})")
            return 0
        if args.operation == "library":
            from .viewer import library

            print(library(args.root.resolve()))
            return 0
        if args.operation == "assets":
            print(json.dumps(ASSETS, indent=2))
            return 0
        if args.operation == "scaffold":
            if args.engine == "metal":
                from .metal.project import scaffold as metal_scaffold

                if args.animal or args.world != "forest":
                    raise ValueError("请在 Metal 分镜中定义角色与场景")
                board = metal_scaffold(args.out, script=args.script, title=args.title,
                                       lang=args.lang, mix=args.mix)
                print(f"Metal · {len(board['shots'])} 镜 · {args.out/'animation.json'}")
                if args.auto:
                    from .series_render import produce
                    print(produce(args.out, board, preview=True))
                    print("请先静音审看并完成带声预审，再运行 animation render")
                return 0
            if not args.script or args.mix:
                raise ValueError("请提供故事文本。JSON 分镜或 --mix 请使用 --engine metal")
            from ..cli import load_env_file
            load_env_file()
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
            from .metal import selected as is_metal
            if is_metal(doc):
                if args.board or args.operation not in ("preview", "render"):
                    raise ValueError("请编辑工程内的 animation.json 并运行 animation preview 或 render")
                from .series_render import produce as produce_native
                final = args.operation == "render"
                movie = produce_native(args.folder, doc, preview=not final, force_shots=args.force_shots or ())
                _report_render(args.folder, movie, final=final)
                return 0
            if getattr(args, "engine", "auto") == "metal":
                raise ValueError("该工程不是 Metal 分镜。请用 animation scaffold --engine metal 创建独立工程")
            if args.operation in ("preview", "render"):
                from ..cli import load_env_file
                load_env_file()
            if getattr(args, "force_shots", None):
                from . import series, series_render

                edit = series.cinema_edit(folder, doc)
                if args.board or edit.get("production") != series.PRODUCTION:
                    raise ValueError("--rerender-shot 只适用于已保存分镜的横屏系列工程")
                final = args.operation == "render"
                movie = series_render.produce(args.folder, edit, preview=not final, force_shots=args.force_shots)
                _report_render(args.folder, movie, final=final)
                return 0
            if isinstance(doc, dict) and doc.get("format") in ("vagent.cinema/3", "vagent.cinema.episode/1"):
                if args.board or args.operation not in ("preview", "render"):
                    raise ValueError("Edit animation.json and use animation preview/render or cinema")
                from .cinema_v3.workflow import run as cinema
                _report_render(args.folder, cinema(folder, args.operation), final=args.operation == "render")
                return 0
            if isinstance(doc, dict) and doc.get("format") == "vagent.animation/2":
                if args.board or args.operation not in ("preview", "render"):
                    raise ValueError("Use animation preview/render with the project’s config/ files")
                from .v2.workflow import run as produce_v2
                result = produce_v2(folder, "film", quick=args.operation == "preview")
                _report_render(args.folder, result, final=args.operation == "render")
                return 0
            if isinstance(doc, dict) and doc.get("format") == "vagent.curly.episode/1":
                if args.board:
                    raise ValueError("本集的 --board 不能用于渲染。请在 studio.html 导入审片备注。")
                if args.operation != "render":
                    raise ValueError("Use animation render <folder> for the full Curly S01E01 episode")
                from .curly.full_project import CurlyEpisode
                from .curly.full_production import render

                CurlyEpisode.model_validate(doc)
                _report_render(args.folder, render(folder), final=True)
                return 0
            if args.board:
                from .series import FORMAT, cinema_edit

                if isinstance(doc, dict) and cinema_edit(folder, doc).get("format") == FORMAT:
                    raise ValueError("本集使用独立横屏分镜，请在工程内编辑 cinema.json")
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
        if args.operation == "pilot":
            from .wild import WildBoard, pilot

            if not isinstance(board, WildBoard):
                raise ValueError("animation pilot requires a vagent.wild/1 storyboard")
            print(pilot(board, folder, args.workers))
            return 0
        from .render import produce

        preview = args.operation == "preview"
        result = produce(board, folder, preview=preview, workers=getattr(args, "workers", 1))
        project = args.out if args.operation == "scaffold" else args.folder
        _report_render(project, result, final=not preview)
        return 0
    except (ValueError, RuntimeError, OSError, subprocess.CalledProcessError) as exc:
        print(f"Animation Studio: {exc}", file=sys.stderr)
        return 1
