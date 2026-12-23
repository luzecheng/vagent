"""Compile explicit pulse_* poses in robot2/beats.py for independent Blender workers."""

from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass
from math import isfinite

from .pulse import BEATS, LABELS, Body, Dance, smooth

# Changing the sampler/rig needs a new cache identifier only for opt-in episodes.
CACHE_VERSION = 1


def dance_cues(timeline: dict, beats: dict, *, clip_start: float = 0.0) -> list[dict]:
    """Keep source timing, even when a clip starts inside a move."""
    result = []
    for shot in timeline.get("shots", []):
        shot_id = shot.get("id")
        beat = beats.get(shot_id, beats.get(str(shot_id))) or {}
        if not isinstance(beat, dict):
            continue
        items = beat.get("actions") or [beat]
        if not any(
            isinstance(item, dict)
            and isinstance(item.get("pose"), str)
            and item["pose"].startswith("pulse_")
            for item in items
        ):
            continue
        cursor = float(shot.get("start", 0)) - clip_start
        end = float(shot.get("end", 0)) - clip_start
        actions = beat.get("actions") or [dict(pose=beat.get("pose"), duration=end - cursor)]
        for action in actions:
            if not isinstance(action, dict):
                continue
            pose = action.get("pose")
            active = isinstance(pose, str) and pose.startswith("pulse_") and not action.get("walk")
            duration = float(action.get("duration", 0))
            stop = cursor + duration
            if active:
                if pose not in LABELS:
                    raise ValueError(f"BEATS[{shot_id}] unknown robot dance {pose!r}")
                if not isfinite(duration) or duration <= 0:
                    raise ValueError(f"BEATS[{shot_id}] {pose} requires a positive, finite duration")
                if end > cursor:
                    result.append(
                        {"pose": pose, "start": cursor, "end": min(stop, end), "duration": duration}
                    )
            cursor = stop
    return result


@dataclass(frozen=True)
class Phrase:
    dance: Dance
    starts: tuple[float, ...]
    durations: tuple[float, ...]
    end: float

    @classmethod
    def from_cues(cls, group):
        return cls(
            Dance(tuple(c["pose"] for c in group)),
            tuple(c["start"] for c in group),
            tuple(c["duration"] for c in group),
            group[-1]["end"],
        )

    def at(self, t: float, *, hook: float, limit: float) -> tuple[Body, float] | None:
        start = max(hook, self.starts[0])
        stop = min(limit, self.end)
        if not start <= t < stop:
            return None
        i = bisect_right(self.starts, t) - 1
        b = BEATS * (i + (t - self.starts[i]) / self.durations[i])
        # Blend only at the boundary with ordinary speech. Consecutive steps
        # share foot placement, anticipation and wrist interpolation.
        fade = min(0.25, 0.2 * (stop - start))
        weight = smooth(min(t - start, stop - t) / fade)
        return self.dance.at_beat(b), weight


def phrases(cues: list[dict]) -> list[Phrase]:
    groups = []
    for cue in sorted(cues, key=lambda c: c["start"]):
        if groups and cue["start"] < groups[-1][-1]["end"] - 1e-6:
            raise ValueError("Overlapping robot dance cues")
        if not groups or cue["start"] - groups[-1][-1]["end"] > 1e-6:
            groups.append([])
        groups[-1].append(cue)
    return [Phrase.from_cues(group) for group in groups]


# Only short, front-facing fragments are suitable while speaking. Times below
# are source beats (preparation, stroke, recovery) within the eight-count move.
ACCENTS = {
    "pulse_glide": (0.5, 1.94, 2.85),
    "pulse_shuffle": (5.0, 5.5, 6.0),
    "pulse_breeze": (1.25, 2.45, 3.15),
    "pulse_spring": (5.27, 6.25, 7.2),
    "pulse_groove": (0.2, 0.98, 1.53),
}


def accent_at(motion: dict, t: float):
    """Warp a small fragment to the voice stress, with zero velocity at both ends."""
    start, peak, end = motion["start"], motion["peak"], motion["end"]
    if not start < t < end:
        return None
    name = motion["pose"]
    a, b, c = ACCENTS[name]
    if t < peak:
        amount = smooth((t - start) / (peak - start))
        phase = a + (b - a) * amount
    else:
        amount = smooth((end - t) / (end - peak))
        phase = c + (b - c) * amount
    return Dance((name,)).at_beat(phase), amount * motion["weight"]


def speech_phase(cue: dict, t: float):
    """Normalize the two sides of a spoken stress independently."""
    a, peak, b = cue["start"], cue["accent"], cue["end"]
    if t <= peak:
        u = 0.5 * max(0.0, (t - a) / max(0.001, peak - a))
    else:
        u = 0.5 + 0.5 * min(1.0, (t - peak) / max(0.001, b - peak))
    if cue["intent"] == "contrast_a":
        u = 0.34 * u
    elif cue["intent"] == "contrast_b":
        u = 0.66 + 0.34 * u
    return u


def speech_weight(cue: dict, t: float):
    # Attack ahead of the vowel. Let the hands and shoulders settle in silence.
    peak = cue["accent"]
    distance = max(0, peak - t - 0.04, t - peak - 0.12)
    weight = cue["strength"] * (0.68 + 0.32 * smooth(1 - distance / 0.44))
    for left, right in cue.get("pauses", ()):
        if left < t < right:
            weight *= 1 - smooth(min(t - left, right - t) / 0.23)
    return weight


def speech_layers(cues, t):
    """Deterministic sampling across frame skips and separate Blender batches."""
    for cue in cues:
        start, end = cue["start"], cue["end"]
        if start > t + 0.14:
            break
        if t > end + 0.28:
            continue
        fade = min(0.24, (end - start) * 0.46)
        attack = smooth((t - start + 0.14) / (min(start + fade, cue["accent"]) - start + 0.14))
        release = smooth((end + 0.28 - t) / 0.30)
        yield cue, speech_phase(cue, t), attack * release * speech_weight(cue, t)
