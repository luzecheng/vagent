"""Continuous stage marks, measured from the studio floor. No Blender dependency."""

from math import pi, sin, cos

if __package__ == "cinema_ep4":
    from cinema_v31.motion import arc, unit, ease as E, bump as B, gate as G, ring as R
else:
    from ..cinema_v31.motion import arc, unit, ease as E, bump as B, gate as G, ring as R
from .story import DUEL

STOOL = (0.55, 0.50, 0.215 * 1.16)
# The rolling chair is independent of the owl's fixed stool.
SEAT_TOP = 0.245
SEAT_RADIUS = 0.163
RIDE_Z = 0.12
LANE = -0.77
BASKET = (2.03, LANE, 0)
BOX = (0.64, LANE, 0)
BUMPER = -2.44
TRIPOD = (-0.32, 0.165, 0)
CHAIR = [
    (20.45, -0.82),
    (21.32, -1.82),
    (21.91, -1.82),
    (22.87, 0.03),
    (23.46, 0.03),
    (24.30, -1.76),
    (25.07, 0.05),
    (25.68, -1.66),
    (26.05, -1.35),
    (26.5, -2.12),
    (26.62, -2.12),
    (27.04, -1.70),
    (28, 0.23),
]


def path(t, keys):
    p = keys[0][1]
    for (a, x), (b, y) in zip(keys, keys[1:]):
        p += (y - x) * E(t, a, b)
    return p


def chair(t):
    if t < 27.04:
        return path(t, CHAIR)
    if t < 28:
        return -1.70 + 1.93 * unit(t, 27.04, 28)
    return 0.23 - 0.23 * E(t, 28, 28.54) + 0.023 * R(t, 28.54)


def ride_leg(t, side, speed):
    """Knee and foot marks relative to the rider, with the screen on the left."""
    reach = G(t, 26.29, 26.48, 26.62, 26.82) if side < 0 else 0
    # Sweep the knee around the rim. A straight blend cuts across the corner.
    angle = 0.45 + 0.81 * reach
    radius = SEAT_RADIUS + 0.052
    knee = (side * radius * sin(angle), -radius * cos(angle), SEAT_TOP + 0.048 - RIDE_Z)
    # Extend over the cushion before landing. Tuck only after leaving it.
    clear = 1 - G(t, 19.65, 19.92, 27.80, 28.06)
    swing = min(1, abs(speed)) * (0.6 + 0.4 * side * sin(19 * t))
    x = side * 0.111
    y = -0.225 - 0.119 * clear - 0.044 * swing
    z = 0.002 - RIDE_Z + (RIDE_Z + 0.043) * clear + 0.067 * swing
    if side > 0:
        # Keep one foot planted for the initial push, then pick it up.
        plant = G(t, 20.25, 20.43, 20.56, 20.68)
        x += plant * (chair(20.45) - chair(t))
        y += plant * (-0.225 - y)
        z += plant * (0.002 - RIDE_Z - z)
    if reach:
        # Point the toes at the screen and hold them there through contact.
        x += reach * (BUMPER + 0.082 - chair(t) - x)
        y += reach * (-0.126 - y)
        z += reach * (0.160 - RIDE_Z - z)
    return knee, (x, y, z), reach


def eyes(t, guest, delay):
    s = t - (0.375 if guest else 0)
    l = G(s, 4.88, 5, 6.23, 6.53)
    r = G(s, 8.86, 9, 10.23, 10.52)
    v = t - (0.125 if guest else 0)
    for j, a in enumerate(DUEL):
        end = DUEL[j + 1] if j + 1 < len(DUEL) else 15.47
        w = G(v, a - 0.075, a, end - 0.075, end + 0.005)
        if j % 2:
            r = max(r, w)
        else:
            l = max(l, w)
    lead = t - (0 if guest else delay)
    l = max(l, G(lead, 49.17, 49.25, 49.47, 49.585))
    both = max(
        B(t, u, 0.056)
        for u in (
            (0.63, 3.01, 7.75, 17.61, 22.72, 29.36, 32.15, 34.83, 39.24, 41.62, 47.29, 52.46, 56.91)
            if guest
            else (
                0.92,
                2.65,
                7.94,
                16.68,
                18.83,
                20.05,
                24.22,
                26.27,
                30.05,
                34.8,
                39.32,
                41.55,
                42.23,
                47.45,
                53.37,
            )
        )
    )
    return max(l, both), max(r, both)


