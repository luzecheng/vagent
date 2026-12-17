"""Apply sampled acting layers after the registered puppet's base pose and IK."""
from __future__ import annotations

import bpy
from mathutils import Vector
from cast import _aim_eyeball
from film_stage import scale
from kit import make_box, make_obj, make_tube_along_points

from .performance import CHANNELS


def _mix(a, b, t):
    return a + (b-a)*t


def _angles(ob, target, weight):
    ob.rotation_euler = [_mix(x,y,weight) for x,y in zip(ob.rotation_euler,target)]


def _mouth_shapes(ctx):
    """The tips of the arc bend around the muzzle. The base mesh stays untouched."""
    if "expression_rig" in ctx:
        return ctx["expression_rig"]
    c = ctx["curly"]
    lips = []
    for sign in (-1., 1.):
        points = [(sign*x,y,z) for x,y,z in (
            (.012,-.156,.033),(.023,-.150,.031),(.034,-.142,.031),
            (.046,-.136,.034),(.057,-.136,.041),(.063,-.134,.048))]
        ob = make_tube_along_points("Expression_Lip", c.m_mouth_in, points,
            [(r,r) for r in (.0018,.0032,.0035,.0035,.003,.0007)],
            parent=c.head_pivot, segs=12)
        ob.shape_key_add(name="Smile")
        pout = ob.shape_key_add(name="Pout")
        for vertex in pout.data:
            x = abs(vertex.co.x)
            vertex.co.z -= .031 * max(0., (x-.019)/.045)**1.6
        lips.append((ob, pout))
    clench = make_obj("Expression_Clench", parent=c.head_pivot, loc=(0,-.150,.02))
    make_box("Expression_Gum", c.m_mouth_in, clench, size=(.067,.014,.025), bevel=.007)
    for i in range(4):
        make_box("Expression_Teeth", c.m_tooth, clench,
                 loc=((i-1.5)*.014,-.005,0),size=(.013,.013,.016),bevel=.003)
    for ob in [clench, *(ob for ob,_ in lips)]:
        scale(ob, 0)
        ctx["extras"].append(ob)
    ctx["expression_rig"] = lips, clench
    return lips, clench


def _mouth(ctx, c, v, weight):
    lips, clench = _mouth_shapes(ctx)
    jaw = v["open"]
    c.jaw.rotation_euler.x = _mix(c.jaw.rotation_euler.x, .58*jaw, weight)
    c.jaw.location = c.jaw.location.lerp(Vector((0,-.088+.008*jaw,.04-.012*jaw)),weight)
    c.mouth_cavity.scale = c.mouth_cavity.scale.lerp(
        Vector((.022+.014*jaw,.016,.003+.030*jaw)),weight)
    c.mouth_cavity.location.z = _mix(c.mouth_cavity.location.z, .037-.019*jaw, weight)
    c.tongue.scale = c.tongue.scale.lerp(Vector((.014,.019,.007))*v["tongue"],weight)
    for arc in ctx.get("smiles", []):
        arc.scale *= 1-weight
    for ob, key in lips:
        # Scaling about the head origin would bury the corners inside the face.
        a = abs(v["smile"]) * weight
        key.value = 1. if v["smile"] < 0 else 0.
        ob.scale = (1.,1.,1.) if a else (0.,0.,0.)
        ob.location.y = .032*(1.-a)
        ob.location.z = -.010*jaw
    scale(clench, v["clench"]*weight)


def _body(actor, duck, v, w):
    pivot = actor.body_pivot if duck else actor.pelvis
    gain = .65 if duck else 1.
    pivot.location.x = _mix(pivot.location.x, v["shift"]*gain, w)
    pivot.location.z = _mix(pivot.location.z, (.024 if duck else .172)+v["bob"]*gain, w)
    _angles(pivot, (v["lean"],v["side"],pivot.rotation_euler.z), w)
    # Keep feet fixed. Balance the chest lift by narrowing the torso slightly.
    h = v["squash"] + .45*v["chest"]
    pivot.scale = pivot.scale.lerp(Vector((h**-.5,h**-.5,h)),w)
    rest_height = .154 if duck else .278
    actor.head_pivot.location.z = rest_height + w*gain*v["neck"]


def _head(actor, duck, v, w):
    _angles(actor.head_pivot, (v["nod"],v["tilt"],v["turn"]),w)
    if not duck:
        for ear in actor.ears.values():
            ear.rotation_euler.x = _mix(ear.rotation_euler.x, .08-.55*v["ear_pin"],w)


