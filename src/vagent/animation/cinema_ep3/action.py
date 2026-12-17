"""Third-episode blocking. Pure action sampling is separate from rig and camera."""

from math import sin, pi, cos

if __package__.startswith("vagent."):
    from ..cinema_v31.motion import Stride, arc, reflect, flight, unit, ease as E, gate as G, bump as B, ring
else:
    from cinema_v31.motion import Stride, arc, reflect, flight, unit, ease as E, gate as G, bump as B, ring

HOOK = (0.31, 0.035, 0.641)
MARK = -0.86


def trajectory(t, config):
    gait = Stride(**config["stride"])
    slide = G(t, 8.125, 8.45, 9.12, 9.53)
    seat = G(t, 9.82, 10.125, 13.45, 13.98)
    run = G(t, 17.93, 18.09, 19.35, 19.54)
    leap = G(t, 19.46, 19.62, 20.34, 20.5)
    wipe = G(t, 40.39, 40.53, 41.8, 42.94)
    grip = G(t, 28.74, 29.31, 31.18, 31.25)
    jam = G(t, 32.25, 32.5, 32.87, 33)
    bend = G(t, 23.82, 24.41, 24.94, 25.52)
    stunt = G(t, 31.22, 31.44, 34.08, 34.26)
    split = G(t, 8.125, 8.40, 9.2, 9.6) + seat * 0.67
    land = B(t, 20.54, 0.102) + B(t, 38.03, 0.119)
    squat = B(t, 17.86, 0.18) + B(t, 19.45, 0.091)
    applaud = G(t, 38, 38.5, 40.31, 40.53)
    flop = G(t, 44, 44.81, 48.12, 48.56)
    transfer = G(t, 55.37, 55.61, 56.34, 56.63)
    pull = E(t, 25.98, 29.9)
    # Timed foot placements. The lead paw lands at MARK on the insert.
    launch = MARK - 0.985
    origin = launch - gait.step * 1.5 / gait.period
    stride = gait.pose(t - 18, origin)
    walk = Stride(step=(origin - (MARK - 0.316)) / 8, period=0.18, stance=1.1, lift=0.069)
    back = walk.pose(t - 16.25, MARK - 0.316)
    walk_weight = G(t, 16.24, 16.34, 17.59, 17.74)
    x = -0.46 - 0.31 * E(t, 7.57, 8.125) + 0.46 * E(t, 8.125, 9.65)
    z = 0.002
    y = -0.12
    roll = 0.0
    yaw = 0.57 + 0.52 * E(t, 6.5, 7.5) - 0.88 * E(t, 8.11, 8.69)
    if 14 <= t < 16.25:
        x = MARK - 0.316
        y = -0.02
        yaw = 1.17
    elif 16.25 <= t < 18:
        x = back["x"] if t < 17.69 else origin
        y = 0.0
        yaw = 1.18
    elif 18 <= t < 19.5:
        x = stride["x"]
        y = 0.0
        yaw = 1.36
    elif 19.5 <= t < 20.5:
        x, y, z = arc(t, 19.5, 20.5, (launch, 0, 0.002), (MARK, 0, 0.02), 0.66)
        yaw = 1.36 + 2 * pi * E(t, 19.5, 20.5) - 0.48 * E(t, 20.25, 20.5)
    elif 20.5 <= t < 31.25:
        x = (
            MARK
            + 0.095 * E(t, 22.44, 22.68)
            + 1.45 * unit(t, 22.5, 25.65)
            + 0.39 * E(t, 25.36, 26.78)
            + 0.88 * E(t, 26.0, 30.78)
        )
        x += 0.038 * sin(14 * t) * grip
        y = 0.0
        z = 0.019
        yaw = 0.88 + 0.35 * bend - 1.28 * E(t, 25.68, 26.72) + 1.29 * E(t, 27.77, 29.01)
    elif 31.25 <= t < 32.5:
        x, y, z = arc(t, 31.25, 32.5, (1.955, 0, 0.019), (-1.80, 0, 0.88), 0.77)
        yaw = 0.94 - 1.64 * E(t, 31.25, 31.7)
        roll = -2 * pi * unit(t, 31.25, 32.5)
    elif 32.5 <= t < 33:
        x = -1.80 + 0.36 * (1 - jam)
        y = 0.0
        z = 0.88
        yaw = -0.7
    elif 33 <= t < 34.25:
        spring = config["bounce"]
        v = reflect((-2.24, 0.0, 1.81), (1, 0, 0), spring["restitution"], spring["friction"])
        x, y, z = flight(t, 33, (-1.44, 0.0, 0.88), v, spring["gravity"])
        roll = 2 * pi * unit(t, 33, 34.25)
        yaw = -0.7 + 0.71 * E(t, 33, 33.73)
    elif 34.25 <= t < 36.5:
        x = 1.164
        y = 0.108 - 0.087 * E(t, 34.25, 34.43) - 0.47 * E(t, 36.16, 36.5)
        z = 0.443 - 0.086 * E(t, 36.13, 36.5)
        yaw = 0
    elif 36.5 <= t < 38:
        x, y, z = arc(t, 36.5, 38, (1.164, -0.45, 0.357), (-0.44, -0.32, 0.002), 1.12)
        roll = -5 * pi * unit(t, 36.5, 38) + pi * E(t, 36.5, 36.77)
        yaw = 0.13
    elif 38 <= t < 50:
        x = -0.44
        y = -0.32
        yaw = 0.13 + 0.46 * E(t, 42.0, 43)
    elif t >= 50:
        x = 0.57 - 0.41 * E(t, 54.73, 55.42) - 0.045 * E(t, 55.39, 55.98) + 0.243 * E(t, 56, 56.48)
        y = -0.29
        yaw = -0.58 + 0.67 * E(t, 56.03, 56.69)
        roll = -0.54 * transfer
        z = 0.002 + 0.24 * 4 * unit(t, 55.375, 56.5) * (1 - unit(t, 55.375, 56.5))
    jolts = (8.125, 10.125, 20.5, 22.5, 26.0, 31.25, 32.5, 33.0, 34.25, 36.5, 38.0, 40.5, 55.5, 56.0)
    shock = sum(ring(t, k) for k in jolts)
    late = sum(ring(t, k + config["follow"], 2.32, 4.35) for k in jolts)
    flail = slide + stunt + G(t, 36.36, 36.63, 37.83, 38)
    panic = max(
        slide,
        stunt,
        grip,
        transfer,
        flail,
        B(t, 8.2, 0.18),
        B(t, 22.74, 0.27),
        B(t, 26.57, 0.36),
        B(t, 31.08, 0.19),
        B(t, 40.33, 0.14),
        B(t, 54.99, 0.34),
        B(t, 57.52, 0.51),
    )
    crouch = G(t, 13.85, 14.09, 14.84, 15.25)
    lean = (
        0.38 * run
        + 0.42 * squat
        + 0.86 * crouch
        - 0.31 * slide
        - 1.06 * bend
        + 0.11 * grip
        + 0.45 * flop
        + 0.21 * land
        + 0.066 * shock
    )
    bob = (
        0.005 * sin(t * 5)
        + run * stride["bob"]
        + walk_weight * back["bob"]
        - 0.144 * seat
        - 0.054 * squat
        - 0.041 * land
        - 0.042 * bend
        - 0.062 * crouch
        - 0.122 * wipe
        - 0.047 * flop
    )
    scale = (
        1
        + 0.083 * stunt
        - 0.22 * land
        - 0.19 * squat
        - 0.115 * seat
        - 0.15 * crouch
        - 0.186 * jam
        - 0.70 * wipe
        - 0.19 * flop
        - 0.037 * shock
    )
    return locals()
