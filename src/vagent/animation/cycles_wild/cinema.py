"""Native 1080x1920 Forest Light profile for Wild Heart."""

import sys, os
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cast, windcoat

cast.groom = windcoat.upgrade
args = sys.argv[sys.argv.index("--") + 1 :]
sys.argv[sys.argv.index("--") + 2] = "cinema"
import scene
from kit import *
from forest_light import forest

g = vars(scene)
skylight = scene.light("Open sky reflection", (-3.1, 8.3, 7.5), 0.0, 7.5, "e2ebff")
skylight.rotation_euler = V((3, -0.8, -7.5)).to_track_quat("-Z", "Y").to_euler()
build = scene.build
stage = scene.stage
plan = scene.plan
S.cycles.samples = int(os.getenv("WILD_SAMPLES", "8"))
S.cycles.max_bounces = 3
S.cycles.glossy_bounces = 2
S.cycles.diffuse_bounces = 2
S.cycles.denoising_quality = "HIGH"
S.cycles.use_adaptive_sampling = True
S.cycles.adaptive_threshold = 0.072
S.cycles.adaptive_min_samples = 4
S.render.resolution_percentage = 100
S.render.image_settings.quality = 99
woods = forest(g)
from forest_light import close_grass

fringe = close_grass(scene.bank)
scene.groups[scene.bank].append(fringe)
# Far trees contribute atmospheric silhouettes while avoiding secondary occlusion.
for tree in D.objects:
    if tree.name.startswith("Pine") and tree.location.y > 11:
        tree.visible_diffuse = False
        tree.visible_shadow = False
    if tree.type == "CURVES":
        tree.visible_glossy = False
windcoat.details(g)
coat = windcoat.prepare(g)
from whitewater import geometry

waves = geometry(scene.water)
for m in D.materials:
    if m.use_nodes:
        m.cycles.emission_sampling = "NONE"


def action(i):
    line = stage(i)
    fringe.location.x = 0.042 * sin(4 * i / 30)
    waves(i / 30, line)
    woods(i / 30, line)
    coat(i / 30, line)
    cam = scene.cam
    cam.data.dof.aperture_fstop = 1.08
    if line["camera"] == "close":
        cam.data.lens = 42
        cam.data.dof.focus_distance -= 0.27
    skylight.data.energy = 0.0
    if line["camera"] == "river":
        skylight.data.energy = 1260
        scene.bg.inputs[1].default_value = 0.68
        t = i / 30
        u = ease(line["start"], line["until"], t)
        scene.look(
            (0.48 + 1.01 * u, -1.25 - 4.88 * u, 1.47 + 2.92 * u),
            (0, 10.68 - 6.98 * u, 1.85 - 1.32 * u),
            36,
            (0, 9.4 - 7 * u, 0.7),
        )
        cam.data.dof.aperture_fstop = 4.2
        scene.rim.data.energy *= 0.67
    else:
        scene.rim.data.energy *= 1.28
    if line["camera"] == "track":
        cam.data.lens = 40
    if line["action"] == "drink":
        scene.disk.location.x = 9.7
    return line


if args[1] == "look":
    for i in map(int, args[2:] or [0, 630, 1073, 1650]):
        action(i)
        scene.shot(build / "look" / ("c%04d.jpg" % i))


if args[1] == "sample":
    from selects import cache, indices

    out = cache(build)
    out.mkdir(exist_ok=True, parents=True)
    (build / "native.txt").write_text(out.name)
    seq = indices()
    # Check the complete shot range early, then fill the intervening animation.
    order = [0, 64, 449, 497, 558, 601, 662, 694, 699, 790, 844, 901, 931]
    for i in dict.fromkeys(order + seq):
        if i not in seq:
            continue
        target = out / f"f{i:04d}.jpg"
        if target.is_file() and target.stat().st_size > 10000:
            continue
        line = action(i)
        partial = target.with_suffix(".rendering.jpg")
        scene.shot(partial)
        partial.replace(target)
        print("SHOT", line["action"], i, flush=True)
