"""Pulse Steps (电光踏拍) choreography in beats, independent of a scene or renderer."""

from __future__ import annotations

from dataclasses import dataclass
from math import atan2, acos, cos, degrees, exp, floor, hypot, isfinite, pi, sin, sqrt, tanh
from types import MappingProxyType

BPM = 101.0
BEATS = 8
LABELS = MappingProxyType(
    {
        "pulse_wake": "亮眼起舞",
        "pulse_groove": "重心律动",
        "pulse_glide": "横向滑步",
        "pulse_tut": "手臂几何舞",
        "pulse_bounce": "弹跳换脚",
        "pulse_sway": "左右摇摆",
        "pulse_breeze": "舒展摆臂",
        "pulse_spring": "蓄力起跳",
        "pulse_hook": "副歌主舞步",
        "pulse_switch": "交替换步",
        "pulse_wave": "手臂波浪",
        "pulse_spin": "整圈转身",
        "pulse_break": "机械停顿",
        "pulse_slide": "后仰滑步",
        "pulse_shuffle": "快速踏步",
        "pulse_finish": "收势定格",
    }
)
ORIGINAL = tuple(
    "pulse_" + move
    for move in (
        "wake groove glide tut bounce sway sway breeze tut spring hook switch wave spin "
        "break slide breeze groove shuffle wave glide spring switch hook bounce spin "
        "breeze slide sway wave tut break shuffle spring hook switch glide spin "
        "wave hook spring finish"
    ).split()
)

Point = tuple[float, float, float]


@dataclass(frozen=True)
class Body:
    """Rig-local targets, right then left. Distances in metres, XYZ angles in radians."""

    beat: float
    hips: Point
    yaw: float
    turn: float
    spine: Point
    head: Point
    wake_head: Point | None
    wake_weight: float
    hands: tuple[Point, Point]
    feet: tuple[tuple[Point, Point], tuple[Point, Point]]
    face: str
    kick: float


