"""Local Blender readback before rendering. No MP4 or project script is needed."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter

from ...animation.v2.cache import save
from ..lessons import match_shots
from ..motion import digest, fingerprint
from .project import read
from .prop_checks import evaluate
from .prop_plan import Plan

PLAN = "interaction_plan.json"
REPORT = "interaction_preflight.json"
SAMPLES = "interaction_samples.json"
PROBE = Path(__file__).with_name("prop_probe.py")
# Old releases predate the sidecar. Keep their case-specific data with their adapter.
TEMPLATES = {("vagent.cinema.episode/1", "cinema-3.1", 3):
             Path(__file__).parents[2] / "animation/cinema_ep3" / PLAN}


def has_history(root):
    build = root/"build"
    brief_path = build/"interaction_brief.json"
    return ((build/SAMPLES).exists() or (build/REPORT).exists()
            or (brief_path.is_file() and bool(read(brief_path).get("plan_hash"))))


def plan_path(root, board):
    path = Path(root) / PLAN
    if path.is_symlink():
        raise ValueError("Interaction plan must be a regular local file")
    if path.exists():
        return path
    default = TEMPLATES.get((board.get("format"), board.get("production"), board.get("episode")))
    if has_history(root):
        prior = [read(root/"build"/name) for name in (REPORT, "interaction_brief.json")
                 if (root/"build"/name).is_file()]
        if not default or not prior or any(r.get("plan_origin") != "template" for r in prior):
            raise ValueError(f"Missing {PLAN} for a previously declared interaction check")
    return default


def archive_files(root):
    """Keep the opt-in contract and its evidence together in existing release archives."""
    if not (root/PLAN).exists() and not has_history(root):
        return []
    from ...animation.series import cinema_edit
    board = cinema_edit(root, read(root/"animation.json"))
    path = plan_path(root, board)
    if not path:
        raise ValueError("Missing prop plan")
    review = read(root/"review.json")
    _, issues = bound_checks(root, board, review.get("source_sha256") or review.get("project_sha256"))
    if issues:
        raise ValueError("Cannot package unresolved interaction defects")
    return ([PLAN] if path == root/PLAN else []) + ["build/" + REPORT, "build/" + SAMPLES]


def load_plan(path, board):
    data = read(path)
    plan = Plan.model_validate(data)
    try:
        plan.check_board(board)
    except (TypeError, KeyError, OverflowError) as exc:
        raise ValueError("Interaction checks require a shot clock, frame rate and start times") from exc
    return plan, fingerprint(data)


def brief(root, board, *, out=None):
    """Text selects shots for questions. It cannot prove a hand, angle or contact."""
    root = Path(root)
    out = Path(out) if out else root/"build"
    path = plan_path(root, board)
    candidates = match_shots(board).get("prop_handling", [])
    if not path and not candidates:
        return None
    info = dict(schema="vagent.interaction/1", status="needs_review", frames_read=0,
                board_hash=fingerprint(board), candidate_shots=candidates, phases=[])
    if path:
        plan, signature = load_plan(path, board)
        info["plan_origin"] = "project" if path == root/PLAN else "template"
        info.update(status="planned", plan_hash=signature, scene=plan.scene,
                    frames_requested=len(plan.request()["indices"]),
                    phases=[dict(prop=t.prop, **p.model_dump(exclude_none=True)) for t in plan.tracks for p in t.phases])
    info["unplanned_shots"] = [s for s in candidates if not any(p["shot"] == s for p in info["phases"])]
    save(out/"interaction_brief.json", info)
    return info


def capture(scene, request):
    with TemporaryDirectory(prefix="vagent-prop-") as folder:
        source, result = Path(folder)/"request.json", Path(folder)/"response.json"
        save(source, request)
        cmd = ["blender", "-b", "--factory-startup", "--disable-autoexec", str(scene),
               "-t", "4", "--python-exit-code", "1", "-P", str(PROBE), "--", str(source), str(result)]
        run = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=600)
        if run.returncode or not result.is_file():
            # Never place machine paths or an entire Blender log in a shared report.
            errors = run.stdout.decode("utf8", "replace").splitlines()
            message = next((s for s in reversed(errors) if s.startswith("ValueError:")), "")
            raise ValueError(f"Blender readback failed ({run.returncode}) {message}")
        return read(result)


def _summary(report):
    lines = ["# 角色和道具交互预检", "", f"**{report['status']}** · {report['frames_read']} 帧", ""]
    if "error" in report:
        lines.append(report["error"])
    if report["phases"]:
        lines.extend(["| 镜头 | 道具 | 区间 | 动作 | 指定接触点 | 判定 |", "|---|---|---|---|---|---|"])
        for p in report["phases"]:
            lines.append(f"| {p['shot']} | {p['prop']} | [{p['start']}, {p['stop']}) | {p['state']} "
                         f"| {', '.join(p['hands']) or '无'} | {p['verdict']} |")
    for row in report["findings"]:
        a, b = row["start_frame"], row["end_frame_exclusive"]
        lines.extend(["", f"## {row['scene_id']} · {row['type']} · F{a}–{b-1}",
                      "", f"{row['start_time']:.3f}–{row['end_time']:.3f} 秒 · {row['mark']}", "",
                      row["repair_suggestion"], "",
                      "首个异常帧实测值", "", "```json", json.dumps(row["observed"], ensure_ascii=False),
                      "```"])
    lines.extend(["", "长度使用场景世界单位。角度使用度。区间含起点，不含终点。",
                  "仅检查计划声明的物体、时段和判据。相机投影不证明无遮挡，网格相交不证明穿入深度合理。",
                  "证据和阈值见同名 JSON，原始测量见 interaction_samples.json。", ""])
    return "\n".join(lines)


def _write(out, report):
    md = out/"interaction_preflight.md"
    if md.is_symlink():
        raise ValueError("Refusing a linked report")
    save(out/REPORT, report)
    md.write_text(_summary(report), encoding="utf8")


def inspect(root, board, *, out=None, scene_name=None, plan_only=False, explicit=False):
    """Always re-read the scene. Never let an old pass stand in for a new measurement."""
    root = Path(root).resolve()
    out = Path(out) if out else root/"build"
    if out.is_symlink():
        raise ValueError("Refusing a linked output directory")
    if plan_only:
        result = brief(root, board, out=out)
        if not result and explicit:
            raise ValueError(f"Missing {PLAN}. No interaction cues found.")
        return result
    path = plan_path(root, board)
    if path is None:
        if explicit or board.get("interaction_required"):
            raise ValueError(f"Missing {PLAN}. Restore the declared interaction plan.")
        return None
    start = perf_counter()
    report = dict(schema="vagent.interaction/1", status="blocked", stage="pre_render",
                  plan_origin="project" if path == root/PLAN else "template",
                  board_hash=fingerprint(board), frames_read=0, phases=[], findings=[], remote_calls=0)
    try:
        plan, signature = load_plan(path, board)
        if scene_name and plan.scene != scene_name:
            raise ValueError("Interaction plan names a different scene from the render worker")
        scene = root/plan.scene
        if scene.is_symlink() or not scene.is_file():
            raise ValueError(f"Missing local baked scene {plan.scene}")
        scene_sha = digest(scene)
        report.update(scene=plan.scene, scene_sha256=scene_sha, plan_hash=signature,
                      probe_sha256=digest(PROBE), fps=plan.fps, frames=plan.frames)
        take = root/"build/take.json"
        if take.is_file():
            manifest = read(take)
            locked = manifest.get(plan.scene, manifest.get("scene_sha256"))
            if locked != scene_sha:
                raise ValueError("Unverified scene version in take.json")
        data = capture(scene, plan.request())
        from ...animation.series import cinema_edit
        current = cinema_edit(root, read(root/"animation.json"))
        if (digest(scene) != scene_sha or plan_path(root, board) != path or fingerprint(read(path)) != signature
                or fingerprint(current) != report["board_hash"]):
            raise ValueError("Scene, board or plan changed during readback")
        phases, findings = evaluate(plan, data)
        save(out/SAMPLES, data)
        report.update(frames_read=len(data["samples"]), samples_sha256=digest(out/SAMPLES),
                      phases=phases, findings=findings, status="blocked" if findings else "pass")
    except (OSError, KeyError, TypeError, ValueError, subprocess.SubprocessError) as exc:
        report["error"] = f"{type(exc).__name__} · {str(exc)[:800]}"
    report["elapsed_s"] = round(perf_counter()-start, 4)
    _write(out, report)
    return report


def gate(root, board, scene_name, *, preview=False):
    """Previews can expose a defect. Full renders and recompositions cannot ignore it."""
    result = inspect(root, board, scene_name=scene_name)
    if result and result["status"] != "pass":
        message = f"角色道具交互未通过，见 {root / 'build' / REPORT}"
        if not preview:
            raise ValueError(message)
        print(message)
    return result


def bound_checks(root, board, scene_sha):
    """Recompute results from bound measurements. Never trust a stored verdict alone."""
    out = root/"build"
    path = plan_path(root, board)
    if not path or not (out/REPORT).is_file():
        raise FileNotFoundError("Missing pre-render interaction evidence")
    plan, signature = load_plan(path, board)
    report = read(out/REPORT)
    if (report.get("board_hash") != fingerprint(board) or report.get("plan_hash") != signature
            or report.get("scene_sha256") != scene_sha or not scene_sha
            or report.get("scene") != plan.scene or report.get("probe_sha256") != digest(PROBE)
            or report.get("samples_sha256") != digest(out/SAMPLES)):
        raise ValueError("Stale interaction evidence")
    if (root/plan.scene).is_symlink() or digest(root/plan.scene) != scene_sha:
        raise ValueError("Current scene differs from delivered scene")
    return evaluate(plan, read(out/SAMPLES))
