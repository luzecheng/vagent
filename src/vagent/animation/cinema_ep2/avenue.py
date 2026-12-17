"""Rain puddles, a copper trail, loose maple leaves, and a skyline."""
import bpy as b
from mathutils import Vector as V
from math import sin,cos,pi
import numpy as np
from random import Random
from cinema_v3 import lane,water,optics
from cinema_v3.movement import ease as E
from kit import make_sphere as sphere,make_pbr_mat as mat,make_tube_along_points as tube,make_obj
def leaf_mesh(name,m):
    # Fluted edge and central raised vein.
    verts=[];polys=[]
    for j,k in enumerate([.014,.34,.57,.77,.68,1.,.43,.48,.15,.23,.002]):
        u=j/10
        for i in [-1,-.09,.09,1]:
            verts.append((u-.5,k*i*.355,.071*u**2+.028*abs(i)*k+.025*sin(6*u)*i))
        if j:
            for i in range(3):
                a=(j-1)*4+i;polys.append((a,a+1,a+5,a+4))
    data=b.data.meshes.new(name);data.from_pydata(verts,[],polys)
    data.materials.append(m);data.materials.append(b.data.materials['Cam_Brass'])
    for p in data.polygons:p.material_index=(p.index%3==1)
    return data

def build(ctx,cfg):
    rng=Random(cfg['seed'])
    lane.build(cfg['seed'])
    # Continue the avenue past the plaza and add two roof storeys for the crane.
    for src in list(b.data.collections['C3 · Rue de la Lumière'].objects):
        if 'Distant' in src.name:continue
        for dx,dz in [(7.26,0),(-7.26,0),(0,3.68),(7.26,3.68)]:
            if dz and 'studio' not in src.name:continue
            ob=src.copy()
            b.context.scene.collection.objects.link(ob);ob.location+=V((dx,0,dz))
    cam=optics.setup(cfg)
    tree=b.context.scene.world.node_tree
    lightpath=tree.nodes.new('ShaderNodeLightPath')
    mix=tree.nodes.new('ShaderNodeMixRGB')
    mix.inputs[1].default_value=(.65,.79,1.,1.)
    mix.inputs[2].default_value=(.19,1.37,3.1,1.)
    tree.links.new(lightpath.outputs['Is Camera Ray'],mix.inputs[0])
    tree.links.new(mix.outputs[0],tree.nodes['Background'].inputs[0])
    for k,x in enumerate([-.8,1.62]):
        data=b.data.lights.new('Balcony glow','AREA')
        data.energy=98
        data.shape='DISK';data.size=2.
        data.color=(1,.86,.68)
        ob=make_obj('Balcony',data,loc=(x,-1.8,3.72))
        ob.rotation_euler=V((-.36,1,-.67)).to_track_quat('-Z','Y').to_euler()
    pool=water.Water(dict(seed=27,duration=4.,weather=dict(spray=0,rain=0,ripples=1.),
        events=dict(stop=2.4,splash=3),gait=dict(steps=4,stance=.8,stride=.25,lift=.08,lag=.13)),(.64,.09,0))
    pool.packets=[]
    drops=[]
    for at,x,y in [(.52,.50,.54),(1.42,.84,.32),(2.34,.62,.19)]:
        pool.packets.append((at,np.hypot(pool.coords[:,0]-x,pool.coords[:,1]-y),.009))
        for _ in range(18):
            angle=rng.uniform(0,2*pi);v=rng.uniform(.17,.65)
            vel=V((v*cos(angle),v*sin(angle),rng.uniform(.66,1.68)))
            p=V((x+.068*cos(angle),y+.06*sin(angle),.002))
            ob=sphere('Rain gems',b.data.materials['Sunlit beads'],segs=10,rings=6)
            drops.append((ob,at+rng.uniform(0,.053),p,vel,rng.uniform(.003,.01)))
    ctx.update(cam=cam,pool=pool,drops=drops)
    tin=mat('Winding silver','BAE2E4',metallic=.57,coat=.52,emit_hex='E3FBFF',emit_strength=.26)
    points=[(.17+.056*sin(i*.19),.75-i*.015,.002)for i in range(110)]
    ctx['trail']=tube('Who came with Gigi',tin,points,[(.006,.001)]*len(points),segs=6)
    maple=[leaf_mesh('Autumn',mat('Gilt '+x,x,rough=.43,coat=.3)) for x in ('B85414','EA8021','FFBD41','DB4921','C38312','FCD157')]
    ctx['leaves']=[]
    for i in range(175):
        a=rng.random()*pi*2;R=.465*rng.random()**.55
        x=-.967+R*cos(a); y=-.63+.74*R*sin(a)
        z=.006+.092*(1-R/.47)*rng.random()
        ob=make_obj('Pile',rng.choice(maple),loc=(x,y,z),rot=(rng.uniform(-.15,.14),rng.uniform(-.18,.18),a))
        s=rng.uniform(.063,.167)
        ob.scale=(s,s,s)
        if i<48:ctx['leaves'].append((ob,ob.location.copy(),a,rng.uniform(.29,.84),rng.uniform(.1,.65)))
    for i in range(55):
        s=rng.uniform(.05,.16)
        make_obj('Litter',rng.choice(maple),loc=(rng.uniform(-4,2),rng.uniform(.4,1.7),.004),scale=(s,s,s),rot=(0,0,rng.uniform(0,6.28)))
    make_obj('A little higher',maple[2],loc=(.208,-.935,.001),scale=(.246,.164,.052),rot=(0,0,-.09))
    ctx['lastleaf']=make_obj('Feather fall',maple[2],scale=(.104,)*3)
    # Leaf canopy and cloud silhouettes seen above the rooftops.
    cloud=mat('Cloud','FFF9E6',emit_hex='FFEACB',emit_strength=.45)
    for j in range(4):
        for i in range(8):
            sphere('Cumulus',cloud,loc=(j*3.5-5+rng.uniform(-1.27,1.27),14+rng.random(),17.68+1.32*sin(j*4)+rng.uniform(-.19,.19)),
                   scale=(rng.uniform(.35,1.02),.38,rng.uniform(.25,.51)),segs=14,rings=10)
    return cam

def weather(ctx,t,f,bake):
    ctx['trail'].location.z=0 if t<3 else -2
    pool=ctx['pool']
    if f<=95 or not bake:pool.pose(min(4.,t),f,bake)
    for ob,at,p,v,r in ctx['drops']:
        dt=t-at
        if 0<dt<2*v.z/9.81:
            ob.location=p+v*dt+V((0,0,-4.905*dt*dt))
            ob.scale=(r,r,1.44*r)
        else:ob.location=p;ob.scale=(0.,)*3
    for i,(ob,p,a,duration,speed) in enumerate(ctx['leaves']):
        dt=max(0,t-37.63-.045*sin(i))
        u=min(1,dt/duration)
        ob.location=p+V((cos(a)*u*speed,sin(a)*speed*u,.5*9.81*duration**2*u*(1-u)-u*(p.z-.012)))
        ob.rotation_euler=(.07+.6*sin(5*u)*sin(pi*u),sin(3*pi*u),a+u*6)
    q=E(t,38.03,39.52)
    ob=ctx['lastleaf']
    ob.location=(-.49+.115*sin(11*q),-.963,.68-.67*q)
    ob.rotation_euler=(.15+.86*sin(5*q)*sin(pi*q),.54*cos(11*q)*(1-q),q*5.)
    ob.scale=(.113*E(t,37.89,38.12),)*3
