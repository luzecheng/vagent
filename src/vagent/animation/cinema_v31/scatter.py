"""Seekable debris and lofted down. Each flake follows its own launch and settle."""

from random import Random
from math import sin, cos, pi, exp
from kit import make_box, make_sphere, make_pbr_mat


class Scatter:
    def __init__(self, seed, count):
        rng = Random(seed)
        ivory = make_pbr_mat("Paper · cream", "FFF1C5")
        mats = [
            ivory,
            ivory,
            make_pbr_mat("Paper · celadon", "57BACC"),
            make_pbr_mat("Paper · ochre", "E19636"),
        ]
        self.flakes = []
        for i in range(count):
            size = rng.uniform(0.017, 0.052)
            ob = (
                make_box("Torn paper", rng.choice(mats), size=(size, size * 0.48, 0.001))
                if i % 3
                else make_sphere("Down", ivory, scale=(size, 0.009, 0.003), rings=6, segs=10)
            )
            self.flakes.append(
                (ob, rng.random(), rng.uniform(-1.0, 1.0), rng.uniform(-1.0, 1.0), rng.random() * pi * 2)
            )

    def pulse(self, t, mark, origin, scale=1.0, slow=0.0):
        x, y, z = origin
        for i, (ob, r, h, v, phase) in enumerate(self.flakes):
            age = (t - mark - 0.066 * r) / (1 + slow * r)
            if age < 0 or age > 8:
                ob.location.z = -8
                continue
            gravity = 3.4 + r
            speed = (0.42 + 1.76 * r) * scale
            flight = (speed + (speed**2 + 2 * gravity * z) ** 0.5) / gravity
            u = min(age, flight)
            drift = 1.26 * (1 - exp(-2.6 * u)) * scale
            altitude = z + speed * u - 0.5 * gravity * u * u
            rest = max(0.0, age - flight)
            ob.location = (
                x + drift * h + 0.046 * sin(9 * u + phase),
                y + drift * v * 0.43,
                0.005 + max(0.0, altitude) + 0.034 * abs(sin(rest * 14)) * exp(-rest * 9),
            )
            ob.rotation_euler = (
                sin(phase + u * 14) * exp(-rest * 11),
                (0.9 + r) * cos(8 * u) * exp(-rest * 14),
                phase + h * u * 10,
            )
