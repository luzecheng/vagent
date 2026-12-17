"""Sun and sky, photographic area lights and a continuous camera dolly. Blender units are metres."""
from math import sin, pi
import bpy as b
from mathutils import Vector as V
from .movement import ease, mix, pulse


def setup(cfg):
    sc=b.context.scene
    sc.world=b.data.worlds.new('June · sunlit lane')
    sc.world.use_nodes=True
    bg=sc.world.node_tree.nodes.get('Background')
    bg.inputs[0].default_value=(.65,.79,1,1)
    bg.inputs[1].default_value=cfg['light']['sky']
    def light(name,kind,loc,target,col,power,radius):
        data=b.data.lights.new(name,kind)
        data.energy=power
        data.color=col
        if kind=='SUN': data.angle=radius
        else: data.shape='DISK';data.size=radius
        if kind=='AREA' and loc[1]>0:
            data.spread=1.43
            data.specular_factor=.18
        obj=b.data.objects.new(name,data)
        sc.collection.objects.link(obj)
        obj.location=loc
        if kind=="AREA" and loc[1]>0: obj.visible_glossy=False
        obj.rotation_euler=(V(target)-V(loc)).to_track_quat('-Z','Y').to_euler()
    light('Sun · 3950 K','SUN',(-4,.57,2.2),(0,0,0),(1,.658,.34),cfg['light']['sun'],.042)
    light('Window bounce','AREA',(0,-2.45,2.14),(-1,0,.12),(.94,.92,1),cfg['light']['fill'],2.35)
    light('Amber rim','AREA',(-2,1.13,1.48),(-.9,0,.4),(1,.61,.285),135,1.24)
    light('Sun on mist','AREA',(-3.64,.98,1.38),(-2.68,0,.43),(1,.64,.36),91,.89)
    light('Rim at the kerb','AREA',(-.43,1.13,1.27),(.2,0,.42),(1,.69,.33),98,.91)
    light('Catchlight','AREA',(.88,-1.16,.88),(.1,0,.46),(.89,.92,1),24,.48)
    cam=b.data.objects.new('Rain · rail',b.data.cameras.new('Cinema · full frame'))
    sc.collection.objects.link(cam)
    cam.data.sensor_fit='HORIZONTAL'
    cam.data.sensor_width=36.
    cam.data.clip_start=.014
    cam.data.dof.use_dof=True
    cam.data.dof.aperture_blades=8
    sc.camera=cam
    return cam


def shoot(cam,t,cfg,actor):
    evt=cfg['events']
    hit,peek=evt['splash'],evt['peek']
    s=ease(t,.05,evt['stop']+.4)
    x=actor['x']
    eye=V((x+mix(1.61,.57,s),mix(-2.19,-2.48,s),.37-.132*s+.012*sin(t*3)))
    target=V((x+.028-.166*s,0,.436-.025*s))
    focus=V((x+.05,-.11,.526))
    lens=cfg['camera']['lens_mm']
    stop=cfg['camera']['aperture']
    # The focal plane moves to the virtual subject behind the reflecting water.
    for u,point,aim,focal,f,ap in [
        (ease(t,hit-1.03,hit+.23),(-.105,-2.18,.24),(-.236,.02,.329),
         (-.485,.09,.078),43,4.5),
        (ease(t,hit+.25,peek-.35),(.47,-1.44,.57),(.483,-.13,-.188),
         (.488,-.08,-.245),53,4.1),
        (ease(t,peek-.14,peek+.73),(.61,-1.84,.275),(.417,-.061,.245),
         (.48,-.137,.26),52,3.95)]:
        eye=eye.lerp(V(point),u)
        target=target.lerp(V(aim),u)
        focus=focus.lerp(V(focal),u)
        lens=mix(lens,f*cfg['camera']['lens_mm']/46.,u)
        stop=mix(stop,ap*cfg['camera']['aperture']/2.4,u)
    back=ease(t,peek+.67,evt['click']+.41)
    eye=eye.lerp(V((.43,-2.28,.336)),back)
    target=target.lerp(V((.104,-.06,.401)),back)
    lens=mix(lens,43,back)
    stop=mix(stop,4.2,back)
    cam.location=eye
    direction=(target-eye).normalized()
    cam.rotation_euler=direction.to_track_quat('-Z','Y').to_euler()
    cam.data.lens=lens
    cam.data.dof.focus_distance=(focus-eye).dot(direction)
    cam.data.dof.aperture_fstop=stop
    return [round(v,4) for v in (*eye,lens,cam.data.dof.focus_distance,stop)]
