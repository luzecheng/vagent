"""Match a mostly continuous real camera take on the narration clock, without generative inference."""
from __future__ import annotations

import hashlib
import json
import subprocess
import tempfile
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.ndimage import gaussian_filter1d

from .real_pip_assets import resolve_lab_dir


def _segment(pack: Path) -> tuple[int, int, int]:
    meta = json.loads((pack / "manifest.json").read_text(encoding="utf-8"))
    fps = int(meta["fps"])
    best = max(meta["segments"], key=lambda s: s["end_frame"] - s["start_frame"])
    start, stop = int(best["start_frame"]), int(best["end_frame"])
    crops = np.load(pack / f"circle_crops_{fps}fps.npy", allow_pickle=False)
    if fps != 25 or not 0 <= start < stop <= len(crops) or len(crops) != meta["total_frames"]:
        raise ValueError("Invalid 25 fps presenter metadata")
    x, y, side, shot = crops[start:stop].T
    w, h = meta["resolution"]
    if (np.any(shot != best["segment_id"]) or np.any(side <= 0) or np.any(x < 0)
            or np.any(y < 0) or np.any(x + side > w) or np.any(y + side >= 0.74 * h)
            or any(start < i < stop for i in meta.get("shot_cut_frames", []))):
        raise ValueError("Unsafe presenter segment (cut or possible burned-in subtitles)")
    return start, stop, fps


def _aperture(pack: Path, start: int, stop: int) -> np.ndarray:
    """Cache normalized lip motion only, keyed by the actual input clip and crop data."""
    digest = hashlib.sha256(b"aperture-v1")
    digest.update((pack / "manifest.json").read_bytes())
    digest.update((pack / "circle_crops_25fps.npy").read_bytes())
    for i in range(start, stop):
        info = (pack / "frames_25fps" / f"{i + 1:05d}.jpg").stat()
        digest.update(f"{info.st_size}:{info.st_mtime_ns};".encode())
    cache = Path.home() / ".cache" / "vagent" / "real_pip"
    cache.mkdir(parents=True, exist_ok=True)
    target = cache / f"{digest.hexdigest()}.npy"
    if not target.exists():
        lab = resolve_lab_dir()
        script = Path(__file__).with_name("real_pip_landmarks.py")
        model = lab / "MuseTalk" / "models" / "mediapipe" / "face_landmarker.task"
        with tempfile.TemporaryDirectory(dir=cache) as scratch:
            tmp = Path(scratch) / "gap.npy"
            proc = subprocess.run([str(lab / ".venv/bin/python"), "-B", str(script), str(pack),
                                   str(model), str(start), str(stop), str(tmp)],
                                  capture_output=True, text=True, timeout=180)
            if proc.returncode:
                raise RuntimeError(f"Presenter lip measurement failed: {proc.stderr[-500:]}")
            tmp.replace(target)
    gap = np.load(target, allow_pickle=False)
    if gap.shape != (stop - start,) or not np.isfinite(gap).all() or gap.max() < 0.015:
        raise ValueError(f"Invalid presenter lip measurements in {target}")
    return np.clip(gap / np.percentile(gap, 96), 0, 1.2)


def _energy(path: Path, fps: int, length: int) -> np.ndarray:
    """Short-term speech amplitude on the output clock. Digital silence stays silent."""
    with sf.SoundFile(path) as src:
        sample_rate = src.samplerate
        samples = src.read(frames=round(length * sample_rate / fps), dtype="float32", always_2d=True)
    squares = np.mean(np.square(samples), axis=1)
    edges = np.minimum(len(squares), np.rint(np.arange(length + 1) * sample_rate / fps).astype(int))
    power = np.diff(np.r_[0., np.cumsum(squares, dtype=np.float64)][edges])
    rms = np.sqrt(power / np.maximum(np.diff(edges), 1))
    active = rms[rms > .004]
    if not len(active):
        return np.zeros(length)
    level = np.clip(rms / np.percentile(active, 94), 0, 1.2)
    # A lip gesture starts just before its sound. Moderate large vowel peaks.
    level = .7 * level + .3 * np.r_[level[1:], 0.]
    return gaussian_filter1d(np.clip((level - .025) / .93, 0, 1.0) ** .64, .75)


