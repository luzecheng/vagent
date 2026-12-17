"""Plant each pad in world space while the parent's hips move. Blender only."""
from mathutils import Euler, Vector
from math import pi,sin

from .physics import progress
import bpy


def plant(role,actor,frame,steps):
    """Evaluate one or more turns or steps, with independent left and right swing phases.

    Each item supplies the two rooted transforms [x,y,z,yaw] in metres and radians
    and per-foot lift/plant frames. In support phase the sole's world transform
    stays fixed even while the root rotates. No previous-frame state is needed.
    """
    duck=role=='duck'
    if not steps:return {}
    bpy.context.view_layer.update()
    height={}
    for side,sign in [('L',-1.),('R',1.)]:
        ob=bpy.data.objects[('Pip' if duck else 'Curly')+'_Foot_'+side]
        local=Vector((sign*(.042 if duck else .064),-.008 if duck else -.018,0.))
        def transform(p):
            rot=Euler((0,0,p[3]))
            return Vector(p[:3])+rot.to_matrix()@local,p[3]+(.14*sign if duck else 0.)
        base,yaw=transform(steps[0]['from'])
        air=0.
        for step in steps:
            a,z=step[side]
            if frame<a:break
            u=progress(frame,a,z)
            start,r0=transform(step['from'])
            end,r1=transform(step['to'])
            base=start.lerp(end,u)
            yaw=r0+((r1-r0+pi)%(2*pi)-pi)*u
            air=step['height']*sin(pi*(frame-a)/(z-a)) if frame<z else 0.
        base.z+=air
        ob.location=ob.parent.matrix_world.inverted()@base
        ob.rotation_euler=(0.,0.,yaw-actor.root.rotation_euler.z)
        height[side]=air
    return height
