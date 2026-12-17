"""Curly's camera tower: five hand-made props and reversible animation in metres."""
from __future__ import annotations

from math import pi, sin
import bpy
from mathutils import Euler, Matrix, Vector
from cinema_v3.lane import _Set, _linear, _surface
from cinema_v3.movement import ease, ring

X = -1.18
# Top first. New supports spring open under the assembled pieces.
# name, thickness, enter, lock, yaw
PARTS = (
    ("Piano stool", .33, 21.05, 21.60, .10),
    ("Folding ladder", .87, 23.00, 23.65, -.055),
    ("Portrait plates", .34, 25.10, 25.55, .14),
    ("Studio lights", .34, 26.12, 26.55, -.11),
    ("Spare lenses", .34, 27.15, 27.55, .045),
)
# Centre at rest, flight duration and final spin for each free object.
FALL = (
    (-1.06, .205, .71, (pi, 0., -.53)),
    (-2.72, .10, .535, (.0, -pi/2, .27)),
    (-1.23, .85, .35, (0., pi/2, -.17)),
    (-1.98, .66, .282, (0., 0., .66)),
    (-.50, .63, .42, (0., pi/2, -.36)),
)


def _wood(label, light, shade):
    mat = _surface("Tower " + label, light, rough=.49)
    tree = mat.node_tree
    create, link = tree.nodes.new, tree.links.new
    uv = create("ShaderNodeTexCoord")
    grain = create("ShaderNodeTexNoise")
    scale = create("ShaderNodeVectorMath")
    scale.operation = "MULTIPLY"
    scale.inputs[1].default_value = (2.2, 8.2, 28.)
    grain.inputs["Scale"].default_value = 3.9
    grain.inputs["Detail"].default_value = 2.4
    grain.inputs["Distortion"].default_value = .25
    color = create("ShaderNodeValToRGB")
    lo, hi = color.color_ramp.elements
    lo.position, hi.position = .28, .66
    lo.color, hi.color = _linear(shade), _linear(light)
    bump = create("ShaderNodeBump")
    bump.inputs["Strength"].default_value = .23
    bump.inputs["Distance"].default_value = .0024
    bsdf = tree.nodes["Principled BSDF"]
    link(uv.outputs["Object"], scale.inputs[0])
    link(scale.outputs[0], grain.inputs["Vector"])
    link(grain.outputs["Fac"], color.inputs["Fac"])
    link(grain.outputs["Fac"], bump.inputs["Height"])
    link(bump.outputs[0], bsdf.inputs["Normal"])
    link(color.outputs["Color"], bsdf.inputs["Base Color"])
    for index, node in enumerate((uv, scale, grain, color, bump)):
        node.location = (-1220 + 213 * index, -280 if node == bump else 125)
    return mat


def _stool(g):
    for z, zz, mat, r in ((.273, .296, "teal", .143), (.296, .307, "brass", .162),
                        (.306, .328, "walnut", .176), (.327, .330, "oak", .168)):
        g.rod(mat, (0,0,z), (0,0,zz), r, n=48)
    for sx in (-1, 1):
        for sy in (-1, 1):
            def point(z):
                w = .124 - z * .093
                return sx * w, sy * w, z
            for lo, hi, r, end, mat in (
                (0., .017, .020, .021, "brass"), (.016, .057, .018, .021, "teal"),
                (.055, .078, .025, .024, "walnut"), (.078, .208, .015, .025, "teal"),
                (.207, .225, .028, .028, "brass"), (.224, .283, .023, .026, "teal")
            ):
                a, b = point(lo), point(hi)
                if lo == 0.:
                    a = (b[0],b[1],0.)
                g.rod(mat, a, b, r, end, n=14)
            g.ball("teal", point(.087), .022, 12, 8)
            if sx > 0:
                g.rod("oak", point(.114), (-.114, .114*sy, .114), .012)
            if sy > 0:
                g.rod("oak", point(.11), (.113*sx, -.113, .11), .012)


