"""Blender readback for this specific study. Run at the VAgent root, after finishing."""
from pathlib import Path
import json, sys, runpy
from mathutils import Vector as V
sys.path.insert(0,str(Path.cwd()/'src'))
from vagent.qa.motion import digest, record, part_delta, socket_errors, front_clearance, support_errors

base=Path(__file__).resolve().parent
board=json.loads((base/'animation.json').read_bytes())
plan=json.loads((base/'motion_plan.json').read_bytes())
movie=base/board['movie']
if digest(movie)!=json.loads((base/'check.json').read_bytes())['sha256']:
    raise ValueError("Movie differs from the verified edit")
sys.argv=['blender','--','test','960']
scene=runpy.run_path(str(base/'spring.py'))
def stage(p):
    return V(scene['xyz'](p))
def pts(obj):
    return [stage(obj.matrix_world @ p.co.xyz) for p in obj.data.splines[0].points]
N=plan['frames']
signals={c['id']:{k:[None]*N for k in c['metrics']} for c in plan['checks']}
net,ladder,hook=[signals[id] for id in ('net','ladder','hook')]
contacts={round(24*(2.78+1.21*i/7)):i for i in range(1,8)}
for n in range(N):
    scene['pose'](n)
    obs={o.name:o for o in scene['active'] if not o.hide_render}
    rod=pts(obs['spring cane'])
    edge=pts(obs['E5Ch.bag.rim'])
    mount=pts(obs['E5Ch.fan.hook'])
    net['joint_gap'][n]=(rod[0]-edge[12]).length
    if n < 129:
        values=socket_errors(rod[-1],rod[0],edge[12],edge[0]-edge[12],
                             rest_length=(196**2+104**2+36**2)**.5,rest_angle=scene['BETA'])
        for name,value in values.items(): net[name][n]=value
    if 60<=n<67:
        tread=obs['steps.5']
        outward=tread.matrix_world.to_quaternion() @ V((0,-1,0))
        actors=[scene['ctx']['curly'].root]+[scene['ctx']['_hero_obj']['Curly_Foot_'+s] for s in 'LR']
        ladder['front_clearance'][n]=front_clearance(
            [o.matrix_world.translation for o in actors],tread.matrix_world.translation,
            outward,margin=38/500)*500
    if n in contacts:
        beat=contacts[n]
        foot=scene['ctx']['_hero_obj']['Curly_Foot_'+('L' if beat%2 else 'R')]
        sole=stage(foot.matrix_world.translation)
        target=V(scene['foothold'](-1 if beat%2 else 1,beat))
        tread=obs['steps.'+(str(6-beat) if beat<6 else 'top')]
        target.y=stage(tread.matrix_world.translation).y-tread.dimensions.z*250
        ladder['foot_error'][n]=(sole-target).length
    if n>=96:
        # Compare the entire active stage, exempting the three drawn impact accents.
        parts=set(obs)-{'spark0','spark1','spark2'}
        if n==96: initial=parts
        hook['parts_changed'][n]=part_delta(initial,parts)
        if initial!=parts and parts!=last:print('parts',n,sorted(parts^initial))
        last=parts
    if n>=129:
        front=(edge[5]+edge[6]*6+edge[7])/8
        bottom=(mount[2]+mount[3]*6+mount[4])/8
        if n==129: rest=front-bottom
        values=support_errors(front,bottom,rest_offset=rest,contact_distance=14.1)
        for name,value in values.items(): hook[name][n]=value
for key,channels in signals.items():
    for name,values in channels.items():
        measured=[v for v in values if v is not None]
        print(key,name,len(measured),min(measured),max(measured))
record(base,board,plan,movie,signals,frames=N,fps=24)
