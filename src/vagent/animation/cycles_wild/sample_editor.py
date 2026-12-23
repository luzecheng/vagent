"""Bake a scrubbable copy of the native proof. Run with blender -b -P ... -- <project> edit."""

import sys, struct, json
from contextlib import ExitStack
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cinema as c
from kit import *
from editor import install_curves
from selects import indices
from inspect import getsource


def bubble_field(surf, carrier):
    tree = D.node_groups.new("Transfer foam by vertex index", "GeometryNodeTree")
    for io in ("INPUT", "OUTPUT"):
        tree.interface.new_socket(name="Geometry", in_out=io, socket_type="NodeSocketGeometry")
    new = tree.nodes.new
    link = tree.links.new
    source = new("GeometryNodeObjectInfo")
    source.inputs["Object"].default_value = carrier
    store = new("GeometryNodeStoreNamedAttribute")
    store.domain = "POINT"
    store.data_type = "FLOAT"
    store.inputs["Name"].default_value = "breakers"
    read = new("GeometryNodeSampleIndex")
    read.domain = "POINT"
    read.data_type = "FLOAT_VECTOR"
    xyz = new("ShaderNodeSeparateXYZ")
    link(source.outputs["Geometry"], read.inputs["Geometry"])
    link(new("GeometryNodeInputPosition").outputs[0], read.inputs["Value"])
    link(new("GeometryNodeInputIndex").outputs[0], read.inputs["Index"])
    link(read.outputs["Value"], xyz.inputs[0])
    link(xyz.outputs[0], store.inputs["Value"])
    link(new("NodeGroupInput").outputs["Geometry"], store.inputs["Geometry"])
    link(store.outputs["Geometry"], new("NodeGroupOutput").inputs["Geometry"])
    surf.modifiers.new("Foam", "NODES").node_group = tree


