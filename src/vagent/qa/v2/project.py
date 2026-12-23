"""Resolve a delivered version explicitly. Intent and observations use separate inputs."""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from ...animation.v2.cache import fingerprint
from ..critic import _shots, _timeline
from .media import digest


def read(path):
    data = json.loads(path.read_bytes())
    if not isinstance(data, dict):
        raise ValueError(f"Invalid JSON object in {path.name}")
    return data


def movie_at(root, video=None):
    if video is not None:
        path = Path(video).resolve()
    else:
        path = None
        for key in ("rendered.json", "animation.json"):
            if (root / key).is_file():
                name = read(root / key).get("movie", "animation_zh.mp4")
                if not isinstance(name, str) or Path(name).name != name:
                    raise ValueError("Invalid movie name")
                path = root / name
                break
        if path is None:
            choices = list(root.glob("*.mp4")) + list((root/"robot2").glob("*.mp4"))
            if len(choices) != 1:
                raise ValueError("Specify --video to select one delivery")
            path = choices[0]
    if not path.is_file() or path.suffix.lower() != ".mp4":
        raise ValueError(f"Missing MP4: {path}")
    return path


@dataclass
class Project:
    root: Path
    board: dict
    lang: str
    timeline: dict
    shots: list[dict]
    tags: dict
    sources: dict
    trusted: bool
    expected_hash: str | None
    report: dict
    changed_board: bool
    script: str


def load(root, media, lang=None):
    inputs = {}

    def document(name):
        path = root / name
        inputs[name] = digest(path)
        return read(path)

    changed = False
    timing, board, report, rows = {}, {}, {}, []
    expected = None
    tags = {"text": False}
    published = (root/"rendered.json").is_file()
    if published or (root/"animation.json").is_file():
        board = document("rendered.json" if published else "animation.json")
        if published and (root/"animation.json").is_file():
            changed = board != document("animation.json")
        lang = lang or board.get("lang", "zh")
        rows = board.get("shots", [])
        timing = board
        review = "review.json"
        if board.get("format") == "vagent.animation/2":
            from ...animation.v2.critic import EVIDENCE

            data = EVIDENCE.get(media.path.stem)
            if data:
                review, phase = data
                board = dict(board, movie=media.path.name)
                if phase == "guest":
                    timing = document("build/guest/board.json")
                    rows = timing["shots"]
                if phase == "slice":
                    # This delivery is the 7–16 s excerpt in the existing V2 format.
                    rows = [dict(r, start=max(0, r["start"]-7), end=min(9, r["end"]-7))
                            for r in rows if r["start"] < 16 and r["end"] > 7]
                    timing = {"duration": 9}
        if (root/review).is_file():
            report = document(review)
            expected = report.get("video_sha256") or report.get("sha256") or report.get("spec", {}).get("sha256")
        silent = board.get("format") in {"vagent.animation/2", "vagent.cinema.episode/1",
                                         "vagent.curly.episode/1"} or board.get("dialogue") is False
        tags.update(text=bool(rows), action=bool(rows), audio=True)
        if silent:
            tags.update(speech=False, forbid_speech=True, visible_speaker=False, sfx=True, timed_event=True)
    elif (root/"storyboard.json").is_file():
        board = document("storyboard.json")
        lang, timeline_path, timing = _timeline(root, media.path, lang)
        inputs[timeline_path.relative_to(root).as_posix()] = digest(timeline_path)
        rows = _shots(board, timing, lang)
        tags.update(text=True, speech=True, audio=True)
    lang = lang or "zh"
    if lang not in ("zh", "en"):
        raise ValueError("Unknown script language")
    script = f"script_{lang}.txt"
    script_text = ""
    if (root/script).is_file():
        inputs[script] = digest(root/script)
        script_text = (root/script).read_text(encoding="utf8").strip()
        tags["text"] = True
    shots = []
    for i, row in enumerate(rows):
        if "start" not in row:
            raise ValueError("Shot has no clock")
        start = row["start"]
        end = row.get("end", rows[i+1]["start"] if i+1 < len(rows) else timing.get("duration", media.duration))
        if not 0 <= start < end:
            raise ValueError("Invalid shot time range")
        a, b = media.span(start, end)
        shots.append(dict(id=str(row["id"]), start=start, end=end, start_frame=a, end_frame_exclusive=b,
                          source_text=row.get("source_text", ""), visual=row.get("text") or row.get("visual", ""),
                          sound=row.get("sound", ""), emotion=row.get("emotion"), subs=row.get("subs", [])))
    if len({s["id"] for s in shots}) != len(shots):
        raise ValueError("Duplicate shot identifiers")
    if shots:
        tags["multi_shot"] = len(shots) > 1
    trusted = bool(expected == media.sha256 and (
        not report.get("board_key") or fingerprint(board) == report["board_key"]))
    return Project(root, board, lang, timing, shots, tags, inputs, trusted, expected, report, changed, script_text)
