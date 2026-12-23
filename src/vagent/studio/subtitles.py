"""Map existing external captions onto an edited frame clock, never synthesize words."""

from __future__ import annotations

import hashlib
from pathlib import Path
import re
import tempfile

from .projects import safe


def _timecode(ms):
    seconds, ms = divmod(ms, 1000)
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02}:{minutes:02}:{seconds:02},{ms:03}"


def _read(stamp):
    h, m, s, ms = map(int, re.split("[:,.]", stamp))
    return ((h * 60 + m) * 60 + s) * 1000 + ms


def retime(text, board):
    """Split crossing cues, omit replaced speech and leave holds silent."""
    cues = []
    for block in re.split(r"\n\s*\n", text.replace("\r", "").strip()):
        lines = block.strip().splitlines()
        if lines and lines[0].strip().isdigit():
            lines.pop(0)
        if not lines:
            continue
        match = re.fullmatch(r"(\d+:\d\d:\d\d[,.]\d{3})\s+-->\s+(\d+:\d\d:\d\d[,.]\d{3}).*", lines[0])
        if not match or len(lines) < 2:
            raise ValueError("字幕格式无法自动重排，请检查 SRT")
        cues.append((_read(match[1]), _read(match[2]), "\n".join(lines[1:])))
    clock = 1000 / board["fps"]
    output = []
    cursor = 0
    for shot in board["shots"]:
        first, stop = shot["first"] * clock, shot["stop"] * clock
        ratio = (shot["frames"] - shot["hold"]) / (shot["stop"] - shot["first"])
        if not shot["clip_audio"]:
            for a, b, line in cues:
                if b <= first or a >= stop:
                    continue
                start = round(cursor * clock + (max(a, first) - first) * ratio)
                end = round(cursor * clock + (min(b, stop) - first) * ratio)
                if start < end:
                    output.append((start, end, line))
        cursor += shot["frames"]
    return (
        "\n\n".join(
            f"{i}\n{_timecode(a)} --> {_timecode(b)}\n{line}" for i, (a, b, line) in enumerate(output, 1)
        )
        + "\n"
    )


def write(project: Path, board, target: Path):
    if not board.get("caption") or not board["video"] or board["estimated"]:
        return None
    raw = safe(project, board["caption"]).read_bytes()
    if hashlib.sha256(raw).hexdigest() != board["captions_hash"]:
        raise ValueError("源字幕发生变化，请重新载入")
    content = retime(raw.decode("utf-8-sig"), board)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=target.parent, delete=False) as tmp:
        tmp.write(content)
    Path(tmp.name).replace(target)
    return str(target)
