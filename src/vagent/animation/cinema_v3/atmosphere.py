"""Deterministic street drizzle, drifting snow and translucent steam in metres."""
from dataclasses import dataclass
from math import cos, pi, sin, tau

import numpy as np


@dataclass(frozen=True)
class _Particle:
    kind: str
    x: float
    y: float
    phase: float
    period: float
    size: float

    def pose(self, seconds):
        # Collapse fully between cycles, including both sides of the shutter
        # at 24 fps, so wrapping never draws a long streak across the lane.
        u = (seconds / self.period + self.phase) % 1.
        fade = min(1., max(0., (min(u, 1-u) * self.period - .055) / .09))
        size = self.size * max(.00001, fade*fade*(3-2*fade))
        drift = seconds * 2.2 + self.x * 3
        if self.kind == "rain":
            pos = (self.x + .064*u, self.y, 1.38 - 1.49*(.7*u + .3*u*u))
            return pos, (0, -.045, 0), (size, size, size*(3 + 2*u))
        if self.kind == "snow":
            pos = (self.x + .17*u + .05*sin(drift), self.y + .037*cos(drift), 1.34 - 1.36*u)
            return pos, (drift, .68*cos(drift), .53*drift), (size, size, .34*size)
        # A puff rises, expands, then dissipates before the next one forms.
        pos = (self.x + .32*u*u + .135*u*sin(drift), self.y, .035 + .65*u**1.27)
        width = size*(.19 + .81*u)*sin(pi*u)**.6
        return pos, (pi/2, -.15 + .28*sin(drift+tau*u), .38), (width, 1.68*width, .01)


def _layout(weather, seed):
    particles = []
    for i, kind in enumerate(("rain", "snow", "smoke")):
        count = weather.get(kind, 0)
        if type(count) is not int or count < 0:
            raise ValueError(f"{kind} must be a nonnegative integer")
        rng = np.random.default_rng([seed, i])
        for j in range(count):
            if kind == "smoke":
                # Three overlapping wisps for each point source along the curb.
                x = -4.3 + (j + .5) * 4.5 / count
                phase, period = rng.random(), rng.uniform(3.2, 4.6)
                for k in range(3):
                    particles.append(_Particle(kind, x, .95+.052*k, phase+k/3,
                                               period, rng.uniform(.31, .44)))
            else:
                period = rng.uniform(.86, 1.32) if kind == "rain" else rng.uniform(3.5, 6.7)
                radius = rng.uniform(.0010, .0018) if kind == "rain" else rng.uniform(.002, .006)
                x = -4.6 + 5.45 * (j + rng.random()) / count
                particles.append(_Particle(kind, x, rng.uniform(.45, 1.08), rng.random(),
                                           period, radius))
    return particles


def _material(bpy, kind):
    mat = bpy.data.materials.new("Lane · " + kind)
    mat.use_nodes = True
    mat.cycles.emission_sampling = "NONE"
    nodes = mat.node_tree.nodes
    link = mat.node_tree.links.new
    nodes.clear()
    output = nodes.new("ShaderNodeOutputMaterial")
    glow = nodes.new("ShaderNodeEmission")
    if kind != "smoke":
        snow = kind == "snow"
        glow.inputs[0].default_value = (.86, .95, 1, 1) if snow else (1, .78, .43, 1)
        glow.inputs[1].default_value = 1.7 if snow else 3.8
        link(glow.outputs[0], output.inputs[0])
        return mat

    # Camera-only additive scattering on soft, noise-masked cards. No volume
    # marches, stochastic alpha or rigid rectangular boundaries in the bokeh.
    # Ignore the zero-thickness mesh's generated Z coordinate.
    plane = nodes.new("ShaderNodeVectorMath")
    plane.operation = "MULTIPLY"
    link(nodes.new("ShaderNodeTexCoord").outputs["Generated"], plane.inputs[0])
    plane.inputs[1].default_value = (1, 1, 0)
    uv = plane.outputs[0]
    center = nodes.new("ShaderNodeVectorMath")
    center.operation = "DISTANCE"
    link(uv, center.inputs[0])
    center.inputs[1].default_value = (.5, .5, 0)
    edge = nodes.new("ShaderNodeMapRange")
    link(center.outputs["Value"], edge.inputs[0])
    edge.interpolation_type = "SMOOTHSTEP"
    edge.inputs[1].default_value = .0
    edge.inputs[2].default_value = .49
    edge.inputs[3].default_value = .12
    edge.inputs[4].default_value = 0
    flow = nodes.new("ShaderNodeVectorMath")
    flow.operation = "ADD"
    link(uv, flow.inputs[0])
    link(nodes.new("ShaderNodeObjectInfo").outputs["Location"], flow.inputs[1])
    noise = nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 3.
    noise.inputs["Detail"].default_value = 2.3
    noise.inputs["Distortion"].default_value = .48
    link(flow.outputs[0], noise.inputs["Vector"])
    wisps = nodes.new("ShaderNodeMapRange")
    link(noise.outputs["Fac"], wisps.inputs[0])
    wisps.inputs[1].default_value = .37
    wisps.inputs[2].default_value = .68
    strength = nodes.new("ShaderNodeMath")
    strength.operation = "MULTIPLY"
    link(edge.outputs[0], strength.inputs[0])
    link(wisps.outputs[0], strength.inputs[1])
    glow.inputs[0].default_value = (1., .91, .76, 1.)
    link(strength.outputs[0], glow.inputs["Strength"])
    add = nodes.new("ShaderNodeAddShader")
    link(glow.outputs[0], add.inputs[0])
    link(nodes.new("ShaderNodeBsdfTransparent").outputs[0], add.inputs[1])
    link(add.outputs[0], output.inputs[0])
    return mat


def _geometry(bpy, kind):
    mesh = bpy.data.meshes.new("Street · " + kind)
    if kind == "smoke":
        mesh.from_pydata([(-1,-1,0), (1,-1,0), (1,1,0), (-1,1,0)], [], [(0,1,2,3)])
    else:
        rim = [(cos(tau*k/8), sin(tau*k/8), -.18) for k in range(8)]
        faces = [(k, (k+1)%8, 8) for k in range(8)] + [((k+1)%8, k, 9) for k in range(8)]
        mesh.from_pydata(rim + [(0,0,1), (0,0,-1)], [], faces)
    mesh.materials.append(_material(bpy, kind))
    return mesh


class _Atmosphere:
    def __init__(self, weather, seed):
        import bpy

        self.particles = _layout(weather, seed)
        self.objects = []
        self.stats = {k: weather.get(k, 0) for k in ("rain", "snow", "smoke")}
        self.stats.update(objects=len(self.particles), seed=seed)
        collection = bpy.data.collections.new("Cinema · Atmosphere")
        bpy.context.scene.collection.children.link(collection)
        models = {}
        for index, particle in enumerate(self.particles):
            kind = particle.kind
            if kind not in models:
                models[kind] = _geometry(bpy, kind)
            obj = bpy.data.objects.new(f"Lane_{kind}_{index:03d}", models[kind])
            obj.visible_shadow = obj.visible_diffuse = obj.visible_glossy = False
            obj.visible_transmission = obj.visible_volume_scatter = False
            collection.objects.link(obj)
            self.objects.append(obj)
        self.pose(0)

    def pose(self, t):
        for particle, obj in zip(self.particles, self.objects):
            obj.location, obj.rotation_euler, obj.scale = particle.pose(t)


def build(weather, seed):
    """Return a keyable rig. All counts default to zero, including steam sources."""
    return _Atmosphere(weather, seed)
