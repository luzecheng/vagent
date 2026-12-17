"""Frame-addressable acting tracks. No scene handles or mutable clocks.

Distances are metres. Angles are radians. Frame zero is the first visible
sample. Delay shifts a group's entire envelope, including its release.
"""
from __future__ import annotations

from math import isfinite, sin, tau

# (rest, minimum, maximum). Anatomical limits belong to the rig adapter.
CHANNELS = {
    "eyes": {
        "lid_l": (.15, -.25, 1), "lid_r": (.15, -.25, 1),
        "lower_l": (.10, -.2, 1), "lower_r": (.10, -.2, 1),
        "pupil": (1., .50, 1.35), "yaw": (0., -.7, .7), "pitch": (0., -.65, .65),
        "cross": (0., 0, 1), "blink": (0., 0, 1),
    },
    "brows": {
        "raise_l": (0., -.024, .055), "raise_r": (0., -.024, .055),
        "tilt_l": (0., -.72, .72), "tilt_r": (0., -.72, .72),
    },
    "mouth": {
        "open": (.04, 0., 1.), "smile": (0., -1., 1.),
        "clench": (0., 0., 1.), "tongue": (0., 0., 1.),
    },
    "head": {
        "nod": (0., -.50, .5), "tilt": (0., -.65, .65),
        "turn": (0., -1.6, 1.6), "ear_pin": (0., 0., 1.),
    },
    "body": {
        "lean": (0., -.4, .4), "side": (0., -.38, .38),
        "bob": (0., -.045, .045), "squash": (1., .78, 1.21),
        "neck": (0., -.040, .024), "chest": (0., -.10, .10),
        "shift": (0., -.045, .045),
    },
    "tail": {"sway": (0., -.70, .70), "droop": (0., -.8, .8), "puff": (1., .75, 1.25)},
}
BOUNDS = {k: v for group in CHANNELS.values() for k, v in group.items()}


def _number(value, lo, hi, name):
    if type(value) not in (int, float) or not isfinite(value) or not lo <= value <= hi:
        raise ValueError(f"{name} out of range [{lo}, {hi}]")
    return value


def _frame(value, name):
    if type(value) is not int or value < 0:
        raise ValueError(f"{name} must be a non-negative frame count")
    return value


def ease(x):
    """Quintic easing with zero velocity and acceleration at both ends."""
    x = min(1., max(0., x))
    return x*x*x*(10. + x*(-15. + 6.*x))


def gaze(source, target, frame, start, transition):
    """Interpolate between two world targets, including moving ones."""
    if len(source) != 3 or len(target) != 3 or not all(isfinite(x) for x in (*source, *target)):
        raise ValueError("Gaze needs two 3D positions")
    elapsed = _frame(frame, "frame") - _frame(start, "start")
    progress = ease((elapsed+1) / max(1, _frame(transition, "transition")))
    return tuple(a + progress*(b-a) for a, b in zip(source, target))


def _envelope(age, duration, attack, release):
    if age < 0 or (duration is not None and age >= duration):
        return 0.
    strength = ease((age+1)/attack) if attack else 1.
    if release:
        strength *= ease((duration-age)/release)
    return strength


def _micro(values, time, settings):
    # Two periods with offset phases avoid simultaneous blink, breath and sway.
    values["bob"] += settings["breath_m"] * sin(time*tau*settings["breath_hz"])
    values["side"] += settings["sway_rad"] * sin(2.1*time)
    values["sway"] += settings["tail_rad"] * sin(2.6*time-.35)
    period = settings["blink_period_s"]
    window = settings["blink_half_s"]
    cycle = round(time/period - .5)
    center = (cycle+.5)*period + .13*sin(cycle*2.11)
    values["blink"] = max(values["blink"], ease(1-abs(time-center)/window))


