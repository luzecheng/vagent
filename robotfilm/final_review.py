"""Sample real encoded Fast3D frames. Pixel heuristics surface review candidates, never certify meaning."""

from __future__ import annotations

import json
import subprocess

import numpy as np
from PIL import Image, ImageDraw

from vagent.episode.semantics import demonstration_acts


def _frame(path, when):
    buf = subprocess.check_output(
        [
            "ffmpeg",
            "-v",
            "error",
            "-ss",
            f"{when:.3f}",
            "-i",
            str(path),
            "-map",
            "0:V:0",
            "-frames:v",
            "1",
            "-vf",
            "scale=270:480",
            "-pix_fmt",
            "rgb24",
            "-f",
            "rawvideo",
            "-",
        ]
    )
    return np.frombuffer(buf, np.uint8).reshape(480, 270, 3)


def _times(tl, lang):
    dur = tl["duration"]
    acts = demonstration_acts(tl["shots"], lang, "")
    act = next(
        (a for a in acts if a.get("turn") is not None and a["t_start"] + 0.5 < a["turn"] < a["t_end"] - 0.5),
        None,
    )
    if act:
        before = max(act["t_start"] + 0.2, act["turn"] - 1.4)
        after = min(act["t_end"] - 0.2, act["turn"] + 1.6)
    else:
        before, after = dur * 0.37, dur * 0.63
    return [min(0.25, dur * 0.1), before, after, max(dur * 0.8, dur - 3)], act


def _sky(frame):
    return frame[96:240, 20:250].astype(float).mean(axis=2)


def _signature(frame):
    # Keep localized high-contrast detail. A repeated city alone should not trigger a duplicate.
    sky = _sky(frame)
    return sky.reshape(24, 6, 46, 5).mean(axis=(1, 3)).round().astype(np.uint8).tobytes().hex()


def _clearance(frame, sub, subtitle_y):
    """Look for white ceramic extending into the caption band in a standing portrait shot."""
    if not sub:
        return None
    import cairo
    from .compose import smart_fit_rows

    cr = cairo.Context(cairo.ImageSurface(cairo.FORMAT_RGB24, 1, 1))
    rows, size = smart_fit_rows(cr, sub["text"], 52, 864)
    top = int(480 * subtitle_y - ((len(rows) - 1) * 1.32 + 0.6) * size / 4)
    band = frame[max(0, top - 12) : top, 58:212].astype(int)
    if not band.size:
        return None
    pale = (band.min(axis=2) > 194) & (np.ptp(band, axis=2) < 48)
    return bool((pale.sum(axis=1) >= 6).sum() >= 5)


def inspect_movie(path, timeline, lang, directory, *, stage=None, subtitle_y=0.775):
    directory.mkdir(parents=True, exist_ok=True)
    times, act = _times(timeline, lang)
    frames = [_frame(path, t) for t in times]
    sheet = Image.new("RGB", (1080, 510), "#091729")
    draw = ImageDraw.Draw(sheet)
    captions = [s for shot in timeline["shots"] for s in shot.get("subs", [])]
    warnings = []
    for i, (t, frame) in enumerate(zip(times, frames)):
        sheet.paste(Image.fromarray(frame), (270 * i, 30))
        draw.text((270 * i + 10, 7), f"{('OPEN','BEFORE','AFTER','END')[i]}   {t:.2f}s", fill="#e4eeee")
        sub = next((s for s in captions if s["start"] <= t <= s["end"]), None)
        clean = _frame(stage, t) if stage and sub else frame
        if _clearance(clean, sub, subtitle_y):
            warnings.append({"code": "CHECK_CAPTION_SPACE", "time": round(t, 3)})
    change = float((np.abs(_sky(frames[1]) - _sky(frames[2])) > 24).mean())
    if act and change < 0.012:
        warnings.append({"code": "CHECK_STATIC_DIAGRAM", "time": act["turn"]})
    flashes = [s for s in captions if s["end"] - s["start"] < 0.9999]
    if flashes:
        warnings.append({"code": "SHORT_CAPTIONS", "count": len(flashes)})
    sheet.save(directory / f"final_{lang}.jpg", quality=92)
    report = dict(
        times=times,
        demonstration=act["builder"] if act else None,
        changed_fraction=round(change, 4),
        warnings=warnings,
        sky_signatures=[_signature(f) for f in frames[:3]],
    )
    (directory / f"final_{lang}.json").write_text(json.dumps(report, ensure_ascii=False, indent=2))
    return report


def similar_scenes(a, b):
    """Identify near-identical opening AND body compositions in two films of the same language."""

    def diff(x, y):
        v = np.frombuffer(bytes.fromhex(x), np.uint8).astype(float)
        w = np.frombuffer(bytes.fromhex(y), np.uint8).astype(float)
        return float(np.mean(np.abs(v - w)))

    scores = [diff(x, y) for x, y in zip(a["sky_signatures"], b["sky_signatures"])]
    return len(scores) == 3 and max(scores) < 3.0
