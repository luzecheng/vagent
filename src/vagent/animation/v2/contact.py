"""Fit the registered comb's actual tip pads to a posed, deforming feather."""
from math import isfinite

import bpy
from mathutils import Euler, Vector
from mathutils.bvhtree import BVHTree


def _tooth_samples(ctx):
    """Support points in the wrist frame, independent of last frame's grip or visibility."""
    socket = ctx["curly"].comb_socket.matrix_basis
    for tooth in ctx["studio"]["comb"].teeth:
        axis = socket @ tooth.matrix_basis
        points = [axis @ vertex.co for vertex in tooth.data.vertices]
        bottom = min(point.z for point in points)
        rim = [p for p in points if p.z <= bottom + 1.e-6]
        centre = sum(rim, Vector()) / len(rim)
        yield centre
        yield from (p.lerp(centre, .12) for p in rim)


def vane_topology(ctx, mesh):
    """Largest connected shell of the versioned feather. Ignore isolated rim-light strands."""
    if 'vane_shell' not in ctx:
        links=[set() for _ in mesh.vertices]
        for edge in mesh.edges:
            a,b=edge.vertices
            links[a].add(b)
            links[b].add(a)
        seen=set()
        largest=set()
        for i in range(len(links)):
            if i in seen:
                continue
            pending=[i]
            group=set()
            while pending:
                v=pending.pop()
                if v not in group:
                    group.add(v)
                    pending.extend(links[v]-group)
            seen.update(group)
            if len(group)>len(largest):
                largest=group
        faces=[p.vertices[:] for p in mesh.polygons if p.vertices[0] in largest]
        ctx['vane_shell']=sorted(largest),faces
    return ctx['vane_shell']


def vane_overlap(ctx):
    """Independent world-space triangle intersections, after the arm has been solved."""
    from .measure import tree
    graph=bpy.context.evaluated_depsgraph_get()
    vane=ctx['pip'].feather.obj.evaluated_get(graph)
    _,faces=vane_topology(ctx,vane.data)
    shell=BVHTree.FromPolygons([vane.matrix_world@v.co for v in vane.data.vertices], faces)
    return sum(bool(shell.overlap(tree(ob,graph))) for ob in ctx['studio']['comb'].teeth)


def press_target(ctx, progress, *, compression_mm=1.05, sweep_mm=39.):
    """Return palm position (metres) and world XYZ Euler angles (radians).

    Call after posing the guest and before solving the photographer's arm.
    Progress is eased stroke travel, independent of the shape-key weights.
    Compression only allows a soft bristle to sink into the vane, never the head.
    """
    if not isfinite(progress) or not 0. <= progress <= 1.:
        raise ValueError("Stroke progress must be in [0,1]")
    if not .1 <= compression_mm <= 1.5 or not 0 <= sweep_mm <= 55:
        raise ValueError("Check comb compression and stroke length in mm")
    bpy.context.view_layer.update()
    graph = bpy.context.evaluated_depsgraph_get()
    vane = ctx["pip"].feather.obj.evaluated_get(graph)
    world = vane.matrix_world
    # Pitch the handle down on approach so the outstretched arm can reach
    # the uppermost fibres. Follow the guest's head tilt through the stroke.
    pitch = -.145 + .163 * progress
    orientation = world.to_quaternion() @ Euler((0., pitch, 0.)).to_quaternion()
    inverse = orientation.inverted().to_matrix()
    mesh_to_comb = inverse @ world.to_3x3()
    points = [mesh_to_comb @ vertex.co for vertex in vane.data.vertices]
    indices, faces = vane_topology(ctx, vane.data)
    crest = max(points[i].z for i in indices)
    # A weighted band prevents lateral pops when one fine barb overtakes its neighbour.
    top = [(v, (.010 + v.z - crest)**2) for v in (points[i] for i in indices) if v.z > crest-.010]
    y = sum(v.y*w for v, w in top) / sum(w for _, w in top)
    x = -.110 + sweep_mm * .001 * progress
    tree = BVHTree.FromPolygons(points, faces)
    tips = list(_tooth_samples(ctx))
    supports = []
    for tip in tips:
        hit = tree.ray_cast((x+tip.x, y+tip.y, crest+.010), (0., 0., -1.))[0]
        if hit is not None:
            supports.append(hit.z - tip.z)
    if not supports:
        raise ValueError("Comb footprint missed the evaluated feather")
    z = max(supports) - compression_mm * .001
    # A separating plane in the moving tool frame protects the scalp even if
    # a pose or character variant extends beyond the nominal crown.
    head = bpy.data.objects["Pip_Head"].evaluated_get(graph)
    rel = inverse @ head.matrix_world.to_3x3()
    offset = inverse @ (head.matrix_world.translation - world.translation)
    head_limit = max((rel @ v.co).z for v in head.data.vertices) + offset.z
    z = max(z, head_limit + .0005 - min(tip.z for tip in tips))
    return world.translation + orientation @ Vector((x, y, z)), tuple(orientation.to_euler("XYZ"))
