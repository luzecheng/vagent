"""Wet dressed stone, ray-traced shallow pools and damped surface wave packets."""
from math import pi, sin, cos, sqrt
import numpy as np
import bpy as b
from .movement import walk, clock, flight


def mesh(label,points,faces,mats):
    geo=b.data.meshes.new(label)
    geo.from_pydata(points,[],faces)
    for mat in mats: geo.materials.append(mat)
    ob=b.data.objects.new(label,geo)
    b.context.scene.collection.objects.link(ob)
    return ob


def stone(seed):
    from giant_acorn_cycles.cinema_kit import make_pbr_mat
    rng=np.random.default_rng(seed)
    mats=[make_pbr_mat('Slate '+c,c,rough=.33,coat=.45,coat_rough=.155,
                       noise_scale=22,noise_amp=.55,bump_strength=.52,bump_dist=.004)
          for c in ('766E61','72675F','80746A','655F55','7D7971','8D7967','746F6C')]
    pts,faces,mids=[],[],[]
    for j in range(-9,19):
        y=.162*j
        x=-10+rng.uniform(-.2,.2)
        while x<4:
            w=rng.uniform(.212,.331)
            a=len(pts)
            h=rng.uniform(-.0022,-.0004)
            corners=[(x+.002,y+.002),(x+w-.002,y+.002),(x+w-.002,y+.159),(x+.002,y+.159)]
            for z in (-.06,h):
                pts.extend([(xx+rng.uniform(-.001,.001),yy+rng.uniform(-.001,.001),z) for xx,yy in corners])
            faces.append(tuple(a+k for k in (4,5,6,7)))
            faces.extend((a+k,a+(k+1)%4,a+4+(k+1)%4,a+4+k) for k in range(4))
            mids.extend([rng.integers(len(mats))]*5)
            x+=w
    ob=mesh('Blue limestone · coursed paving',pts,faces,mats)
    ob.data.polygons.foreach_set('material_index',np.array(mids,dtype='i'))
    bevel=ob.modifiers.new('Eroded edges','BEVEL')
    bevel.width=.0036;bevel.segments=2
    mesh('Grout',[(-18,-7,-.009),(7,-7,-.009),(7,18,-.009),(-18,18,-.009)],[(0,1,2,3)],[mats[3]])


class Water:
    def __init__(self,config,contact):
        from giant_acorn_cycles.cinema_kit import make_pbr_mat,make_sphere
        rng=np.random.default_rng(config['seed']+3)
        self.power=config['weather']['ripples']
        stone(config['seed'])
        # Curvilinear shoreline sampled on a regular grid. Discard cells outside.
        x,y=np.meshgrid(np.linspace(-2.12,1.29,245),np.linspace(-1.12,.486,118))
        self.coords=np.column_stack([x.ravel(),y.ravel(),np.zeros(x.size)])
        z=.047*np.sin(x*9+y*5)+.032*np.cos(y*23-x*12)+.015*np.sin(53*x+y*59)
        mask=((x+.32)/1.63)**2+((y+.29)/.681)**2+z < 1.
        mask|=((x+1.48)/.49)**2+((y+.12)/.19)**2+z<1.
        i,j=np.where(mask[:-1,:-1])
        a=i*x.shape[1]+j
        polys=np.column_stack([a,a+1,a+1+x.shape[1],a+x.shape[1]])
        mat=make_pbr_mat('Sky in shallow water','A4B7C3',rough=.013,metallic=.975,coat=.47,coat_rough=.021)
        self.surface=mesh('Pool · capillary waves',self.coords.tolist(),polys.tolist(),[mat])
        self.surface.data.polygons.foreach_set('use_smooth',np.ones(len(polys),dtype=bool))
        self.surface.shape_key_add(name='Level')
        e=clock(config)
        self.events=[]
        for n,t in enumerate(e['steps']):
            x,y,_=walk(t,config)['feet'][n%2]
            if x>-1.68: self.events.append((t,x,y,.003))
        self.events.append((e['splash'],contact[0],contact[1],.012))
        self.packets=[(at,np.hypot(self.coords[:,0]-xx,self.coords[:,1]-yy),power)
                      for at,xx,yy,power in self.events]
        self.packets+=[(at,np.hypot(self.coords[:,0]-rng.uniform(-1.38,.7),
                                      self.coords[:,1]-rng.uniform(-.65,-.05)),.001)
                       for at in np.arange(.3,config['duration'],.44) if config['weather']['rain']]
        water=make_pbr_mat('Sunlit beads','AAD5DE',metallic=.44,rough=.06,coat=.78,
                           coat_rough=.02,emit=.35,emit_hex='CBEFFF')
        self.spray=[]
        for at,x,y,h in self.events:
            big=h>.01
            for i in range(config['weather']['spray'] if big else min(5,config['weather']['spray'])):
                phi=rng.uniform(0,2*pi)
                size=rng.uniform(.0025,.009) if big else rng.uniform(.0017,.0045)
                v=rng.uniform(.18,.93)
                speed=(v*cos(phi),v*sin(phi),rng.uniform(1.02,2.88) if big else rng.uniform(.43,1.08))
                origin=(x+.06*cos(phi),y+.059*sin(phi),.004)
                obj=make_sphere('Spray',water,loc=(x,y,-2),segs=8,rings=6)
                self.spray.append((obj,at+rng.uniform(0,.057),origin,speed,size))
        self.objects=[s[0] for s in self.spray]
        self.times=[]

    def pose(self,t,frame,bake):
        z=self.coords[:,2]
        z.fill(.00035)
        for at,r,amp in self.packets:
            age=t-at
            if not 0<age<1.4: continue
            dist=r-.74*age
            z+=self.power*amp*np.sin(95*dist)*np.exp(-2.5*age-(dist/.091)**2)*min(1,age*30)
        if bake:
            # Sparse relative keys retain exact ripples in the stand-alone .blend.
            key=self.surface.shape_key_add(name=f'Ripple {frame:03}',from_mix=False)
            key.data.foreach_set('co',self.coords.astype('f').ravel())
            for idx,value in ((frame-1,0.),(frame,1.),(frame+1,0.)):
                key.value=value;key.keyframe_insert('value',frame=idx)
        else:
            self.surface.data.shape_keys.key_blocks[0].data.foreach_set('co',self.coords.astype('f').ravel())
            self.surface.data.vertices.foreach_set('co',self.coords.astype('f').ravel())
            self.surface.data.update()
        for ob,at,o,v,r in self.spray:
            age=t-at
            if 0<=age<=2*v[2]/9.81:
                ob.location=flight(o,v,age)
                ob.scale=(r,r,1.65*r)
            else:
                ob.location=o
                ob.scale=(.000001,)*3
