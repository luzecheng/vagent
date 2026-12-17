"""A portrait performance reel. Titles are applied by the reel editor."""
from film_stage import V, cam, reset, scale
from .acting import apply
from .performance import sample, blend


def setup(ctx, spec):
    config = spec["performance"]
    demo = config["demo"]
    if spec["frames"] != len(config["order"])*demo["frames_each"] or demo["fps"] != 30:
        raise ValueError("Performance reel length differs from the animation clock")
    if set(config["order"]) != set(config["presets"]):
        raise ValueError("Incomplete performance reel")


def pose(ctx, spec, f):
    config = spec["performance"]
    demo = config["demo"]
    length = demo["frames_each"]
    idx = f//length
    previous = config["order"][max(0,idx-1)]
    name = config["order"][idx]
    reset(ctx,f/demo["fps"])
    scale(ctx["tripod"],0.)
    c,p = ctx["curly"],ctx["pip"]
    c.root.rotation_euler.z = .025
    c.pose(hand_r_world=V((-.066,-.096,.239)), left_elbow_rot=(-.9,-.16,.38))
    p.pose()
    target = (-.144,-1.31,.538)
    cam(ctx, target, (-.156,-.05,.522), 65, (-.155,-.102,.532), 7)
    base = sample(config,previous,f,start=max(0,idx-1)*length)
    current = sample(config,name,f,start=idx*length,transition=demo["transition"],delays=demo["delays"])
    state = blend(base,current)
    apply(ctx,"squirrel",state,look=target)
    signals = {"emotion":name, "groups":current["weights"]}
    if not any(state["values"][k] for k in ("yaw","pitch","cross")):
        signals["look"] = {"squirrel":list(target)}
    return signals

