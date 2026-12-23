"""Blender entry point. Run from the VAgent repository with the project as argument."""

from pathlib import Path
import sys, os, json, time, math

sys.path.insert(0, str(Path(__file__).resolve().parent))
from kit import *
from cast import Wolf

args = sys.argv[sys.argv.index("--") + 1 :]
root = Path(args[0]).resolve()
build = root / "build"
plan = json.loads((build / "timeline.json").read_text())
for x in list(D.objects):
    D.objects.remove(x, do_unlink=True)
S.render.engine = "CYCLES"
pref = b.context.preferences.addons["cycles"].preferences
pref.compute_device_type = "METAL"
pref.refresh_devices()
for dev in pref.devices:
    dev.use = dev.type == "METAL"
S.cycles.device = "GPU" if any(d.use for d in pref.devices) else "CPU"
print("Cycles", S.cycles.device, flush=True)
S.cycles.samples = int(os.environ.get("WILD_SAMPLES", "3"))
S.cycles.max_bounces = 1
S.cycles.diffuse_bounces = 1
S.cycles.glossy_bounces = 1
S.cycles.use_denoising = True
S.cycles.denoising_use_gpu = True
S.cycles.denoising_quality = "FAST"
S.cycles.denoising_prefilter = "FAST"
S.cycles.use_adaptive_sampling = False
S.cycles.sample_clamp_indirect = 3
S.render.use_persistent_data = True
S.render.fps = 30
S.render.image_settings.file_format = "JPEG"
S.render.image_settings.quality = 96
S.render.resolution_x = 1080
S.render.resolution_y = 1920
S.render.resolution_percentage = 100 if os.getenv("WILD_NATIVE") == "1" else 50
S.view_settings.view_transform = "AgX"
S.view_settings.look = "AgX - Medium High Contrast"
S.world = D.worlds.new("Twilight air")
S.world.use_nodes = True
bg = S.world.node_tree.nodes.get("Background")
bg.inputs[0].default_value = rgb("c1ddff")
bg.inputs[1].default_value = 0.68
cam = obj("Cinema Camera", D.cameras.new("Portrait lens"))
S.camera = cam
cam.data.sensor_fit = "VERTICAL"
cam.data.sensor_height = 36
cam.data.dof.use_dof = True
cam.data.dof.aperture_fstop = 1.55
cam.data.dof.aperture_blades = 8


def look(eye, target, lens=49, focus=None):
    cam.location = eye
    cam.rotation_euler = (V(target) - V(eye)).to_track_quat("-Z", "Y").to_euler()
    cam.data.lens = lens
    cam.data.dof.focus_distance = (V(focus or target) - V(eye)).length


def light(label, pt, power, size, hue):
    data = D.lights.new(label, "AREA")
    data.energy = power
    data.shape = "DISK"
    data.size = size
    data.color = rgb(hue)[:3]
    m = obj(label, data, None, pt)
    m.rotation_euler = (V((0, 0, 1)) - m.location).to_track_quat("-Z", "Y").to_euler()
    return m


main = light("Softbox · sky", (-3, -4, 6), 480, 4.6, "ffe1b4")
rim = light("Rim · sun", (2, 3.2, 4.4), 1150, 2.7, "ffac65")
bounce = light("Eye light", (2, -4, 2.5), 138, 3, "c6e4ff")
ash = Wolf()


def shot(path):
    t0 = time.monotonic()
    S.render.filepath = str(path)
    b.ops.render.render(write_still=True)
    print("OK", path.name, round(time.monotonic() - t0, 3), flush=True)


if args[1] == "actor":
    ball(None, "595e46", (0, 0, -0.334), (6, 6, 0.334))
    for i in range(4):
        ash.pose(1.54 + i * 0.17, "watch" if not i else "run", "joy" if i < 2 else "fear", 0.5)
        ash.rig.rotation_euler.z = 0.25 if not i else 1.32
        look((0, -5.8, 1.29), (0, 0, 1.27), 50 if not i else 39, (0, -0.64, 1.38))
        shot(build / "look" / ("ash%d.jpg" % i))
    sys.exit(0)


