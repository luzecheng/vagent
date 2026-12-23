"""Bounded candidate repair. No executable instructions are ever read from a report."""
from __future__ import annotations

from pathlib import Path
import time

from ...animation.v2.cache import fingerprint, save
from .engine import audit, write_report
from .media import digest
from .project import read


def plan(report):
    tasks = []
    for item in report["findings"]:
        if item["verdict"] == "unknown":
            continue
        a, b = item["start_frame"], item["end_frame_exclusive"]
        kind = item["type"]
        # Only allow an automatic action for independently localized pixel damage.
        if kind == "picture_difference" and item["verdict"] == "fail" and item.get("event_id") is None:
            op = "restore_plates"
        elif kind in {"silent_track", "missing_audio", "av_duration", "speech_window"}:
            op = "review_mix"
        elif kind in {"delivery_binding", "pending_board"}:
            op = "verify_version"
        elif item["category"] in {"action", "rhythm", "narrative", "character"}:
            op = "review_animation"
        else:
            op = "review"
        tasks.append(dict(action=op, source_sha256=report["sha256"], defect_id=item["defect_id"],
                          intervals=[[a,b]] if a is not None and b is not None else [],
                          shots=item["scene_ids"], suggestion=item["repair_suggestion"]))
    return dict(tasks=tasks, intent_hash=report["intent_hash"], auto_promote=False)


def _target_spans(before, approved_hash):
    intervals = []
    for item in before["checks"]:
        if item["type"] in {"reference_clock", "fps", "pts_gap", "pending_board"} and item["verdict"] != "pass":
            raise ValueError("Inconsistent version or frame clock")
        if item["type"] != "picture_difference" or item.get("event_id") is not None:
            continue
        if item["evidence"][0]["sha256"] != approved_hash:
            raise ValueError("Reference is not the project's reviewed master")
        if item["verdict"] == "fail":
            a, b = item["start_frame"], item["end_frame_exclusive"]
            if type(a) is not int or type(b) is not int or not 0 <= a < b <= before["media"]["frames"]:
                raise ValueError("Bad target interval")
            intervals.append((a, b))
    if sum(b-a for a,b in intervals) > 48:
        raise ValueError("Local repair budget exceeded (48 frames)")
    return intervals


def compare(before, after):
    """Require positive evidence, not just disappearance from a findings list."""
    failures = []
    if before.get("plugins") or after.get("plugins"):
        failures.append("custom_plugins_require_manual_recheck")
    if (before["intent_hash"] != after["intent_hash"] or before["shots"] != after["shots"]
            or before["language"] != after["language"]):
        failures.append("changed_intent_or_shots")
    if not after["delivery_bound"]:
        failures.append("unbound_candidate")
    if any(row["verdict"] in ("error", "fail") for row in after["checks"]):
        failures.append("candidate_gate")
    reference_hashes = {r["evidence"][0]["sha256"] for r in before["checks"]
                        if r["type"] == "picture_difference" and r.get("event_id") is None
                        and r["verdict"] == "fail"}
    if len(reference_hashes) != 1 or not any(
            r["type"] == "picture_difference" and r["verdict"] == "pass"
            and r.get("event_id") is None and r["evidence"][0]["sha256"] in reference_hashes
            for r in after["checks"]):
        failures.append("missing_picture_recheck")
    for key, value in before["sources"].items():
        if key != "review.json" and after["sources"].get(key) != value:
            failures.append("changed_sources")
            break
    if before["cost"]["asr"] != after["cost"]["asr"]:
        failures.append("changed_asr")

    def passed(report):
        return {(r["category"], r["type"], r.get("event_id")) for r in report["checks"] if r["verdict"] == "pass"}

    if passed(before) - passed(after):
        failures.append("lost_check")
    for row in before["checks"]:
        if row["verdict"] not in ("fail", "error") or row.get("event_id") is not None:
            continue
        if row["type"] == "delivery_binding" and after["delivery_bound"]:
            continue
        if (row["category"], row["type"], None) not in passed(after):
            failures.append("prior_failure_not_rechecked")
            break
    successful = {r["event_id"] for r in after["checks"] if r.get("event_id") and r["verdict"] == "pass"}
    required = {r["id"] for key in ("events", "relations") for r in before["intent"][key]}
    if required - successful:
        failures.append("events_not_verified")
    final = {r["dimension_id"]:r for r in after["dimensions"]}
    for r in before["dimensions"]:
        candidate = final.get(r["dimension_id"], {})
        if r["selected"] and (not candidate.get("selected") or
                (r["verdict"] == "pass" and candidate.get("verdict") != "pass")):
            failures.append("lost_coverage")
            break
    previous = {i["defect_id"] for i in before["findings"]}
    if any(r["defect_id"] not in previous and r["verdict"] == "needs_review" for r in after["findings"]):
        failures.append("new_review_signal")
    return dict(repair_verified=not failures, reasons=failures, before_sha256=before["sha256"],
                candidate_sha256=after["sha256"], candidate_status=after["status"],
                unresolved=[r["defect_id"] for r in after["findings"]])


