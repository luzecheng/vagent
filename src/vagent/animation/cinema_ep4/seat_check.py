"""Check the baked rider against every solid under the rolling stool.

Run in Blender with `-b Wink.blend -P seat_check.py -- report.json`.
The caller supplies the current scene frame, with video frame zero at Blender 1.
"""

from functools import cached_property
from itertools import groupby
import json
from pathlib import Path
import sys

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree
import numpy as np


class _Mesh:
    """The basis meshes are rigid, but their transforms include animated scaling."""

    def __init__(self, ob):
        self.ob = ob
        mesh = ob.data
        self.xyz = np.empty((len(mesh.vertices), 3), dtype="f")
        mesh.vertices.foreach_get("co", self.xyz.ravel())
        self.edges = np.empty((len(mesh.edges), 2), dtype="i")
        mesh.edges.foreach_get("vertices", self.edges.ravel())
        self.faces = [tuple(t.vertices) for t in mesh.loop_triangles]
        lo, hi = self.xyz.min(axis=0), self.xyz.max(axis=0)
        self.centre, self.extent = (lo + hi) / 2, (hi - lo) / 2


class _Surface:
    def __init__(self, mesh, matrix):
        self.xyz = mesh.xyz @ matrix[:, :3].T + matrix[:, 3]
        self.lo, self.hi = self.xyz.min(axis=0), self.xyz.max(axis=0)
        self.edges = mesh.edges
        self.tree = BVHTree.FromPolygons(self.xyz.tolist(), mesh.faces, all_triangles=True)

    @cached_property
    def samples(self):
        # The straight side of a calf has no intermediate vertices. Checking
        # only its end rings misses a calf passing right through the cushion.
        a, b = self.xyz[self.edges.T]
        steps = np.maximum(1, np.ceil(np.linalg.norm(b - a, axis=1) / 0.004).astype(int))
        idx = np.repeat(np.arange(len(steps)), steps - 1)
        if not len(idx):
            return self.xyz
        ends = np.cumsum(steps - 1)
        u = (ends[idx] - np.arange(len(idx))) / steps[idx]
        return np.vstack((self.xyz, a[idx] + (b[idx] - a[idx]) * u[:, None]))

    def depth(self, other):
        # All components are closed with outward winding. Query each solid
        # separately so internal seams between overlapping props cannot hide a hit.
        points = other.samples
        inside = ((points > self.lo) & (points < self.hi)).all(axis=1)
        worst = 0.0
        for p in points[inside].tolist():
            hit, normal, _, distance = self.tree.find_nearest(p)
            if distance > worst and (Vector(p) - hit).dot(normal) < 0:
                worst = distance
        return worst

    def bounds_contain(self, other):
        return (self.lo <= other.lo).all() and (self.hi >= other.hi).all()

    def penetration(self, other):
        # A contained mesh need not cross a single triangle of the outer shell.
        if not (self.tree.overlap(other.tree) or self.bounds_contain(other) or other.bounds_contain(self)):
            return 0.0
        return max(self.depth(other), other.depth(self))


class SeatCheck:
    def __init__(self):
        objects = bpy.context.scene.objects
        names = ["Curly_Torso", "Curly_Belly"]
        for side in "LR":
            names += ["Curly_Leg_" + side, "Curly_FootPad_" + side]
            names += [f"Curly_Toe_{side}_{i}" for i in range(3)]
        if any("Curly_Thigh_" + side in objects for side in "LR"):
            names += ["Curly_Thigh_L", "Curly_Thigh_R"]
        stool = objects["Portrait stool · floor"]
        parts = [o for o in stool.children_recursive if o.type == "MESH" and not o.hide_render]
        if "Upholstered seat" not in {o.name for o in parts}:
            raise ValueError("Missing rolling stool cushion")
        self.split = len(names)
        self.meshes = [_Mesh(objects[k]) for k in names] + [_Mesh(o) for o in parts]
        self.centres = np.array([m.centre for m in self.meshes])
        self.extents = np.array([m.extent for m in self.meshes])
        self.depths = {}

    def sample(self, n):
        # Reject separated pairs using world AABBs, including the rotating casters.
        matrices = np.array([m.ob.matrix_world for m in self.meshes])[:, :3, :]
        axes = matrices[:, :, :3]
        c = matrices[:, :, 3] + np.einsum("ijk,ik->ij", axes, self.centres)
        r = np.einsum("ijk,ik->ij", abs(axes), self.extents)
        k = self.split
        overlap = abs(c[:k, None] - c[k:]) < r[:k, None] + r[k:]
        surfaces = {}
        worst = (0.0, "", "")
        for i, j in np.argwhere(overlap.all(axis=2)):
            j += k
            for p in (i, j):
                if p not in surfaces:
                    surfaces[p] = _Surface(self.meshes[p], matrices[p])
            depth = surfaces[i].penetration(surfaces[j]) * 1000
            worst = max(worst, (depth, self.meshes[i].ob.name, self.meshes[j].ob.name))
        self.depths[n] = worst

    def report(self):
        def example(n):
            depth, actor, part = self.depths[n]
            return dict(frame=n, actor=actor, part=part, depth_mm=round(depth, 3))

        threshold = 2.0
        bad = sorted(n for n, (d, _, _) in self.depths.items() if d > threshold)
        ranges = []
        for _, rows in groupby(enumerate(bad), lambda item: item[1] - item[0]):
            frames = [n for _, n in rows]
            ranges.append([frames[0], frames[-1]])
        peak = max(self.depths, key=lambda n: self.depths[n][0])
        depth = self.depths[peak][0]
        return dict(
            frames=len(self.depths),
            threshold_mm=threshold,
            warning_frames=len(bad),
            max_penetration_mm=round(depth, 3),
            worst=example(peak) if depth else None,
            ranges=ranges,
            examples=[example(n) for n in bad[:5]],
            scope="Lower body and rolling stool basis meshes. Maximum sampled depth in either solid "
            "using vertices and edges at 4 mm spacing or finer. Excludes fur and subdivision.",
        )


if __name__ == "__main__":
    check = SeatCheck()
    scene = bpy.context.scene
    for frame in range(scene.frame_end):
        scene.frame_set(frame + 1)
        check.sample(frame)
    report = json.dumps(check.report(), indent=2)
    if "--" in sys.argv:
        Path(sys.argv[sys.argv.index("--") + 1]).write_text(report)
    print(report)
