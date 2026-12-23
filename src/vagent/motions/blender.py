"""Native ceramic robot IK. Import only in Blender, after building a robot rig."""

from math import pi, sin, sqrt

from mathutils import Euler, Vector

from .pulse import Body


def _rotation(x=0.0, y=0.0, z=0.0):
    return Euler((x, y, z), "XYZ").to_quaternion()


_DOWN = Vector((0, 0, -1))


def _bend(target, pole, upper, lower, reference):
    """Solve a two-link limb with the elbow or knee on the preferred side."""
    length = max(abs(upper - lower) + 0.001, min(upper + lower - 0.0002, target.length))
    direction = target.normalized()
    along = (length * length + upper * upper - lower * lower) / (2 * length)
    pole = (pole - direction * pole.dot(direction)).normalized()
    first = direction * along + pole * sqrt(max(1e-7, upper * upper - along * along))
    second = direction * length - first
    parent = _DOWN.rotation_difference(first)
    absolute = reference.rotation_difference(second)
    return parent, parent.inverted() @ absolute, absolute


def solve(body: Body) -> dict:
    """Return local rotations plus camera and trail anchors for a single frame."""
    hippos = Vector(body.hips)
    root = _rotation(z=body.turn)
    hips = _rotation(z=body.yaw)
    spine = _rotation(*body.spine)
    head = _rotation(*body.head)
    if body.wake_head is not None:
        head = head.slerp(_rotation(*body.wake_head), body.wake_weight)
    chest_q = hips @ spine
    chest = hippos + hips @ Vector((0, 0, 0.115)) + chest_q @ Vector((0, 0, 0.105))
    legs, arms, hands, feet = [], [], [], []
    for j, side in enumerate((-1, 1)):
        foot, angles = body.feet[j]
        foot = Vector(foot)
        feet.append(root @ foot)
        offset = hips @ Vector((side * 0.118, 0, -0.055))
        end = hips.inverted() @ (foot - hippos - offset)
        a, b, total = _bend(end, Vector((side * 0.39, -1, 0)), 0.262, 0.311, Vector((0, -0.025, -0.31)))
        legs.append((a, b, total.inverted() @ hips.inverted() @ _rotation(*angles)))
        target = Vector(body.hands[j])
        a, b, _ = _bend(target, Vector((side * 0.59, 0.324, -1)), 0.23, 0.235, _DOWN)
        arms.append(
            (a, b, _rotation(0.215 * sin(max(0, body.beat) * pi + side), 0.142 * side, -side * 0.568))
        )
        wrist = chest + chest_q @ (
            Vector((side * 0.242, 0, 0.24)) + target.normalized() * min(0.4648, target.length)
        )
        hands.append(root @ wrist)
    face = chest + chest_q @ Vector((0, 0, 0.388)) + (chest_q @ head) @ Vector((0, 0, 0.242))
    return dict(
        hippos=hippos,
        rotations=(root, hips, spine, head),
        arms=arms,
        legs=legs,
        hands=hands,
        center=root @ hippos,
        face=root @ face,
        feet=feet,
    )


def _rotate(obj, target, weight):
    # Keep the actor's rotation mode, so ordinary presenter frames still drive it.
    if obj.rotation_mode == "QUATERNION":
        obj.rotation_quaternion = obj.rotation_quaternion.slerp(target, weight)
    else:
        q = obj.rotation_euler.to_quaternion().slerp(target, weight)
        obj.rotation_euler = q.to_euler(obj.rotation_mode)


def apply(rig, body: Body, *, weight=1.0, mats=None, speaking=False, base_glow=3.2, presenter=False):
    """Apply once per frame, after the host's ordinary pose. Keep world placement intact."""
    if not 0 <= weight <= 1:
        raise ValueError("Dance weight must be in [0, 1]")
    state = solve(body)
    root, hips, spine, head = state["rotations"]
    # Rotate the entire pelvis subtree in rig space. The pier's anchor and heading
    # remain fixed even across random seeks, spins and Blender worker batches.
    rig["hips"].location = rig["hips"].location.lerp(state["center"], weight)
    for part, rotation in (("hips", root @ hips), ("spine", spine), ("head", head)):
        if not presenter or part != "head":
            _rotate(rig[part], rotation, weight)
    for key, parts in (("arms", ("shoulder", "elbow", "hand")), ("legs", ("hip", "knee", "foot"))):
        for side, angles in zip(("right", "left"), state[key]):
            for part, q in zip(parts, angles):
                _rotate(rig[key][side][part], q, weight)
    if mats is not None:
        if not speaking and weight >= 0.5 and body.face in mats["visor_imgs"]:
            mats["visor_tex_node"].image = mats["visor_imgs"][body.face]
        strength = mats["glow"].node_tree.nodes["Principled BSDF"].inputs["Emission Strength"]
        strength.default_value = base_glow + weight * (3.1 + 3.2 * body.kick - base_glow)
    return state