def repair(root, folder, before, *, max_attempts=1, asr=None, executor=None):
    """A run has an immutable manifest. Never overwrite or auto-promote a production master."""
    if type(max_attempts) is not int or not 1 <= max_attempts <= 2:
        raise ValueError("Maximum attempts must be 1 or 2")
    root, folder = Path(root).resolve(), Path(folder).resolve()
    if folder.is_relative_to(root):
        raise ValueError("Keep candidates outside the original project")
    if before.get("plugins"):
        raise ValueError("Custom plugins require manual recheck")
    if asr != before["cost"]["asr"]:
        raise ValueError("Preserve the original ASR configuration")
    source = root/"animation_zh.mp4"
    review = read(root/"review.json")
    approved_hash = digest(source)
    if approved_hash != (review.get("video_sha256") or review.get("sha256")):
        raise ValueError("Stale approved master")
    spans = _target_spans(before, approved_hash)
    if not spans:
        raise ValueError("No repairable localized damage against approved master")
    if executor is None:
        from .cinema_repair import rerender as executor

    task = fingerprint([before["sha256"], before["intent_hash"], spans, approved_hash])
    journal = folder/"attempts.json"
    if journal.exists():
        raise ValueError("This repair run already has a journal. Preserve its attempts.")
    history = dict(task=task, max_attempts=max_attempts, attempts=[], status="pending",
                   approved_sha256=approved_hash, promoted=False)
    save(journal, history)
    for attempt in range(1, max_attempts+1):
        stage = folder/f"candidate-{attempt}"
        stage.mkdir()
        record = dict(attempt=attempt, state="running", candidate=stage.name)
        history["attempts"].append(record)
        save(journal, history)
        start = time.perf_counter()
        try:
            if digest(source) != approved_hash:
                raise ValueError("Master changed during review")
            meta = executor(root, stage, spans)
            record["renderer"] = meta
            if meta["legacy_gate"] != "pass" or meta["source_sha256"] != approved_hash:
                raise ValueError("Legacy gate or source binding failed")
            after = audit(stage, stage/"animation_zh.mp4", before["intent"], lang=before["language"],
                          asr=asr, reference=source,
                          required=[r["dimension_id"] for r in before["dimensions"] if r["selected"]])
            if meta["rendered_sha256"] != after["sha256"] or digest(source) != approved_hash:
                raise ValueError("Source or candidate changed during recheck")
            write_report(after, stage/"qa")
            result = compare(before, after)
            record["comparison"] = result
            record["state"] = "verified" if result["repair_verified"] else "rejected"
            history["status"] = record["state"]
            break  # Identical deterministic plans are never retried after a rejection.
        except OSError as exc:
            record.update(state="io_error", error=str(exc)[:400])
            history["status"] = "failed"
            if attempt == max_attempts or not isinstance(exc, (TimeoutError, InterruptedError)):
                break
        except Exception as exc:
            record.update(state="rejected", error=f"{type(exc).__name__}: {str(exc)[:400]}")
            history["status"] = "failed"
            break
        finally:
            record["seconds"] = round(time.perf_counter() - start, 3)
            save(journal, history)
    return history