def _strut(g, mat, a, b, width, depth):
    direction = Vector(b) - Vector(a)
    tilt = direction.to_track_quat("Z", "Y")
    start = len(g.verts)
    g.block(mat, 0,0,0,width,depth,direction.length)
    center = Vector(a) + direction * .5
    g.verts[start:] = [center + tilt @ Vector(v) for v in g.verts[start:]]


def _ladder(g):
    g.block("oak", 0,0,.850,.442,.336,.040)
    g.block("teal", 0,0,.817,.403,.256,.026)
    for side in (-1, 1):
        for front in (-1, 1):
            x = side * .179
            _strut(g, "maple", (x,.18*front,.012), (x,.044*front,.828), .053, .047)
            g.block("iron", x, .18*front, .02, .062, .062, .04)
            for z in (.22, .54, .765):
                y = front * (.18 - .167*z)
                g.rod("brass", (x-.031,y,z),(x+.031,y,z), .011, n=12)
            g.rod("brass", (x,front*.062,.764),(x,front*.092,.764), .014, n=16)
        g.block("brass", side*.209,0,.824,.019,.174,.055)
        g.rod("teal", (side*.179,-.13,.355),(side*.179,.13,.355), .016)
    g.rod("iron", (-.178,.18-.166*.39,.39),(.178,.18-.166*.39,.39), .010)
    for i in range(5):
        z = .116 + i*.145
        y = -.18 + z*.167
        g.block("oak",0,y,z,.321,.073,.032)
        for side in (-1,1):
            g.rod("brass", (side*.13,y-.031,z), (side*.13,y-.041,z),.007,n=10)
    _strut(g, "walnut", (-.148,.16,.08), (.148,.07,.73), .029, .022)


def _crate(g, i):
    edge = ("walnut", "teal", "walnut")[i]
    g.block("walnut", 0,0,.17,.455,.359,.316)
    for j in range(4):
        mat = ("oak","maple","maple","oak")[(i+j)%4]
        z = .0425 + j * .085
        g.block(mat, 0,0,z,.486,.389,.081)
    for side in (-1,1):
        for y in (-.19,.19):
            g.block(edge, side*.216,y,.17,.052,.042,.34)
            for z in (.038,.302):
                g.rod("brass", (side*.215,y,z), (side*.215,y*1.136,z), .009, n=12)
        for z in (.024,.316):
            g.block(edge, side*.238,0,z,.032,.417,.048)
            g.block("maple" if i==0 else "oak",0,side*.199,z,.386,.027,.048)
            g.block("brass",side*.237,-.191,z,.041,.049,.047)
        g.block("walnut",side*.2435,0,.208,.012,.126,.042)
        g.block("iron",side*.251,0,.214,.011,.118,.011)
    _strut(g, "oak" if i==1 else "maple", (-.18,-.21,.063), (.18,-.21,.277), .024, .047)
    # Enamel medallion with a tiny brass camera on the face of each case.
    for j, (mat, radius) in enumerate((("brass", .077), ("teal", .066))):
        g.rod(mat, (0,-.226,.17),(0,-.24-j*.006,.17), radius, n=36)
    g.block("ivory",0,-.25,.17,.093,.008,.055)
    g.block("ivory",-.019,-.25,.2,.028,.008,.012)
    for j,(mat, radius) in enumerate((("teal",.021),("brass",.013),("iron",.008))):
        g.rod(mat,(0,-.251,.17),(0,-.258-j*.003,.17),radius,n=24)


def setup():
    group = bpy.data.collections.new("Curly · Camera tower")
    bpy.context.scene.collection.children.link(group)
    mats = {
        "oak": _wood("Oak","D59352","A3562F"),
        "maple": _wood("Maple","F1C585","BC7141"),
        "walnut": _wood("Walnut","995433","5B2F21"),
        "iron": _surface("Tower iron", "263335", .38, .68),
        "teal": _surface("Tower enamel", "1D6667", .29, .21),
        "brass": _surface("Tower hinge", "F3B360", .31, .66),
        "ivory": _surface("Tower ivory", "FFF1BC", .39),
    }
    g = _Set(group,mats)
    rig = {"moving": [], "points":[]}
    for i, (name, height, *_) in enumerate(PARTS):
        if i == 0:
            _stool(g)
        elif i == 1:
            _ladder(g)
        else:
            _crate(g,i-2)
        g.verts[:] = [(x,y,z-height*.5) for x,y,z in g.verts]
        rig["points"].append(tuple(Vector(v) for v in g.verts))
        g.commit("Tower · "+name)
        obj = group.objects[-1]
        obj["asset_id"] = "prop.studio_tower." + str(i)
        bevel = obj.modifiers.new("Worn corners", "BEVEL")
        bevel.width, bevel.segments, bevel.use_clamp_overlap = .003, 2, False
        bevel.angle_limit = .66
        bevel.harden_normals = True
        obj.modifiers.new("Normals","WEIGHTED_NORMAL")
        rig["moving"].append(obj)
    pose(rig, 0.)
    return rig