def bake():
    seq = indices()
    s = c.scene
    S.frame_end = len(seq)
    cache = c.build / "proof"
    cache.mkdir(exist_ok=True)
    surf = D.objects["Whitewater • front"]
    drops = D.objects["Crest • ballistic drops"]
    foam = mesh("Foam values", np.zeros((len(surf.data.vertices), 3), "f"), [], smooth=False)
    foam.hide_render = True
    foam.hide_set(True)
    shots = {0: "日落", 448: "追蝶", 570: "倾听", 696: "山洪"}
    items = [
        s.cam,
        s.main,
        s.rim,
        s.bounce,
        s.fly,
        s.bank,
        s.grass,
        s.flowers,
        s.disk,
        s.ash.rig,
        s.water.river,
        c.fringe,
        surf,
        drops,
        *s.wings,
        *s.water.logs,
        *s.ash.pupils,
    ]
    items += [m for m in D.objects if m.name.startswith(("Pine", "Pollen", "Sapling", "Sword fern"))]
    values = {}

    def note(m, prop):
        owner = m.id_data
        path = m.path_from_id(prop) if m != owner else prop
        v = getattr(m, prop)
        values.setdefault((owner, path), []).append(tuple(v) if hasattr(v, "__len__") else v)

    # Embed a manual playback helper with the same root-pinned response as the renderer.
    # Do not register any automatic Python startup script.
    for m in s.ash.rig.children_recursive:
        if m.type == "CURVES":
            h = m.data
            arr = np.empty(len(h.points) * 3, "f")
            h.attributes["position"].data.foreach_get("vector", arr)
            h.attributes.new("rest_coat", "FLOAT_VECTOR", "POINT").data.foreach_set("vector", arr)
    c.coat = lambda *a: None
    s.water.spray.hide_viewport = True
    first = seq.index(696)
    outputs = [(surf, "front"), (drops, "spray"), (foam, "foam")]
    with ExitStack() as stack:
        fp = {}
        for m, key in outputs:
            fp[m] = stack.enter_context((cache / (key + ".pc2")).open("wb"))
            fp[m].write(
                struct.pack(
                    "<12siiffi", b"POINTCACHE2", 1, len(m.data.vertices), 0.0, 1.0, len(seq) - first
                )
            )
        for k, i in enumerate(seq):
            if i in shots:
                S.timeline_markers.new(shots[i], frame=k + 1)
            line = c.action(i)
            for m in items:
                note(m, "location")
                note(m, "rotation_euler")
            for m in [s.bank, s.fly, s.ash.rig, s.water.river, surf, drops]:
                note(m, "hide_render")
            for bone in s.ash.controls:
                note(bone, "location")
                note(bone, "rotation_euler")
                note(bone, "scale")
            for h in s.hues:
                note(h, "color")
            for light in [s.main, s.rim, c.skylight, D.objects["Sun through the canopy"]]:
                note(light.data, "energy")
                note(light.data, "color")
            note(s.cam.data, "lens")
            note(s.cam.data.dof, "focus_distance")
            note(s.cam.data.dof, "aperture_fstop")
            note(s.bg.inputs[1], "default_value")
            note(s.water.tint, "default_value")
            tex = D.materials["Silt, foam and sky"].node_tree
            note(next(n for n in tex.nodes if n.type == "VECT_MATH").inputs[1], "default_value")
            if k >= first:
                for m, key in outputs:
                    v = np.empty((len(m.data.vertices), 3), "f")
                    if m == foam:
                        a = np.empty(len(v), "f")
                        surf.data.attributes["breakers"].data.foreach_get("value", a)
                        v.fill(0)
                        v[:, 0] = a
                    else:
                        m.data.vertices.foreach_get("co", v.ravel())
                    v.tofile(fp[m])
            if k % 100 == 0:
                print("CACHE", k, flush=True)
    for m, key in outputs:
        mod = m.modifiers.new("Moving " + key, "MESH_CACHE")
        mod.cache_format = "PC2"
        mod.filepath = "//build/proof/" + key + ".pc2"
        mod.play_mode = "CUSTOM"
        mod.time_mode = "FRAME"
        values[m, mod.path_from_id("eval_frame")] = [max(0, i - first) for i in range(len(seq))]
    for item in [surf, drops, s.water.river]:
        values[item, "hide_viewport"] = list(values[item, "hide_render"])
    bubble_field(surf, foam)
    # Actors are moved below the scene when off camera. Leave their children enabled.
    for m in [s.bank, s.fly, s.ash.rig]:
        for child in m.children_recursive:
            child.hide_render = False
    install_curves(values, list(range(1, len(seq) + 1)))
    load_hair = (
        getsource(c.windcoat.prepare)
        .replace("hair_material(h)", "pass")
        .replace(
            'h.attributes["position"].data.foreach_get', 'h.attributes["rest_coat"].data.foreach_get'
        )
    )
    helper = (
        """import bpy, numpy as np
from math import sin,cos,tau as TAU
from types import SimpleNamespace
"""
        + load_hair
        + """
rig=bpy.data.objects['Ash']
apply=prepare(dict(ash=SimpleNamespace(rig=rig),mum=SimpleNamespace(rig=SimpleNamespace(children_recursive=[]))))
def ash_coat(scene,*args):
    k=scene.frame_current-1
    i=k if k<75 else k+373
    action='drink' if i<75 else 'chase' if i<570 else 'listen' if i<696 else 'surge'
    if i<696:apply(i/30,dict(action=action,world='overcast'))
handlers=bpy.app.handlers.frame_change_post
for h in list(handlers):
    if h.__name__=='ash_coat':handlers.remove(h)
handlers.append(ash_coat)
ash_coat(bpy.context.scene)
"""
    )
    D.texts.new("Play coat.py").write(helper)
    for f in ("cinema", "whitewater", "forest_light", "windcoat", "selects", "cut_native"):
        D.texts.new(f + ".py").write(Path(__file__).with_name(f + ".py").read_text())
    S.render.filepath = "//build/proof/editor/"
    S.render.use_sequencer = False
    S.frame_set(1)
    for area in b.context.screen.areas:
        if area.type == "VIEW_3D":
            area.spaces.active.region_3d.view_perspective = "CAMERA"
            area.spaces.active.overlay.show_overlays = False
    b.ops.wm.save_as_mainfile(
        filepath=str(c.build.parent / "ForestLight.blend"), compress=True, relative_remap=False
    )


bake()
