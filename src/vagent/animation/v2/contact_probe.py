"""Measure contact in a clean Blender session against a versioned rig."""
import json
from math import pi, sin
from pathlib import Path
import sys

import bpy

here = Path(__file__).resolve().parent
sys.path[:0] = [str(here), str(here.parent), str(here.parent/'curly')]
from asset_loader import load, check
from film_stage import reset, grip
from v2.contact import press_target, vane_overlap
from v2.measure import contact
from kit import smootherstep


def sweep(ctx, start=1., end=.05, tilt=0., bob=.0, frames=45, lean=(.055, .064, 0.)):
    c, p = ctx["curly"], ctx["pip"]
    measurements = []
    for i in range(frames):
        t = i / (frames-1)
        u = smootherstep(0, 1, t)
        amount = start+(end-start)*u
        reset(ctx, t)
        p.pose(body_bob=bob, body_squash=1.-.028*sin(pi*u), head_rot=(.042, tilt, .032),
               curl_amount=amount, press_angle=(1-amount)*1.18/.95, curl_whip_x=.055*sin(pi*u))
        palm, angles = press_target(ctx, u)
        c.pose(hand_r_world=palm, comb_world_euler=angles, working_reach=1., body_lean=lean)
        grip(ctx)
        bpy.context.view_layer.update()
        measurements.append(dict(frame=i, vane_teeth=vane_overlap(ctx), amount=round(amount, 4), target=[round(v,6) for v in palm],
                             angles=[round(a,6) for a in angles],
                             wrist_mm=round((palm - c.paw_r.location).length*1000,6), **contact(ctx)))
    return measurements


def run(library, out):
    ctx = load(library)
    results = {"full": sweep(ctx), "first": sweep(ctx, end=.38, frames=33),
               "second": sweep(ctx, start=.50, frames=36),
               "lean_left": sweep(ctx, tilt=-.08, bob=.004, frames=31),
               "lean_right": sweep(ctx, tilt=.08, bob=.004, frames=31),
               "neutral": sweep(ctx, frames=31, lean=(0.,0.,0.))}
    # Frame-independent evaluation is required for parallel and resumed renders.
    repeat = sweep(ctx, frames=3)
    for row, original in zip(repeat, results["full"][::22]):
        assert row["target"] == original["target"] and row["angles"] == original["angles"]
    bad = [(-.1, {}), (float("nan"), {}), (1.1, {}), (.5, {"compression_mm": 2.0}),
           (.5, {"sweep_mm": -5.})]
    for value, opts in bad:
        try:
            press_target(ctx, value, **opts)
        except ValueError:
            continue
        raise AssertionError("Invalid target accepted")
    report = {}
    for key, rows in results.items():
        report[key] = dict(frames=len(rows), touch=sum(bool(m["feather_teeth"]) for m in rows),
                           failed=[m["frame"] for m in rows if not m["feather_teeth"]],
                           head=sum(bool(m["head_teeth"]) for m in rows),
                           max_axis_mm=max(m["tooth_axis_mm"] for m in rows),
                           max_wrist_mm=max(m["wrist_mm"] for m in rows))
    out.write_text(json.dumps(dict(check=check(ctx), summary=report, trials=results, repeat_frames=len(repeat), invalid_inputs=len(bad)), indent=2)+"\n")
    print(report)
    for spec in report.values():
        assert spec["touch"] == spec["frames"] and not spec["head"]
        assert spec["max_axis_mm"] < 3. and spec["max_wrist_mm"] < .1


if __name__ == "__main__":
    run(*map(Path, sys.argv[sys.argv.index("--")+1:]))