def _flight(obj, points, start, spin, index, t):
    """Launch each prop on its own arc and bounce on its lowest rotated vertex."""
    x,y,duration,final = FALL[index]
    passed = min(1.65, t - 36.)
    u = min(1., passed/duration)
    bounce = max(0., passed-duration)
    overshoot = .032*ring(bounce,0.,3.2,7.)
    phase = u + overshoot
    dest = Vector((x,y,0.))
    initial = spin.to_euler()
    turn = ease(passed, (.17,.13,.13,.09,.15)[index], duration) + overshoot
    if index == 4:
        phase = (1-(1-u)**10) + overshoot
    angles = tuple(a + turn*(b-a) for a,b in zip(initial,final))
    rotation = Euler(angles)
    obj.rotation_euler = rotation
    normal = rotation.to_matrix()[2]
    h = -min(normal.dot(p) for p in points)
    final_normal = Euler(final).to_matrix()[2]
    finish = -min(final_normal.dot(p) for p in points)
    center = start.lerp(dest, phase)
    z = (1-u)*start.z + u*finish + .5*9.81*duration**2*u*(1-u)
    if index == 4:
        z = h
    center.z = max(h,z) + .134*abs(ring(bounce,0.,2.4,6.))
    obj.location = center


def pose(rig, t):
    """Return the centre of the stool top in world space and its pitch in radians."""
    phase = min(t,36.)
    gust = ease(phase,28.35,30.65)
    tilt = gust * (.054*sin((phase-29)*4.3) + .024*sin((phase-29)*6.6))
    tilt += .10*ease(phase,35.37,35.57) + .031*ring(phase,35.4,3.,4.)
    for _, _, _, end, _ in PARTS:
        tilt += .026*ring(phase,end,2.1,5.3)
    pitch = Matrix.Rotation(tilt,3,"Y")
    up = pitch @ Vector((0,0,1))
    if phase <= PARTS[0][2]:
        for obj, (_, _, _, _, yaw) in zip(rig["moving"], PARTS):
            obj.scale = (0.,)*3
            obj.location = (X,0.,0.)
            obj.rotation_euler = (0.,0.,yaw)
        return X,0.,0.,0.
    base = Vector((X,0.,0.))
    first = True
    for i in reversed(range(len(PARTS))):
        obj = rig["moving"][i]
        _, height, enter, end, yaw = PARTS[i]
        s = ease(phase,enter,end) + .093*ring(phase,end,3.2,9.)
        if s <= 1e-6:
            obj.scale = (0.,)*3
            obj.location = (X,0.,0.)
            obj.rotation_euler = (0.,0.,yaw)
            continue
        size = min(1.,s*3)
        obj.scale = (size,size,s)
        spin = pitch @ Matrix.Rotation(yaw,3,"Z")
        if first:
            # Offset the bottommost prop by its true support point as the stack leans.
            axis = spin[2]
            normal = Vector((axis.x*size,axis.y*size,axis.z*s))
            base.z = -min(normal.dot(p) for p in rig["points"][i]) - .5*up.z*height*s
            first = False
        center = base + up * (.5*height*s)
        if t >= 36.:
            _flight(obj,rig["points"][i],center,spin,i,t)
        else:
            obj.rotation_euler = spin.to_euler()
            obj.location = center
        base += up * (height*s)
    return base.x,0.,base.z,tilt
