"""Seekable prop and foot contacts in stage space (right, down, toward camera).

Use a common distance unit for all marks, radians for angles and one beat per
landing. The shot controls the clock, framing, geometry and material choices.
"""

from dataclasses import dataclass
from math import cos, isfinite, pi, sin

from .motion import ease, unit

Point = tuple[float, float, float]


@dataclass(frozen=True)
class SocketProp:
    """A handle with a head mounted at a fixed angle.

    ``length`` is the shaft's in-plane length and ``depth`` the grip's depth
    relative to the socket. ``radius`` runs from the socket to the head centre.
    """

    length: float
    angle: float = 0.0
    radius: float = 0.0
    depth: float = 0.0

    def __post_init__(self):
        if not all(map(isfinite, vars(self).values())) or self.length <= 0 or self.radius < 0:
            raise ValueError("Invalid handle dimensions or mounting angle")

    def from_grip(self, grip: Point, angle: float) -> tuple[Point, Point, float]:
        """Drive the whole rigid prop from the grip. Return socket, centre, head angle."""
        x, y, d = grip
        tilt = angle + self.angle
        end = x + self.length * cos(angle), y + self.length * sin(angle), d - self.depth
        centre = end[0] + self.radius * cos(tilt), end[1] + self.radius * sin(tilt), end[2]
        return end, centre, tilt

    def socket(self, centre: Point, tilt: float) -> Point:
        """Drive the same joint from the head when caught or supported."""
        x, y, d = centre
        return x - self.radius * cos(tilt), y - self.radius * sin(tilt), d

    def shaft_path(self, end: Point, tilt: float, flex: float = 0.0, *,
                   segments: int = 12, grip_half: float = .125) -> tuple[list[Point], Point, Point]:
        """Sample from the socket to the grip, plus the two hand marks.

        Flex is the total turning angle under load. The planar curve is a
        circular arc parameterised by length, with linear depth travel.
        Hand marks straddle the grip by ``grip_half`` of the shaft length.
        """
        if not isinstance(segments, int) or segments < 1 or not 0 < grip_half <= 1:
            raise ValueError("Invalid segment count or grip size")
        if not all(map(isfinite, (*end, tilt, flex))):
            raise ValueError("Invalid socket pose or flex")

        def point(q):
            half = .5 * flex * q
            chord = self.length * q * (sin(half) / half if abs(half) > 1e-7 else 1)
            angle = tilt - self.angle - half
            return end[0] - chord * cos(angle), end[1] - chord * sin(angle), end[2] + q * self.depth

        return [point(j / segments) for j in range(segments + 1)], point(1 - grip_half), point(1 + grip_half)


@dataclass(frozen=True, kw_only=True)
class Climb:
    """A ladder and its alternating foot targets share a single transform.

    ``origin`` is (x, depth). ``top`` is the platform's (y, outward) contact.
    ``rung`` is the (y, outward) reference for the ladder at index zero.
    The highest rung is one rise down and one run out from this reference.
    ``start`` holds the left and right sole positions on the approach side.
    """

    origin: tuple[float, float]
    yaw: float
    start: tuple[Point, Point]
    rungs: int
    rise: float
    run: float
    rung: tuple[float, float]
    top: tuple[float, float]
    half_width: float
    lift: float
    lead: int = -1
    stance: float = .38
    clearance: float = 1.48

    def __post_init__(self):
        if not isinstance(self.rungs, int) or self.rungs < 1 or self.lead not in (-1, 1):
            raise ValueError("Expected a positive rung count and lead side -1 or 1")
        if len(self.start) != 2 or any(len(mark) != 2 for mark in (self.origin, self.rung, self.top)):
            raise ValueError("Expected two soles and two-coordinate ladder marks")
        dimensions = (self.yaw, self.rise, self.run, self.half_width, self.lift, self.stance, self.clearance)
        if not all(map(isfinite, (*dimensions, *self.origin, *self.rung, *self.top))):
            raise ValueError("Expected finite ladder marks and gait")
        if self.rise <= 0 or self.run < 0 or self.half_width <= 0 or self.top[0] >= self.rung[0] + self.rise:
            raise ValueError("Invalid ladder geometry")
        if self.lift < 0 or not 0 < self.stance < 2 or self.clearance < 1:
            raise ValueError("Invalid climbing gait")
        for x, y, d in self.start:
            out = cos(self.yaw) * (d - self.origin[1]) - sin(self.yaw) * (x - self.origin[0])
            if (not all(map(isfinite, (x, y, d))) or out <= self.rung[1] + self.rungs * self.run
                    or y < self.rung[0] + self.rungs * self.rise):
                raise ValueError("Both feet must start in front of the lowest rung at or below its height")

    @property
    def beats(self) -> int:
        """One landing per rung and two on the platform."""
        return self.rungs + 2

    def stair(self, x: float, y: float, outward: float) -> Point:
        """Transform local ladder geometry or a sole target into stage space."""
        c, s = cos(self.yaw), sin(self.yaw)
        return self.origin[0] + c * x - s * outward, y, self.origin[1] + s * x + c * outward

    def foothold(self, side: int, beat: int) -> Point:
        """World-space support mark. Side is -1 for left or +1 for right."""
        if side not in (-1, 1):
            raise ValueError("Expected side -1 or 1")
        if beat <= 0:
            return self.start[0 if side == -1 else 1]
        j = self.rungs + 1 - beat
        if j <= 0:
            return self.stair(side * self.half_width, *self.top)
        return self.stair(side * self.half_width, self.rung[0] + self.rise * j, self.rung[1] + self.run * j)

    def striding(self, side: int, beat: float) -> Point:
        """Lift before advancing to the next rung. Hold the other foot on takeoff."""
        if not isfinite(beat):
            raise ValueError("Expected a finite beat")
        prev = 0
        for dest in range(1 if side == self.lead else 2, self.beats + 1, 2):
            if beat <= dest:
                start = 0 if dest == 1 else prev + self.stance
                q = unit(beat, start, dest)
                a, b = self.foothold(side, prev), self.foothold(side, dest)
                travel = ease(q, 0, 1)
                height = ease(q * self.clearance, 0, 1)
                return (a[0] + (b[0] - a[0]) * travel,
                        a[1] + (b[1] - a[1]) * height - self.lift * sin(pi * q),
                        a[2] + (b[2] - a[2]) * travel)
            prev = dest
        return self.foothold(side, prev)
