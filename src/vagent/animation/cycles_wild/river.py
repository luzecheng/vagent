"""Dam-break test for a stylised valley. SI units. Conservative 2D shallow water
with reflective side banks, open ends and a Rusanov flux. The mesh also carries
sub-grid turbulence and an aeration field. Debris follows the computed current.
"""

import numpy as np

DX = 0.225
NX, NY = 124, 190
X, Y = np.meshgrid((np.arange(NX) - NX / 2) * DX, np.arange(NY) * DX - 4)
G = 9.81


def flux(left, right, axis):
    h, u, v = np.moveaxis(left, -1, 0)
    k, w, z = np.moveaxis(right, -1, 0)
    a = (u if axis == 1 else v) / np.maximum(0.01, h)
    c = (w if axis == 1 else z) / np.maximum(0.01, k)
    l = np.maximum(abs(a) + np.sqrt(G * h), abs(c) + np.sqrt(G * k))
    q = 0.5 * (left * a[..., None] + right * c[..., None] - (right - left) * l[..., None])
    q[..., axis] += 0.25 * G * (h * h + k * k)
    return q


def solve(path):
    rng = np.random.default_rng(421)
    field = np.zeros((NY, NX, 3), "f")
    depth = field[:, :, 0]
    depth[:] = 0.42 + 3.16 * (Y > 26 + 0.92 * np.sin(X * 1.3) + 0.33 * np.cos(X * 3))
    depth += rng.uniform(-0.065, 0.065, X.shape)
    field[:, :, 2] = -depth * (0.21 + 1.33 * (Y > 26))
    # Fixed submerged boulders and irregular channel walls.
    bed = 0.53 * np.maximum(0, abs(X) - 9.8 + np.sin(Y * 0.61 + X * 0.3)) ** 1.26
    for x, y in [(-2, 16), (2.5, 8), (-4, 5), (1.2, 20), (5.22, 14), (-6, 21)]:
        bed += 0.55 * np.exp(-((X - x) ** 2 + (Y - y) ** 2) * 0.68)
    by, bx = np.gradient(bed, DX)
    bx = bx.astype("f")
    by = by.astype("f")
    screen = np.zeros((NY, NX), "f")
    result = []
    for it in range(421):
        h, uh, vh = np.moveaxis(field, -1, 0)
        if not it % 3:
            velx = uh / h
            vely = vh / h
            curl = np.abs(np.gradient(vely, axis=1)) + np.abs(np.gradient(velx, axis=0))
            foam = np.clip((np.hypot(*np.gradient(h)) - 0.018) * 3 + curl * 0.16, 0, 1)
            screen[:] = np.maximum(foam, screen * 0.965)
            result.append(np.stack([h.copy(), velx, vely, screen.copy()], axis=-1))
        for _ in range(2):
            pad = np.pad(field, ((1, 1), (1, 1), (0, 0)), mode="edge")
            pad[:, [0, -1], 1] *= -1
            qx = flux(pad[1:-1, :-1], pad[1:-1, 1:], 1)
            qy = flux(pad[:-1, 1:-1], pad[1:, 1:-1], 2)
            dt = 1 / 120
            field -= dt / DX * (np.diff(qx, axis=1) + np.diff(qy, axis=0))
            np.maximum(h, 0.045, out=h)
            uh -= G * dt * h * bx
            vh -= G * dt * h * by
            uh[:] = np.clip(uh * 0.999, -8 * h, 8 * h)
            vh[:] = np.clip(vh * 0.999, -9 * h, 9 * h)
    arr = np.asarray(result, dtype="f")
    if not np.isfinite(arr).all():
        raise RuntimeError("Unstable water solution")
    np.save(path, arr)


def sample(a, x, y):
    return a[
        np.clip(np.round((y + 4) / DX).astype(int), 0, NY - 1),
        np.clip(np.round(x / DX + NX / 2).astype(int), 0, NX - 1),
    ]


class Flood:
    def __init__(self, path):
        if not path.exists():
            solve(path)
        self.history = np.load(path, mmap_mode="r")
        self.logs = []
        r = np.random.default_rng(351)
        x = r.uniform(-6, 6, 42)
        y = r.uniform(19, 35, len(x))
        vel = np.zeros((len(x), 2))
        spin = r.uniform(-0.62, 0.67, len(x))
        for a in self.history:
            fluid = sample(a, x, y)
            vel += 0.19 * (fluid[:, 1:3] - vel)
            x = x + 0.05 * vel[:, 0]
            y = y + 0.05 * vel[:, 1]
            self.logs.append(np.stack([x, y, spin * fluid[:, 2]], axis=1))
        self.logs = np.array(self.logs)

    def step(self, t, progress, mode, stage):
        j = np.clip(progress, 0, 0.99) * 139
        a = int(j)
        f = j - a
        h, vx, vy, foam = np.moveaxis(self.history[a] * (1 - f) + self.history[a + 1] * f, -1, 0)
        rip = 0.019 * np.sin(4 * Y + 3 * t + np.sin(X * 3)) + 0.021 * np.cos(2.73 * X + Y * 1.9 + 2 * t)
        rough = mode * np.clip((h - 0.55) * 1.9 + foam, 0, 1)
        turb = (
            0.16 * np.sin(X * 1.7 + Y * 3.21 + 5.94 * t)
            + 0.179 * np.cos(X * 2.62 - Y * 1.43 - 4.7 * t)
            + 0.138 * np.cos(X * 3.74 + Y * 2.23 + 7 * t)
            + 0.083 * np.sin(6.63 * Y + X * 3.33 + 8.64 * t)
        )
        height = stage + rip + mode * (h - 0.42) + rough * (turb + 0.48 * foam)
        froth = np.clip(foam * mode * 1.84 + rough * (turb * 1.85 + 0.22), 0, 1)
        return height, froth, self.logs[a] * (1 - f) + self.logs[a + 1] * f
