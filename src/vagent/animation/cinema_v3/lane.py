"""Modular sandstone shopfront, distant alley and planting for Blender.

Geometry is batched by set piece, with shared materials and no external textures.
The pavement, world and lighting are supplied by the shot. X is the travel axis,
+Y is away from the camera, and Z=0 is the walking surface.
"""
from __future__ import annotations

import math
import random
from math import cos, pi, sin, tau

import bpy
from mathutils import Vector


def _linear(hexcode):
    return tuple((int(hexcode[i:i + 2], 16) / 255) ** 2.2 for i in (0, 2, 4)) + (1.,)


def _surface(label, color, rough=.62, metal=0., glow=0., grain=0):
    mat = bpy.data.materials.new("Lane · " + label)
    mat.use_nodes = True
    mat.diffuse_color = _linear(color)
    nt = mat.node_tree
    shaders = nt.nodes.get("Principled BSDF")
    shaders.inputs["Base Color"].default_value = mat.diffuse_color
    shaders.inputs["Metallic"].default_value = metal
    shaders.inputs["Roughness"].default_value = rough
    if glow:
        shaders.inputs["Emission Color"].default_value = mat.diffuse_color
        shaders.inputs["Emission Strength"].default_value = glow
        # Decorative filament highlights, not additional sampled scene lights.
        if hasattr(mat.cycles, "emission_sampling"):
            mat.cycles.emission_sampling = "NONE"
    if grain:
        uv = nt.nodes.new("ShaderNodeTexCoord")
        tex = nt.nodes.new("ShaderNodeTexNoise")
        bump = nt.nodes.new("ShaderNodeBump")
        uv.location, tex.location, bump.location = (-870, 100), (-640, 100), (-340, 100)
        tex.inputs["Scale"].default_value = grain
        tex.inputs["Detail"].default_value = 3.
        bump.inputs["Distance"].default_value = .006
        bump.inputs["Strength"].default_value = .32
        nt.links.new(uv.outputs["Object"], tex.inputs["Vector"])
        nt.links.new(tex.outputs["Fac"], bump.inputs["Height"])
        nt.links.new(bump.outputs["Normal"], shaders.inputs["Normal"])
    return mat


def _palette():
    return {
        "limestone": _surface("Sandstone", "CBA882", grain=34),
        "blond": _surface("Honey stone", "E0C29B", grain=34),
        "salt": _surface("Cream stone", "E4D1AE", grain=30),
        "mortar": _surface("Mortar", "967B60", grain=50),
        "slate": _surface("Granite", "706455", grain=33),
        "timber": _surface("Chestnut", "713E24", .42, grain=45),
        "bark": _surface("Plane bark", "503422", grain=45),
        "teal": _surface("Enamel", "184449", .32, .15),
        "sage": _surface("Beading", "386265", .34, .12),
        "iron": _surface("Wrought iron", "212D31", .42, .54),
        "gold": _surface("Antique brass", "DB984D", .28, .74),
        "ivory": _surface("Gilt lettering", "FFDA8A", .34, .45, .25),
        "window": _surface("Sky reflected in glass", "496B7C", .14, .3, .15),
        "dark": _surface("Tinted glass", "1D3239", .16, .4, .1),
        "inner": _surface("Honey interior", "AA6336", .5, glow=.24),
        "opal": _surface("Opaline bulbs", "FFB456", .25, glow=7.5),
        "filament": _surface("Filaments", "FFDB94", .32, glow=13.),
        "pot": _surface("Terracotta", "B05B35", grain=55),
        "rose": _surface("Geraniums", "FC6651", glow=.14),
        "milk": _surface("Daisies", "FFF0B0", glow=.21),
        "bud": _surface("New growth", "A2B744", glow=.1),
        "fern": _surface("Fern", "558536", glow=.08),
        "leaf": _surface("Laurel", "305B33", glow=.06),
    }


