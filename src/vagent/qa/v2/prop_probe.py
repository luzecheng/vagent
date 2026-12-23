"""Blender-only, read-only world-space measurements for prop preflight.

Run via Blender --disable-autoexec -P prop_probe.py -- request.json response.json.
The request names object-local marks. It supplies no expected poses or verdicts.
"""
import json
import math
from pathlib import Path
import sys

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector
from mathutils.bvhtree import BVHTree


def collections(layer):
    """Follow enabled collection paths, including multiply linked meshes."""
    if layer.exclude or layer.holdout or layer.indirect_only or layer.collection.hide_render:
        return
    yield layer.collection
    for child in layer.children:
        yield from collections(child)


def resolve(scene, spec):
    obj = scene.objects.get(spec["object"])
    if obj is None:
        raise ValueError("missing object")
    if spec.get("mesh"):
        witness = scene.objects.get(spec["mesh"])
        if witness is None or witness.type != "MESH":
            raise ValueError("missing witness mesh")
        node = witness
        while node is not None and node != obj:
            node = node.parent
        if node is None:
            raise ValueError("witness mesh does not belong to object")
        meshes = [witness]
    else:
        meshes = [o for o in (obj, *obj.children_recursive)
                  if o.type == "MESH" and o.name in scene.objects]
    if not meshes:
        raise ValueError("no mesh for this object")
    point, axis = Vector(spec["point"]), Vector(spec["axis"])
    if (len(point) != 3 or len(axis) != 3 or not all(map(math.isfinite, (*point, *axis)))
            or not axis.length):
        raise ValueError("invalid local mark")
    return obj, point, axis, meshes


def enabled(mesh, active, depsgraph):
    if mesh.hide_render or not mesh.visible_camera or active.isdisjoint(mesh.users_collection):
        return False
    evaluated = mesh.evaluated_get(depsgraph)
    return bool(evaluated.data.polygons and all(s > 1e-8 for s in evaluated.matrix_world.to_scale()))


def measure(scene, camera, active, depsgraph, binding):
    obj, point, local_axis, meshes = binding
    matrix = obj.evaluated_get(depsgraph).matrix_world
    position = matrix @ point
    axis = matrix.to_3x3() @ local_axis
    if not all(map(math.isfinite, (*position, *matrix.translation, *axis))):
        raise ValueError("invalid world transform")
    # A collapsed scale has no unit axis. Report the disabled state even then.
    live = (not obj.hide_render and all(s > 1e-8 for s in matrix.to_scale())
            and any(enabled(m, active, depsgraph) for m in meshes))
    x, y, depth = world_to_camera_view(scene, camera, position)
    in_frame = (0 <= x <= 1 and 0 <= y <= 1
                and camera.data.clip_start <= depth <= camera.data.clip_end)
    return dict(position=list(position), origin=list(matrix.translation),
                axis=list(axis.normalized()), enabled=live, in_frame=in_frame)


def world_tree(obj, depsgraph):
    """Triangulate the evaluated mesh in the same world space as its partner."""
    evaluated = obj.evaluated_get(depsgraph)
    mesh = evaluated.data
    matrix = evaluated.matrix_world
    mesh.calc_loop_triangles()
    if not mesh.loop_triangles:
        raise ValueError("empty witness surface")
    vertices = [matrix @ v.co for v in mesh.vertices]
    if not all(math.isfinite(c) for v in vertices for c in v):
        raise ValueError("non-finite mesh coordinates")
    return BVHTree.FromPolygons(vertices, [tuple(t.vertices) for t in mesh.loop_triangles],
                                all_triangles=True)


def contact_samples(request, frame, bindings, marks, errors, depsgraph):
    """Surface intersections only. No test of penetration depth or containment."""
    contacts, trees = {}, {}
    for rule in request.get("contacts", []):
        if not rule["start"] <= frame < rule["stop"]:
            continue
        prop, hand = rule["prop"], rule["hand"]
        pair = contacts.setdefault(prop, {})
        if hand in pair:
            continue
        pair[hand] = None
        try:
            for key in (prop, hand):
                if not marks.get(key) or not marks[key]["enabled"]:
                    raise ValueError(f"missing or disabled mark {key}")
                if not request["marks"][key].get("mesh"):
                    raise ValueError(f"explicit witness mesh required for {key}")
                if key not in trees:
                    trees[key] = world_tree(bindings[key][3][0], depsgraph)
            if bindings[prop][3][0] == bindings[hand][3][0]:
                raise ValueError("contact requires distinct meshes")
            pair[hand] = bool(trees[prop].overlap(trees[hand]))
        except (RuntimeError, ValueError, ReferenceError, TypeError) as exc:
            errors[f"contact:{prop}:{hand}"] = str(exc)[:120]
    return contacts


def probe(request):
    scene = bpy.context.scene
    fps = scene.render.fps / scene.render.fps_base
    frames = scene.frame_end - scene.frame_start + 1
    if (scene.frame_start != 1 or frames != request["frames"]
            or not math.isclose(fps, request["fps"], rel_tol=1e-6)):
        raise ValueError(f"Scene clock mismatch: {fps} fps, frames {scene.frame_start}–{scene.frame_end}")
    indices = request["indices"]
    if not indices or any(type(i) is not int or not 0 <= i < frames for i in indices):
        raise ValueError("Expected zero-based frame indices within the scene")
    for rule in request.get("contacts", []):
        if (type(rule["start"]) is not int or type(rule["stop"]) is not int
                or not 0 <= rule["start"] < rule["stop"] <= frames):
            raise ValueError("Expected a half-open contact interval within the scene")
    bindings, missing = {}, {}
    for key, spec in request["marks"].items():
        try:
            bindings[key] = resolve(scene, spec)
        except (KeyError, TypeError, ValueError) as exc:
            missing[key] = str(exc)

    samples = []
    for i in indices:
        scene.frame_set(i + 1)
        depsgraph = bpy.context.evaluated_depsgraph_get()
        if scene.camera is None:
            raise ValueError("Missing active camera")
        camera = scene.camera.evaluated_get(depsgraph)
        active = {c for layer in scene.view_layers if layer.use for c in collections(layer.layer_collection)}
        marks, errors = dict.fromkeys(request["marks"]), missing.copy()
        for key, binding in bindings.items():
            try:
                marks[key] = measure(scene, camera, active, depsgraph, binding)
            except (RuntimeError, ValueError, ReferenceError, TypeError) as exc:
                errors[key] = str(exc)[:120]
        row = dict(frame=i, marks=marks, errors=errors)
        if "contacts" in request:
            row["contacts"] = contact_samples(request, i, bindings, marks, errors, depsgraph)
        samples.append(row)
    return dict(fps=fps, frames=frames, samples=samples)


if __name__ == "__main__":
    source, target = map(Path, sys.argv[sys.argv.index("--") + 1:])
    result = probe(json.loads(source.read_bytes()))
    with target.open("x", encoding="utf8") as out:
        json.dump(result, out, ensure_ascii=False, allow_nan=False)