def _motion(values, age, group, motion):
    """One transient gesture over the sustained emotion."""
    name = motion["type"]
    part = {"nod": "head", "shake": "head", "tilt": "head", "turn": "head",
            "brow_pop": "brows", "blink": "eyes"}.get(name)
    if not part:
        raise ValueError(f"Unknown gesture {name}")
    if part != group:
        return
    n = _frame(motion["frames"], "gesture frames")
    if n < 2:
        raise ValueError("A gesture needs at least two frames")
    u = (age - _frame(motion.get("at", 0), "gesture offset")) / n
    amount = _number(motion["amount"], -2., 2., "gesture amount")
    if not 0 <= u < 1:
        return
    pulse = ease(1.-abs(2*u-1))
    if name == "shake":
        values["turn"] += amount*sin(tau*u)*sin(.5*tau*u)
    elif name == "turn":
        # Anticipate, overshoot, hold the glance, ease out.
        values["turn"] += amount*(-.1*ease(u/.12)+1.21*ease((u-.12)/.21)
                                  -.11*ease((u-.33)/.16)-ease((u-.69)/.31))
    elif name == "brow_pop":
        for side in "lr":
            values["raise_"+side] += amount*pulse
    elif name == "blink":
        values["blink"] = max(values["blink"], amount*pulse)
    else:
        values[name] += amount*pulse


def sample(config, emotion, frame, *, start=0, duration=None, transition=0, release=0,
           delays=None, intensity=1., micro=True, overrides=None, gestures=None,
           fps=30, phase=0.):
    """Sample a single cue without scene state. Duration includes both ramps.

    Intensity and the envelope control the mix over the caller's base pose.
    A missing duration sustains the cue indefinitely. The first sample with a
    nonzero weight occurs at start + delay. Delay values are in frames.
    """
    _frame(frame, "frame")
    _frame(start, "start")
    _frame(transition, "transition")
    _frame(release, "release")
    if duration is not None and (not _frame(duration, "duration") or transition+release > duration):
        raise ValueError("Duration must accommodate transition and release")
    if duration is None and release:
        raise ValueError("Release requires a finite duration")
    _number(intensity, 0., 1., "intensity")
    _number(fps, .001, 1000, "fps")
    _number(phase, -86400, 86400, "phase")
    if emotion not in config["presets"]:
        raise ValueError(f"Unknown emotion {emotion}")
    preset = config["presets"][emotion]
    shifts = {**preset.get("delays", {}), **(delays or {})}
    if shifts.keys() - CHANNELS.keys():
        raise ValueError(f"Unknown delay group {shifts.keys() - CHANNELS.keys()}")
    values = {key: rest for key, (rest, _, _) in BOUNDS.items()}
    for key, value in {**preset["pose"], **(overrides or {})}.items():
        if key not in BOUNDS:
            raise ValueError(f"Unknown performance channel {key}")
        values[key] = _number(value, *BOUNDS[key][1:], key)
    weights = {}
    for group in CHANNELS:
        age = frame - start - _frame(shifts.get(group, 0), "delay")
        weights[group] = intensity*_envelope(age, duration, transition, release)
        for motion in (preset.get("gestures", []) if gestures is None else gestures):
            _motion(values, age, group, motion)
    if micro:
        _micro(values, frame/fps+phase, config["micro"])
    for key, (_, low, high) in BOUNDS.items():
        values[key] = max(low, min(high, values[key]))
    return {"emotion": emotion, "values": values, "weights": weights}


def blend(base, layer):
    """Composite two tracks per body part before touching any rig controls."""
    values, weights = {}, {}
    for group, channels in CHANNELS.items():
        top = layer["weights"][group]
        bottom = (1.-top)*base["weights"][group]
        weights[group] = top+bottom
        for key, (default, _, _) in channels.items():
            value = base["values"][key]*bottom + layer["values"][key]*top
            values[key] = value / weights[group] if weights[group] else default
    return dict(emotion=layer["emotion"], values=values, weights=weights)