@dataclass(frozen=True)
class Dance:
    """An immutable sequence. One action occupies eight beats."""

    moves: tuple[str, ...] = ORIGINAL
    bpm: float = BPM

    def __post_init__(self):
        if isinstance(self.moves, str) or not self.moves:
            raise ValueError("Pass a non-empty sequence of pulse_* action names")
        object.__setattr__(self, "moves", tuple(self.moves))
        for move in self.moves:
            if not isinstance(move, str) or move not in LABELS:
                raise ValueError(f"Unknown dance move {move!r}. Choose from {', '.join(LABELS)}")
        if (
            isinstance(self.bpm, bool)
            or not isinstance(self.bpm, (float, int))
            or not isfinite(self.bpm)
            or self.bpm <= 0
        ):
            raise ValueError("BPM must be positive and finite")

    @property
    def beats(self) -> int:
        return len(self.moves) * BEATS

    @property
    def duration(self) -> float:
        return 60 * self.beats / self.bpm

    def actions(self) -> list[dict]:
        return [{"pose": move, "duration": 60 * BEATS / self.bpm} for move in self.moves]

    def segment(self, b: float) -> tuple[str, float, int]:
        z = max(0, min(self.beats - 1.0e-5, b))
        i = int(z // BEATS)
        return self.moves[i].removeprefix("pulse_"), z - BEATS * i, i

    def sample(self, seconds: float) -> Body:
        return self.at_beat(seconds * self.bpm / 60)

    def at_beat(self, beat: float) -> Body:
        if not isfinite(beat):
            raise ValueError("Beat must be finite")
        return _sample(self, beat)


def clamp(x):
    return min(1, max(0, x))


def smooth(x):
    x = clamp(x)
    return x * x * (3 - 2 * x)


def mix(a, b, t):
    return a + (b - a) * t


def bell(b, w=0.16):
    return exp(-(((b - round(b)) / w) ** 2))


def envelope(x, attack=0.035, release=7.0):
    return smooth((x + attack) / attack) * exp(-release * max(x, 0))


def _kicks(bar, original):
    if original:
        if bar == 83:
            return (0.0,)
        if bar == 0:
            return (0, 2.75)
        if bar in (1, 2, 52, 53, 54, 55, 56, 57, 58):
            return (0, 2.5)
    return [(0, 0.75, 2, 2.75), (0, 1.5, 2.5, 3.75), (0, 0.5, 1.75, 2.5), (0, 1.5, 2, 2.75, 3.5)][
        bar % 4
    ]


def _impact(dance, b):
    j = floor(b / 4)
    if not 0 <= b < dance.beats:
        return 0.0
    original = dance.moves == ORIGINAL
    strength = max(envelope(b - j * 4 - k, 0.075, 6.0) for k in _kicks(j, original))
    # Let a new mix anticipate the next downbeat across bar boundaries.
    # Preserve the exact attack of the authored score when replaying it.
    if not original and (j + 1) * 4 < dance.beats:
        strength = max(strength, envelope(b - (j + 1) * 4, 0.075, 6.0))
    return strength


# Horizontal offsets are measured outward from each shoulder. Y is forward.
poses = {
    "n": (0.084, 0.041, -0.425),
    "r": (0.262, 0.277, -0.146),
    "p": (0.071, 0.387, 0.036),
    "i": (-0.177, 0.313, -0.178),
    "x": (-0.333, 0.241, -0.054),
    "b": (-0.313, 0.335, 0.074),
    "v": (0.285, 0.063, 0.349),
    "e": (0.428, 0.072, 0.062),
    "a": (0.366, 0.083, -0.237),
    "c": (0.194, 0.207, 0.292),
    "h": (0.128, 0.076, 0.394),
    "o": (0.251, 0.238, 0.087),
    "d": (0.046, 0.237, -0.336),
    "l": (0.164, -0.115, -0.35),
    "t": (0.319, 0.014, 0.207),
    "s": (0.172, 0.198, -0.194),
    "y": (0.205, 0.038, 0.356),
    "f": (-0.208, 0.247, 0.076),
}
# Each pair describes a dance pose on the half beat. Alternating forearms
# stay in different depth planes when the hands pass across the chest.
patterns = {
    "wake": "nn nn nn nn dn rn op co en ai xp rv ac fe ye nn",
    "groove": "id rd po di da pa oe ad di ai ec ri px ra vc dn",
    "glide": "al dr ri na la ds oi rn dl or er pn ar sx ne cn",
    "tut": "ii xf oe oc ec ce ca aa vv eo rr ab do ip xo nn",
    "bounce": "dr ip eo ec ar nf ce oa rd pi oe ce ra fn ec ao",
    "sway": "da dn fa rp xa er vn ti ad nd af pr ax re nv it",
    "breeze": "nn nd sr rv ec yc vt he ea an dx oe ie tr nc av",
    "spring": "ir op vv ad fn dp cc nn ss da od ae rr nn vv ee",
    "hook": "xo oe iv xe ce op ar id ox eo vi ex ec po ra di",
    "switch": "ia oc re vc ho ri pn af ai co er cv oh ir np fa",
    "wave": "ea co vr et ce vh or an ae oc rv te ec hv ro na",
    "spin": "ir ad co vv oe da ii ii ii re oo ae vt od ee ad",
    "break": "ol np xi oe id aa cv aa lo pn ix eo di aa vc aa",
    "slide": "nd ne nc ie ra dr ad dn dn en cn ei ar rd da nd",
    "shuffle": "ad pn ai vr od cn an xp da np ia rv do nc na px",
    "finish": "nd ie ea pc ac vr eo ii ra da ca ve ve ve ve ve",
}
patterns = {key: tuple(value.split()) for key, value in patterns.items()}


def _arm(dance, b, side):
    z = (b + 0.083) * 2
    j = floor(z)
    u = z - j

    def key(j):
        k = max(0, min(2 * dance.beats - 1, j))
        i = k // 16
        name = dance.moves[i].removeprefix("pulse_")
        flip = i % 3 == 2 and name not in ["finish", "wake"]
        index = int(side > 0) ^ int(flip)
        a = poses[patterns[name][k % 16][index]]
        return side * a[0], -a[1], a[2]

    a, c = key(j), key(j + 1)
    name, sub, _ = dance.segment(b)
    # The wrist anticipates the beat. Keep its easing curve fixed for the
    # whole half-beat when mixing actions with different timing styles.
    curve = name if dance.moves == ORIGINAL else dance.segment(b + 0.083)[0]
    u = smooth(u) if curve in ("wave", "glide", "breeze", "sway") else smooth((u - 0.123) * 1.16)
    x, y, z = (mix(v, w, u) for v, w in zip(a, c))
    y -= 0.052 * sin(pi * u)
    if name in ("wave", "breeze"):
        x += side * 0.054 * sin(b * pi + side * pi / 2) * sin(sub * pi / 8)
        z += 0.092 * sin(b * pi + side) * sin(sub * pi / 8)
    if z > 0.07:
        x = side * max(side * x, -0.365 + 0.508 * smooth((z - 0.065) / 0.154))
        y -= 0.049 * smooth((z - 0.075) / 0.073) * (1 - smooth((z - 0.17) / 0.115))
    return x, y, z


def _release(dance, index, t):
    # A held finale can also be followed by another step in a custom phrase.
    return 1.0 if index == len(dance.moves) - 1 else smooth((BEATS - t) / 0.8)


def _foot(dance, b, sg):
    name, t, i = dance.segment(b)

    # Build footprints first. The supporting foot is stationary while its
    # partner is airborne, and both contact the same floor on each downbeat.
    def landing(k):
        n, q, j = dance.segment(k + 0.00001)
        if k <= 0 or k >= dance.beats:
            return (0.167 * sg, -0.028 * sg)
        width = 0.192
        center = 0.0
        y = 0.0
        if n in ["glide", "slide", "shuffle", "sway"]:
            center = 0.288 * sin(pi * q / 4) * (-1 if j % 2 else 1)
            width = 0.154 + 0.048 * cos(q * pi / 2)
            y = 0.086 * sg * sin(q * pi / 2)
        elif n in ["bounce", "hook", "groove", "switch"]:
            width = 0.157 + 0.091 * (q % 4 < 2)
            y = 0.09 * sg * cos(q * pi / 2)
        elif n == "spin":
            width = 0.119 if 2 <= q <= 5 else 0.192
        elif n in ["break", "spring", "finish"]:
            width = 0.26 if 3 <= q < 7 else 0.193
        elif n == "wake":
            width = 0.165
        return center + width * sg, y

    p = 0 if sg == -1 else 1
    k = floor((b - p) / 2) * 2 + p
    last, nxt = landing(k), landing(k + 2)
    u = clamp(b - k - 1)
    m = smooth(u)
    h = sin(u * pi) ** 2
    lift = {
        "glide": 0.042,
        "slide": 0.027,
        "shuffle": 0.203,
        "sway": 0.088,
        "spring": 0.084,
        "spin": 0.037,
        "break": 0.122,
        "hook": 0.153,
        "bounce": 0.184,
        "switch": 0.19,
        "groove": 0.114,
        "breeze": 0.064,
        "wave": 0.087,
        "finish": 0.039,
    }.get(name, 0.063)
    if name == "wake" and t < 3:
        lift = 0
    if name == "finish" and t > 4:
        a = smooth((t - 4) / 1.16) * _release(dance, i, t)
        return (
            mix(mix(last[0], nxt[0], m), sg * 0.236, a),
            mix(mix(last[1], nxt[1], m), -sg * 0.047, a),
            0.056 + lift * h * (1 - a),
        ), (0, 0, sg * (0.15 + 0.11 * a))
    fore = 0.107 if int(b) % 4 in (0, 1) else -0.073
    if name == "shuffle":
        fore = 0.211 if t < 4 else -0.121
    if name == "spin" and 2.4 < t < 5.3:
        fore = 0
    return (mix(last[0], nxt[0], m), mix(last[1], nxt[1], m) + h * fore, 0.056 + lift * h), (
        0.35 * h * (1 if fore > 0 else -1),
        0,
        0.158 * sg + sg * h * 0.38,
    )


def _sample(dance: Dance, b: float) -> Body:
    name, t, i = dance.segment(b)
    z = max(0, b)
    end = smooth((t - 4.7) / 1.36) * _release(dance, i, t) if name == "finish" else 0.0
    wake_in = smooth(t / 0.48) if i else 1.0
    v = (0.62 + 0.38 * smooth((z - 1.7) / 1.5) if dance.moves[0] == "pulse_wake" else 1.0) * (1 - end)
    step = sin(pi * z - 0.61)
    body = sin(pi * z / 2 + 0.42)
    lift = sin(pi * z) ** 2
    kick = _impact(dance, b)
    feet = [_foot(dance, z, sg) for sg in (-1, 1)]
    middle_x = (feet[0][0][0] + feet[1][0][0]) * 0.5
    # Torso counterbalances the swing leg.
    sway = 0.078 * step
    yaw = 0.185 * body
    lean = 0.145 + 0.085 * cos(2 * pi * z - 0.62)
    roll = 0.106 * sin(pi * z - 1.12)
    arc = 0.0
    squat = 0
    travel = 0
    base = lean, yaw, roll, sway
    if name == "wake":
        lean += 0.22 * wake_in * (1 - smooth((t - 0.56) / 1.75))
    if name in ["sway", "breeze", "wave"]:
        roll = 0.235 * sin(pi * z * 0.5 - 0.48)
        yaw = 0.306 * sin(pi * z * 0.5)
    if name in ["break", "tut", "hook", "switch"]:
        yaw = 0.257 * tanh(2 * sin(pi * z - 0.84))
        roll += 0.094 * body
        squat = 0.074 * bell(z / 2, 0.162)
    if name == "spring":
        # Anticipation, ballistic rise, soft touchdown.
        squat += 0.11 * exp(-(((t - 5.48) / 0.304) ** 2)) + 0.082 * exp(-(((t - 6.933) / 0.236) ** 2))
        x = clamp((t - 5.793) / 0.905)
        arc = 0.319 * 4 * x * (1 - x)
        for j, (pos, q) in enumerate(feet):
            feet[j] = ((*pos[:2], pos[2] + arc * (1 + 0.268 * (j == 0))), q)
        lean -= 0.234 * arc
    if name == "spin":
        travel = 2 * pi * smooth((t - 2.03) / 3.54) * (-1 if i % 2 else 1)
        sway *= 0.45
        lean *= 0.65
    if name == "slide":
        lean = -0.115 + 0.058 * sin(2 * pi * z)
        roll = body * 0.197
    # Return to the common groove on both sides of a phrase change.
    gate = smooth(min(t, 8 - t) / 0.48) if name not in ("wake", "finish") else 1.0
    lean, yaw, roll, sway = (mix(x, y, gate) for x, y in zip(base, (lean, yaw, roll, sway)))
    squat *= gate
    # Keep the center within the reach of both soles.
    hx = middle_x + sway * v + end * 0.053
    hy = -0.022 + 0.03 * sin(z * pi / 2)
    hip_angle = yaw * 0.57 * v + 0.13 * end

    cap = min(
        pos[2]
        + 0.055
        + sqrt(
            max(
                0.001,
                0.568**2
                - (pos[0] - hx - side * 0.118 * cos(hip_angle)) ** 2
                - (pos[1] - hy - side * 0.118 * sin(hip_angle)) ** 2,
            )
        )
        for (pos, _), side in zip(feet, (-1, 1))
    )
    hz = min(
        cap,
        0.603 + v * (0.037 * lift - 0.028 * bell(z, 0.146) - squat - 0.027 * kick) + arc + 0.023 * end,
    )
    spine = (v * lean + 0.04, v * roll + 0.066 * end, (yaw * 0.731 + 0.092 * step) * v - 0.39 * end)
    head = (
        -v * lean * 0.67 + 0.132 * v * cos(2 * pi * z - 0.27) + 0.095 * kick - 0.058 * end,
        -0.49 * v * roll + 0.079 * cos(pi * z - 0.24) * v + 0.13 * end,
        -yaw * v * 0.892 + 0.142 * sin(z * 1.57) * v + 0.42 * end,
    )
    wake_head = (
        (0.26 * (1 - smooth((t - 0.47) / 1.31)) - 0.07 + 0.084 * cos(2 * pi * z), 0, -0.153 * body)
        if name == "wake"
        else None
    )
    face = "talk_0"
    if (b + 2.21) % 6.574 < 0.153:
        face = "blink"
    elif name in ("wave", "breeze", "hook", "switch", "spring") and t % 4 < 2.033:
        face = "happy_cam"
    elif name in ("glide", "shuffle", "spin", "tut", "break") and t % 4 < 1.928:
        face = "focus_lake"
    elif name == "wake" and t < 0.51:
        face = "blink"
    elif name == "finish" and t >= 5:
        face = "happy_cam"
    elif name in ("sway", "groove") and t % 2 < 0.5:
        face = "talk_happy"

    return Body(
        b,
        (hx, hy, hz),
        hip_angle,
        travel,
        spine,
        head,
        wake_head,
        wake_in * smooth((8 - t) / 0.5),
        (_arm(dance, b, -1), _arm(dance, b, 1)),
        tuple(feet),
        face,
        kick,
    )


def _chain(x, z, upper, lower, bend):
    # Two-link sagittal projection in the absolute-angle convention of Walker.solve.
    distance = max(abs(upper - lower) + 0.001, min(upper + lower - 0.0001, hypot(x, z)))
    base = atan2(x, -z)
    a = acos(clamp_cos((upper**2 + distance**2 - lower**2) / (2 * upper * distance)))
    b = acos(clamp_cos((lower**2 + distance**2 - upper**2) / (2 * lower * distance)))
    return degrees(base + bend * a), degrees(base - bend * b)


def clamp_cos(x):
    return min(1.0, max(-1.0, x))


def side_pose(move: str):
    """Legacy planar pose derived from the same hand, foot and spine targets."""
    dance = Dance((move,))

    def sample(lt: float, duration: float = dance.duration):
        b = BEATS * clamp(lt / (duration if duration > 0 else dance.duration))
        state = dance.at_beat(b)
        pitch = state.head[0]
        if state.wake_head is not None:
            pitch = mix(pitch, state.wake_head[0], state.wake_weight)
        result = {
            "lean": degrees(state.spine[0]),
            "head": degrees(pitch),
            "jump": max(0.0, min(p[2] for p, _ in state.feet) - 0.056) / 1.78,
        }
        for side, hand, (foot, angles) in zip("fb", state.hands, state.feet):
            # Foreshorten lateral travel when projecting the 3D limbs to profile.
            reach = -hand[1] * cos(state.turn) + hand[0] * sin(state.turn)
            result["ua_" + side], result["la_" + side] = _chain(reach, hand[2], 0.23, 0.235, -1)
            step = state.hips[1] - foot[1] + 0.22 * (foot[0] - state.hips[0])
            result["th_" + side], result["sh_" + side] = _chain(
                step, foot[2] - state.hips[2] + 0.055, 0.262, 0.311, 1
            )
            result["ft_" + side] = degrees(angles[0])
        return result

    sample.__name__ = move
    return sample
