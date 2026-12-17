"""Curly and Pip discover that the tall client wants a portrait with a tiny friend."""

from math import pi, sin, cos
import bpy
from mathutils import Vector as V
from bpy_extras.object_utils import world_to_camera_view

from film_stage import reset, scale, blink, cam
from reversal import comb_at
from . import visitors
from .physics import Physics, progress, anticipate
from .timing import current
from .acting import apply
from .performance import sample


def setup(ctx, spec):
    visitors.setup(ctx)
    ctx["marks"] = {beat["id"]: beat["start"] for beat in spec["plan"]["beats"]}
    ctx["camera_home"] = {x.name: x.location.copy() for x in ctx["tripod"].children}
    ctx["physics_v2"] = Physics(**spec["physics"])


def pedestal(ctx, extension, press):
    """Telescope the vintage stand from fixed ground points, without scaling the lens."""
    scale(ctx["tripod"], 0.85)
    for obj in ctx["tripod"].children:
        obj.location = ctx["camera_home"][obj.name]
        if obj.name.startswith("Tripod_Leg_"):
            i = int(obj.name.split("_")[-1])
            angle = 0.5 * pi + 2 * pi * i / 3
            foot = V((0.125 * cos(angle), 0.125 * sin(angle), 0))
            top = V((0.026 * cos(angle), 0.026 * sin(angle), 0.245 + extension))
            along = top - foot
            obj.location = (top + foot) * 0.5
            obj.rotation_quaternion = along.to_track_quat("Z", "Y")
            obj.scale.z = along.length / (0.245**2 + 0.099**2) ** 0.5
        else:
            obj.location.z += extension
    ctx["button"].location.z -= 0.009 * press
    bpy.context.view_layer.update()
    return ctx["button"].matrix_world.translation.copy()


