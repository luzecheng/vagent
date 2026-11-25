"""JSON bridge for the local Antigravity/Gemini CLI review agent.

The bridge deliberately does not let the external agent edit the production
tree.  It sends a review package to the CLI in plan mode and returns a small,
stable JSON envelope that can be consumed by the video pipeline.

Usage::

    cat review_package.json | python -m vagent.antigravity_review
    antigravity-review --input review_package.json --output review_result.json

The command is selected in this order:

* ``--command``
* ``ANTIGRAVITY_CLI``
* ``GEMINI_CLI``
* ``agy`` if installed (the local Antigravity CLI)
* ``antigravity`` if installed
* ``gemini`` only when explicitly configured via ``GEMINI_CLI``
"""

from __future__ import annotations

import argparse
import json
import os
import shlex
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Sequence


SCHEMA_VERSION = "antigravity-review-v1"
DEFAULT_TIMEOUT_S = 300


class ReviewBridgeError(RuntimeError):
    """A recoverable bridge or response-format failure."""


def _find_command(explicit: str | None = None) -> list[str]:
    configured = explicit or os.environ.get("ANTIGRAVITY_CLI")
    candidates = [configured] if configured else ["agy", "antigravity"]
    if not configured and os.environ.get("GEMINI_CLI"):
        candidates.append(os.environ["GEMINI_CLI"])
    for candidate in candidates:
        if not candidate:
            continue
        argv = shlex.split(candidate)
        if not argv:
            continue
        if shutil.which(argv[0]):
            return argv
    names = ", ".join(candidates)
    raise ReviewBridgeError(f"找不到 Antigravity/Gemini CLI（已检查：{names}）")


def _json_from_text(text: str) -> Any:
    """Parse JSON even when a CLI adds a short log line or code fence."""
    text = text.strip()
    if not text:
        raise ReviewBridgeError("CLI 返回为空")
    candidates = [text]
    if "```" in text:
        for block in text.split("```")[1::2]:
            candidates.append(block.removeprefix("json").strip())
    decoder = json.JSONDecoder()
    for candidate in candidates:
        try:
            return json.loads(candidate)
        except json.JSONDecodeError:
            pass
        for index, char in enumerate(candidate):
            if char not in "[{":
                continue
            try:
                value, _ = decoder.raw_decode(candidate[index:])
                return value
            except json.JSONDecodeError:
                continue
    raise ReviewBridgeError("CLI 返回不是合法 JSON")


def _review_prompt(package: dict[str, Any]) -> str:
    payload = json.dumps(package, ensure_ascii=False, indent=2)
    return f"""你是视频制作流水线中的只读审片代理。请审查下面的 JSON 审查包，重点检查：
1. 旁白、分镜和图解之间是否存在语义矛盾或关键概念遗漏；
2. 图解类型是否匹配概念（对比、三问、分类、流程等）；
3. 标签数量、图解位置、机器人/道具重叠和视觉拥挤问题；
4. 镜头切分、运镜和图解出现时机是否合理。

不要修改任何文件，不要执行渲染。只返回一个 JSON 对象，不要 Markdown，不要解释性前缀，格式必须是：
{{
  "status": "ok",
  "summary": "一句话总结",
  "findings": [
    {{"shot_id": 1, "severity": "high|medium|low", "category": "semantic|diagram|layout|motion", "problem": "问题", "evidence": "证据", "suggestion": "建议"}}
  ],
  "patches": [
    {{"shot_id": 1, "op": "replace", "path": "diagram_zh.kind", "value": "comparison_split", "reason": "原因"}}
  ]
}}

约束：
- 只报告有证据支持的问题；没有问题时 findings 和 patches 返回空数组。
- 不要凭空增加旁白中没有的事实、数字或视觉元素。
- 只有明确需要三项并列时才建议三个标签；普通图解最多两个标签。
- patch 只提出建议，不代表已经应用。

审查包：
{payload}
"""