class _Set:
    """Batch disconnected hard surfaces and botanical shapes into one mesh."""
    def __init__(self, collection, materials):
        self.collection = collection
        self.materials = materials
        self.verts, self.faces, self.tags = [], [], []
        self.n_faces = 0

    def shape(self, mat, points, polys):
        start = len(self.verts)
        self.verts.extend(points)
        for face in polys:
            self.faces.append(tuple(start + i for i in face))
            self.tags.append(mat)

    def commit(self, name):
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(self.verts, [], self.faces)
        slots = {key: i for i, key in enumerate(dict.fromkeys(self.tags))}
        for key in slots:
            mesh.materials.append(self.materials[key])
        mesh.polygons.foreach_set("material_index", [slots[k] for k in self.tags])
        mesh.update()
        obj = bpy.data.objects.new(name, mesh)
        self.collection.objects.link(obj)
        self.n_faces += len(self.faces)
        self.verts.clear()
        self.tags.clear()
        self.faces.clear()

    def block(self, mat, x, y, z, w, d, h):
        points = [(x+i*w/2, y+j*d/2, z+k*h/2) for k in (-1, 1)
                  for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        self.shape(mat, points, ((0,3,2,1), (4,5,6,7), (0,1,5,4),
                                 (1,2,6,5), (2,3,7,6), (3,0,4,7)))

    def rod(self, mat, a, b, r, top=None, n=8):
        ax = (Vector(b) - Vector(a)).normalized()
        u = ax.orthogonal().normalized()
        v = ax.cross(u)
        ring = [u*cos(tau*i/n) + v*sin(tau*i/n) for i in range(n)]
        pts = [Vector(p) + e*s for p, s in ((a, r), (b, r if top is None else top)) for e in ring]
        self.shape(mat, pts, [range(n-1, -1, -1), range(n, 2*n)] +
                   [(i, (i+1)%n, n+(i+1)%n, n+i) for i in range(n)])

    def ball(self, mat, center, radius, n=8, rings=5):
        c = Vector(center)
        pts = [c + Vector((0., 0., -radius))]
        for j in range(1, rings):
            alt = pi*(j/rings - .5)
            pts.extend(c + radius*Vector((cos(alt)*cos(i*tau/n), cos(alt)*sin(i*tau/n), sin(alt)))
                       for i in range(n))
        pts.append(c + Vector((0., 0., radius)))
        faces = []
        for i in range(n):
            a, b = i+1, (i+1)%n+1
            faces.append((b, a, 0))
            for j in range(rings-2):
                faces.append((a, b, b+n, a+n))
                a, b = a+n, b+n
            faces.append((a, b, len(pts)-1))
        self.shape(mat, pts, faces)

    def arch(self, mat, x, y, z, r, width, n=20):
        for i in range(n):
            a, b = i*pi/n, (i+1)*pi/n
            self.shape(mat, [(x+cos(t)*radius, y, z+sin(t)*radius)
                             for t, radius in ((a,r), (a,r+width), (b,r+width), (b,r))
                             if radius or t == a], [(0,1,2,3) if r else (0,1,2)])


def _sconce(g, x, y, z):
    g.block("iron", x, y, z-.11, .06, .07, .17)
    g.rod("gold", (x, y, z-.16), (x, y-.12, z-.16), .014)
    g.rod("gold", (x, y-.12, z-.16), (x, y-.12, z-.05), .013, .032)
    g.ball("opal", (x, y-.12, z), .065, 12, 8)
    g.rod("iron", (x, y-.12, z+.049), (x, y-.12, z+.079), .056, .018, 12)
    g.ball("gold", (x, y-.12, z+.087), .011)


def _emblem(g, x, y, z):
    """Backlit camera pictogram inside an enamel and brass medallion."""
    g.rod("iron", (x, 2.13, z+.32), (x, y-.05, z+.32), .018)
    g.rod("gold", (x, y+.02, z+.32), (x, y+.02, z+.16), .012)
    g.rod("iron", (x, 2.10, z+.1), (x, 1.72, z+.32), .012)
    for i, (m, r) in enumerate((("gold", .199), ("teal", .186), ("ivory", .16), ("teal", .154))):
        g.rod(m, (x, y+.04, z), (x, y-i*.006, z), r, n=40)
    g.block("ivory", x, y-.027, z-.013, .212, .01, .133)
    g.block("ivory", x-.019, y-.026, z+.06, .077, .01, .038)
    g.rod("teal", (x, y-.03, z-.012), (x, y-.037, z-.012), .059, n=24)
    g.rod("ivory", (x, y-.037, z-.012), (x, y-.044, z-.012), .039, n=24)


def _boutique(g, x, door=False):
    """Tall fanlight, reflected panes and raised timber panels."""
    half = .45
    g.block("teal", x, 2.214, .94, 1.109, .162, 1.88)
    g.block("timber", x, 2.124, .79, .94, .024, 1.42)
    g.arch("dark", x, 2.102, 1.23, 0., half)
    g.arch("sage", x, 2.086, 1.23, half, .046)
    g.arch("gold", x, 2.082, 1.23, half-.009, .01)
    for i in range(1, 6):
        t = i*pi/6
        g.rod("gold", (x, 2.091, 1.23), (x+cos(t)*half, 2.091, 1.23+sin(t)*half), .007)
    g.arch("sage", x, 2.075, 1.23, 0., .109)
    for side in (-1, 1):
        post = x+side*.478
        g.block("sage", post, 2.104, .66, .049, .099, 1.32)
        g.block("gold", post-side*.025, 2.073, .68, .01, .045, 1.13)
        for h, w in ((.11, .095), (.18, .077), (1.21, .065), (1.26, .084)):
            g.block("teal", post, 2.086, h, w, .122, .065)
        g.block("teal", x+side*.23, 2.096, .254, .428, .056, .345)
        g.block("sage", x+side*.23, 2.059, .254, .374, .022, .291)
        g.block("teal", x+side*.23, 2.045, .254, .344, .025, .261)
    for j in range(3):
        px = x+(j-1)*.303
        for k in range(2):
            g.block("dark" if door or not k else "window", px, 2.100, .627+.394*k, .30, .015, .387)
        g.block("teal", px-.151, 2.073, .83, .022, .055, .805)
        g.block("gold", px-.139, 2.056, .83, .006, .012, .801)
        if not door:
            g.rod("gold", (px, 2.043, .968), (px, 2.043, 1.245), .004)
            g.rod("inner", (px, 2.043, .955), (px, 2.043, 1.032), .084, .023)
            g.ball("filament", (px, 2.043, .945), .027)
    for h, d, height, mat in ((.063,.3,.122,"slate"), (.425,.197,.044,"sage"),
                               (.452,.178,.011,"gold"), (.822,.103,.023,"teal"),
                               (1.231,.139,.035,"sage"), (1.842,.24,.086,"teal"),
                               (1.80,.25,.013,"gold"), (1.91,.27,.042,"salt")):
        g.block(mat, x, 2.09, h, 1.088 if h != .822 else .933, d, height)
    if door:
        g.block("gold", x+.344, 2.025, .598, .038, .044, .178)
        g.ball("gold", (x+.344, 1.981, .607), .039)


def _foliage(g, rnd, center, rx, ry, rz, count, size, flowers=False):
    """Individual folded leaves, allowing the key light through the canopy."""
    for i in range(count):
        a = rnd.uniform(0, tau)
        h = rnd.uniform(-1., 1.)
        u = rnd.uniform(.42, 1.) * math.sqrt(1.-h*h)
        base = Vector(center) + Vector((u*cos(a)*rx, u*sin(a)*ry, h*rz))
        length = size*rnd.uniform(.52, 1.25)
        width = length*rnd.uniform(.19, .38)
        mid = base + length*Vector((.54*cos(a), .54*sin(a), .31))
        end = base + length*Vector((cos(a), sin(a), rnd.uniform(-.47,.44)))
        span = width*Vector((-sin(a),cos(a),rnd.uniform(-.35,.35)))
        shade = rnd.choice(("leaf","leaf","fern","fern","bud") if h < .3 else ("fern","bud","bud"))
        g.shape(shade, [base, mid-span, end, mid+span, mid],
                [(0,1,4),(1,2,4),(2,3,4),(3,0,4)])
        if flowers and i%11 == 0 and h > -.18:
            g.ball(rnd.choice(("milk","rose")), end, .023, 6, 3)


def _planter(g, rnd, x, y, s):
    def band(mat, a, b, r, R):
        g.rod(mat, (x,y,a*s), (x,y,b*s), r*s, R*s, 14)
    band("pot",0,.249,.11,.167)
    band("pot",.211,.256,.184,.184)
    band("slate",.256,.26,.15,.15)
    band("blond",.182,.192,.16,.165)
    _foliage(g, rnd, (x,y,.314*s), .14*s, .14*s, .126*s, 183, .104*s, True)


def _tree(g, rnd, x, y, s):
    base = Vector((x,y,0))
    trunk = base + Vector((-.086,0,.95))*s
    g.rod("bark", base, trunk, .099*s,.059*s,12)
    g.rod("bark", base, base+Vector((-.018,0,.207))*s, .158*s,.079*s,10)
    for j in range(8):
        a = tau*j/8
        pos = trunk + s*Vector((.52*cos(a), .196*sin(a), .38+rnd.uniform(.12,.78)))
        g.rod("bark", trunk, pos, .046*s,.012*s)
        _foliage(g, rnd, pos, .34*s, .182*s, .29*s, 185, .13*s)


def build(seed=27):
    """Build a sunny street without modifying the scene's camera or lights."""
    rnd = random.Random(seed)
    collection = bpy.data.collections.new("C3 · Rue de la Lumière")
    bpy.context.scene.collection.children.link(collection)
    g = _Set(collection, _palette())
    g.block("mortar", -1.74, 2.49, 1.85, 7.50, .32, 3.7)
    for row in range(18):
        for j in range(15):
            x = -5.22+j*.502 + (row%2)*.143
            g.block(rnd.choice(("limestone","limestone","blond","salt")), x, 2.31,
                    .102+row*.205, .496, rnd.uniform(.088,.117), .201)
    for j in range(20):
        g.block("slate" if j%3 else "mortar", -5.286+j*.37, 2.019, .05, .368, .61, .10)
    g.block("blond", -1.76, 1.712, .08, 7.39,.045,.042)
    for x in (-5.373, -3.922, -2.468, -1.019, .43, 1.88):
        g.block("blond", x, 2.188, 1.02, .212, .171, 2.04)
        for h in (.16,.238,1.685,1.771):
            g.block("salt", x, 2.168,h,.263,.265,.073)
        _sconce(g,x,2.002,1.15)
    for j in range(5):
        x = -4.65 + 1.45*j
        _boutique(g,x,j in (1,4))
        for h in (2.55,3.14):
            g.block("window",x,2.239,h,.747,.105,.548)
            g.block("salt",x,2.194,h-.285,.89,.184,.064)
            g.block("blond",x,2.166,h,.025,.05,.55)
    _emblem(g,-3.23,1.501,1.054)
    for x in (-5.16,-.739):
        g.rod("iron",(x,2.001,.11),(x,2.001,3.59),.031)
        for i in range(6):
            g.rod("gold",(x,2.001,.29+i*.5),(x,2.001,.323+i*.5),.038)
    g.commit("Street · Portrait studio")

    for x, y, scale in ((-4.12,1.538,.96), (-3.846,1.39,.59), (-2.45,1.462,1.1),
                        (-.941,1.432,.91), (.286,1.515,1.15)):
        _planter(g,rnd,x,y,scale)
    g.commit("Street · Window garden")
    for x, y, scale in ((-5.458,1.561,1.07), (-1.563,1.524,1.16), (-7.13,3.23,1.25)):
        _tree(g,rnd,x,y,scale)
    g.commit("Street · Plane trees")

    for j in range(9):
        x = -16.0 + 1.735*j
        y = rnd.uniform(6.45,7.44)
        height = rnd.uniform(3.1,4.35)
        g.block(rnd.choice(("blond","limestone","salt","mortar")), x,y,height/2,1.752,1.,height)
        g.block("slate",x,y-.51,height-.12,1.79,.24,.13)
        for side in (-1,1):
            k = x+.413*side
            g.block(rnd.choice(("timber","teal","sage")), k,y-.536,.608,.755,.111,1.215)
            for h in (.675,1.86,2.855):
                g.block(rnd.choice(("dark","inner","window")),k,y-.621,h,.519,.097,.748)
                g.block("blond",k,y-.677,h-.408,.671,.139,.072)
                g.block("sage",k,y-.676,h,.037,.067,.812)
            g.ball("opal",(k,y-.729,.902),.052)
    for x,y in ((-6.754,2.251),(-9.624,3.528),(-11.081,5.144)):
        g.rod("iron",(x,y,0),(x,y,1.108),.044,.026,12)
        g.rod("iron",(x,y,0),(x,y,.291),.086,.051,12)
        g.ball("opal",(x,y,1.182),.103,12,8)
        g.rod("iron",(x,y,1.249),(x,y,1.287),.112,.029,12)
        g.ball("gold",(x,y,1.301),.022)
    g.commit("Street · Distant façades")
    return {"collection":collection.name,"objects":len(collection.objects),
            "faces":g.n_faces,"materials":len(g.materials),"seed":seed}
