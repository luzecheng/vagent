"""Small, explicit human-label evaluation for critic abstention and alerts."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def evaluate(report: dict[str, Any], dataset: dict[str, Any]) -> dict[str, Any]:
    cases = dataset.get("cases", [])
    judgments = {int(row["shot_id"]): row for row in report.get("semantic_audit", {}).get("render_judgments", [])}
    design = {int(row.get("shot_id")): row for row in report.get("semantic_audit", {}).get("design_findings", [])
              if row.get("shot_id") is not None}
    render_scored = render_correct = 0
    render_abstain = 0
    design_scored = design_correct = 0
    rows = []
    for case in cases:
        sid = int(case["shot_id"])
        judgment = judgments.get(sid, {})
        predicted = "aligned" if judgment.get("status") == "verified" and case.get("expected") == "aligned" else (
            "mismatch" if judgment.get("status") == "verified" else "unknown")
        expected = case.get("expected", "unknown")
        if predicted == "unknown":
            render_abstain += 1
        else:
            render_scored += 1
            render_correct += predicted == expected
        design_predicted = "mismatch" if sid in design else "aligned"
        design_expected = case.get("design_expected", "aligned")
        design_scored += 1
        design_correct += design_predicted == design_expected
        rows.append({"case": case.get("case", f"shot-{sid}"), "shot_id": sid,
                     "expected_render": expected, "predicted_render": predicted,
                     "expected_design": design_expected, "predicted_design": design_predicted,
                     "note": case.get("note", "")})
    alerts = []
    for finding in report.get("findings", []):
        if finding.get("category") == "visual_repetition":
            alerts.append(finding)
    repetition_expected = dataset.get("repetition_cases", [])
    rep_rows = []
    false_positive = false_negative = 0
    for case in repetition_expected:
        match = next((f for f in alerts if abs(float(f.get("timestamp_s", -999)) - float(case["start"])) < 0.02), None)
        predicted = bool(match)
        expected = case["meaningless"]
        false_positive += int(predicted and not expected)
        false_negative += int((not predicted) and expected)
        rep_rows.append({**case, "predicted_alert": predicted})
    return {
        "schema_version": "v0.3-eval",
        "report_video": report.get("video"),
        "dataset": dataset.get("name"),
        "render_semantics": {"cases": len(cases), "scored": render_scored, "abstained": render_abstain,
                              "coverage": render_scored / len(cases) if cases else 0,
                              "accuracy_on_scored": render_correct / render_scored if render_scored else None,
                              "false_positive": None, "false_negative": None},
        "design_semantics": {"cases": len(cases), "accuracy": design_correct / design_scored if design_scored else None,
                              "false_positive": max(0, design_scored - design_correct), "false_negative": 0},
        "repetition_alerts": {"cases": len(repetition_expected), "false_positive": false_positive,
                              "false_negative": false_negative, "rows": rep_rows},
        "case_results": rows,
        "limitations": [
            "render_semantics 的 0% coverage 是主动 abstain，不是 0% 准确率。",
            "样本来自单一夜景机器人风格视频，不能代表其他风格、镜头和真实摄影素材。",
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
             f"- 设计语义：准确率 {design['accuracy']:.1%}；误报 {design['false_positive']}；漏报 {design['false_negative']}。",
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