from valley import meadow, foliage, sky, Torrent, R, Batch

foliage(S)
bank, grass, flowers, ledge = meadow()
hues, disk = sky()
water = Torrent(build)
mum = Wolf(True)
# Butterfly • pivot both wings at the thorax.
fly = obj("Copper butterfly")
wings = []
for side in (-1, 1):
    w = obj("Wing", None, fly)
    wings.append(w)
    for j in range(2):
        for c, d, off in [("371e24", 1.0, 0), (mat("ff8b16", 0.52, 0.28), 0.84, -0.008)]:
            ball(
                w,
                c,
                (side * 0.109, off, 0.084 - j * 0.141),
                (0.101 * d, 0.016, 0.14 * d - j * 0.066),
                "Wing",
                20,
                (0, side * 0.57, 0),
            )
        for k in range(3):
            ball(
                w,
                "ffdc7a",
                (side * (0.138 + 0.016 * k), -0.022, 0.173 - j * 0.192 - 0.028 * k),
                0.014,
                "Spot",
                10,
            )
ball(fly, "241931", (0, 0, 0), (0.023, 0.027, 0.122), "Thorax")
for side in (-1, 1):
    rod(fly, "211b16", (0, 0, 0.077), (side * 0.067, 0, 0.17), 0.005)
# Broken pine, falling about an exposed root hinge.
tree = obj("Broken pine • hinge")
rod(tree, "4b2f22", (0, 0, 0), (0, 0, 8.3), 0.391, 0.206, n=18)
for j in range(23):
    a = j * 2.399
    rod(
        tree,
        "342319" if j % 2 else "6b3c1f",
        (0.37 * cos(a), 0.37 * sin(a), 0),
        (0.204 * cos(a), 0.204 * sin(a), 8.3),
        0.042,
        0.025,
        n=5,
    )
    if j % 4 == 0:
        rod(
            tree,
            "44271c",
            (0, 0, 1 + j * 0.235),
            (0.69 * cos(a), 0.8 * sin(a), 1.78 + j * 0.235),
            0.117,
            0.025,
        )
# Ink peeks through a moving bank of waxy leaves.
ink = obj("Ink")
ball(ink, "121528", (0, 0, 0.56), (0.4, 0.333, 0.55), "Breast")
groom(
    ball(ink, "191932", (0, 0, 1.13), (0.47, 0.418, 0.443), "Feathers", 36),
    "363356",
    4600,
    0.025,
    (0, 0.65, -0.8),
)
for k in (-1, 1):
    ball(ink, "343165", (k * 0.2, -0.303, 1.167), (0.171, 0.125, 0.152), "Eye ring")
    ball(ink, mat("090812", 0.105), (k * 0.2, -0.342, 1.165), (0.126, 0.139, 0.126), "Onyx", 32)
    ball(ink, mat("d2ebff", 0.3, 3.0), (k * 0.2 - 0.029, -0.465, 1.212), 0.022, "Highlight")
    for j in range(6):
        ball(
            ink,
            ["242149", "171a39", "202047"][j % 3],
            (k * 0.351, 0.035 + j * 0.039, 0.639 - 0.047 * j),
            (0.138, 0.17, 0.323),
            "Wing",
            16,
            (0.56, 0, k * 0.23),
        )
