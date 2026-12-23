"""Read-only, evidence-grounded quality critic for rendered episode videos.

This module deliberately separates measurements from visual interpretation.  It
does not call an LLM or modify a render; semantic judgements are reported as
unverified when no multimodal evidence is available.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
import json
from pathlib import Path
import re
import subprocess
import tempfile
from typing import Any

import numpy as np
from PIL import Image

from .semantic import (JsonVisionAdapter, OllamaVisionAdapter, UnavailableVisionAdapter, design_findings,
                       render_judgments, source_rows)


@dataclass
class Finding:
    timestamp_s: float | None
    source_text: str | None
    category: str
    status: str  # verified | needs_review | unknown
    evidence: str
    confidence: str  # high | medium | low | unknown
    responsible_module: str | None
    frame_paths: list[str] = field(default_factory=list)


def _json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _probe(path: Path) -> dict[str, Any]:
    raw = subprocess.run(
        ["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)],
        check=True, capture_output=True, text=True,
    ).stdout
    return json.loads(raw)


def _duration(info: dict[str, Any]) -> float:
    return float(info.get("format", {}).get("duration") or max(
        [float(s.get("duration", 0) or 0) for s in info.get("streams", [])] or [0]
    ))


def _normal(text: str) -> str:
    return "".join(text.lower().split()).replace("，", "").replace("。", "")


def _video_stream(info: dict[str, Any]) -> dict[str, Any] | None:
    return next((s for s in info.get("streams", []) if s.get("codec_type") == "video"
                 and not s.get("disposition", {}).get("attached_pic")), None)


def _sample_frames(video: Path, times: list[float], root: Path) -> list[tuple[float, Path]]:
    """Return decoded presentation times. A seek may land across a cut or past EOF."""
    root.mkdir(parents=True, exist_ok=True)
    output: list[tuple[float, Path]] = []
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        for index, time_s in enumerate(times):
            # Name the fresh image by its PTS in microseconds. Never pick up a stale image
            # from another run when an overlong timeline asks for a frame past EOF.
            subprocess.run([
                "ffmpeg", "-loglevel", "error", "-copyts", "-start_at_zero",
                "-ss", f"{max(0, time_s):.6f}", "-i", str(video), "-map", "0:V:0",
                "-frames:v", "1", "-fps_mode", "passthrough", "-enc_time_base", "1:1000000",
                "-pix_fmt", "yuvj420p", "-frame_pts", "1", "-q:v", "4", str(Path(tmp) / "%d.jpg"),
            ], check=True)
            image = next(Path(tmp).glob("*.jpg"), None)
            if image is None:
                continue
            pts = int(image.stem) / 1_000_000
            target = root / f"frame_{index:03d}_{pts:.6f}s.jpg"
            image.replace(target)
            output.append((pts, target))
    return output


def _frame_signature(path: Path) -> np.ndarray:
    image = Image.open(path).convert("L").resize((32, 32))
    return np.asarray(image, dtype=np.float32) / 255.0


def _similarity(a: np.ndarray, b: np.ndarray) -> float:
    return float(1.0 - np.mean(np.abs(a - b)))


def _timeline(folder: Path, video: Path, lang: str | None = None) -> tuple[str, Path, dict[str, Any]]:
    """Use a standalone language token or the sole available timeline for monolingual edits."""
    if lang is None:
        tokens = re.split(r"[^a-z0-9]+", video.stem.lower())
        lang = next((s for s in reversed(tokens) if s in ("en", "zh")), None)
    if lang not in (None, "zh", "en"):
        raise ValueError(f"Unsupported language {lang}")
    for code in ([lang] if lang else ["zh", "en"]):
        for path in (folder / f"timeline_{code}.json", folder / "timeline.json",
                     folder / "build" / f"timeline_{code}.json"):
            if not path.is_file():
                continue
            timeline = _json(path)
            declared = timeline.get("lang") or ("zh" if path.name == "timeline.json" else code)
            if declared == code:
                return code, path, timeline
    raise FileNotFoundError(f"No matching {lang or 'zh/en'} timeline for {video.name}")


def _shots(storyboard: dict[str, Any], timeline: dict[str, Any], lang: str) -> list[dict[str, Any]]:
    source = storyboard.get("shots", [])
    timed = timeline.get("shots", [])
    if not source and storyboard.get("scenes"):
        sentences = {int(row.get("id")): row for row in timeline.get("sentences", [])}
        screens = timeline.get("screens", [])
        source = []
        for scene in storyboard["scenes"]:
            ids = [int(value) for value in scene.get("sentence_ids", [])]
            rows = [sentences[i] for i in ids if i in sentences]
            if not rows:
                continue
            start, end = float(rows[0].get("start", 0)), float(rows[-1].get("end", 0))
            source.append({
                "id": int(scene.get("id", len(source) + 1)),
                "start": start, "end": end,
                "narration": " ".join(str(row.get("text", "")) for row in rows),
                "visual": scene.get("why") or scene.get("component", "unknown"),
                "subs": [screen for screen in screens if float(screen.get("start", 0)) < end and float(screen.get("end", 0)) > start],
            })
        timed = source
    by_id = {str(s.get("id")): s for s in timed}
    result = []
    for shot in source:
        current = by_id.get(str(shot.get("id")), {})
        field = "narration_en" if lang == "en" else "narration"
        source_text = shot.get(field) or current.get("narration") or current.get(field, "")
        result.append({**shot, **current, "source_text": source_text})
    return result


def _subtitle_findings(shots: list[dict[str, Any]], total: float) -> list[Finding]:
    findings: list[Finding] = []
    previous_end = 0.0
    for shot in shots:
        source = shot.get("source_text") or None
        for sub in shot.get("subs", []) or []:
            start, end = float(sub.get("start", 0)), float(sub.get("end", 0))
            text = str(sub.get("text", ""))
            if start < 0 or end <= start or end > total + 0.15:
                findings.append(Finding(start, source, "subtitle_timing", "verified",
                    f"字幕 {start:.2f}–{end:.2f}s 超出有效时间轴（视频 {total:.2f}s）；文本：{text}",
                    "high", "subtitles.segment"))
            if start < previous_end - 0.01:
                findings.append(Finding(start, source, "subtitle_timing", "verified",
                    f"字幕与上一条重叠：{start:.2f}–{end:.2f}s；文本：{text}",
                    "high", "subtitles.segment"))
            previous_end = max(previous_end, end)
    return findings


def _metadata_findings(video: Path, info: dict[str, Any], timeline: dict[str, Any]) -> list[Finding]:
    findings: list[Finding] = []
    streams = info.get("streams", [])
    video_stream = _video_stream(info)
    audio_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)
    actual = _duration(info)
    expected = float(timeline.get("duration", 0) or 0)
    if abs(actual - expected) > 0.25:
        findings.append(Finding(None, None, "audio_video_duration", "verified",
            f"MP4 时长 {actual:.2f}s，timeline 时长 {expected:.2f}s，差值 {actual - expected:+.2f}s",
            "high", "robotfilm.compose"))
    if video_stream is None:
        findings.append(Finding(None, None, "file_integrity", "verified", "未找到视频流", "high", "robotfilm.compose"))
    if audio_stream is None:
        findings.append(Finding(None, None, "audio", "verified", "MP4 没有音频流", "high", "audio.mix"))
    elif video_stream is not None and abs(float(video_stream.get("duration", actual)) - float(audio_stream.get("duration", actual))) > 0.25:
        findings.append(Finding(None, None, "audio_video_duration", "verified",
            f"视频流与音频流时长相差 {abs(float(video_stream.get('duration', actual)) - float(audio_stream.get('duration', actual))):.2f}s",
            "high", "audio.mix"))
    return findings


def _repetition_findings(video: Path, shots: list[dict[str, Any]], frame_root: Path, *,
                         frame_times: dict[str, float] | None = None) -> tuple[list[Finding], list[dict[str, Any]]]:
    times = []
    for shot in shots:
        start, end = float(shot.get("start", 0)), float(shot.get("end", 0))
        if end > start:
            times.extend([start + (end - start) * 0.25, start + (end - start) * 0.75])
    sampled = _sample_frames(video, times, frame_root)
    if frame_times is not None:
        frame_times.update((str(path), ts) for ts, path in sampled)
    rows = []
    findings = []
    for (time_a, path_a), (time_b, path_b) in zip(sampled, sampled[1:]):
        # This is only a deterministic screen-similarity signal, not proof of
        # meaningless repetition: narration can legitimately hold on a frame.
        similarity = _similarity(_frame_signature(path_a), _frame_signature(path_b))
        rows.append({"time_a": time_a, "time_b": time_b, "similarity": round(similarity, 4),
                     "frame_a": str(path_a), "frame_b": str(path_b)})
        if similarity >= 0.985 and time_b - time_a >= 1.0:
            shot = next((s for s in shots if float(s.get("start", 0)) <= time_a < float(s.get("end", 0))), {})
            findings.append(Finding(time_a, shot.get("source_text") or None, "visual_repetition", "needs_review",
                f"抽样画面 {time_a:.2f}s→{time_b:.2f}s 相似度 {similarity:.3f}；这只能证明画面变化很小，不能证明语义上无意义重复",
                "medium", "robotfilm.robot_story", [str(path_a), str(path_b)]))
    return findings, rows


def _audio_metrics(folder: Path, lang: str) -> dict[str, Any] | None:
    candidates = [folder / "build" / f"robot2_{lang}" / "final_mix.wav",
                  folder / "build" / f"final_mix_{lang}.wav"]
    path = next((p for p in candidates if p.exists()), None)
    if path is None:
        return None
    import soundfile as sf

    samples, rate = sf.read(path)
    samples = np.asarray(samples, dtype=np.float64)
    if samples.ndim > 1:
        samples = samples.mean(axis=1)
    rms = max(float(np.sqrt(np.mean(samples * samples))), 1e-12)
    peak = max(float(np.max(np.abs(samples))), 1e-12)
    silence = float(np.mean(np.abs(samples) < 10 ** (-55 / 20)))
    return {"path": str(path), "duration_s": round(len(samples) / rate, 3),
            "rms_dbfs": round(20 * np.log10(rms), 2), "peak_dbfs": round(20 * np.log10(peak), 2),
            "silence_ratio_below_-55dBFS": round(silence, 4)}


def critique(folder: Path, video: Path | None = None, sample_dir: Path | None = None,
             vision_json: Path | None = None, vision_ollama: str | None = None, *,
             lang: str | None = None) -> dict[str, Any]:
    """Critique one rendered MP4 against the folder's script/storyboard, read-only."""
    folder = folder.resolve()
    board_file = folder / "animation.json"
    if board_file.is_file() and not (folder / "storyboard.json").is_file():
        doc = _json(board_file)
        if isinstance(doc, dict) and doc.get("format") == "vagent.animation/2":
            from ..animation.v2.critic import critique as check_animation
            return check_animation(folder, video)
    storyboard = _json(folder / "storyboard.json")
    if video is None:
        candidates = sorted((folder / "robot2").glob("*.mp4")) + sorted(folder.glob("*.mp4"))
        if not candidates:
            raise FileNotFoundError(f"no MP4 found under {folder}")
        video = candidates[0]
    video = video.resolve()
    lang, timeline_path, timeline = _timeline(folder, video, lang)
    shots = _shots(storyboard, timeline, lang)
    info = _probe(video)
    total = _duration(info)
    sample_dir = sample_dir or folder / "qa" / f"critic_frames_{video.stem}"
    findings = _metadata_findings(video, info, timeline) + _subtitle_findings(shots, total)
    audio_metrics = _audio_metrics(folder, lang)
    if audio_metrics:
        if audio_metrics["rms_dbfs"] < -35:
            findings.append(Finding(None, None, "audio_level", "verified",
                f"混音 RMS {audio_metrics['rms_dbfs']:.2f} dBFS，低于 -35 dBFS", "high", "audio.mix"))
        if audio_metrics["peak_dbfs"] > -0.1:
            findings.append(Finding(None, None, "audio_clipping", "verified",
                f"混音峰值 {audio_metrics['peak_dbfs']:.2f} dBFS，高于 -0.1 dBFS", "high", "audio.mix"))
        if audio_metrics["silence_ratio_below_-55dBFS"] > 0.8:
            findings.append(Finding(None, None, "audio_dead_air", "needs_review",
                f"低于 -55 dBFS 的样本占比 {audio_metrics['silence_ratio_below_-55dBFS']:.1%}", "medium", "audio.mix"))
    samples = []
    frame_times: dict[str, float] = {}
    checks_run = ["file_integrity", "audio_video_duration", "subtitle_timing"]
    has_video = _video_stream(info) is not None
    if has_video:
        repetition, samples = _repetition_findings(video, shots, sample_dir, frame_times=frame_times)
        findings.extend(repetition)
        if samples:
            checks_run.append("frame_similarity")
    # Existing semantic source artifacts are auditable even without a VLM.
    source_plan, plan_path, full_plan = source_rows(folder, lang)
    design = design_findings(shots, full_plan, plan_path)
    findings.extend(Finding(
        item.get("timestamp_s"), item.get("source_text"), item.get("category", "design_semantic"),
        item.get("status", "unknown"), item.get("evidence", "unknown"), item.get("confidence", "unknown"),
        item.get("responsible_module"), item.get("frame_paths", [])) for item in design)
    # Each observation belongs to its own half-open shot interval. Adjacent pairs
    # used for repetition detection may straddle a cut.
    paths_by_time = {ts: path for path, ts in frame_times.items()}
    frame_map = {
        int(s["id"]): [path for ts, path in paths_by_time.items()
                       if float(s.get("start", 0)) <= ts < float(s.get("end", 0))]
        for s in shots
    }
    adapter = UnavailableVisionAdapter()
    if has_video and vision_json:
        adapter = JsonVisionAdapter(vision_json)
    elif has_video and vision_ollama:
        adapter = OllamaVisionAdapter(vision_ollama)
    semantic = render_judgments(shots, source_plan, plan_path, frame_map, adapter, frame_times=frame_times)
    script_key = "script_en" if lang == "en" else "script"
    report = {
        "schema_version": "v0.3",
        "base_schema_version": "v0.2",
        "mode": "read_only",
        "video": str(video),
        "language": lang,
        "inputs": {"script": storyboard.get(script_key, str(folder / f"script_{lang}.txt")),
                   "storyboard": str(folder / "storyboard.json"), "timeline": str(timeline_path)},
        "deterministic_checks": {"video_duration_s": round(total, 3), "audio_metrics": audio_metrics, "samples": samples,
                                  "checks_run": checks_run},
        "findings": [asdict(f) for f in findings],
        "semantic_audit": {
            "adapter": getattr(adapter, "name", type(adapter).__name__),
            "design_findings": design,
            "design_covered_shots": [sid for sid, row in source_plan.items()
                                     if sid in frame_map and row.get("enabled", True)],
            "render_judgments": semantic,
            "svg_renderer_source": "robotfilm/svg_diagrams.py",
            "svg_plan_source": plan_path,
            "comparison_boundary": "design findings inspect source intent; render judgments inspect sampled frames only when a VLM adapter is supplied",
        },
        "unverified_judgments": [s for s in semantic if s["status"] != "verified"
                                 or s["alignment"] not in ("mismatch", "aligned")] + [{
            "category": "missing_motion", "status": "unknown", "confidence": "unknown",
            "evidence": "静态抽样能发现画面相似，但不能可靠判断动作是否缺失或是否符合旁白。",
            "responsible_module": "robotfilm.robot_story",
        }],
        "limitations": [
            "没有调用付费或远程视觉模型；visual_semantics、missing_motion 和 meaningless repetition 不可被确定验证。",
            "字幕检查依赖 timeline.json，不等同于 OCR 读取 MP4 中实际烧录的字幕。",
            "抽样帧相似度是信号，不是对创意或语义质量的结论。",
        ],
    }
    return report


