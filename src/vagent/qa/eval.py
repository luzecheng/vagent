"""Small, explicit human-label evaluation for critic abstention and alerts."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .semantic import alignment_of


def _prediction(row: dict[str, Any]) -> str:
    """'verified' alone cannot distinguish agreement from disagreement."""
    decision = alignment_of(row)
    if row.get("status") == "verified" and decision in ("aligned", "mismatch"):
        return decision
    return "unknown"


def _metrics(rows: list[dict[str, Any]], domain: str) -> dict[str, Any]:
    """Score only binary labels, reporting abstention separately. Defects are positive."""
    pairs = [(row[f"expected_{domain}"], row[f"predicted_{domain}"]) for row in rows
             if row[f"expected_{domain}"] in ("aligned", "mismatch")]
    tp = pairs.count(("mismatch", "mismatch"))
    tn = pairs.count(("aligned", "aligned"))
    fp = pairs.count(("aligned", "mismatch"))
    fn = pairs.count(("mismatch", "aligned"))
    scored = tp + tn + fp + fn
    positives = sum(expected == "mismatch" for expected, _ in pairs)
    return {
        "cases": len(rows), "unlabeled": len(rows) - len(pairs), "scored": scored,
        "abstained": len(pairs) - scored, "coverage": scored / len(pairs) if pairs else 0,
        "accuracy_on_scored": (tp + tn) / scored if scored else None,
        "true_positive": tp, "true_negative": tn, "false_positive": fp, "false_negative": fn,
        "precision": tp / (tp + fp) if tp + fp else None,
        "recall": tp / (tp + fn) if tp + fn else None,
        "end_to_end_recall": tp / positives if positives else None,
        "false_positive_rate": fp / (fp + tn) if fp + tn else None,
    }


def evaluate(report: dict[str, Any], dataset: dict[str, Any]) -> dict[str, Any]:
    cases = dataset.get("cases", [])
    audit = report.get("semantic_audit", {})
    predictions = {int(row["shot_id"]): _prediction(row) for row in audit.get("render_judgments", [])}
    design = {int(row["shot_id"]) for row in audit.get("design_findings", []) if row.get("shot_id") is not None}
    # Older reports have no per-shot design coverage manifest.
    covered = audit.get("design_covered_shots")
    rows = []
    for case in cases:
        sid = int(case["shot_id"])
        design_predicted = "unknown"
        if sid in design:
            design_predicted = "mismatch"
        elif "design_findings" in audit and (covered is None or sid in covered):
            design_predicted = "aligned"
        rows.append({"case": case.get("case", f"shot-{sid}"), "shot_id": sid,
                     "expected_render": case.get("expected", "unknown"),
                     "predicted_render": predictions.get(sid, "unknown"),
                     "expected_design": case.get("design_expected", "unknown"), "predicted_design": design_predicted,
                     "note": case.get("note", "")})
    design_metrics = _metrics(rows, "design")
    alerts = []
    for finding in report.get("findings", []):
        if finding.get("category") == "visual_repetition" and finding.get("timestamp_s") is not None:
            alerts.append(finding)
    repetition_expected = dataset.get("repetition_cases", [])
    rep_rows = []
    false_positive = false_negative = 0
    for case in repetition_expected:
        distance = lambda f: abs(float(f["timestamp_s"]) - float(case["start"]))
        match = min(alerts, key=distance, default=None)
        predicted = match is not None and distance(match) < 0.02
        if predicted:
            alerts.remove(match)
        expected = case["meaningless"]
        false_positive += int(predicted and not expected)
        false_negative += int((not predicted) and expected)
        rep_rows.append({**case, "predicted_alert": predicted})
    return {
        "schema_version": "v0.3-eval",
        "report_video": report.get("video"),
        "dataset": dataset.get("name"),
        "render_semantics": _metrics(rows, "render"),
        "design_semantics": {**design_metrics, "accuracy": design_metrics["accuracy_on_scored"]},
        "repetition_alerts": {"cases": len(repetition_expected), "false_positive": false_positive,
                              "false_negative": false_negative, "rows": rep_rows},
        "case_results": rows,
        "limitations": [
            "以错配为正类。覆盖率按有明确标签的样本计算，未判定项仅计入端到端召回的分母。",
            "设计维度比较图解告警。旧报告没有逐镜覆盖清单时，按已有设计审查的告警列表计分。",
            "重复画面标签只覆盖少量抽样对，不能估计全片漏报率。",
        ],
    }


def markdown(data: dict[str, Any]) -> str:
    render = data["render_semantics"]
    design = data["design_semantics"]
    rep = data["repetition_alerts"]
    lines = ["# V0.3 语义 Critic 小规模评测", "", f"- 视频：`{data.get('report_video')}`",
             f"- 数据集：`{data.get('dataset')}`", "", "## 指标", "",
             f"- 渲染语义：覆盖率 {render['coverage']:.1%}；已评分准确率 {render['accuracy_on_scored'] if render['accuracy_on_scored'] is not None else 'N/A'}；主动 abstain {render['abstained']} 条。",
             f"- 设计语义的已评分准确率为 {format(design['accuracy'], '.1%') if design['accuracy'] is not None else 'N/A'}，误报 {design['false_positive']}，漏报 {design['false_negative']}。",
             f"- 重复告警：样本 {rep['cases']} 对；误报 {rep['false_positive']}；漏报 {rep['false_negative']}。", "", "## 案例", "",
             "| 案例 | 镜头 | 人工渲染标签 | AI结果 | 设计标签 | 设计结果 | 备注 |", "|---|---:|---|---|---|---|---|"]
    for row in data["case_results"]:
        lines.append(f"| {row['case']} | {row['shot_id']} | {row['expected_render']} | {row['predicted_render']} | "
                     f"{row['expected_design']} | {row['predicted_design']} | {row['note']} |")
    lines += ["", "## 限制", ""] + [f"- {x}" for x in data["limitations"]] + [""]
    return "\n".join(lines)


def write(report_path: Path, dataset_path: Path, out: Path | None = None) -> tuple[Path, Path]:
    report = json.loads(report_path.read_text(encoding="utf-8"))
    dataset = json.loads(dataset_path.read_text(encoding="utf-8"))
    data = evaluate(report, dataset)
    target = out or report_path.with_name("semantic_eval_report")
    json_path = target.with_suffix(".json")
    md_path = target.with_suffix(".md")
    json_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    md_path.write_text(markdown(data), encoding="utf-8")
    return json_path, md_path
