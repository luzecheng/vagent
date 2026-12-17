"""End-to-end delivery verification for this pilot. No changes to source media."""

from __future__ import annotations

import json
from pathlib import Path
import sys

from .cache import digest, save
from .critic import EVIDENCE, critique
from .film import approved_hero
from .media import inspect, run
from .project import read
from .rhythm import rebound
from .reviewer import _manifest


def require(condition, text):
    if not condition:
        raise ValueError(text)


def document(path):
    return json.loads(path.read_text(encoding="utf-8"))


def verify_snapshot(root, original=None):
    base = root / "baseline"
    manifest = document(base / "manifest.json")
    for folder in [base, original] if original else [base]:
        for name, sha in manifest["files"].items():
            require(digest(folder / name) == sha, f"Snapshot drift: {name}")
        require(len(manifest["frames"]) == 1800, "Missing archived frames")
        for i, sha in enumerate(manifest["frames"]):
            require(digest(folder / f"build/frames/f{i:04d}.jpg") == sha, f"Frame {i} changed")
    return dict(
        files=len(manifest["files"]),
        frames=len(manifest["frames"]),
        film=manifest["files"]["animation_zh.mp4"],
        checked_original=bool(original),
    )


def verify_project(root, original=None):
    root = Path(root).resolve()
    board = read(root)
    checks = dict(
        format="vagent.release-check/2",
        lock=board.asset_lock,
        baseline=verify_snapshot(root, original),
        movies={},
        edits={},
        critic={},
    )
    require(approved_hero(root, rebound(root)), "Hero acceptance receipt is stale")
    clips = {
        "animation_v1_baseline_9s": 270,
        "animation_v2_optimized_9s": 270,
        "animation_v1_v2_comparison": 270,
        "animation_v2_emotions": 450,
        "animation_v2_physics": 204,
        "animation_v2_timing": 535,
        "animation_v2_optimized_60s": 1800,
        "animation_v2_episode02": 240,
    }
    review = (root / "animation_v2_review.html").read_text()
    require(review == (root / "studio.html").read_text(), "Stale studio page")
    manifest = _manifest(root)
    linked = {Path(t["src"]).stem for r in manifest["reels"] for t in r["sources"]}
    require(set(clips) == linked, "Review deck does not cover the delivery")
    for name, frames in clips.items():
        p = root / (name + ".mp4")
        receipt = document(p.with_suffix(".json"))
        meta = inspect(p, frames)
        require(meta["sha256"] == receipt["sha256"] and p.name in review, f"Stale media or page: {name}")
        run("ffmpeg", "-v", "error", "-xerror", "-i", p, "-map", "0:V:0", "-map", "0:a:0", "-f", "null", "-")
        checks["movies"][name] = meta
        print(f"{p.name}: {frames} frames, SHA-256 and audio/video decode OK", flush=True)
    for name, (report, phase) in EVIDENCE.items():
        assessment = critique(root, root / (name + ".mp4"))
        require(
            not any(x["status"] == "verified" for x in assessment["findings"]), f"Blocking finding {name}"
        )
        qa = document(root / report)
        require(all(qa["acceptance"]["gates"].values()), f"Action constraints failed {name}")
        require(len(qa["manual_review"]) == 11, f"Missing review boundaries in {name}")
        checks["critic"][phase] = dict(
            alerts=assessment["findings"],
            covered=qa["evidence"]["geometry"]["covered_frames"],
            offset_samples=qa["spec"]["aac_offset_samples"],
            human_checks=len(qa["manual_review"]),
        )
    for name, total in [("Curly-V2-9s", 270), ("Curly-V2-S01E01", 1800), ("Curly-V2-S01E02", 240)]:
        receipt = document(root / f"build/editable/{name}.json")
        require(
            receipt["frames"] == total
            and receipt["verified"]
            and receipt["asset_lock"] == board.asset_lock
            and receipt["sha256"] == digest(root / (name + ".blend")),
            f"Invalid editable project {name}",
        )
        checks["edits"][name] = dict(
            frames=total,
            verified=True,
            sha256=receipt["sha256"],
            samples=sum(len(s["samples"]) for s in receipt["scenes"].values()),
        )
    rows = document(root / "build/film/conform.json")
    require([x["frame"] for x in rows] == list(range(board.frames)), "Master is not continuous")
    master = document(root / "build/slice/job.json")["key"]
    archive = document(root / "baseline/manifest.json")["frames"]
    indices = {}
    for row in rows:
        key = row.get("job")
        f = row["frame"]
        if key:
            i = indices.get(key, 0)
            require(digest(root / f"build/cache/{key}/f{i:04d}.jpg") == row["sha256"], f"Insert {f} changed")
            indices[key] = i + 1
        else:
            require(archive[f] == row["sha256"], f"Original {f} changed")
        require((210 <= f < 480) == (key == master), f"Incorrect replacement at {f}")
    checks["conform"] = dict(
        changed=sum(indices.values()),
        archived=len(rows) - sum(indices.values()),
        renders=len(indices),
        hero_frames=indices[master],
    )
    guest = document(root / "build/guest/reuse.json")
    require(
        guest["identity"]["asset_lock"] == board.asset_lock and guest["cache"]["recomputed"] == 0,
        "Second episode reuse check failed",
    )
    checks["reuse"] = guest
    save(root / "acceptance.json", checks)
    return root / "acceptance.json"


if __name__ == "__main__":
    print(verify_project(Path(sys.argv[1]), Path(sys.argv[2]) if len(sys.argv) > 2 else None))