def _match(target: np.ndarray, lips: np.ndarray, used: np.ndarray, close_at=()):
    """Choose a monotone path with steps of 0, 1 or 2. Never freeze or skip twice in a row."""
    loss = np.square(target[:, None] - lips[None, :]) * (1 + 2 * (target[:, None] < .1))
    loss += .32 * np.square(np.diff(target, prepend=target[0])[:, None]
                            - np.diff(lips, prepend=lips[0])[None, :])
    for frame in close_at:
        loss[frame, lips > .55] += 1.5
    # Prefer previously unseen parts of the safe take without requiring a new shot.
    loss[:, used] += .02
    # Each row tracks the most recent step. At 25 fps an isolated hold lasts 80 ms.
    prev = np.full((3, len(lips)), np.inf)
    prev[1] = loss[0]
    history = []
    for error in loss[1:]:
        history.append(prev.argmin(axis=0))
        curr = np.full_like(prev, np.inf)
        curr[0] = prev[1] + .08
        curr[1, 1:] = prev.min(axis=0)[:-1]
        curr[2, 2:] = prev[1, :-2] + .08
        prev = curr + error
    if not np.isfinite(prev).any():
        return None, "no_continuous_take"
    step, pos = np.unravel_index(prev.argmin(), prev.shape)
    path = [pos]
    for best in reversed(history):
        pos -= step
        path.append(pos)
        step = best[pos] if step == 1 else 1
    path = np.array(path[::-1])
    observed = lips[path]
    gap = abs(observed - target)
    if np.mean(gap) > .19 or np.mean(gap > .40) > .1:
        return path, "poor_rhythm"
    if np.any((target < .08) & (observed > .43)):
        return path, "open_during_pause"
    if np.any((target > .68) & (observed < .11)):
        return path, "closed_during_speech"
    return path, "matched"


