"""Check the serialized scene strips, key poses and packed media offline."""
import bpy as b
from pathlib import Path
import json

d=b.data
s=b.context.scene
folder=Path(d.filepath).parent
assert (s.name,s.frame_start,s.frame_end,s.render.fps)==('00 • Curly S01E01',1,1800,30)
assert len(s.timeline_markers)==16
seq=s.sequence_editor.strips
assert len(seq)==3
parts=sorted((x for x in seq if x.type=='SCENE'),key=lambda x:x.frame_start)
audio=next(x for x in seq if x.type=='SOUND')
assert audio.sound.packed_file and audio.frame_start==1 and audio.frame_final_duration==1800
assert [(x.frame_final_start,x.frame_final_end) for x in parts]==[(1,1635),(1635,1801)]
assert sum(1 for img in d.images if img.packed_file and tuple(img.size)==(1080,1920))==1
studio,desk=(p.scene for p in parts)
assert len(studio.objects)>180 and len(d.hair_curves)>5 and len(desk.objects)>20
assert all(len(d.collections[x].objects) for x in ('Pip','Curly','Comb','Studio','Stool','InstantCamera'))
b.context.window.scene=studio
feather=d.objects['Pip_Curl_Feather'].data.shape_keys.key_blocks
curl={}
for f in [0,209,210,336,366,479,638,724,1070,1127,1269,1390,1497,1615,1617,1633]:
    studio.frame_set(f+1)
    assert 35<studio.camera.data.lens<95
    curl[f]=round(feather['Smooth'].value,4)
    if f==1269:
        assert d.objects['Pip_Wing_R'].data.shape_keys.key_blocks['Touch crown'].value>.97
    if f==1617: assert studio.view_settings.exposure>6
    if f==1615: assert studio.view_settings.exposure<0
assert all(curl[k]>.89 for k in (336,638,1127,1269,1390)),curl
assert all(curl[k]<.05 for k in (0,210,366,479,724,1070,1497,1615,1633)),curl
b.context.window.scene=desk
paper=next(o for o in desk.objects if o.type=='MESH' and o.data.shape_keys)
weights=[]
for f in (1634,1726,1799):
    desk.frame_set(f+1)
    weights.append(round(sum(x.value for x in paper.data.shape_keys.key_blocks[1:]),3))
assert weights[0]<.001 and .90<weights[1]<1.1 and 1.85<weights[2]<2.1, weights
b.context.window.scene=s
result=dict(sets=[x.scene.name for x in parts],frames=1800,packed_audio=True,packed_photo=True,
            smooth_key=curl,paper_weights=weights)
(folder/'build'/'checked-edit.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
print(result)