rod(ink, "1d1929", (0, -0.337, 1.082), (0, -0.717, 0.961), 0.132, 0.014, "Bill", 8)
hedge = obj("Hazel")
sprigs = []
for j in range(14):
    sign = (-1) ** j
    branch = obj("Hazel leaf", None, hedge, (sign * (0.06 + 0.128 * (j // 2)), R(-0.26, 0.11), 0))
    sprigs.append((branch, sign))
    rod(branch, "372e21", (0, 0, 0), (0, 0, 1.81), 0.023, 0.008)
    for i in range(12):
        k = (-1) ** i
        ball(
            branch,
            ["205248", "235244", "386343", "25504f"][i % 4],
            (0.124 * k, 0, 0.17 + i * 0.142),
            (0.18, 0.074, 0.081),
            "Leaf",
            12,
            (0.25, 0.52 * -k, 0.12),
        )
PAL = {
    "sunset": ("ffe292", "ffa971", "6683bf", "ffdcad", "ff983c", 570, 1630, 0.66),
    "overcast": ("ffc897", "7585a5", "263752", "f0ddd4", "ffc582", 410, 900, 0.51),
    "storm": ("87a4ba", "425174", "182843", "b7d7ff", "91b7f8", 316, 985, 0.31),
    "flood": ("adc1c9", "667f9b", "374457", "e3f5ff", "b9dcff", 318, 904, 0.49),
    "after": ("ffc289", "ef947c", "425388", "ffce9c", "ff9149", 393, 1470, 0.56),
    "memory": ("ffe7a7", "ffa166", "a9c7df", "fff1cf", "ffb658", 685, 1920, 0.89),
    "dusk": ("ffae98", "b777a2", "293660", "caceff", "f9856c", 319, 1195, 0.364),
}
# Opening in the canopy, reflected sky, snapped trunks on the flooded plain.
# Only back views from high ground use this layer.
floodplain = obj("Floodplain drift")


def elevated(s):
    return s["action"] == "climb" or (s["action"] == "watch" and s["camera"] in ("behind", "vista"))


ferns = [m for m in ledge.children if m.name.startswith("Cliff fern")]
canopy = [
    (m, m.location.z)
    for m in D.objects
    if m.name.startswith("Pine") and 9 < m.location.y < 30 and abs(m.location.x) < 8.2
]
for j in range(33):
    ball(
        floodplain,
        "294050",
        (R(-21, 21), R(17, 27), -1.91),
        (R(1.97, 4.42), R(1.6, 4.6), R(1.45, 3.08)),
        "Flood bank",
        12,
    )
for j in range(19):
    x = R(-5, 5)
    y = R(3.9, 17)
    z = R(-1.22, -1.076)
    size = R(0.59, 1.85)
    pole = obj("Raft", None, floodplain, (x, y, z))
    pole.rotation_euler.z = R(-1.9, 1.9)
    rod(pole, "473230", (-size, 0, 0), (size, 0, 0.11), 0.135, 0.106)
    rod(pole, "ba9169", (size, 0, 0.11), (size + 0.031, 0, 0.11), 0.106, 0.093)
    rod(pole, "50332a", (-0.15, 0, 0.06), (0.4, 0.11, 0.51), 0.063, 0.02)
for j in range(29):
    x = R(-6.6, 6.6)
    y = R(3.85, 21)
    rod(floodplain, "513328", (x, y, -2.4), (x + R(-0.5, 0.5), y + 0.19, R(-0.81, 0.28)), 0.23, 0.142)
for side in [-1, 1]:
    tuft = Batch()
    for j in range(420):
        x = R(1.24, 2.76)
        y = R(-1.61, 1.75)
        if x < 1.74 + 0.29 * sin(5 * y) + 0.13 * cos(9 * y) or x * x + 1.8 * y * y > 7.42:
            continue
        h = R(0.051, 0.34)
        for m in range(4):
            a = m * 1.57 + j
            tuft.tube(
                (x * side, y, -0.074),
                (x * side + 0.142 * sin(a), y + 0.14 * cos(a), h),
                0.018,
                0.002,
                j % 3,
                3,
            )
    tuft.finish("Heather", ["947944", "61652f", "465c32"], floodplain)


def move(t):
    s = next((l for l in plan["lines"] if l["until"] > t), plan["lines"][-1])
    a = s["action"]
    camera = s["camera"]
    w = s["world"]
    first = s is plan["lines"][0]
    duration = s["until"] - (0 if first else s["start"])
    elapsed = t - (0 if first else s["start"])
    u = sat(elapsed / duration)
    v = ease(0, 1, u)
    storm = w == "storm"
    rush = a == "surge"
    high = w in ("flood", "after", "dusk")
    bank.location.z = 0 if not high and not rush else -35
    ledge.location.z = 0.12 if a == "climb" else 0 if high and not rush else -40
    ledge.rotation_euler.x = 0.173 if a == "climb" else 0
    grass.location.x = 0.046 * sin(3 * t)
    flowers.location.x = 0.077 * sin(3 * t)
    expanse = elevated(s)
    floodplain.location.z = 0 if expanse else -90
    floodplain.rotation_euler.x = 0
    for m, z0 in canopy:
        m.location.z = -60 if expanse else z0
    for m in ferns:
        m.location.z = -32 if expanse else 0
    water.move(t, u, s)
    run = a in ("run", "chase", "fall")
    x = y = 0
    z = 0
    angle = 0.052
    if a == "run":
        x = 4.49 * (elapsed - duration * 0.5)
        angle = 1.515
    if a == "chase":
        x = 3.65 * (elapsed - duration * 0.5)
        angle = 1.466
    if a == "walk":
        x = 0.91 * (elapsed - duration * 0.5)
        angle = 1.48
    if a == "fall":
        x = -4.65 + min(0.793, elapsed) * 4.49
        angle = 1.36 - 0.284 * ease(0.25, 0.46, u)
    if a == "climb":
        y = -2.01 + 2.9 * ease(0, 0.655, u)
        z = 0.132 + y * 0.175
        angle = 3.128
    if camera in ("behind", "vista") and a != "climb":
        angle = 2.87
    if a == "nuzzle":
        x = -0.837
        y = -0.26
        angle = 0.73
    if a == "howl":
        angle = 0.883
    if a == "listen":
        angle = 0.307
    ash.rig.location = (x, y, z if a not in ("warn", "surge", "reveal") else -48)
    ash.rig.rotation_euler = (0.173 if a == "climb" else 0, 0, angle)
    ash.pose(t, a, s["mood"], u)
    mum.rig.location = (1.017 if a == "nuzzle" else 0, 0, 0 if a in ("nuzzle", "warn") else -48)
    mum.rig.rotation_euler.z = -0.632 if a == "nuzzle" else -0.235
    mum.pose(
        t + 0.49,
        a,
        s["mood"],
        u,
        plan["mouth"][min(len(plan["mouth"]) - 1, int(30 * t))] if a == "warn" else 0,
    )
    fly.location = (
        (x + 1.49 + 0.251 * cos(4 * t), -0.24 + 0.4 * sin(3 * t), 1.585 + 0.302 * sin(5 * t))
        if a == "chase"
        else (
            (-0.699 + 0.28 * sin(2 * t), -0.731, 1.3 + 0.39 * cos(3 * t))
            if a == "drink"
            else (0, 0, -24)
        )
    )
    fly.rotation_euler.y = 0.31 * cos(t * 4)
    for m, k in zip(wings, (-1, 1)):
        m.rotation_euler.z = k * sin(30 * t) * 1.28
    # Torque about the stump accelerates the trunk, followed by a damped bounce.
    tree.location = (0.181, 2.966, 0.351 if a == "fall" else -30)
    tree.rotation_euler = (
        pi * 0.5 * ease(0.038, 0.46, u) ** 1.66 - 0.134 * pulse(u, 0.46, 0.501, 0.522, 0.58),
        0.084,
        -0.42,
    )
    if a == "fall":
        tree.rotation_euler.z = 0.454
    show = 0 if a == "reveal" else -24
    reveal = ease(0.34, 0.625, u)
    ink.location = (0, 0.129, show + 0.104 * reveal + 0.021 * sin(t * 4))
    ink.rotation_euler = (0, -0.081 * cos(t * 1.6), 0.205 * sin(u * 4))
    hedge.location = (0, -0.589, show)
    for j, (branch, k) in enumerate(sprigs):
        branch.rotation_euler.y = k * (0.062 + 0.38 * reveal) + 0.074 * cos(t * 28 + j) * pulse(
            u, 0.157, 0.23, 0.33, 0.465
        )
        branch.location.z = -0.416 * reveal - 0.059
    cols = PAL[w]
    for h, c in zip(hues, cols):
        h.color = rgb(c)
    disk.location.z = 19 if w in ("sunset", "memory", "after", "dusk") else -32
    main.data.color = rgb(cols[3])[:3]
    rim.data.color = rgb(cols[4])[:3]
    main.data.energy = cols[5]
    rim.data.energy = cols[6]
    if storm:
        rim.data.energy += 1810 * pulse(u, 0.139, 0.161, 0.175, 0.204)
    bg.inputs[1].default_value = cols[7]
    main.location.x = x - 3
    rim.location.x = x + 2
    bounce.location.x = x + 2
    eye = (x, -0.55, 1.44)
    if camera == "portrait":
        if a == "warn":
            look((-0.86 + 0.44 * v, -6.18 + 0.81 * v, 1.63), (0, -0.32, 1.578), 49, (-0.18, -0.98, 1.63))
        else:
            look(
                (-1.32 + 2.31 * v, -6.81 + 1.73 * v, 1.048 + 0.381 * v),
                (0, -0.34, 1.61 - 0.398 * v),
                49,
                eye,
            )
    if camera == "close":
        look((1.026 - 1.91 * v, -4.57 + 0.418 * v, 1.28 + 0.26 * v), (0, -0.39, 1.351), 48, eye)
    if camera == "track":
        look(
            (x + 2.71 - 1.3 * v, -8.46 if run else -7.99, 1.18 + 0.334 * sin(t * 1.56)),
            (x + 0.214, 0, 1.076),
            42,
            (x + 0.55, -0.19, 1.35),
        )
    if camera == "wide":
        look(
            (x * 0.66 - 1.04, -10.55 + 0.83 * v, 2.03 + 1.63 * v),
            (x * 0.75 + 0.24, 0, 1.052),
            42,
            (x, -0.27, 1.36),
        )
    if camera == "ridge":
        look((-0.87, -7.91 + 1.266 * v, 0.72), (0, 0, 2.71 - 1.416 * v), 43, eye)
    if camera == "river":
        look(
            (0.1 + 0.561 * v, -1.12 - 4.1 * v, 2.316 + v * 1.05),
            (0, 9.21 - 5.38 * v, 1.094),
            39,
            (0, 9.4 - 7 * v, 1),
        )
    if camera == "vista":
        look((-1.704 + 2.29 * v, -10.03 + 1.25 * v, 6.08 + 1.27 * v), (0, 4.4, -0.47), 42, (0, 4, 0))
    if camera == "behind":
        look(
            (1.161 - 1.96 * v, -8.1 - 3.27 * v, 2.37 + 5.66 * v),
            (0, 1.01 + 3.15 * v, 1.57 - 2.84 * v),
            44,
            (0, y, 1.48),
        )
    if camera == "profile":
        look(
            (-0.68 - 0.64 * v, -7.08 + 0.69 * v, 1.022 + 0.773 * v),
            (0.42, -0.12, 1.282),
            48,
            (0.46, -0.477, 1.418),
        )
    if camera == "pair":
        look(
            (0.089 - 0.452 * v, -8.07 + 0.612 * v, 1.43 + 0.19 * v),
            (0, -0.206, 1.32),
            48,
            (0, -0.813, 1.339),
        )
    if camera == "bush":
        look(
            (0.173 - 0.21 * v, -6.55 + 2.83 * reveal + 0.55 * (1 - v), 1.17),
            (0, -0.05, 1.228),
            49,
            (0, -0.29, 1.24),
        )
    if expanse:
        dolly = ease(0.089, 0.95, u) if a == "climb" else v
        if camera == "vista":
            look((-2.6 + 3.1 * v, -12.77, 9.55 + 3 * v), (0, 4.9, -0.71), 36, (0, 2.31, 1.05))
        else:
            look(
                (1.1 - 3.6 * dolly, -7.71 - 5.31 * dolly, 2.42 + 8.77 * dolly),
                (0, 1 + 4.26 * dolly, 1.31 - 1.97 * dolly),
                42 - 6 * dolly,
                (0, 1.8, 1.2),
            )
        rim.location = (1.18, 10.0, 4.6)
        rim.data.energy = 2370
        rim.rotation_euler = (V((0, 6, -1)) - rim.location).to_track_quat("-Z", "Y").to_euler()
        rim.data.size = 6.1
        bg.inputs[1].default_value = 1.1
    else:
        rim.location = (x + 2, 3.2, 4.4)
        rim.rotation_euler = V((-2, -3.2, -3.4)).to_track_quat("-Z", "Y").to_euler()
        rim.data.size = 2.7
    if storm:
        cam.rotation_euler.rotate_axis("Z", 0.007 * sin(26 * t))
    if a == "fall":
        cam.rotation_euler.rotate_axis("Z", 0.046 * sin(32 * t) * pulse(u, 0.421, 0.455, 0.473, 0.614))
    return s


if args[1] == "look":
    for j, l in enumerate(plan["lines"]):
        t = l["start"] + 0.42 * (l["until"] - l["start"]) if j else 0.33
        move(t)
        shot(build / "look" / ("%02d.jpg" % (j + 1)))


for m in D.materials:
    if m.use_nodes:
        m.cycles.emission_sampling = "NONE"
S.cycles.use_light_tree = False
groups = {
    parent: [parent, *parent.children_recursive]
    for parent in [ash.rig, mum.rig, ink, hedge, fly, tree, bank, ledge]
}


def stage(i):
    line = move(i / 30)
    for parent, items in groups.items():
        hide = parent.location.z < -10
        if parent.hide_render != hide:
            for item in items:
                item.hide_render = hide
    return line


if args[1] == "bench":
    for i in [0, 12, 244, 802, 878, 912, 1060, 1062, 1216, 1665, 1800, 2780]:
        stage(i)
        shot(build / "look" / ("b%04d.jpg" % i))


if args[1] in ("pilot", "full", "save", "ridge_pass"):
    from frames import folder, exposure, pilot

    out = folder(build, plan)
    out.mkdir(exist_ok=True, parents=True)
    steps = list(exposure(plan))
    if args[1] == "save":
        from editor import bake

        bake(globals())
    else:
        (build / "active.txt").write_text(out.name)
        print("Render", len(steps), out, flush=True)
        for j, (i, span) in enumerate(steps):
            if args[1] == "pilot" and not any(pilot(k) for k in range(i, i + span)):
                continue
            if args[1] == "ridge_pass":
                line = next(q for q in plan["lines"] if q["until"] > i / 30)
                if not elevated(line):
                    continue
            target = out / ("f%04d.jpg" % i)
            if target.exists() and target.stat().st_size > 1024:
                continue
            stage(i)
            tmp = target.with_suffix(".part.jpg")
            shot(tmp)
            tmp.replace(target)
            if j % 60 == 0:
                print("FRAME", j, len(steps), flush=True)

if args[1] == "ridge":
    for i in [1366, 1458, 1515, 1560, 2384]:
        stage(i)
        shot(build / "look" / ("r%04d.jpg" % i))