def actions(t, settings):
    d = settings["copy_frames"] / 24

    # The last series of echoes is played in one uninterrupted two-shot.
    def raise_both(q):
        return [G(q, f - 0.125, f, 56.20, 56.68) for f in (50.125, 51)]

    owl = [E(t, a - 0.125, a) for a in (50.125, 51)]
    hands = raise_both(t - d)
    wave = G(t, 52.12, 52.25, 53.96, 54.25) * sin(19 * (t - 52.25))
    flap = E(t, 52.08, 52.25) * (0.9 * sin((t - 52.25) * 17.7))
    height = settings["glide_height"]
    rise = unit(t, 53.625, 54.25)
    fall = unit(t, 56.375, 56.875)
    hover = G(t, 54.24, 54.45, 55.5, 55.875)
    z = height * (rise * (2 - rise) - fall**2) + 0.015 * hover * sin(9 * t)
    flight = E(t, 52.75, 53.68)
    owl_z = STOOL[2] + (height - STOOL[2] + 0.09) * flight + 0.032 * flight * sin(t * 8.85)
    seat = G(t, 19.65, 19.75, 28, 28.12)
    bend = G(t, 19.38, 19.59, 28.08, 28.30)
    on = chair(t)
    turn = 0
    if t < 19.25:
        x, y, z = -0.65 - 0.034 * G(t, 4.32, 4.89, 10.52, 10.79), 0.032 - 0.115 * E(t, 16.86, 17.8), 0
    elif t < 19.75:
        x, y, z = arc(t, 19.25, 19.75, (-0.65, -0.083, 0), (-0.82, LANE, RIDE_Z), 0.27)
    elif t < 28:
        x, y, z = on, LANE, RIDE_Z
    elif t < 30:
        x, y, z = arc(t, 28, 30, (0.23, LANE, RIDE_Z), (BASKET[0], LANE, 0.142), 1.015)
        turn = 3 * pi * E(t, 28, 29.83)
    elif t < 40.5:
        q = E(t, 33.16, 33.72)
        x, y, z = (
            BASKET[0] - 0.065 * q,
            LANE - 0.296 * q,
            0.142 + 0.207 * q - 0.043 * R(t, 30, 2.7, 4) + 0.015 * sin(9 * t) - 0.08 * B(t, 40.43, 0.14),
        )
        turn = 3 * pi + 0.105 * sin(t * 7) * G(t, 30, 30.38, 33.05, 33.48) + 0.17 * q
    elif t < 41.5:
        x, y, z = arc(t, 40.5, 41.5, (BASKET[0] - 0.065, LANE - 0.296, 0.313), (1.17, LANE, 0), 0.526)
        turn = (3 * pi + 0.17) * (1 - E(t, 40.5, 41.5)) + 2 * pi * E(t, 40.5, 41.5)
    elif t < 47.625:
        # Pass in front of the case and the empty chair before turning upstage.
        x = 1.17 - 1.877 * E(t, 42.48, 43.24)
        y = LANE - 0.48 * G(t, 42.48, 42.7, 43.04, 43.36) + 0.745 * E(t, 43.13, 43.46)
        z = 0
    elif t < 49:
        x, y, z = arc(t, 47.64, 48.91, (-0.707, -0.025, 0), (-0.805, 0.49, 0), 0.349)
        turn = 0.12 * sin(pi * unit(t, 47.625, 49))
    else:
        x, y = -0.805, 0.49
    return dict(
        x=x,
        y=y,
        z=z,
        roll=turn,
        seat=seat,
        bend=bend,
        chair=on,
        owl_z=owl_z,
        flight=flight,
        owl_wings=owl,
        hands=hands,
        wave=wave,
        flap=flap,
        lids=eyes(t, False, d),
        owl_eyes=eyes(t, True, d),
        fall=fall,
    )