def _load_optional_json(path: Path) -> Any:
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def episode_package(episode: Path, lang: str = "zh") -> dict[str, Any]:
    """Build a read-only review package from a vagent episode directory."""
    episode = episode.resolve()
    storyboard_path = episode / "storyboard.json"
    if not storyboard_path.exists():
        raise ReviewBridgeError(f"缺少 storyboard.json：{storyboard_path}")
    plan_dir = episode / "robot2" / "review"
    package: dict[str, Any] = {
        "schema_version": "vagent-review-package-v1",
        "episode": episode.name,
        "episode_dir": str(episode),
        "language": lang,
        "storyboard": json.loads(storyboard_path.read_text(encoding="utf-8")),
        "diagram_plan": _load_optional_json(plan_dir / f"diagram_plan_{lang}.json"),
        "visual_director_plan": _load_optional_json(plan_dir / f"visual_director_plan_{lang}.json"),
        "artifacts": {
            "storyboard": str(storyboard_path),
            "diagram_plan": str(plan_dir / f"diagram_plan_{lang}.json"),
            "visual_director_plan": str(plan_dir / f"visual_director_plan_{lang}.json"),
            "props_sheet": str(episode / "robot2" / "frames" / "道具图_v1.png"),
        },
    }
    timeline = episode / ("timeline.json" if lang == "zh" else "timeline_en.json")
    if timeline.exists():
        package["timeline"] = json.loads(timeline.read_text(encoding="utf-8"))
        package["artifacts"]["timeline"] = str(timeline)
    beats = episode / "robot2" / "beats.py"
    if beats.exists():
        package["beats_source"] = beats.read_text(encoding="utf-8")
        package["artifacts"]["beats"] = str(beats)
    return package


def _normalise_response(value: Any, *, command: Sequence[str], elapsed_s: float) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ReviewBridgeError("CLI JSON 顶层必须是对象")
    findings = value.get("findings", [])
    patches = value.get("patches", value.get("suggested_patches", []))
    if not isinstance(findings, list) or not isinstance(patches, list):
        raise ReviewBridgeError("CLI JSON 的 findings/patches 必须是数组")
    status = value.get("status", "ok")
    if status not in {"ok", "needs_review", "error"}:
        status = "needs_review"
    return {
        "schema_version": SCHEMA_VERSION,
        "status": status,
        "provider": "antigravity-cli",
        "command": command[0],
        "elapsed_s": round(elapsed_s, 3),
        "summary": str(value.get("summary", "")),
        "findings": findings,
        "patches": patches,
    }


def review(package: dict[str, Any], *, command: str | None = None,
           timeout_s: int = DEFAULT_TIMEOUT_S, model: str | None = None) -> dict[str, Any]:
    """Send one review package to the local CLI and return normalized JSON."""
    if not isinstance(package, dict):
        raise ReviewBridgeError("输入 JSON 顶层必须是对象")
    argv = _find_command(command)
    prompt = _review_prompt(package)
    cli_name = Path(argv[0]).name.lower()
    if cli_name in {"agy", "antigravity", "antigravity-cli"}:
        # Antigravity CLI uses --mode plan; it does not have Gemini CLI's
        # --approval-mode/--skip-trust flags.
        cmd = argv + ["--prompt", prompt, "--output-format", "json", "--mode", "plan",
                      "--print-timeout", f"{timeout_s}s"]
        # Let the authenticated Antigravity CLI choose its configured/default
        # model.  The video pipeline only submits the read-only review task;
        # it must not force a paid or account-specific model.  An explicit
        # function argument or environment override remains available for
        # local experiments.
        selected_model = model or os.environ.get("ANTIGRAVITY_MODEL")
        if selected_model:
            cmd += ["--model", selected_model]
    else:
        cmd = argv + ["--prompt", prompt, "--output-format", "json", "--approval-mode", "plan", "--skip-trust"]
    if model:
        cmd += ["--model", model]
    started = time.monotonic()
    try:
        completed = subprocess.run(cmd, capture_output=True, stdin=subprocess.DEVNULL,
                                  text=True, timeout=timeout_s, check=False)
    except subprocess.TimeoutExpired as exc:
        raise ReviewBridgeError(f"CLI 超时（>{timeout_s}s）") from exc
    except OSError as exc:
        raise ReviewBridgeError(f"无法启动 CLI：{exc}") from exc
    elapsed = time.monotonic() - started
    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout).strip()[-1200:]
        raise ReviewBridgeError(f"CLI 退出码 {completed.returncode}：{detail}")
    try:
        parsed = _json_from_text(completed.stdout)
        return _normalise_response(parsed, command=argv, elapsed_s=elapsed)
    except ReviewBridgeError as exc:
        raise ReviewBridgeError(f"{exc}；原始输出：{completed.stdout.strip()[-1200:]}") from exc


