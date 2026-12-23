"""vagent command line: run | check | watch | audition | doctor | demo | youtube."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

from . import config as configmod
from .log import RunLog


def load_env_file() -> None:
    """Machine-local settings (e.g. VAGENT_CLAUDE_PROXY) from <project>/.env; real env vars win."""
    path = configmod.PROJECT / ".env"
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            name, value = line.split("=", 1)
            os.environ.setdefault(name.strip(), value.strip())


def read_script(args) -> tuple[str, str]:
    if args.text:
        return args.text, "text"
    if args.file and args.file != "-":
        path = Path(args.file)
        return path.read_text(encoding="utf-8"), path.stem
    if not sys.stdin.isatty():
        return sys.stdin.read(), "stdin"
    raise SystemExit("no script: give a file, --text \"...\", or pipe text on stdin")


def overrides(args) -> dict:
    out: dict = {}
    if getattr(args, "allow_long", False):
        out.setdefault("duration", {})["allow_long"] = True
    if getattr(args, "disclaimer", None):
        out["disclaimer_override"] = args.disclaimer
    if getattr(args, "landscape", False):
        out.setdefault("video", {})["landscape_16x9"] = True
    if getattr(args, "adapt_zh", False):
        out.setdefault("script", {})["allow_zh_adaptation"] = True
    if getattr(args, "tts", None) and getattr(args, "command", None) == "run":
        out["tts_mode"] = args.tts
    return out


def main(argv=None) -> int:
    tokens = sys.argv[1:] if argv is None else list(argv)
    from .studio import commands as studio_commands
    desk = len(tokens) >= 2 and tokens[0] == "studio" and tokens[1] in studio_commands.COMMANDS
    local_review = tokens[:1] == ["video-review"] and any(
        option in tokens for option in ("--template", "--submit", "--review-json", "--help", "-h")
    )
    if not local_review and not desk and tokens[:1] not in (["x"], ["critic-v2"]) and tokens[:2] not in (
        ["animation", "cinema"], ["animation", "library"], ["animation", "notes"],
        ["animation", "checks"], ["animation", "interactions"], ["animation", "series"],
        ["animation", "direction"], ["animation", "adventure"], ["animation", "editorial"],
        ["animation", "refine"], ["animation", "cache"], ["animation", "shot-scene"],
        ["animation", "scaffold"], ["animation", "preview"], ["animation", "render"],
    ):
        load_env_file()
    parser = argparse.ArgumentParser(prog="vagent", description="Chinese script in, zh + en short videos out.")
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="produce videos for one script")
    run.add_argument("file", nargs="?", help="script .txt/.md, or - for stdin")
    run.add_argument("--text", help="script text inline")
    run.add_argument("--out", help="output directory (default output/YYYY-MM-DD_<slug>)")
    run.add_argument("--allow-long", action="store_true", help="render past the 140s hard cap instead of pausing")
    run.add_argument("--disclaimer", choices=["on", "off"], help="force the disclaimer on or off")
    run.add_argument("--adapt-zh", action="store_true",
                     help="use the saved Chinese adaptation for narration; default keeps source wording")
    run.add_argument("--landscape", action="store_true", help="also render en_x_16x9.mp4")
    run.add_argument("--tts", choices=["config", "fast", "final", "kokoro", "cosyvoice"], default="config",
                     help="Chinese TTS channel: config (default), fast/kokoro (~20s local draft), or final/cosyvoice")
    run.add_argument("--stage", choices=["audio", "plan", "all"], default="all", help="stop after this stage")
    chk = sub.add_parser("check", help="rerun the automatic checks on an output folder and rewrite its report.md")
    chk.add_argument("folder")
    from .qa.v2 import cli as critic_v2_cli
    critic_v2_cli.register(sub)
    critic = sub.add_parser("critic", help="read-only MP4 quality critic against script/storyboard")
    critic.add_argument("folder")
    critic.add_argument("--lang", choices=("zh", "en"))
    critic.add_argument("--video", help="specific MP4; default is the first robot2 MP4")
    critic.add_argument("--vision-json", help="offline reviewed vision judgments JSON; never calls a provider")
    critic.add_argument("--vision-ollama", metavar="MODEL", help="local Ollama vision model, e.g. qwen3-vl:2b-instruct")
    critic_eval = sub.add_parser("critic-eval", help="evaluate critic output against a reviewed JSON label set")
    critic_eval.add_argument("report")
    critic_eval.add_argument("dataset")
    critic_eval.add_argument("--out")
    aesthetic = sub.add_parser("aesthetic", help="run 5-metric VLM Aesthetic Critic (0-100) + optional targeted auto-repair")
    aesthetic.add_argument("folder")
    aesthetic.add_argument("--lang", choices=["zh", "en"], default="zh")
    aesthetic.add_argument("--video", type=Path, help="optional MP4 to sample 8 key frames from when qa_frames are absent")
    aesthetic.add_argument("--vlm", default="auto", help="auto | gemini | openai | ollama:<model> | off")
    aesthetic.add_argument("--vlm-json", type=Path, help="offline reviewed VLM JSON")
    aesthetic.add_argument("--threshold", type=int, default=85, help="pass score threshold (default 85)")
    aesthetic.add_argument("--auto-repair", action="store_true", help="apply targeted repairs when score < threshold")
    vrev = sub.add_parser("video-review", help="原生带声 MP4 两轮审看与边看边修闭环（时间戳+问题+改法）")
    vrev.add_argument("folder", help="单集工程目录")
    vrev.add_argument("--lang", choices=["zh", "en"], default="zh")
    vrev.add_argument("--video", type=Path, help="可选：显式指定待审看的 MP4 路径")
    vrev.add_argument("--provider", default=os.environ.get("VAGENT_VIDEO_REVIEW", "auto").lower(), choices=["auto", "agy", "gemini", "openai", "off"],
                      help="音视频模型后端（auto 依次查找 Gemini、OpenAI，agy 仅限显式指定）")
    vrev.add_argument("--model", help="可选模型名覆盖")
    vrev.add_argument("--stage", choices=("preview", "final"), default="final",
                      help="preview 预审当前系列预演与混音，final 核对交付母版")
    mode = vrev.add_mutually_exclusive_group()
    mode.add_argument("--review-json", type=Path, help="仅测试离线回放，不能作为交付凭据")
    mode.add_argument("--template", action="store_true", help="打印绑定当前影片的本地双轮审片表")
    mode.add_argument("--submit", type=Path, help="登记审片人员或制作 Agent 实际复看后的两轮观察")
    vrev.add_argument("--max-rounds", type=int, help="最大审看轮次（默认 3）")
    vrev.add_argument("--clean-passes", type=int, help="连续无阻塞通过所需轮次（默认 2）")
    vrev.add_argument("--min-severity", choices=["critical", "high", "medium", "low"], default="high",
                      help="触发返修的最低严重度（默认 high）")
    vrev.add_argument("--auto-fix", action="store_true", help="发现阻塞问题时自动应用定向修复并重渲复看")
    vrev.add_argument("--agent-fix", action="store_true", help="确定性规则无法覆盖时，允许本机 agy 定向改脚本")
    vrev.add_argument("--no-rerender", action="store_true", help="仅应用修复，不自动重渲 MP4")
    vrev.add_argument("--timeout", type=int, default=300, help="单轮审片超时秒数（默认 300）")
    agent_review = sub.add_parser("review", help="调用 Antigravity CLI 审查 episode 的分镜与视觉方案")
    agent_review.add_argument("folder")
    agent_review.add_argument("--lang", choices=["zh", "en"], default="zh")
    agent_review.add_argument("--out", help="审查结果 JSON 输出路径")
    agent_review.add_argument("--command", dest="cli_command", help="Antigravity/Gemini CLI 命令覆盖")
    agent_review.add_argument("--model", help="模型名覆盖")
    agent_review.add_argument("--timeout", type=int, default=300)
    studio = sub.add_parser("studio", help="VAgent Studio bounded workflow")
    studio_sub = studio.add_subparsers(dest="studio_command", required=True)
    studio_commands.register(studio_sub)
    studio_run = studio_sub.add_parser("run", help="produce an MP4 and critic report")
    studio_run.add_argument("script", help="script text file")
    studio_run.add_argument("--out", required=True, help="task output folder")
    studio_run.add_argument("--backend", choices=["offline", "existing"], default="offline")
    studio_run.add_argument("--allow-llm", action="store_true",
                            help="explicitly permit the existing pipeline's configured LLM calls")
    studio_run.add_argument("--llm-provider", choices=["claude_cli", "codex_cli"],
                            help="explicit structured-text provider; no silent fallback")
    studio_run.add_argument("--llm-model", help="provider model override (used by codex_cli)")
    studio_run.add_argument("--max-retries", type=int, default=1, choices=[0, 1])
    studio_prev = studio_sub.add_parser("preview", help="launch local Remotion-style browser timeline previewer")
    studio_prev.add_argument("folder", type=Path, help="episode directory")
    studio_prev.add_argument("--lang", choices=["zh", "en"], default="zh")
    studio_prev.add_argument("--port", type=int, default=4188)
    studio_prev.add_argument("--fps", type=int, default=30)
    studio_prev.add_argument("--sky-html", type=Path, default=None, help="optional custom HTML5 sky file to overlay")
    studio_prev.add_argument("--no-auto-sky", action="store_true")
    studio_prev.add_argument("--no-open", action="store_true", help="do not auto-open default browser")
    ep = sub.add_parser("episode", help="check one episode's inputs before rendering")
    ep_sub = ep.add_subparsers(dest="episode_command", required=True)
    ep_chk = ep_sub.add_parser("check", help="validate storyboard, beats and timeline")
    ep_chk.add_argument("folder")
    ep_chk.add_argument("--json", action="store_true", help="machine-readable output")
    ep_chk.add_argument("--strict", action="store_true",
                        help="treat warnings that block a re-render as errors")
    ep_chk.add_argument("--phase", choices=["auto", "pre-tts", "pre-render"], default="auto")
    repair_audio = ep_sub.add_parser("repair-audio", help="replace a Robot narration sentence and render a new revision")
    repair_audio.add_argument("folder", type=Path)
    repair_audio.add_argument("--lang", choices=["zh", "en"], default="zh")
    repair_target = repair_audio.add_mutually_exclusive_group(required=True)
    repair_target.add_argument("--shot", type=int, action="append", help="shot id (repeat for a single combined repair)")
    repair_target.add_argument("--at", type=float, help="time in seconds on the original video")
    repair_audio.add_argument("--wav", type=Path, help="a local recording of the selected sentence")
    repair_audio.add_argument("--out", type=Path, help="new revision folder")
    series = ep_sub.add_parser("series", help="批量生成分集视频，重新运行时跳过已完成的语言")
    series.add_argument("script", type=Path)
    series.add_argument("--out", required=True, type=Path)
    series.add_argument("--en-script", type=Path)
    series.add_argument("--lang", choices=["zh", "en", "all"], default="all")
    series.add_argument("--plan", action="store_true", help="只检查分集并写入 series.json 队列")
    series.add_argument("--retries", type=int, default=1)
    series.add_argument("--archive", action="store_true", help="新完成的集自动整理成品。加此选项可补办本次选中的已完成集")
    from .episode.scaffold import DEFAULT_ACTOR, EPISODE_ACTORS
    ep_scaf = ep_sub.add_parser("scaffold", help="scaffold a schema-valid storyboard.json + robot2/beats.py (or full --auto director run)")
    ep_scaf.add_argument("script", nargs="?", help="raw script .txt/.md path (or - for stdin)")
    ep_scaf.add_argument("--text", help="raw script text inline")
    ep_scaf.add_argument("--en-script", type=Path, help="optional English script .txt/.md path to align 1:1 with zh shots")
    ep_scaf.add_argument("--out", type=Path, help="target episode directory (default output/YYYY-MM-DD_<title>)")
    ep_scaf.add_argument("--title", help="override episode title")
    ep_scaf.add_argument("--actor", choices=EPISODE_ACTORS, default=DEFAULT_ACTOR,
                         help="单人讲解默认用真人实拍小圆窗 real_pip，主画面展示内容")
    ep_scaf.add_argument("--max-chars", type=int, default=58, help="target max characters per shot")
    ep_scaf.add_argument("--no-beats", action="store_true", help="skip generating robot2/beats.py")
    ep_scaf.add_argument("--overwrite", action="store_true", help="overwrite existing storyboard.json")
    ep_scaf.add_argument("--auto", action="store_true",
                         help="run full 5-stage Autonomous Director: EN transcreation -> TTS -> 6-act manim_kit -> --qa-frames self-heal -> episode render + derivatives")
    ep_scaf.add_argument("--lang", choices=["zh", "en", "all"], default="all", help="languages to produce in --auto mode (default: all)")
    ep_scaf.add_argument("--tts", choices=["final", "fast"], default="final",
                         help="real_pip 定稿时中文使用本人克隆音色，英文使用 Kokoro。fast 用于本地试听")
    ep_scaf.add_argument("--fast-hook", action=argparse.BooleanOptionalAction, default=True,
                         help="Trim opening silence for robot stages in --auto mode")
    ep_scaf.add_argument("--archive", action="store_true", help="兼容旧命令。正式成片通过检查后自动整理")
    ep_scaf.add_argument("--keep-audio", action=argparse.BooleanOptionalAction, default=True,
                         help="兼容旧命令。工程中的配音和时间轴默认保留")
    ep_scaf.add_argument("--no-llm", action="store_true", help="disable local CLI LLM transcreation / repair in --auto mode")
    ep_scaf.add_argument("--hook", choices=["original", "1", "2", "3"], default="original",
                         help="opening hook version: original (verbatim, default) or generated 2s hook variant 1/2/3")
    ep_scaf.add_argument("--hook-options", action="store_true",
                         help="always generate 3 opening hook variants in hook_options.md even when opening score is high")
    ep_scaf.add_argument("--hook-llm", action="store_true",
                         help="use local CLI LLM (with offline fallback) to refine the 3 opening hook variants")
    ep_scaf.add_argument("--no-hook-check", action="store_true",
                         help="skip STOP-STAY-FEEL-FINISH-SEND Hook & Arc diagnosis during scaffold")
    ep_scaf.add_argument("--json", dest="as_json", action="store_true", help="machine-readable JSON summary")
    ep_hook = ep_sub.add_parser("select-hook", help="switch a scaffolded episode between original verbatim script and hook variant 1/2/3")
    ep_hook.add_argument("folder", type=Path, help="scaffolded episode folder")
    ep_hook.add_argument("--choice", choices=["original", "1", "2", "3"], required=True,
                         help="original (verbatim source) or hook variant 1 / 2 / 3")
    ep_hook.add_argument("--actor", choices=EPISODE_ACTORS, help="不指定时沿用当前项目的出镜方式")
    ep_hook.add_argument("--max-chars", type=int, default=58, help="target max characters per shot")
    ep_hook.add_argument("--no-beats", action="store_true", help="skip rewriting robot2/beats.py")
    ep_hook.add_argument("--hook-llm", action="store_true", help="regenerate hook variants with local CLI LLM if needed")
    ep_hook.add_argument("--json", dest="as_json", action="store_true", help="machine-readable JSON summary")

    vis = sub.add_parser("visual", help="plan a general visual treatment and render a 20-30s sample")
    vis.add_argument("script")
    vis.add_argument("--out", help="output folder (default output/YYYY-MM-DD_visual_<name>)")
    vis.add_argument("--seconds", type=float, default=25.0)
    vis.add_argument("--plan-only", action="store_true", help="only write visual_plan.json")
    vis.add_argument("--tts", choices=["config", "kokoro"], default="config",
                     help="sample voice; kokoro is for quick visual checks")
    director = sub.add_parser("visual-director", help="write a renderer-backed visual director plan without rendering MP4")
    director.add_argument("folder")
    director.add_argument("--lang", choices=["zh", "en", "all"], default="all")
    router = sub.add_parser("route", help="select visual strategy, tools, Manim motifs, and failure policy for a script or episode")
    router.add_argument("target", nargs="?", help="script file or episode folder")
    router.add_argument("--text", help="inline script text")
    router.add_argument("--lang", choices=["zh", "en"], default="zh")
    router.add_argument(
        "--theme",
        choices=[
            "auto",
            "midnight_forest",
            "quantum_vault",
            "rainy_metropolis",
            "morning_metropolis",
            "warm_atelier",
            "editorial_studio",
            "macro_warroom",
            "zen_ink_pavilion",
            "bio_horizon",
            "cloud_observatory",
        ],
        default="auto",
        help="override 3D world theme (default: auto topic detection)",
    )
    router.add_argument("--llm", action="store_true", help="use local CLI LLM structured routing with offline rule fallback")
    router.add_argument("--check-tools", action="store_true", help="print live ToolRegistry health status")
    router.add_argument("--json", action="store_true", help="machine-readable JSON output")
    wat = sub.add_parser("watch", help="make videos for every script dropped into the inbox folder")
    wat.add_argument("--once", action="store_true", help="process what is in the inbox now, then exit")
    wat.add_argument("--interval", type=float, default=5.0, help="seconds between scans")
    aud = sub.add_parser("audition", help="blind Chinese voice samples")
    aud.add_argument("--out", default="output/audition")
    tts_cmd = sub.add_parser("tts", help="inspect or manage resident CosyVoice worker and global TTS audio cache")
    tts_sub = tts_cmd.add_subparsers(dest="tts_command", required=True)
    tts_status = tts_sub.add_parser("status", help="show resident worker status and zh/zh_fast TTS channel config")
    tts_status.add_argument("--json", dest="as_json", action="store_true")
    tts_warm = tts_sub.add_parser("warmup", help="pre-load CosyVoice model and prompt acoustic features into warm worker")
    tts_warm.add_argument("--voice", help="override voice prompt to pre-extract (default: configured zh voice)")
    tts_sub.add_parser("stop", help="stop the resident CosyVoice warm worker to free RAM")
    tts_cache = tts_sub.add_parser("cache", help="show global per-sentence TTS audio cache statistics")
    tts_cache.add_argument("--json", dest="as_json", action="store_true")
    sub.add_parser("doctor", help="check dependencies")
    dem = sub.add_parser("demo", help="render the component gallery reel and safe-area images")
    dem.add_argument("--out", default="output/phase2_demo/gallery")
    dem.add_argument("--narrated", help="a phase-1 run directory: render its first sentences with real narration")
    yt = sub.add_parser("youtube", help="upload a story episode's English video to your YouTube channel")
    yt.add_argument("folder")
    yt.add_argument("--privacy", choices=["private", "unlisted", "public"], default="private")
    qa_cmd = sub.add_parser("qa", help="visual look-metrics gates and blind A/B comparison sheets")
    qa_sub = qa_cmd.add_subparsers(dest="qa_command", required=True)
    qa_meas = qa_sub.add_parser("measure", help="measure visual look metrics on PNG/JPG images or MP4 frames")
    qa_meas.add_argument("inputs", nargs="+", help="image or MP4 paths")
    qa_meas.add_argument("--profile", choices=["robot_night", "grace_editorial", "generic"], default="robot_night")
    qa_meas.add_argument("--target", type=Path, help="optional reference image for delta check")
    qa_meas.add_argument("--at", default="", help="comma-separated seconds when measuring MP4 inputs")
    qa_meas.add_argument("--compact", action="store_true")
    qa_meas.add_argument("--json", dest="as_json", action="store_true")
    qa_meas.add_argument("--strict", action="store_true")
    qa_ab = qa_sub.add_parser("ab", help="build a blind A/B side-by-side comparison sheet with separate key")
    qa_ab.add_argument("candidates", nargs="+", type=Path, help="candidate image(s)")
    qa_ab.add_argument("--ref", type=Path, help="optional reference image")
    qa_ab.add_argument("--out", required=True, type=Path, help="output sheet PNG/JPG")
    qa_ab.add_argument("--key", type=Path, help="answer key JSON path")
    qa_ab.add_argument("--seed", type=int)
    qa_ab.add_argument("--height", type=int)
    qa_ab.add_argument("--cols", type=int)
    qa_ab.add_argument("--crop", action="append", default=[])
    qa_ab.add_argument("--nearest", action="store_true")
    qa_ab.add_argument("--reveal", action="store_true")
    from .animation import cli as animation_cli
    animation_cli.register(sub)
    from .motions import cli as motion_cli
    motion_cli.register(sub)
    from .references import cli as references_cli
    references_cli.register(sub)

    dlg_cmd = sub.add_parser("dialogue", help="portrait (1080x1920) dual-role dialogue videos (Route B Three.js 3D Storybook + Manim Hybrid or Pure Manim)")
    dlg_sub = dlg_cmd.add_subparsers(dest="dialogue_command", required=True)
    dlg_scaf = dlg_sub.add_parser("scaffold", help="parse a two-character dialogue script into storyboard.json + Route B 3D Storybook & Manim starter")
    dlg_scaf.add_argument("script", type=Path, help="dialogue script .txt/.md with speaker prefixes (e.g. 妈妈：... / 儿子：...)")
    dlg_scaf.add_argument("--out", required=True, type=Path, help="episode output folder")
    dlg_scaf.add_argument("--preset", choices=["mom_son", "host_guest"], default="mom_son", help="dual-speaker voice & color preset")
    dlg_scaf.add_argument("--tts", choices=["auto", "kokoro", "final", "cosyvoice"], default="auto",
                          help="Chinese voice backend (auto/kokoro for fast Mom+Son, final/cosyvoice if engines/prompts/mom.wav & son.wav exist)")
    dlg_scaf.add_argument("--title", default="", help="optional cover title override")
    dlg_scaf.add_argument("--mode", choices=["hybrid", "manim"], default="hybrid",
                          help="visual mode: hybrid (Route B Three.js 3D Storybook + Manim, default) or manim (pure 2D Manim)")
    dlg_scaf.add_argument("--storybook", choices=["bedroom_shadow", "night_walk", "study_desk", "none"], default="bedroom_shadow",
                          help="built-in Three.js 3D storybook stage template for Part 1 (hybrid mode)")
    dlg_scaf.add_argument("--hero-prop", default="toy_dino.glb",
                          help="reusable .glb prop filename in three_robot/storybook_assets/ (default: toy_dino.glb)")
    dlg_scaf.add_argument("--split-shot", type=int, default=None,
                          help="shot id where video crossfades from 3D Storybook to Manim explanation (default: auto midpoint)")
    dlg_scaf.add_argument("--workers", type=int, default=3,
                          help="default parallel WebGL workers for 3D Storybook rendering (default: 3)")
    dlg_ren = dlg_sub.add_parser("render", help="render dual-voice audio + Route B 3D Storybook & Manim (or Pure Manim) + speaker subtitles into MP4")
    dlg_ren.add_argument("folder", type=Path, help="dialogue episode folder")
    dlg_ren.add_argument("--lang", choices=["zh", "en", "all"], default="zh")
    dlg_ren.add_argument("--scene", default="DialogueFullScene", help="Manim Scene class name in dialogue_manim_<lang>.py")
    dlg_ren.add_argument("--mode", choices=["auto", "hybrid", "manim"], default="auto",
                         help="auto (follow storyboard.json), hybrid (force Route B 3D+Manim), or manim (pure Manim)")
    dlg_ren.add_argument("--workers", type=int, default=None,
                         help="override parallel Chrome WebGL workers for 3D Storybook rendering (default: storyboard or 3)")
    dlg_ren.add_argument("--skip-tts", action="store_true", help="reuse existing build/voice*.wav and timeline*.json")
    dlg_ren.add_argument("--no-cover", action="store_true", help="skip the 1.0s opening title card")
    dlg_assets = dlg_sub.add_parser("assets", help="list reusable .glb 3D props and built-in Three.js storybook stage templates")
    dlg_assets.add_argument("--json", dest="as_json", action="store_true", help="machine-readable JSON output")
    args = parser.parse_args(tokens)
    if desk:
        return studio_commands.run(args)
    if args.command == "critic-v2":
        return critic_v2_cli.run(args)
    if args.command == "x":
        return references_cli.run(args)
    if args.command == "motion":
        return motion_cli.run(args)
    if args.command == "animation":
        return animation_cli.run(args)
    if args.command == "dialogue":
        from .dialogue import (
            list_storybook_assets,
            list_storybook_templates,
            render_dialogue_episode,
            scaffold_dialogue_episode,
        )

        if args.dialogue_command == "assets":
            payload = {
                "assets": list_storybook_assets(),
                "templates": list_storybook_templates(),
            }
            if args.as_json:
                print(json.dumps(payload, ensure_ascii=False, indent=2))
            else:
                print("📦 可复用 3D 道具资产库 (three_robot/storybook_assets/):")
                if not payload["assets"]:
                    print("   （暂无 .glb 道具）")
                for a in payload["assets"]:
                    print(f"   - {a['name']:24s} {a['size_kb']:7.1f} KB  ({a['url']})")
                print("\n🎬 内置 Three.js 3D 绘本舞台模板 (Route B):")
                for k, info in payload["templates"].items():
                    props_str = ", ".join(info.get("default_props") or []) or "procedural"
                    print(f"   - {k:16s} {info['title']}  [props: {props_str}]")
                    print(f"     {info['description']}")
            return 0
        if args.dialogue_command == "scaffold":
            res = scaffold_dialogue_episode(
                args.script,
                args.out,
                preset=args.preset,
                tts_mode=args.tts,
                title=args.title,
                mode=args.mode,
                storybook=args.storybook,
                hero_prop=args.hero_prop,
                split_shot=args.split_shot,
                workers=args.workers,
            )
            print(f"已生成双角色对话脚手架：{res['out_dir']}")
            mode_tag = (
                f"hybrid (3D={res['storybook']}, hero={res['hero_prop']}, split_shot=#{res['hybrid_split_shot']})"
                if res["mode"] == "hybrid"
                else "manim (pure 2D)"
            )
            print(f"标题：{res['title']} | 模式：{mode_tag} | 预设：{res['preset']} | 角色：{res['speakers']} | 台词镜数：{res['turns']}")
            print(f"Manim 动画脚本：{res['manim_script']}")
            print(f"  -> .venv/bin/vagent dialogue render {res['out_dir']} --lang {res['lang']}")
            return 0
        if args.dialogue_command == "render":
            langs = ["zh", "en"] if args.lang == "all" else [args.lang]
            for lg in langs:
                if args.lang == "all" and lg == "en":
                    sb = json.loads((args.folder / "storyboard.json").read_text(encoding="utf-8"))
                    if not all(s.get("narration_en") for s in sb.get("shots", [])):
                        continue
                out = render_dialogue_episode(
                    args.folder,
                    lang=lg,
                    scene_name=args.scene,
                    skip_tts=args.skip_tts,
                    show_cover=not args.no_cover,
                    mode=args.mode,
                    workers=args.workers,
                )
                extra = f", 3D->Manim@{out['split_t']:.1f}s" if out.get("mode") == "hybrid" and out.get("split_t") else ""
                print(f"✅ 已生成竖屏对话视频 ({lg}, {out.get('mode', 'manim')}{extra}): {out['video']}  ({out['duration']:.1f}s, {out['sub_cues']} 条字幕)")
                print(f"   QA 网格图：{out['qa_grid']}")
            return 0
    if args.command == "qa":
        if args.qa_command == "measure":
            from .qa.look_metrics import main as look_main

            fwd = [*args.inputs, "--profile", args.profile]
            if args.target:
                fwd += ["--target", str(args.target)]
            if args.at:
                fwd += ["--at", args.at]
            if args.compact:
                fwd.append("--compact")
            if args.as_json:
                fwd.append("--json")
            if args.strict:
                fwd.append("--strict")
            return look_main(fwd)
        if args.qa_command == "ab":
            from .qa.ab_sheet import build_ab_sheet

            res = build_ab_sheet(
                args.candidates,
                args.out,
                ref=args.ref,
                key_path=args.key,
                seed=args.seed,
                height=args.height,
                cols=args.cols,
                crops=args.crop,
                nearest=args.nearest,
                reveal=args.reveal,
            )
            print(f"wrote sheet: {res['sheet']} (key: {res['key']})")
            return 0
    if args.command == "review":
        from .antigravity_review import ReviewBridgeError, episode_package, review as run_agent_review

        try:
            result = run_agent_review(episode_package(Path(args.folder), args.lang), command=args.cli_command,
                                      timeout_s=args.timeout, model=args.model)
        except ReviewBridgeError as exc:
            print(json.dumps({"schema_version": "antigravity-review-v1", "status": "error",
                              "error": str(exc)}, ensure_ascii=False, indent=2))
            return 1
        text = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
        if args.out:
            Path(args.out).write_text(text, encoding="utf-8")
            print(args.out)
        else:
            print(text, end="")
        return 0 if result["status"] in {"ok", "needs_review"} else 1
    if args.command == "episode":
        if args.episode_command == "series":
            from .episode.series import run_series
            try:
                state = run_series(args.script.read_text(encoding="utf-8-sig"), args.out,
                                   english=args.en_script.read_text(encoding="utf-8-sig") if args.en_script else None,
                                   langs=("zh", "en") if args.lang == "all" else (args.lang,),
                                   retries=args.retries, plan=args.plan, archive=args.archive)
            except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as exc:
                print(str(exc), file=sys.stderr)
                return 1
            jobs = list(state["jobs"].values())
            done = sum(j["status"] == "done" for j in jobs)
            print(f"{done}/{len(jobs)} 完成  {args.out / 'series.json'}")
            return 0 if args.plan or all(j["status"] == "done" for j in jobs
                                         if args.lang in ("all", j["lang"])) else 1
        if args.episode_command == "scaffold":
            from .episode.scaffold import default_output_dir, extract_title_and_paragraphs, scaffold_episode

            if args.text:
                raw_script = args.text
                stem_title = "episode"
            elif args.script and args.script != "-":
                sp = Path(args.script).expanduser()
                raw_script = sp.read_text(encoding="utf-8")
                stem_title = sp.stem
            elif not sys.stdin.isatty():
                raw_script = sys.stdin.read()
                stem_title = "episode"
            else:
                print("请提供文稿文件路径、--text 或 stdin", file=sys.stderr)
                return 2
            cfg = configmod.load()
            parsed_title, _ = extract_title_and_paragraphs(raw_script)
            target_dir = args.out or default_output_dir(Path(cfg["paths"]["output"]), args.title or parsed_title or stem_title)
            if args.auto:
                from .episode.director import run_autonomous_director

                auto_script = raw_script
                if not args.no_hook_check:
                    from .episode.narrative_hook import diagnose_hook_and_arc, resolve_hook_script, write_hook_artifacts

                    diag = diagnose_hook_and_arc(
                        raw_script,
                        title=args.title,
                        use_llm=bool(args.hook_llm),
                        cfg=cfg if args.hook_llm else None,
                        force_variants=bool(args.hook_options) or args.hook in {"1", "2", "3"},
                    )
                    auto_script, norm_choice = resolve_hook_script(raw_script, diag, args.hook)
                    write_hook_artifacts(target_dir, raw_script, diag, selected_choice=norm_choice)

                en_text = args.en_script.expanduser().read_text(encoding="utf-8") if args.en_script else None
                langs_tuple = ("zh", "en") if args.lang == "all" else (args.lang,)
                try:
                    res = run_autonomous_director(
                        auto_script,
                        target_dir,
                        title=args.title,
                        en_script_text=en_text,
                        langs=langs_tuple,
                        tts=args.tts,
                        actor=args.actor,
                        fast_hook=bool(args.fast_hook),
                        archive=bool(args.archive),
                        keep_audio=bool(args.keep_audio),
                        use_llm=not bool(args.no_llm),
                        overwrite=bool(args.overwrite),
                        max_chars_per_shot=args.max_chars,
                    )
                except (OSError, ValueError, FileExistsError, RuntimeError) as exc:
                    print(f"auto-director 失败：{exc}", file=sys.stderr)
                    return 1
                if args.as_json:
                    print(json.dumps(res, ensure_ascii=False, indent=2))
                else:
                    print(f"✅ 全自动导演编排完成：{res['folder']}（耗时 {res['elapsed_s']}s）")
                    for out_p in res["outputs"]:
                        print(f"  成片：{out_p}")
                    for lg, dv in res.get("derivatives", {}).items():
                        print(f"  副产品 ({lg})：{dv.get('highlight_mp4')} + {len(dv.get('covers', []))} 张高 CTR 封面")
                return 0
            try:
                res = scaffold_episode(
                    raw_script,
                    target_dir,
                    title=args.title,
                    actor=args.actor,
                    with_beats=not args.no_beats,
                    max_chars_per_shot=args.max_chars,
                    overwrite=args.overwrite,
                    hook_diagnose=not bool(args.no_hook_check),
                    hook_choice=args.hook,
                    force_hook_options=bool(args.hook_options),
                    hook_use_llm=bool(args.hook_llm),
                )
            except (OSError, ValueError, FileExistsError) as exc:
                print(f"scaffold 失败：{exc}", file=sys.stderr)
                return 1
            if args.as_json:
                print(json.dumps(res, ensure_ascii=False, indent=2))
            else:
                est = res["estimate"]
                print(f"已生成分镜脚手架：{res['folder']}")
                print(f"标题：{res['title']}  |  镜头数：{res['shots']}  |  汉字：{est['han_chars']}  |  {est['advice']}")
                hk = res.get("hook")
                if hk:
                    d = hk["dimensions"]
                    dim_str = " ".join(f"{k}={d[k]['score']}/20" for k in ("STOP", "STAY", "FEEL", "FINISH", "SEND"))
                    icon = "💡" if hk["needs_hook_upgrade"] else "✅"
                    print(f"钩子与叙事诊断：{icon} {hk['total_score']}/100（{dim_str}）| 当前版本：{hk['selected_choice']}")
                    if hk.get("hook_options_md"):
                        print(f"  -> 已生成 {hk['variants_count']} 个 2 秒开场钩子变体：{hk['hook_options_md']}")
                status_icon = "✅" if res["check_ok"] else "🔴"
                print(f"预检 (pre-tts --strict)：{status_icon} {res['check_errors']} errors, {res['check_warnings']} warnings")
                for cmd_hint in res["next_commands"]:
                    print(f"  -> {cmd_hint}")
            return 0 if res["check_ok"] else 1

        if args.episode_command == "select-hook":
            from .episode.scaffold import select_episode_hook

            try:
                res = select_episode_hook(
                    args.folder,
                    args.choice,
                    actor=args.actor,
                    with_beats=not args.no_beats,
                    max_chars_per_shot=args.max_chars,
                    use_llm=bool(args.hook_llm),
                )
            except (OSError, ValueError, FileNotFoundError) as exc:
                print(f"select-hook 失败：{exc}", file=sys.stderr)
                return 1
            if args.as_json:
                print(json.dumps(res, ensure_ascii=False, indent=2))
            else:
                hk = res.get("hook") or {}
                status_icon = "✅" if res["check_ok"] else "🔴"
                print(f"✅ 已切换开场版本为：{hk.get('selected_choice', args.choice)}（{res['folder']}）")
                print(f"镜头数：{res['shots']}  |  预检 (pre-tts --strict)：{status_icon} {res['check_errors']} errors, {res['check_warnings']} warnings")
                if hk.get("hook_options_md"):
                    print(f"方案对比表已更新：{hk['hook_options_md']}")
            return 0 if res["check_ok"] else 1

        if args.episode_command == "repair-audio":
            from .episode.audio_repair import repair

            try:
                out = repair(Path(args.folder), args.lang, shot=args.shot, at=args.at,
                             replacement=args.wav, output=args.out)
            except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as exc:
                print(f"返修失败：{exc}", file=sys.stderr)
                return 1
            print(f"修正版：{out}")
            return 0

        from .episode.check import CheckFatal, check_folder, format_json, format_text

        try:
            report = check_folder(Path(args.folder), phase=args.phase, strict=args.strict)
        except CheckFatal as exc:
            print(exc, file=sys.stderr)
            return 2
        if args.json:
            print(json.dumps(format_json(report), ensure_ascii=False, indent=1))
        else:
            print(format_text(report))
        return 2 if report.fatal else (0 if report.ok else 1)
    config = configmod.load(overrides(args))

    if args.command == "visual":
        from datetime import date
        from .visual.cli import run as run_visual

        out = (Path(args.out) if args.out else
               Path(config["paths"]["output"]) / f"{date.today().isoformat()}_visual_{Path(args.script).stem}")
        return run_visual(Path(args.script), out, config, seconds=args.seconds,
                          plan_only=args.plan_only, tts=args.tts)

    if args.command == "route":
        from .orchestrator import FatalTaskError, plan_episode, route_script

        mode = "auto" if args.llm else "rule"
        theme_override = None if args.theme == "auto" else args.theme
        try:
            if args.target and Path(args.target).is_dir():
                payload = plan_episode(
                    Path(args.target),
                    lang=args.lang,
                    mode=mode,
                    allow_llm=args.llm,
                    config=config,
                    world_theme_override=theme_override,
                )
                dec = payload["episode"]
            else:
                if args.text:
                    raw = args.text
                elif args.target:
                    raw = Path(args.target).read_text(encoding="utf-8")
                elif not sys.stdin.isatty():
                    raw = sys.stdin.read()
                else:
                    raise FatalTaskError("请提供文稿文件路径、集数目录或 --text 参数")
                dec = route_script(
                    raw,
                    lang=args.lang,
                    mode=mode,
                    allow_llm=args.llm,
                    config=config,
                    world_theme_override=theme_override,
                ).model_dump()
                payload = {"schema_version": "vagent-orchestrator-v2", "lang": args.lang, "episode": dec, "shots": []}
        except FatalTaskError as exc:
            print(f"route error: {exc}", file=sys.stderr)
            return 2
        if args.json:
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            fb = " -> ".join(t["name"] for t in dec["fallback_tools"])
            print(f"策略: {dec['strategy']} ({dec['strategy_label_zh']})  置信度: {dec['confidence']:.0%}  来源: {dec['routing_source']}")
            print(f"命中信号: {', '.join(dec['matched_signals'])}")
            print(f"理由: {dec['rationale']}")
            print(f"主工具: {dec['primary_tool']['name']}  推荐积木: {', '.join(dec['recommended_motifs'])}")
            print(f"降级链: {dec['primary_tool']['name']} -> {fb}")
            print(f"角色表演: {dec['robot_acting_style']}")
            if dec.get("world_theme"):
                print(f"3D世界皮肤: {dec['world_theme']} ({dec.get('world_theme_label_zh', '')}) — {dec.get('world_theme_reason', '')}")
            if len(dec.get("acts", [])) > 1:
                print("逐幕混合策略:")
                for a in dec["acts"]:
                    print(f"  - 第{a['act_index']}幕 [{a['strategy']} / {a['strategy_label_zh']}] -> {a['primary_tool']} ({a['motif']}) | {a['excerpt']}")
            if args.check_tools:
                print("工具健康状态 (ToolRegistry):")
                for name, h in dec.get("tool_health", {}).items():
                    icon = "✅" if h["available"] else "⚪"
                    print(f"  {icon} {name:22s} ({h['engine']}) — {h['detail']}")
            print("失败处理策略:")
            for r in dec["failure_policy"]:
                print(f"  - [{r['error_kind']}] action={r['action']} (retries={r['max_retries']}, fallback={r['fallback_tool']}): {r['note']}")
        return 0

    if args.command == "visual-director":
        from robotfilm.robot_story import load_beats
        from vagent.visual.director import build_and_write

        folder = Path(args.folder).resolve()
        beats = load_beats(folder)
        langs = ("zh", "en") if args.lang == "all" else (args.lang,)
        for lang in langs:
            path = build_and_write(folder, beats, lang)
            print(path)
        return 0

    if args.command == "doctor":
        from .doctor import check

        return check(config)
    if args.command == "demo":
        from .render import demo

        out = Path(args.out)
        out.mkdir(parents=True, exist_ok=True)
        if args.narrated:
            print(demo.narrated_demo(Path(args.narrated), out / "narrated_zh.mp4", config, RunLog()))
            return 0
        for lang in ("zh", "en"):
            print(demo.gallery_reel(lang, out / f"gallery_{lang}.mp4", config, RunLog()))
            print(demo.safe_area_overlay(lang, out / f"safe_area_{lang}.png", config))
        return 0
    if args.command == "youtube":
        from .publish import youtube

        try:
            out = youtube.upload(Path(args.folder), youtube.service(configmod.PROJECT / "config"), args.privacy)
        except youtube.PublishError as exc:
            print(exc, file=sys.stderr)
            return 1
        print(f"{out['url']} ({out['privacy']}); cover: {out['thumbnail'] or 'no cover file'}")
        return 0 if out["thumbnail"] in ("set", None) else 1
    if args.command == "check":
        from .qa import report

        folder = Path(args.folder)
        data = report.write(folder, config, report.title_of(folder), RunLog(folder / "run.log.jsonl"))
        marks = report.attention(data)
        for level, text in marks:
            print(f"{report.ICON[level]} {text}")
        errors = sum(1 for level, _ in marks if level == "error")
        print(f"{folder / 'report.md'}: {errors} must-fix, {len(marks) - errors} to review")
        return 1 if errors else 0
    if args.command == "critic":
        from .qa import critic as criticmod

        try:
            json_path, md_path = criticmod.write(Path(args.folder), Path(args.video) if args.video else None,
                                                  Path(args.vision_json) if args.vision_json else None,
                                                  args.vision_ollama, lang=args.lang)
        except (FileNotFoundError, subprocess.CalledProcessError, json.JSONDecodeError) as exc:
            print(f"critic failed: {exc}", file=sys.stderr)
            return 2
        print(f"{json_path}\n{md_path}")
        return 0
    if args.command == "critic-eval":
        from .qa import eval as evalmod

        json_path, md_path = evalmod.write(Path(args.report), Path(args.dataset),
                                           Path(args.out) if args.out else None)
        print(f"{json_path}\n{md_path}")
        return 0
    if args.command == "aesthetic":
        from PIL import Image
        from .qa.aesthetic_critic import run_aesthetic_critic

        folder = Path(args.folder)
        review_dir = folder / "robot2" / "review"
        qa_dir = review_dir / f"qa_frames_{args.lang}"
        grid_p = review_dir / f"qa_grid_{args.lang}.png"
        frame_records: list[dict] = []

        mp4 = args.video
        if mp4 is None and not (qa_dir.is_dir() and any(qa_dir.glob("*.png"))):
            cand_names = (
                ("robot2_en_portrait.mp4", "robot2/robot2_en_portrait.mp4")
                if args.lang == "en"
                else ("robot2_portrait.mp4", "robot2/robot2_portrait.mp4")
            )
            for cname in cand_names:
                cpath = folder / cname
                if cpath.is_file():
                    mp4 = cpath
                    break

        if mp4 and Path(mp4).is_file():
            mp4 = Path(mp4)
            probe = subprocess.run(
                ["ffprobe", "-v", "error", "-show_entries", "format=duration",
                 "-of", "default=noprint_wrappers=1:nokey=1", str(mp4)],
                capture_output=True, text=True, check=False,
            )
            dur = float(probe.stdout.strip() or "10.0")
            sample_dir = review_dir / f"aesthetic_frames_{args.lang}"
            sample_dir.mkdir(parents=True, exist_ok=True)
            fracs = (0.02, 0.06, 0.16, 0.34, 0.56, 0.68, 0.80, 0.92)
            thumbs = []
            for idx, fr in enumerate(fracs):
                ts = max(0.2, min(dur - 0.3, dur * fr))
                fp = sample_dir / f"frame_{idx:02d}_{ts:.1f}s.png"
                subprocess.run(
                    ["ffmpeg", "-v", "error", "-y", "-ss", f"{ts:.2f}", "-i", str(mp4), "-frames:v", "1", str(fp)],
                    check=True,
                )
                frame_records.append({"slug": fp.stem, "label": f"T={ts:.1f}s", "time": round(ts, 2), "path": str(fp)})
                thumbs.append(Image.open(fp).convert("RGB").resize((270, 480), Image.Resampling.LANCZOS))
            if thumbs:
                grid_img = Image.new("RGB", (270 * 4, 480 * 2), (8, 13, 24))
                for idx, th in enumerate(thumbs[:8]):
                    grid_img.paste(th, ((idx % 4) * 270, (idx // 4) * 480))
                grid_p = review_dir / f"aesthetic_grid_{args.lang}.png"
                grid_img.save(grid_p)

        res = run_aesthetic_critic(
            folder,
            args.lang,
            grid_path=grid_p if grid_p.is_file() else None,
            frame_records=frame_records or None,
            vlm=args.vlm,
            vlm_json=args.vlm_json,
            threshold=args.threshold,
            auto_repair=args.auto_repair,
        )
        icon = "✅" if res["passed"] else "⚠️"
        sc = res["scores"]
        print(
            f"{icon} VLM Aesthetic Critic ({args.lang}, {res['backend']}): {res['overall_score']}/100 "
            f"(threshold={res['threshold']})\n"
            f"   Hook={sc['hook_punch']} | Typo={sc['typography_hygiene']} | Entropy={sc['visual_entropy']} "
            f"| Layer={sc['layer_harmony']} | Metaphor={sc['metaphor_fidelity']}\n"
            f"   Note: {res['art_director_note']}\n"
            f"   Report: {res['md_path']}"
        )
        for rep in res.get("repairs_applied") or []:
            print(f"   🔧 Auto-repair: {rep['setting']} = {rep['value']} ({rep['reason']})")
        return 0 if res["passed"] else 1
    if args.command == "video-review":
        from .qa.review_evidence import template, review_options
        from .qa.video_review import (
            VideoReviewError, detect_project_movie, run_video_review_loop, validate_review_limits,
        )

        try:
            if (args.template or args.submit or args.review_json) and (args.auto_fix or args.agent_fix):
                raise VideoReviewError("离线回放和本地审片表不能触发自动返修")
            policy = review_options()
            if args.clean_passes is None:
                args.clean_passes = policy["clean_passes_required"]
            if args.max_rounds is None:
                args.max_rounds = policy["max_rounds"]
            validate_review_limits(args.max_rounds, args.clean_passes)
            if args.clean_passes < policy["clean_passes_required"]:
                raise VideoReviewError("不能降低工程配置的连续通过轮数")
            folder = Path(args.folder).resolve()
            binding = None
            if args.stage == "preview":
                from .animation.series_review import prepare_preview_review

                if args.video or args.auto_fix or args.agent_fix:
                    raise VideoReviewError("系列预审使用当前预演与混音，请勿指定其他视频或自动返修")
                movie, binding = prepare_preview_review(folder, args.lang)
            else:
                movie = args.video or detect_project_movie(folder, args.lang)
            if args.template:
                if movie is None or not movie.is_file():
                    raise VideoReviewError("未找到审片文件，请用 --video 指定正片")
                print(json.dumps(template(movie, args.lang, args.stage, binding, args.clean_passes),
                                 ensure_ascii=False, indent=2))
                return 0
            res = run_video_review_loop(
                folder,
                lang=args.lang,
                movie=movie,
                submission=args.submit,
                stage=args.stage,
                binding=binding,
                provider=args.provider,
                model=args.model,
                review_json=args.review_json,
                max_rounds=args.max_rounds,
                clean_passes_required=args.clean_passes,
                min_severity=args.min_severity,
                auto_fix=args.auto_fix,
                agent_fix=args.agent_fix,
                rerender=not args.no_rerender,
                timeout=args.timeout,
            )
        except (RuntimeError, ValueError, OSError, subprocess.SubprocessError) as exc:
            print(f"带声审片未完成，{exc}", file=sys.stderr)
            return 1
        icon = "✅" if res["ok"] else ("⚠️" if res["status"] == "needs_fix" else "ℹ️")
        print(
            f"{icon} 原生带声 MP4 审片 ({args.lang}, provider={res['provider']}): {res['status']} "
            f"(连续通过 {res['consecutive_clean_passes']}/{res['clean_passes_required']} 轮，共审 {len(res['rounds'])} 轮)\n"
            f"   报告: {res['md_path']}"
        )
        if res.get("message"):
            print(res["message"])
        for rnd in res.get("rounds") or []:
            print(f"   - 第 {rnd['round']} 轮 [{rnd['verdict']}]: {rnd['summary']} (问题 {len(rnd['flaws'])} 项)")
            for f in rnd.get("flaws") or []:
                print(f"       [{f['timestamp']}] ({f['severity']}/{f['category']}) {f['problem']} -> 改法: {f['fix']}")
            for rep in rnd.get("repairs_applied") or []:
                print(f"       🔧 已修: {Path(rep['file']).name} {rep['setting']}={rep['value']}")
        return 0 if res["ok"] else (2 if res["status"] == "needs_fix" else 1)
    if args.command == "studio":
        if args.studio_command == "preview":
            from robotfilm.studio import main as studio_preview_main

            argv_prev = [
                str(args.folder),
                "--lang", args.lang,
                "--port", str(args.port),
                "--fps", str(args.fps),
            ]
            if args.sky_html is not None:
                argv_prev.extend(["--sky-html", str(args.sky_html)])
            if args.no_auto_sky:
                argv_prev.append("--no-auto-sky")
            if args.no_open:
                argv_prev.append("--no-open")
            return studio_preview_main(argv_prev)
        from .studio.adapters import ExistingPipelineAdapter, OfflineStoryAdapter
        from .studio.workflow import run as run_studio
        from .qa import critic as criticmod

        text = Path(args.script).read_text(encoding="utf-8")
        out = Path(args.out).resolve()
        if args.backend == "existing":
            llm_override = {}
            if args.llm_provider:
                llm_override["provider"] = args.llm_provider
            if args.llm_model:
                llm_override["codex_model"] = args.llm_model
            config = configmod.load(overrides={"llm": llm_override} if llm_override else None)
            adapter = ExistingPipelineAdapter(config, allow_llm=args.allow_llm)
            producer = adapter.run
        else:
            adapter = OfflineStoryAdapter()
            producer = adapter.run

        def run_critic(folder, videos):
            # The production pipeline keeps intermediate scene/cover clips
            # under build/. Critic should receive only final episode videos;
            # intermediate clips are not complete script-aligned deliverables.
            final_videos = [video for video in videos if video.parent == folder]
            for video in final_videos:
                criticmod.write(folder, video=video)

        try:
            task = run_studio(text, out, producer, run_critic, max_retries=args.max_retries)
        except Exception as exc:
            print(f"studio failed: {type(exc).__name__}: {exc}", file=sys.stderr)
            return 1
        print(json.dumps({"status": task.status, "task_id": task.task_id,
                          "state": str(out / "studio_state.json"),
                          "artifacts": task.artifacts}, ensure_ascii=False, indent=2))
        return 0
    if args.command == "watch":
        from .inbox import AlreadyRunning, Lock, Watcher

        inbox = Path(config["paths"]["inbox"])
        log = RunLog(Path(config["paths"]["output"]) / "watch.log.jsonl")
        try:
            with Lock(inbox):
                outcomes = Watcher(inbox, Path(config["paths"]["output"]), log=log).run(args.interval, args.once)
        except AlreadyRunning as exc:
            print(exc, file=sys.stderr)
            return 1
        return 1 if any(o.status == "failed" for o in outcomes) else 0
    if args.command == "audition":
        from . import audition

        out = audition.run(Path(args.out), config, RunLog())
        print(f"samples written to {out}")
        return 0
    if args.command == "tts":
        from .audio.narration import cache_stats
        from .tts.cosyvoice import CosyVoiceProvider

        zh_final = config["tts"].get("zh_final") or config["tts"]["zh"]
        zh_fast = config["tts"].get("zh_fast") or configmod.DEFAULT_ZH_FAST
        cv_model = zh_final.get("model", "cosyvoice2") if zh_final.get("provider") == "cosyvoice" else "cosyvoice2"
        cv = CosyVoiceProvider(
            model=cv_model,
            timeout_s=zh_final.get("timeout_s"),
            log_path=zh_final.get("log_path"),
            seed=zh_final.get("seed"),
            keepalive_s=zh_final.get("keepalive_s"),
        )
        if args.tts_command == "status":
            from .tts import doubao

            info = {
                "robot_final": {"provider": "doubao", "model": doubao.MODEL, "voice": doubao.VOICE,
                                "speech_rate": doubao.SPEECH_RATE, "languages": ["zh", "en"]},
                "worker": cv.worker_status(),
                "zh": config["tts"]["zh"],
                "zh_fast": zh_fast,
                "zh_mode": config["tts"].get("zh_mode", "config"),
            }
            if args.as_json:
                print(json.dumps(info, ensure_ascii=False, indent=2))
            else:
                w = info["worker"]
                state = f"RUNNING (pid={w.get('pid')}, reqs={w.get('requests_served', 0)}, idle={w.get('idle_s')}s)" if w.get("running") else "STOPPED"
                print(f"CosyVoice worker: {state}  device={w.get('device')}  model={w.get('model')}")
                print(f"Robot (final zh/en): doubao:{doubao.MODEL} 渊博小叔 2.0 rate={doubao.SPEECH_RATE}")
                print(f"Local zh: {zh_final.get('provider')}:{zh_final.get('voice')} speed={zh_final.get('speed')} keepalive={zh_final.get('keepalive_s', cv.keepalive_s)}s")
                print(f"zh_fast   : {zh_fast.get('provider')}:{zh_fast.get('voice')} speed={zh_fast.get('speed')}  (--tts fast)")
            return 0
        if args.tts_command == "warmup":
            voice = args.voice or zh_final.get("voice") or "cv2:me"
            reply = cv.warmup(voice=voice)
            print(
                f"CosyVoice warmed up: pid={reply.get('pid')} device={reply.get('device')} "
                f"threads={reply.get('threads')} models={reply.get('loaded_models')} "
                f"prompts={reply.get('cached_prompts')} elapsed={reply.get('elapsed_s')}s"
            )
            return 0
        if args.tts_command == "stop":
            stopped = cv.stop_worker()
            print("CosyVoice worker stopped." if stopped else "CosyVoice worker was not running.")
            return 0
        if args.tts_command == "cache":
            stats = cache_stats(config["paths"]["cache"])
            if args.as_json:
                print(json.dumps(stats, ensure_ascii=False, indent=2))
            else:
                print(f"TTS cache: {stats['cache_dir']}  ({stats['total_sentences']} sentences, {stats['total_size_mb']} MB)")
                for lang, row in stats["by_lang"].items():
                    eng_str = ", ".join(f"{k}={v}" for k, v in list(row["engines"].items())[:4])
                    print(f"  {lang}: {row['sentences']} sentences ({row['size_mb']} MB)  [{eng_str}]")
            return 0
    from .pipeline import run_script
    from .script import frontmatter

    text, origin = read_script(args)
    try:
        options, text = frontmatter.split_front_matter(text)
    except frontmatter.FrontMatterError as exc:
        print(f"script settings: {exc}", file=sys.stderr)
        return 2
    if options:  # settings written in the file; command-line flags still win
        config = configmod.load(configmod._merge(frontmatter.overrides(options), overrides(args)))
    return run_script(text, origin, config, stage=args.stage, out_dir=Path(args.out) if args.out else None)


if __name__ == "__main__":
    sys.exit(main())
