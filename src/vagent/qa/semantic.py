"""Semantic visual audit primitives for the read-only video critic.

No provider is selected by default.  A future local/VLM adapter can implement
the protocol, while the source-level audit remains useful without a model.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict
import base64
import json
from pathlib import Path
import re
import urllib.request
import urllib.error
from typing import Any, Protocol


@dataclass
class VisualRequest:
    shot_id: int | None
    timestamp_s: float | None
    source_text: str | None
    storyboard_visual: str | None
    diagram_intent: dict[str, Any]
    svg_source: dict[str, Any]
    frame_paths: list[str]


@dataclass
class VisualJudgment:
    category: str
    status: str  # verified | needs_review | unknown
    confidence: str  # high | medium | low | unknown
    evidence: str
    responsible_module: str | None = "robotfilm.robot_story"
    details: dict[str, Any] | None = None
    alignment: str = "unknown"  # status records certainty, alignment records direction


def alignment_of(row: dict[str, Any]) -> str:
    """Read an explicit decision, including the comparison in older Ollama traces."""
    details = row.get("details") or {}
    comparison = details.get("comparison") or details.get("comparison_json") or {}
    value = row.get("alignment", comparison.get("alignment"))
    return value if value in ("aligned", "mismatch", "partial") else "unknown"


class VisualModelAdapter(Protocol):
    name: str

    def judge(self, request: VisualRequest) -> VisualJudgment: ...


class UnavailableVisionAdapter:
    name = "unavailable"

    def judge(self, request: VisualRequest) -> VisualJudgment:
        return VisualJudgment(
            "visual_semantics", "unknown", "unknown",
            "没有可用的本地图片理解模型；已提供关键帧、Storyboard 和 SVG 语义源，但不能据此断言实际画面是否表达正确。",
        )


class JsonVisionAdapter:
    """Offline adapter for reviewed model outputs or benchmark annotations.

    It reads only a user-supplied JSON file.  It never makes a network call and
    is useful for evaluating an external/local model after a human review.
    """

    name = "json-reviewed"

    def __init__(self, path: Path):
        raw = json.loads(path.read_text(encoding="utf-8"))
        items = raw if isinstance(raw, list) else raw["judgments"]
        self.rows = {int(row["shot_id"]): row for row in items}

    def judge(self, request: VisualRequest) -> VisualJudgment:
        row = self.rows.get(request.shot_id)
        if not row:
            return UnavailableVisionAdapter().judge(request)
        return VisualJudgment(
            row.get("category", "visual_semantics"), row.get("status", "unknown"),
            row.get("confidence", "unknown"), row.get("evidence", "reviewed JSON judgment"),
            row.get("responsible_module", "vision.adapter"),
            details=row.get("details"), alignment=alignment_of(row),
        )


class OllamaVisionAdapter:
    """Minimal local-only two-pass adapter for an Ollama vision model.

    The first request describes visible pixels without narration.  The second
    compares that description and the same frame with the source intent.  It
    is deliberately conservative: malformed or unavailable responses become
    ``unknown`` rather than a guessed score.
    """

    name = "ollama-local"

    def __init__(self, model: str, endpoint: str = "http://127.0.0.1:11434", timeout: int = 180):
        if not endpoint.startswith("http://127.0.0.1:"):
            raise ValueError("OllamaVisionAdapter only permits a local 127.0.0.1 endpoint")
        self.model, self.endpoint, self.timeout = model, endpoint.rstrip("/"), timeout
        self.last_trace: dict[str, Any] = {}

    @staticmethod
    def _json_text(text: str) -> dict[str, Any] | None:
        text = text.strip().replace("```json", "").replace("```", "").strip()
        try:
            value = json.loads(text)
            return value if isinstance(value, dict) else None
        except json.JSONDecodeError:
            start, end = text.find("{"), text.rfind("}")
            if start >= 0 and end > start:
                try:
                    value = json.loads(text[start:end + 1])
                    return value if isinstance(value, dict) else None
                except json.JSONDecodeError:
                    return None
        return None

    def _call(self, prompt: str, images: list[str]) -> tuple[str, dict[str, Any] | None]:
        encoded = [base64.b64encode(Path(path).read_bytes()).decode("ascii") for path in images]
        body = {"model": self.model, "stream": False, "options": {"temperature": 0},
                "messages": [{"role": "user", "content": prompt, "images": encoded}]}
        request = urllib.request.Request(self.endpoint + "/api/chat", data=json.dumps(body).encode(),
                                         headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                raw = json.loads(response.read().decode("utf-8"))
            text = str(raw.get("message", {}).get("content", ""))
            return text, self._json_text(text)
        except (OSError, urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            return "", {"error": f"{type(exc).__name__}: {exc}"}

    def judge(self, request: VisualRequest) -> VisualJudgment:
        if not request.frame_paths:
            return VisualJudgment("visual_semantics", "unknown", "unknown", "没有可供视觉模型读取的关键帧。", details={"model": self.model})
        mid = request.frame_paths[len(request.frame_paths) // 2]
        describe_prompt = (
            "Describe only visible pixels in this image, independently of the narration. "
            "Do not infer intent. Return JSON with visible_objects, visible_actions, visible_text, uncertainty."
        )
        visible_raw, visible = self._call(describe_prompt, [mid])
        compare_prompt = (
            "You are reviewing the middle frame of a rendered video scene. Compare this visible frame and the supplied source intent. "
            "The caller also retains before/mid/after references, but only this middle frame is sent to this request; "
            "therefore motion must be unknown unless the evidence is explicit. "
            "Return JSON with alignment (aligned|partial|mismatch|unknown), repetition "
            "(meaningful|meaningless|unknown), motion (supported_issue|no_issue|unknown), "
            "evidence, confidence (high|medium|low|unknown).\n"
            f"Narration: {request.source_text or 'unknown'}\n"
            f"Storyboard visual: {request.storyboard_visual or 'unknown'}\n"
            f"Diagram intent: {json.dumps(request.diagram_intent, ensure_ascii=False)}\n"
            f"Independent visible description: {json.dumps(visible or {'raw': visible_raw}, ensure_ascii=False)}"
        )
        # Some local Ollama vision builds reject multiple images in one chat
        # message.  Keep all temporal references in the trace, but send the
        # same single frame used for the independent description.
        compare_raw, compare = self._call(compare_prompt, [mid])
        self.last_trace = {"model": self.model, "endpoint": self.endpoint, "prompts": {
            "description": describe_prompt, "comparison": compare_prompt},
            "visible_raw": visible_raw, "visible_json": visible,
            "comparison_raw": compare_raw, "comparison_json": compare,
            "frames": request.frame_paths, "evaluated_frame": mid}
        if not compare or "error" in compare:
            return VisualJudgment("visual_semantics", "unknown", "unknown",
                                  "本地视觉模型未返回可解析的比较结果；保留 unknown。",
                                  details=self.last_trace)
        alignment = alignment_of(compare)
        status = {"aligned": "verified", "partial": "needs_review", "mismatch": "verified"}.get(alignment, "unknown")
        confidence = compare.get("confidence", "unknown")
        evidence = str(compare.get("evidence", "未提供证据"))
        return VisualJudgment("visual_semantics", status, confidence, evidence,
                              "vision.ollama_qwen3_vl", details=self.last_trace | {"comparison": compare},
                              alignment=alignment)


def load_diagram_plan(folder: Path, lang: str) -> tuple[dict[str, Any], str | None]:
    candidates = [folder / "robot2" / "review" / f"diagram_plan_{lang}.json",
                  folder / "diagram_plan.json"]
    for path in candidates:
        if not path.is_file():
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        if "languages" in data:
            data = data.get("languages", {}).get(lang) or {}
        return data, str(path)
    return {}, None


def source_rows(folder: Path, lang: str) -> tuple[dict[int, dict[str, Any]], str | None, dict[str, Any]]:
    plan, path = load_diagram_plan(folder, lang)
    return {int(row["shot_id"]): row for row in plan.get("plans", []) if row.get("shot_id") is not None}, path, plan


def design_findings(shots: list[dict[str, Any]], plan: dict[str, Any], plan_path: str | None) -> list[dict[str, Any]]:
    """Turn existing diagram planner findings into critic findings.

    These are design findings: they are not claims about what the pixels did.
    """
    rows = {int(row["shot_id"]): row for row in plan.get("plans", []) if row.get("shot_id") is not None}
    findings = []
    for issue in plan.get("review", {}).get("issues", []):
        ref = issue.get("shot_id")
        if ref is None:
            match = re.search(r"镜头\s*(\d+)", issue.get("message", ""))
            ref = match[1] if match else None
        shot = next((s for s in shots if str(s["id"]) == str(ref)), {})
        shot_id = shot.get("id")
        findings.append({
            "shot_id": shot_id,
            "timestamp_s": float(shot.get("start", 0)) if shot else None,
            "source_text": shot.get("source_text") if shot else None,
            "category": "design_semantic",
            "status": "verified" if issue.get("level") == "error" else "needs_review",
            "confidence": "high",
            "evidence": f"Storyboard/diagram planner 设计审计 {issue.get('code')}: {issue.get('message')}；来源 {plan_path or 'unknown'}",
            "responsible_module": "robotfilm.diagram_planner",
            "frame_paths": [],
        })
    # Record whether the plan actually contains a source-level SVG semantic row.
    for shot in shots:
        row = rows.get(int(shot.get("id")))
        if row and row.get("enabled", True) and not row.get("concept"):
            findings.append({
                "shot_id": shot.get("id"),
                "timestamp_s": float(shot.get("start", 0)), "source_text": shot.get("source_text"),
                "category": "design_semantic", "status": "needs_review", "confidence": "medium",
                "evidence": "图解已启用但 diagram_plan 缺少 concept；无法确认设计意图。",
                "responsible_module": "robotfilm.diagram_planner", "frame_paths": [],
            })
    return findings


def render_judgments(shots: list[dict[str, Any]], plan: dict[int, dict[str, Any]], plan_path: str | None,
                     frame_map: dict[int, list[str]], adapter: VisualModelAdapter, *,
                     frame_times: dict[str, float] | None = None) -> list[dict[str, Any]]:
    rows = []
    for shot in shots:
        sid = int(shot.get("id"))
        intent = plan.get(sid, {})
        paths = frame_map.get(sid, [])
        times = [(frame_times or {}).get(path) for path in paths]
        request = VisualRequest(
            sid, times[len(times) // 2] if times else None, shot.get("source_text"), shot.get("visual"),
            intent, {"renderer": "robotfilm/svg_diagrams.py", "plan_path": plan_path,
                     "motif": intent.get("motif"), "kind": intent.get("kind"),
                     "labels": intent.get("labels", []), "actions": intent.get("actions", [])},
            paths,
        )
        judgment = adapter.judge(request)
        rows.append({"shot_id": sid, "timestamp_s": request.timestamp_s, "source_text": request.source_text,
                     **asdict(judgment), "frame_paths": request.frame_paths, "frame_times_s": times,
                     "design_intent": intent, "svg_source": request.svg_source,
                     "adapter": getattr(adapter, "name", type(adapter).__name__)})
    return rows