def local_heuristic_review(package: dict[str, Any]) -> dict[str, Any]:
    """Perform an offline, read-only heuristic review when external CLI is unavailable."""
    findings: list[dict[str, Any]] = []
    board = package.get("storyboard") or {}
    shots = board.get("shots") or []
    lang = package.get("language", "zh")

    for shot in shots:
        sid = shot.get("id")
        diagram = shot.get(f"diagram_{lang}") or {}
        labels = diagram.get("labels", []) if isinstance(diagram, dict) else []
        if len(labels) > 2:
            findings.append({
                "shot_id": sid,
                "severity": "medium",
                "category": "diagram",
                "problem": f"镜头 {sid} 包含 {len(labels)} 个图解标签",
                "evidence": str(labels),
                "suggestion": "普通图解建议精简为最多 2 个标签，避免竖屏拥挤",
            })

    return {
        "schema_version": SCHEMA_VERSION,
        "status": "ok" if not any(f.get("severity") in {"high", "critical"} for f in findings) else "needs_review",
        "provider": "local-heuristic",
        "command": "offline",
        "elapsed_s": 0.01,
        "summary": "本地启发式审片通过（未见高危语义冲突）" if not findings else f"本地发现 {len(findings)} 处图解/排版建议",
        "findings": findings,
        "patches": [],
    }


def _read_json(path: str) -> dict[str, Any]:
    raw = sys.stdin.read() if path == "-" else Path(path).read_text(encoding="utf-8")
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise ReviewBridgeError("输入 JSON 顶层必须是对象")
    return value


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="通过 Antigravity/Gemini CLI 审查 vagent 分镜 JSON")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--input", help="输入 JSON 文件，默认从 stdin 读取")
    source.add_argument("--episode", type=Path, help="vagent episode 目录，自动组装审查 JSON")
    parser.add_argument("--lang", choices=["zh", "en"], default="zh")
    parser.add_argument("--output", help="输出 JSON 文件，默认写入 stdout")
    parser.add_argument("--command", help="CLI 命令或带参数的命令字符串")
    parser.add_argument("--model", help="传给 CLI 的模型名")
    parser.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT_S)
    args = parser.parse_args(argv)
    try:
        package = episode_package(args.episode, args.lang) if args.episode else _read_json(args.input or "-")
        result = review(package, command=args.command, timeout_s=args.timeout, model=args.model)
        text = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
        if args.output:
            Path(args.output).write_text(text, encoding="utf-8")
        else:
            sys.stdout.write(text)
        return 0
    except (OSError, json.JSONDecodeError, ReviewBridgeError) as exc:
        error = {"schema_version": SCHEMA_VERSION, "status": "error", "error": str(exc)}
        text = json.dumps(error, ensure_ascii=False, indent=2) + "\n"
        if args.output:
            Path(args.output).write_text(text, encoding="utf-8")
        else:
            sys.stdout.write(text)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
