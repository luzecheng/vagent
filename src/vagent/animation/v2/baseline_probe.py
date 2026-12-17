from pathlib import Path
from mathutils.bvhtree import BVHTree
from mathutils import Vector
import bpy as b,sys,json,statistics as st
s=b.data.scenes['01 • Studio']
b.context.window.scene=s
g=b.context.evaluated_depsgraph_get()
a=b.data.objects
rows=[]
for f in range(44,119):
 if 77<=f<83: continue
 s.frame_set(f+211)
 feather=a['Pip_Curl_Feather'].evaluated_get(g)
 tree=BVHTree.FromPolygons([feather.matrix_world@v.co for v in feather.data.vertices],[p.vertices[:] for p in feather.data.polygons])
 comb=a['Prop_Red_Comb'].matrix_world
 dist=min(tree.find_nearest(comb@Vector((-.002+i*.0096,0,-.004-(.036-.004*abs(i-6)/6)*j/8)))[3] for i in range(13) for j in range(9))
 rows.append([f,round(dist*1000,3)])
print(len(rows),min(d for f,d in rows),st.median(d for f,d in rows),max(d for f,d in rows),sum(1 for f,d in rows if d>5))
Path(sys.argv[-1]).write_text(json.dumps(rows))
