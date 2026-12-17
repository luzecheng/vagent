"""Pip's signature feather. Swept vane, tapered barbs and three sculpted poses."""
from math import pi
import numpy as np
from kit import D, make_obj, assign_mat, set_smooth


def path(ctrl, u):
    n = (len(ctrl) - 1) // 3
    i = np.minimum((u*n).astype(int), n-1)
    x = (u*n - i)[:, None]
    a, b, c, d = (np.asarray(ctrl)[3*i+j] for j in range(4))
    return ((1-x)**3*a + 3*(1-x)**2*x*b + 3*(1-x)*x**2*c + x**3*d) * .001


# X and Z, in millimetres relative to Pip's crown. Keep the root buried.
UP = [(0,-5),(-7,27),(-35,64),(-11,109),
      (15,159),(90,148),(85,94),(80,55),(24,53),(27,86),
      (29,105),(53,103),(49,90)]
BENT = [(0,-5),(2,15),(6,45),(47,52),
        (83,57),(109,33),(105,8),(99,-16),(65,-11),(65,6),
        (65,21),(82,23),(80,13)]
DOWN = [(0,-5),(7,10),(31,5),(47,-1),
        (62,-9),(76,-20),(82,-30),(86,-37),(87,-43),(90,-50),
        (90,-54),(92,-60),(91,-67)]


def geometry(ctrl):
    verts, faces = [], []
    def strip(p, r, sides):
        start = len(verts)
        tangent = np.gradient(p, axis=0)
        n = np.stack((-tangent[:,2], np.zeros(len(p)), tangent[:,0]), axis=-1)
        n /= np.maximum(1e-9, np.linalg.norm(n, axis=1, keepdims=True))
        for k in range(len(p)):
            for j in range(sides):
                a = j * 2*pi / sides
                verts.append(p[k] + r[k]*(np.cos(a)*n[k]+[0, .68*np.sin(a), 0]))
                if k:
                    f = start + k*sides+j
                    g = start + k*sides+(j+1)%sides
                    faces.append((f-sides,g-sides,g,f))
        faces.append(tuple(reversed(range(start,start+sides))))
        faces.append(tuple(range(len(verts)-sides,len(verts))))
    u = np.linspace(0,1,101)
    spine = path(ctrl,u)
    p = np.column_stack((spine[:,0], -.006*np.sin(pi*u), spine[:,1]))
    r = np.interp(u,[0,.08,.23,.40,.60,.92,1],[.002,.006,.010,.009,.006,.003,.0002])
    strip(p,r,14)
    # Fine strands sweep out of the vane, with a few catching rim light.
    normal = np.gradient(spine,axis=0)[:,::-1] * [-1,1]
    normal /= np.maximum(1.e-9,np.linalg.norm(normal,axis=1,keepdims=True))
    for i in range(3,63,2):
        side = (-1 if i%4==1 else 1)
        j = np.arange(i,i+8)
        w = np.linspace(0,1,len(j))
        twig = p[j].copy()
        twig[:,[0,2]] += normal[j]*side*r[j,None]*(.52+(.72+.42*np.sin(i*21))*w[:,None])
        twig[:,1] -= r[j]*.23
        strip(twig,.00155*(1.02-w),5)
    return np.array(verts,dtype='f'),faces


class Feather:
    def __init__(self, root, material):
        v, f = geometry(UP)
        mesh = D.meshes.new('Pip • gold vane')
        mesh.from_pydata(v.tolist(), [], f)
        set_smooth(mesh)
        mesh.update()
        self.obj = assign_mat(make_obj('Pip_Curl_Feather',mesh,root),material)
        self.obj.shape_key_add(name='Standing')
        self.keys = []
        for name, profile in [('Yield',BENT),('Smooth',DOWN)]:
            key = self.obj.shape_key_add(name=name)
            key.data.foreach_set('co',geometry(profile)[0].ravel())
            self.keys.append(key)

    def pose(self, amount, whip):
        q = min(1.,max(0.,(1-amount)/.95))
        self.keys[0].value = 2*q*(1-q)
        self.keys[1].value = q*q
        stretch = max(0.,amount-1.)
        self.obj.scale = (1-.18*stretch,1,1+.55*stretch)
        self.obj.rotation_euler = (whip*.36,-.34*stretch + .25*whip,0.)
