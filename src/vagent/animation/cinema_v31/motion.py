"""Deterministic action primitives. Metres, seconds and radians; sample in any order."""

from dataclasses import dataclass
from math import floor, sin, cos, exp, pi, isfinite


def unit(t, a, b):
    if b <= a:
        raise ValueError("Action must have a positive duration")
    return min(1.0, max(0.0, (t - a) / (b - a)))


def ease(t, a, b):
    u = unit(t, a, b)
    return u * u * (3 - 2 * u)


def gate(t, a, b, c, d):
    return ease(t, a, b) * (1 - ease(t, c, d))


def bump(t, center, width):
    return exp(-(((t - center) / width) ** 2))


def ring(t, hit, hz=2.8, decay=6.0):
    age = max(0.0, t - hit)
    return sin(age * hz * 2 * pi) * exp(-age * decay)


def arc(t, a, b, start, end, rise):
    """Ballistic arc through two blocking marks, rise above their chord at midpoint."""
    if rise < 0 or len(start) != 3 or len(end) != 3:
        raise ValueError("Expected two xyz marks and nonnegative rise")
    u = unit(t, a, b)
    x, y, z = (s + (e - s) * u for s, e in zip(start, end))
    return (x, y, z + 4 * rise * u * (1 - u))


def reflect(velocity, normal, restitution=0.8, friction=0.04):
    """Friction acts on the tangent. Moving apart never creates a new hit."""
    if len(normal) != 3 or len(velocity) != 3 or not 0 <= friction <= 1 or restitution < 0:
        raise ValueError("Invalid collision")
    length = sum(x * x for x in normal) ** 0.5
    if not length:
        raise ValueError("Zero normal")
    n = [x / length for x in normal]
    dot = sum(a * b for a, b in zip(velocity, n))
    if dot >= 0:
        return tuple(velocity)
    return tuple((v - dot * k) * (1 - friction) - dot * k * restitution for v, k in zip(velocity, n))


def flight(t, hit, xyz, velocity, gravity=9.81):
    dt = max(0.0, t - hit)
    return tuple(v + dt * w for v, w in zip(xyz, velocity[:2] + (velocity[2] - 0.5 * dt * gravity,)))


def squash(scale, volume=1.0):
    if scale <= 0 or not 0 <= volume <= 1:
        raise ValueError("Invalid compression")
    w = scale ** (-0.5 * volume)
    return w, w, scale


@dataclass(frozen=True)
class Stride:
    step: float = 0.237
    period: float = 1 / 6
    stance: float = 0.64
    lift: float = 0.098
    lag: float = 0.09

    def __post_init__(self):
        if (
            not all(map(isfinite, vars(self).values()))
            or self.period <= 0
            or not 0 < self.stance < 2
            or self.lift < 0
            or self.lag < 0
        ):
            raise ValueError("Invalid gait")

    def pose(self, t, origin=0.0):
        phase = t / self.period
        feet = []
        for leg in range(2):
            index = floor((phase - leg) / 2) * 2 + leg
            v = unit(phase - index, self.stance, 2.0)
            x = origin + self.step * (index + self.stance / 2 + 2 * v * v * (3 - 2 * v))
            feet.append((x, self.lift * sin(pi * v) ** 2, phase - index <= self.stance))
        return dict(
            x=origin + phase * self.step,
            feet=feet,
            swing=cos(pi * (phase - 0.23)),
            bob=-0.022 * cos(2 * pi * (phase - self.stance / 2)),
            trail=sin(pi * (phase - self.lag / self.period)),
        )


def kick(t, contacts):
    """Signed screen-space impulse, measured in fractions of horizontal FOV."""
    return sum(weight * ring(t, start, 6, 12) for start, weight in contacts)