def markdown(report: dict[str, Any]) -> str:
    if report.get("schema_version") == "animation-critic/2":
        from ..animation.v2.critic import markdown as animation_markdown
        return animation_markdown(report)
    lines = ["# AI Video Quality Critic v0.2", "", f"- 视频：`{report['video']}`", f"- 语言：{report['language']}", "- 模式：只读；没有修改视频、配置或生产代码", ""]
    findings = report["findings"]
    lines += ["## 结论", "", f"确定问题：{sum(f['status'] == 'verified' for f in findings)}；需要人工复核：{sum(f['status'] == 'needs_review' for f in findings)}；未验证判断：{len(report['unverified_judgments'])}。", ""]
    lines += ["## 问题与证据", ""]
    if not findings:
        lines.append("未发现确定的文件、音画时长或字幕时间轴问题。")
    for i, finding in enumerate(findings, 1):
        lines += [f"### {i}. {finding['category']} · {finding['status']}", "",
                  f"- 时间：{finding['timestamp_s'] if finding['timestamp_s'] is not None else 'unknown'}s",
                  f"- 原文：{finding['source_text'] or 'unknown'}",
                  f"- 证据：{finding['evidence']}", f"- 置信度：{finding['confidence']}",
                  f"- 建议负责模块：{finding['responsible_module'] or 'unknown'}"]
        if finding.get("frame_paths"):
            lines.append(f"- 抽样帧：{', '.join('`' + p + '`' for p in finding['frame_paths'])}")
        lines.append("")
    lines += ["## 未验证的多模态判断", ""]
    for item in report["unverified_judgments"]:
        lines.append(f"- 镜头 {item.get('shot_id', 'unknown')} / {item['category']}：{item['evidence']}")
    semantic = report.get("semantic_audit", {})
    lines += ["", "## 语义审查", "",
              f"- 视觉适配器：`{semantic.get('adapter', 'unknown')}`",
              f"- SVG 绘制源：`{semantic.get('svg_renderer_source', 'unknown')}`",
              f"- SVG 语义计划：`{semantic.get('svg_plan_source', 'unknown')}`", "",
              "设计审计与渲染审计分开：设计审计只判断 Storyboard/diagram plan 是否自洽；渲染审计只有在提供图片理解适配器时才会给出画面语义判断。", ""]
    for item in semantic.get("design_findings", []):
        lines.append(f"- 设计问题：镜头 {item.get('timestamp_s', 'unknown')}s，{item['evidence']}")
    for item in semantic.get("render_judgments", []):
        if item.get("status") == "verified" and item.get("alignment") in ("aligned", "mismatch"):
            lines.append(f"- 镜头 {item['shot_id']} · {item['alignment']} · {item['evidence']}")
    lines += ["", "## 限制", ""] + [f"- {item}" for item in report["limitations"]] + [""]
    return "\n".join(lines)


def write(folder: Path, video: Path | None = None, vision_json: Path | None = None,
          vision_ollama: str | None = None, *, lang: str | None = None) -> tuple[Path, Path]:
    report = critique(folder, video=video, vision_json=vision_json, vision_ollama=vision_ollama, lang=lang)
    stem = Path(report["video"]).stem
    suffix = "" if video is None else f"_{stem}"
    json_path, md_path = folder / f"quality_critic{suffix}.json", folder / f"quality_critic{suffix}.md"
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    md_path.write_text(markdown(report), encoding="utf-8")
    return json_path, md_path
