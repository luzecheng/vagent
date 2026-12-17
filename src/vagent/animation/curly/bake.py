"""Bake a self-contained, frame-accurate Blender edit and index reusable assets."""
import json
from pathlib import Path

import bpy as b
from kit import D, S


def group_assets():
    groups = {}
    def group(name, label):
        coll = D.collections.new(name)
        S.collection.children.link(coll)
        coll.asset_mark()
        coll.asset_data.description = label
        groups[name] = coll

    group("Curly", "卷卷｜栗红松鼠、孔雀绿领结、螺旋尾和双臂")
    group("Pip", "啾啾｜小鸭、金色卷毛、眼睛和双翅")
    group("Comb", "红梳｜握柄和梳齿中心")
    group("Stool", "木质圆凳")
    group("InstantCamera", "孔雀绿拍立得和木三脚架")
    group("Studio", "弧形背景、木地板、灯光及浮尘")
    group("ShotCamera", "竖屏机位、对焦和焦距")

    def classify(obj):
        while obj:
            n = obj.name
            if n == "Prop_Red_Comb":
                return "Comb"
            if n.startswith("Curly_"):
                return "Curly"
            if n.startswith("Pip_"):
                return "Pip"
            if n.startswith("Stool_") or "Stool" in n:
                return "Stool"
            if n == "Vintage_Camera_Rig":
                return "InstantCamera"
            if n == "Cinema_Camera":
                return "ShotCamera"
            obj = obj.parent
        return "Studio"

    for ob in list(S.objects):
        coll = groups[classify(ob)]
        coll.objects.link(ob)
        S.collection.objects.unlink(ob)
    return groups


def bake(ctx, evaluate, project, fps, total):
    S.frame_start, S.frame_end, S.render.fps = 1, total, fps
    S.render.resolution_percentage = 100
    S.render.filepath = "//build/manual/"
    S.render.use_sequencer = False
    S.sync_mode = 'AUDIO_SYNC'
    groups = group_assets()
    refs = []
    for ob in list(S.objects):
        if ob.name.startswith(("Curly_", "Pip_", "Cinema_Camera", "Dust_")) and ob.type in ("CAMERA","EMPTY","MESH"):
            for field in ("location","scale","rotation_quaternion" if ob.rotation_mode=="QUATERNION" else "rotation_euler"):
                refs.append((ob,field))
    cam = ctx['cam'].data
    refs.extend([(cam,"lens"),(cam.dof,"focus_distance"),(cam.dof,"aperture_fstop")])
    refs.extend((key,"value") for key in ctx['pip'].feather.keys)
    # Sample first. This isolates the live rig from inserted keyframes and only
    # bakes animated channels. Use full temporal resolution even at the cuts.
    values = [[] for _ in refs]
    errors = []
    for f in range(total):
        evaluate(ctx,f/fps)
        errors.append(ctx["ik_error_mm"])
        for i,(obj,field) in enumerate(refs):
            v = getattr(obj,field)
            values[i].append(float(v) if isinstance(v,(int,float)) else tuple(v))

    changed = 0
    for (obj,field),keys in zip(refs,values):
        if all(k==keys[0] for k in keys):
            continue
        changed += 1
        for i,x in enumerate(keys):
            setattr(obj,field,x)
            obj.keyframe_insert(data_path=field,frame=i+1)
    markers = [(1,"01 • 举梳"),(45,"02 • 轻梳"),(84,"03 • 压平"),(132,"04 • 收梳"),
               (144,"05 • 微颤"),(153,"06 • 啵"),(155,"07 • 眉毛弹起"),(225,"08 • 扑翅")]
    for f,name in markers:
        S.timeline_markers.new(name,frame=f)
    audio = project/"build"/"mix.wav"
    if audio.is_file():
        strip = S.sequence_editor_create().strips.new_sound("Curly • Foley",str(audio),1,1)
        strip.sound.pack()
    for area in b.context.screen.areas:
        if area.type=='VIEW_3D':
            area.spaces.active.region_3d.view_perspective='CAMERA'
            area.spaces.active.overlay.show_overlays=False
            area.spaces.active.shading.color_type='MATERIAL'
    S.frame_set(1)
    b.context.view_layer.update()
    path = project / "CurlySlice.blend"
    b.ops.wm.save_as_mainfile(filepath=str(path),compress=True)
    report=dict(blend=path.name, fps=fps, first_frame=1, last_frame=total, keyed_channels=changed,
        max_wrist_error_mm=max(errors), collections={k:dict(label=v.asset_data.description,objects=len(v.objects)) for k,v in groups.items()},
        markers=[dict(blender_frame=f,name=name) for f,name in markers])
    print(json.dumps(report,ensure_ascii=False))
    (project/"build"/"assets.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n")