def _gaze(actor, duck, v, w, target):
    bpy.context.view_layer.update()
    for side, sign in (("L",1.),("R",-1.)):
        eye = actor.eyes[side]
        prev = tuple(eye.rotation_euler)
        if target is not None:
            _aim_eyeball(eye, Vector(target), .60 if duck else .48, .55 if duck else .45)
        angle = eye.rotation_euler
        x = max(-.62, min(.62, angle.x-v["pitch"]))
        z = max(-.62, min(.62, angle.z+v["yaw"]))
        eye.rotation_euler = (_mix(prev[0],x,w), 0., _mix(prev[2],_mix(z,sign*.61,v["cross"]),w))
        lid = max(v["lid_"+side.lower()], v["blink"])
        lower = max(v["lower_"+side.lower()], lid*.90, v["blink"])
        u, l = actor.lids_u[side], actor.lids_l[side]
        u.rotation_euler.x = _mix(u.rotation_euler.x, -1.34+1.40*lid if duck else -1.30+1.54*lid, w)
        l.rotation_euler.x = _mix(l.rotation_euler.x, 1.28-1.24*lower if duck else 1.20-1.36*lower, w)
        if not duck:
            pupil = actor.pupils[side]
            pupil.scale.x = _mix(pupil.scale.x, .038*.34*v["pupil"], w)
            pupil.scale.z = _mix(pupil.scale.z, .038*.38*v["pupil"], w)


def _brows(ctx, actor, duck, v, w):
    for i, (side, sign) in enumerate((("L",-1.),("R",1.))):
        raise_by = v["raise_"+side.lower()]
        angle = v["tilt_"+side.lower()]
        if duck:
            ob = ctx["arches"][i]
            ob.location.z = .117+.5*raise_by
            ob.rotation_euler.y = sign*angle
            scale(ob, w*min(1.,abs(angle)*2.8+abs(raise_by)*45))
        else:
            ob, base = actor.brows[side]
            # Lowered brows pass over the eyeball dome. Bring them forward
            # enough to preserve the silhouette of the inner corner.
            forward = max(0.,raise_by)*.15 + min(.025, max(0.,-raise_by)*1.72)
            forward += max(0.,-angle) * .008
            ob.location = ob.location.lerp(base+Vector((0,-forward,raise_by)),w)
            ob.rotation_euler.y = _mix(ob.rotation_euler.y,sign*angle,w)


def apply(ctx, character, state, *, parts=None, weight=1., look=None):
    """Overlay a sampled pose on a fresh base pose. Leave unselected parts intact.

    The base should be posed before every frame. Body and head are evaluated
    before aiming the eyes. An omitted look target preserves base eye direction.
    The duck expresses the tail channel with its signature feather.
    """
    if character not in ("squirrel","duck") or not 0 <= weight <= 1:
        raise ValueError("Expected a registered role and weight in [0, 1]")
    selected = set(parts if parts is not None else CHANNELS)
    if selected - CHANNELS.keys():
        raise ValueError(f"Unknown body parts {selected - CHANNELS.keys()}")
    duck = character == "duck"
    actor = ctx["pip"] if duck else ctx["curly"]
    v = state["values"]
    if not duck and "expression_rig" in ctx:
        lips, clench = ctx["expression_rig"]
        scale(clench, 0.)
        for lip, _ in lips:
            scale(lip, 0.)
    for group in ("body","head","eyes","brows","mouth","tail"):
        w = state["weights"][group]*weight
        if group not in selected:
            continue
        if group == "body":
            # Base pose() sets the pelvis but does not animate the neck height.
            actor.head_pivot.location.z = .154 if duck else .278
        if not w:
            continue
        if group == "body":
            _body(actor,duck,v,w)
        elif group == "head":
            _head(actor,duck,v,w)
        elif group == "eyes":
            _gaze(actor,duck,v,w,look)
        elif group == "brows":
            _brows(ctx,actor,duck,v,w)
        elif group == "mouth":
            if duck:
                jaw = min(1.,v["open"]+.21*max(0.,v["smile"]))
                for bill, angle in ((actor.bill_upper,-.16*jaw),(actor.bill_lower,.36*jaw)):
                    bill.rotation_euler.x = _mix(bill.rotation_euler.x,angle,w)
            else:
                _mouth(ctx,actor,v,w)
        elif duck:
            root = actor.curl_root.rotation_euler
            root.x += .18*v["droop"]*w
            root.y += .22*v["sway"]*w
        else:
            tail = actor.tail_pivot
            _angles(tail, (.48*v["droop"]-.6*actor.pelvis.rotation_euler.x,
                           .41*v["sway"]-.76*actor.pelvis.rotation_euler.y,
                           .26*v["sway"]),w)
            tail.scale = tail.scale.lerp(Vector((v["puff"],)*3),w)
    bpy.context.view_layer.update()