def pose(ctx, spec, f):
    plan = spec["plan"]
    beat = current(plan, f)
    cast = spec["cast"]
    m = ctx["marks"]
    ph = ctx["physics_v2"]
    t = f / 30
    s = bpy.context.scene
    reset(ctx, t)
    c, p = ctx["curly"], ctx["pip"]
    for role, node in [("squirrel", c.root), ("duck", p.root), ("tripod", ctx["tripod"])]:
        node.location = cast[role][:3]
        node.rotation_euler.z = cast[role][3]
    scale(ctx["studio"]["softbox_prop"], 0)
    ctx["studio"]["stool"].location = (*cast["duck"][:2], 0)
    comb_at(ctx, cast["comb"], (pi / 2, 0, -0.04))
    reveal = progress(f, m["wait"] + 10, m["discover"] + 3)
    down = progress(f, m["realize"] + 2, m["realize"] + 15)
    bend = progress(f, m["bow"], m["together"] - 3)
    settle = progress(f, m["together"] - 8, m["together"] + 13)
    looks = V((-0.21, -0.45, 0.435)).lerp(V((0.025, -0.325, 0.061)), max(0.0, reveal - settle))
    looks = looks.lerp(V(spec["cameras"]["pair"]["eye"]), settle)
    climb = progress(f, m["discover"], m["together"] + 8)
    x0, x1 = cast["snail_track_m"]
    snail_x = x0 + (x1 - x0) * (climb + 0.013 * sin(climb * 8 * pi))
    stretch = ph.response((f - m["discover"] - 3) / 30.0)
    guest, snail = visitors.pose(
        ctx,
        bend,
        blink(t, 0.31, (m["wait"] + 12) / 30, (m["bow"] + 16) / 30),
        looks,
        0.16 + 0.82 * settle,
        snail_x,
        min(1.0, max(0.0, stretch)),
        t,
        portrait=settle,
    )
    extension = 0.0
    sway = 0.0
    for b, h in zip(
        [b for b in plan["beats"] if b["action"] == "raise_tripod"], cast["extension_m"], strict=True
    ):
        u = (f - b["start"]) / (b["end"] - b["start"] - 4)
        kick = ph.impulse((f - b["end"] + 4) / 52)
        extension += h * (anticipate(u, 0.09) + 0.14 * kick)
        sway += 0.67 * b["intensity"] * kick
    release = progress(f, m["discover"] + 14, m["realize"] + 4)
    extension = extension * (1 - 0.92 * release) * (1 - bend) - 0.076 * bend
    shutter = spec["shutter"]
    press = progress(f, shutter - 5, shutter) - progress(f, shutter, shutter + 6)
    button = pedestal(ctx, extension, press)
    target = button + V((0, -0.01, 0.038 - 0.005 * press))
    q = progress(f, m["ready"], m["raise"] - 1)
    hand = V((-0.253, -0.12, 0.293)).lerp(target, q)
    head_target = guest.lerp(snail, down * (1 - 0.31 * bend))
    observe = progress(f, m["realize"], m["realize"] + 11)
    duck_target = guest.lerp(snail, observe * (1 - 0.36 * bend))
    duck_bob = 0.0024 * sin(t * 3.1) + 0.026 * sway
    p.pose(
        body_bob=duck_bob,
        head_rot=(-0.28 + 0.58 * observe + 0.105 * sway, 0.085 * sin(t * 4) - 0.19 * down, 0.7 - 0.81 * down),
        body_squash=1 + 0.09 * sway,
        blink=blink(t, 1.34, 3.07, 4.56, 6.43),
        bill_open=0.15 + 0.34 * down + 0.21 * sway,
        wing_flap=0.21 + 0.38 * abs(sway) + 0.23 * sin(bend * pi),
        curl_amount=1 + 0.03 * sin(4.8 * t) + 0.1 * sway,
        curl_whip_x=0.34 * sway,
        look_target=duck_target,
    )
    bl = blink(t, 0.69, 2.37, 4.94, 5.85, 7.26)
    c.pose(
        body_bob=0.003 * sin(t * 3.3) + 0.026 * sway - 0.057 * bend,
        body_lean=(0.018 + 0.12 * bend, 0.013 + 0.064 * q, 0.022),
        body_squash=1 + 0.077 * sway - 0.07 * bend,
        head_rot=(-0.235 + 0.54 * down + 0.079 * sway, -0.124 + 0.24 * sin(pi * down), 0.73 - 0.35 * down),
        jaw_open=0.07 + 0.46 * down - 0.18 * bend + 0.16 * abs(sway),
        ear_pin=0.45 * down - 0.25 * bend,
        brow_l_h=0.006 + 0.007 * sway + 0.015 * down,
        brow_r_h=0.012 * down,
        squint_l=max(0.43 - 0.34 * down, bl),
        squint_r=max(0.16 - 0.07 * down, bl),
        left_elbow_rot=(-0.87, -0.11, 0.32),
        hand_r_world=hand,
        comb_world_euler=(0.0, 0.21, 0.09),
        look_target=head_target,
        tail_sway=0.09 * sin(t * 3.2) - 0.23 * sway + 0.18 * bend,
    )
    expected = emotion = None
    for cue in plan["tracks"]:
        state = sample(
            spec["performance"],
            cue["emotion"],
            f,
            start=cue["start"],
            duration=cue["duration"],
            delays=cue["delays"],
            intensity=cue["intensity"],
            transition=cue["transition"],
            release=cue["release"],
            micro=False,
        )
        apply(ctx, cue["character"], state, parts=cue["parts"])
        if max(state["weights"].values()) > 0 and cue["character"] == "squirrel":
            expected = spec["intents"][cue["beat"]]
            emotion = state["emotion"]
    c.tail_pivot.rotation_euler.y += 0.24 * ph.impulse((f - m["realize"] - ph.follow_delay_frames) / 30.0)
    which = next(event["camera"] for event in reversed(plan["cameras"]) if event["frame"] <= f)
    camera = spec["cameras"][which]
    eye = V(camera["eye"])
    aim = V(camera["aim"])
    u = (f - beat["start"]) / (beat["end"] - beat["start"])
    eye.y += 0.032 * progress(u, 0, 1) if which in ("tiny", "tall", "reverse", "pair") else 0.0
    cam(ctx, eye, aim, camera["lens"], aim, camera["stop"])
    if camera.get("finder"):
        scale(ctx["finder"], camera["finder"] * (1 - 0.046 * sin(u * pi)) if f < shutter else 0.0)
    s.view_settings.exposure += 8.15 * max(0.0, 1 - abs(f - shutter - 1) / 2.1)
    bpy.context.view_layer.update()

    def screen(x):
        return [round(v, 5) for v in world_to_camera_view(s, s.camera, V(x))]

    return dict(
        beat=beat["id"],
        camera=which,
        visible=["squirrel", "duck"] if which in ("wide", "reverse") else [],
        expected=expected,
        emotion=emotion,
        look={"squirrel": list(head_target), "duck": list(duck_target)},
        button_error_mm=round((target - c.paw_r.location).length * 1000, 4) if q == 1 else None,
        guest=screen(guest),
        snail=screen(snail),
        bend=bend,
        extension=extension,
        shutter=press,
    )
