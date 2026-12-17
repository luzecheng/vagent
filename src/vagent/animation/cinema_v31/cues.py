"""Compile frame-accurate camera and Foley tracks using the existing V2 comedy clock."""

from ..v2.timing import compile_sequence


def compile_shots(board, phases, cues, rate=48000):
    fps = board["fps"]
    shots = board["shots"]
    total = int(board["duration"] * fps)
    starts = [int(s["start"] * fps) for s in shots] + [total]
    if len(shots) != len(phases) or starts[0] or any(s["start"] * fps != a for s, a in zip(shots, starts)):
        raise ValueError("Shot clock mismatch")
    beats = []
    for s, start, stop, phase in zip(shots, starts, starts[1:], phases):
        sounds = [
            dict(sound=c["sound"], offset=c["frame"] - start) for c in cues if start <= c["frame"] < stop
        ]
        beats.append(
            dict(id=s["id"], type=phase, action=s["id"], frames=stop - start, camera=s["id"], sounds=sounds)
        )
    track = compile_sequence({"comedy_sequence": {"id": "action", "beats": beats}}, fps=fps, sample_rate=rate)
    recorded = sorted((c["frame"], c["sample"], c["sound"]) for c in cues)
    compiled = sorted((c["frame"], c["sample"], c["sound"]) for c in track["audio"])
    if recorded != compiled:
        raise ValueError("Sound list does not match the frame clock")
    return track