def _camera_distances(pack, first, stop):
    """Measure head geometry and expression on the same crops used for compositing."""
    from PIL import Image
    from scipy.spatial.distance import cdist

    crops = np.load(pack / "circle_crops_25fps.npy", allow_pickle=False)
    patches = []
    for i in range(first, stop):
        x, y, side = map(int, crops[i, :3])
        with Image.open(pack / "frames_25fps" / f"{i+1:05d}.jpg") as im:
            w, h = im.size
            im.draft("L", (w // 8, h // 8))
            sx, sy = im.width / w, im.height / h
            box = (x*sx, y*sy, (x+side)*sx, (y+side)*sy)
            small = im.resize((56, 56), Image.Resampling.BILINEAR, box=box).convert("L")
            patches.append(np.asarray(small)[5:47, 9:47].ravel())
    return cdist(patches, patches, "cityblock") / patches[0].size


def _continuous_path(target, lips, onsets, protected, distance):
    """Viterbi search over forward camera motion with image-matched take changes.

    Native edits can still occur within a metadata segment. Block *both* one-
    and two-frame steps through them. Require a stretch of real motion between
    splices by entering the first part of a run and leaving only from the last.
    """
    n, m = len(target), len(lips)
    edges = distance.diagonal(1)
    cuts = np.flatnonzero(edges > max(16., 5 * np.median(edges))) + 1
    runs = np.split(np.arange(m), cuts)
    entries, exits = [], []
    for run in runs:
        if len(run) < 4:
            continue
        width = int(len(run) * .46)
        entries.extend(run[:width])
        exits.extend(run[-width:])
    starts, ends = np.asarray(entries, int), np.asarray(exits, int)
    costs = distance[np.ix_(ends, starts)]
    if not costs.size:
        raise ValueError("No usable continuous presenter take")
    # Keep the most similar candidates. High-contrast face changes
    # cost more than ordinary lip error even during a pause.
    allowed = costs <= max(7.6, costs.min() + .5)
    a, b = np.nonzero(allowed)
    src, dst = ends[a], starts[b]
    penalty = 1.6 + .04 * costs[a, b]**2
    step1 = np.isfinite(edges)
    step1[cuts-1] = False
    step2 = step1[:-1] & step1[1:] & (distance.diagonal(2) < 7.3)
    delta = np.diff(lips, prepend=lips[0])
    # States 0/1/2 are the previous increment. A splice always starts and
    # ends with a normal forward frame. No repeated holds or skips.
    history = np.empty((n, m), dtype=np.int32)
    prev = np.full((3, m), np.inf)
    prev[1] = 0.
    for i, val in enumerate(target):
        loss = (val - lips)**2 * (3 if val < .1 else 1)
        loss += .32 * (val - target[max(0, i-1)] - delta)**2
        if onsets[i]:
            loss[lips > .55] += 1.5
        if not i:
            prev[1] = loss
            continue
        curr = np.full_like(prev, np.inf)
        curr[0] = prev[1] + .32
        best = prev.argmin(axis=0)
        curr[1, 1:] = np.where(step1, prev.min(axis=0)[:-1], np.inf)
        curr[2, 2:] = np.where(step2, prev[1, :-2] + .24, np.inf)
        history[i, 1:] = best[:-1]
        # A negative pointer encodes the predecessor of a splice.
        candidates = prev[1, src] + penalty + .45 * val + 2 * int(protected[i])
        np.minimum.at(curr[1], dst, candidates)
        take = candidates == curr[1, dst]
        history[i, dst[take]] = -1 - src[take]
        prev = curr + loss
    if not np.isfinite(prev).any():
        raise ValueError("No safe continuous presenter path")
    state, pos = np.unravel_index(prev.argmin(), prev.shape)
    route = np.empty(n, dtype=int)
    joins = []
    for i in range(n - 1, 0, -1):
        route[i] = pos
        if state == 1:
            pointer = history[i, pos]
            if pointer < 0:
                joins.append(i)
                pos, state = -1 - pointer, 1
            else:
                pos, state = pos-1, pointer
        else:
            pos, state = pos-state, 1
    route[0] = pos
    return route, joins[::-1]


def plan_presenter(pack_dir: Path, audio_path: Path, cues: list[dict], *, fps: int,
                   total_frames: int, hide_ids=(), repair_ids=(), continuous: bool = False) -> dict:
    """Return zero-based indices and exclusive span ends.

    With continuous=True the camera stays up throughout, overriding hide IDs.
    Otherwise -1 represents a content-only frame.
    """
    pack = Path(pack_dir)
    first, stop, native_fps = _segment(pack)
    if fps != native_fps or total_frames < 1:
        raise ValueError("Real presenter needs a positive duration and the native 25 fps clock")
    hidden, requested = set(map(str, hide_ids)), set(map(str, repair_ids))
    if continuous:
        hidden.clear()
    if hidden & requested:
        raise ValueError("Cannot hide and repair the same presenter cue")
    frames = np.full(total_frames, -1, dtype=int)
    spans = []
    ids = set()
    closures = {}
    for cue in cues:
        name = str(cue["id"])
        if name in ids:
            raise ValueError(f"Duplicate presenter cue id {name}")
        ids.add(name)
        closures[name] = cue.get("closures", [])
        a = max(0, round(float(cue["start"]) * fps))
        b = min(total_frames, round(float(cue["end"]) * fps))
        if a >= b:
            continue
        if spans and spans[-1]["end_frame"] > a:
            raise ValueError("Overlapping presenter cues")
        spans.append(dict(id=name, start_frame=a, end_frame=b, mode="real", reason="matched"))
    unknown = (requested | hidden) - {s["id"] for s in spans}
    if unknown:
        raise ValueError(f"Unknown or empty presenter cues: {sorted(unknown)}")

    target = _energy(audio_path, fps, total_frames)
    lips = _aperture(pack, first, stop)
    protected = np.zeros(total_frames, bool)
    onsets = np.zeros(total_frames, bool)
    boundaries = np.zeros(total_frames, bool)
    for span in spans:
        a, b = span["start_frame"], span["end_frame"]
        boundaries[a] = True
        if span["id"] in requested:
            protected[a:b] = True
        for when in closures[span["id"]]:
            pos = round(when * fps) - 1
            if a <= pos < b:
                onsets[pos] = True
                target[pos] = min(target[pos], .12)

    if continuous:
        distance = _camera_distances(pack, first, stop)
        path, joins = _continuous_path(target, lips, onsets, protected, distance)
        for span in spans:
            span["visible_frames"] = span["end_frame"] - span["start_frame"]
            if span["id"] in requested:
                span.update(mode="repair", reason="manual_repair")
        return dict(frames=(first + path).tolist(), spans=spans, segment=[first, stop],
                    joins=joins, cutaways=[])

    # Count every output frame, including the lead-in, pauses and tail. Only change
    # takes behind a cutaway. Never reverse the footage or cross a source edit.
    budget = total_frames // 10
    cuts = []
    limit = len(lips) if total_frames <= len(lips) else min(8 * fps, len(lips))
    # If a requested hide would be crowded out by optional changes of take,
    # allow longer runs, still entirely inside the locked source segment.
    hide_duration = sum(s["end_frame"] - s["start_frame"] for s in spans if s["id"] in hidden)
    if hide_duration + (total_frames - 1) // limit * min(round(.72 * fps), limit // 12) > budget:
        limit = len(lips)
    pause = gaussian_filter1d(target, 2)
    prefix = np.r_[0, np.cumsum(protected)]
    at = 0
    while total_frames - at > limit:
        # Prefer a quiet phrase boundary close to an even split. Reserve room for
        # later changes of take. Move outside explicitly requested repair ranges.
        remaining = max(1, (total_frames - at - 1) // limit)
        width = min(round(.72 * fps), max(1, budget // remaining), max(1, limit // 12))
        ideal = at + (total_frames - at) // (remaining + 1) - width // 2
        # An early pause must not add extra restarts later in the film.
        earliest = max(at + 1, total_frames - remaining * limit - width)
        candidates = np.arange(earliest, min(total_frames - width, at + limit + 1))
        if prefix[-1]:
            # Accommodate repairs longer than the preferred run length.
            valid = candidates[prefix[candidates + width] == prefix[candidates]]
            if not len(valid):
                candidates = np.arange(at + 1, min(total_frames - width, at + len(lips) + 1))
                valid = candidates[prefix[candidates + width] == prefix[candidates]]
            candidates = valid
        if not len(candidates):
            # An unbroken repair can use the full original take.
            if total_frames - at <= len(lips):
                break
            raise ValueError("Repair must fit in one continuous presenter segment")
        mid = candidates + width // 2
        cost = abs(candidates - ideal) / limit + .28 * pause[mid] - .09 * boundaries[mid]
        start = int(candidates[cost.argmin()])
        if budget < width:
            raise ValueError("Presenter take too short for 90% coverage")
        cuts.append(dict(start_frame=start, end_frame=start + width, reason="take_change"))
        budget -= width
        at = start + width

    # A fresh search per take allows source reuse on long films. Within each
    # visible stretch the dynamic program still forbids consecutive holds/skips.
    at = 0
    used = np.zeros(len(lips), bool)
    mismatch = np.zeros(total_frames)
    missed = np.zeros(total_frames, bool)
    for cut in cuts + [dict(start_frame=total_frames, end_frame=total_frames)]:
        end = cut["start_frame"]
        close_at = np.flatnonzero(onsets[at:end])
        path, _ = _match(target[at:end], lips, used, close_at)
        if path is None:
            raise ValueError("Cannot fit continuous presenter motion")
        frames[at:end] = first + path
        used[path[0]:path[-1] + 1] = True
        observed = lips[path]
        mismatch[at:end] = abs(observed - target[at:end])
        for pos in close_at:
            window = observed[max(0, pos - 2):pos + 3]
            if len(window) >= 3 and window.min() > .55:
                missed[at + pos] = True
        at = cut["end_frame"]

    # Manual cutaways have first claim on the remaining allowance. Protect a
    # conspicuous missed closure next, then sustained rhythm errors. Prefer a
    # single uninterrupted cut to a series of very short flashes.
    severity = gaussian_filter1d(mismatch, 2) + missed

    def priority(span):
        a, b = span["start_frame"], span["end_frame"]
        return span["id"] in hidden, severity[a:b].max()

    for span in sorted(spans, key=priority, reverse=True):
        a, b = span["start_frame"], span["end_frame"]
        if span["id"] in requested:
            span.update(mode="repair", reason="manual_repair")
            continue
        manual = span["id"] in hidden
        peak = a + int(severity[a:b].argmax())
        reason = "manual_hide" if manual else "missed_closure" if missed[peak] else "poor_rhythm"
        if not manual and severity[peak] < .48:
            continue
        # Leave one percentage point of headroom for fades on automatic edits.
        available = budget if manual else budget - total_frames // 100
        width = min(b - a, available, b - a if manual else round(.72 * fps))
        if not manual and (width < round(.56 * fps) or
                           np.any(frames[max(0, peak - fps):peak + fps] < 0)):
            continue
        if width:
            left = min(b - width, max(a, peak - width // 2))
            right = left + width
            budget -= int(np.sum(frames[left:right] >= 0))
            frames[left:right] = -1
            cuts.append(dict(start_frame=left, end_frame=right, reason=reason))
        span["reason"] = reason
        if manual and np.any(frames[a:b] >= 0):
            span["reason"] = "manual_hide_limited"

    for span in spans:
        visible = frames[span["start_frame"]:span["end_frame"]] >= 0
        span["visible_frames"] = int(visible.sum())
        if not visible.any():
            span["mode"] = "content"
        if not visible.all() and span["reason"] == "matched":
            span["reason"] = "take_change"
    return dict(frames=frames.tolist(), spans=spans, segment=[first, stop],
                cutaways=sorted(cuts, key=lambda cut: cut["start_frame"]))
