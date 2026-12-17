"""Short, deterministic wool fibres and material detail for the studio puppets."""
import numpy as np
import bpy as b
from kit import D, make_obj, assign_mat, rgb, make_pbr_mat, add_subsurf


def wool(mesh, rng, count, length):
    """Area-weight the triangles of the smoothed surface before adding fibres."""
    obj = mesh.evaluated_get(b.context.evaluated_depsgraph_get())
    geom = obj.data
    geom.calc_loop_triangles()
    v = np.empty(3*len(geom.vertices),'f')
    geom.vertices.foreach_get('co',v)
    tri = np.empty(3*len(geom.loop_triangles),'i')
    geom.loop_triangles.foreach_get('vertices',tri)
    scale = np.array(mesh.scale)
    a,b1,c = (v.reshape(-1,3)[i]*scale for i in tri.reshape(-1,3).T)
    n = np.cross(b1-a,c-a)
    w = np.linalg.norm(n,axis=1).astype('d')
    ids = rng.choice(len(w),count,p=w/w.sum())
    n = n[ids]/w[ids,None]
    uv = rng.random((count,2))
    uv[uv.sum(axis=1)>1] = 1-uv[uv.sum(axis=1)>1]
    p = a[ids]+(b1-a)[ids]*uv[:,:1]+(c-a)[ids]*uv[:,1:]
    tangent = rng.normal(size=n.shape) + [0,.13,-.26]
    tangent -= (tangent*n).sum(1)[:,None]*n
    tangent /= np.maximum(np.linalg.norm(tangent,axis=1)[:,None],.00001)
    f = np.array([0,.36,.70,1])[None,:,None]
    height = rng.uniform(.46,1.34,(count,1,1))*length
    drift = np.cross(tangent,n)[:,None,:]*rng.normal(0,.24,(count,1,1))
    q = (p[:,None,:] + height*(n[:,None,:]*(1.46*f-.71*f*f-.09)
         + tangent[:,None,:]*f + drift*np.sin(5*f)))
    hairs = D.hair_curves.new(mesh.name + ' • wool')
    hairs.add_curves([4]*count)
    hairs.attributes['position'].data.foreach_set('vector',(q/scale).astype('f').ravel())
    rad = .00032 / scale.mean()*rng.uniform(.55,1.17,(count,1))*np.array([1,.88,.59,.06])
    hairs.attributes.new('radius','FLOAT','POINT').data.foreach_set('value',rad.astype('f').ravel())
    mat = mesh.data.materials[0]
    name = mat.name+'_thread'
    if name not in D.materials:
        fibre = D.materials.new(name); fibre.use_nodes = True
        node = fibre.node_tree.nodes.get('Principled BSDF')
        node.inputs['Base Color'].default_value = mat.diffuse_color
        node.inputs['Roughness'].default_value = .88
        node.inputs['Specular IOR Level'].default_value = .18
        node.inputs['Sheen Weight'].default_value = .15
        node.inputs['Sheen Tint'].default_value = mat.diffuse_color
    assign_mat(make_obj(hairs.name,hairs,mesh),D.materials[name])


def finish():
    rng = np.random.default_rng(210)
    parts = {'Curly_Tail_Main':(29000,.009),'Curly_Tail_Cream':(10500,.007),
             'Curly_Head_Mesh':(17000,.0055),'Curly_Muzzle':(3300,.0035),
             'Curly_Torso':(12000,.006),'Curly_Belly':(6300,.005),
             'Pip_Body':(11300,.0055),'Pip_Head':(16800,.0055),'Pip_BellyPatch':(4800,.0045)}
    for side in 'LR':
        parts['Curly_Cheek_'+side]=(5700,.005)
        parts['Curly_EarOuter_'+side]=(2300,.0055)
        parts['Pip_Wing_'+side]=(1800,.0045)
    for ob in list(D.objects):
        if ob.name in parts or ob.name.startswith(('Curly_BrowMesh','Bowtie_Wing','Curly_EarInner')):
            if ob.name not in ('Curly_Muzzle','Curly_Cheek_L','Curly_Cheek_R','Pip_BellyPatch'):
                add_subsurf(ob,2)
    b.context.view_layer.update()
    for name,(count,length) in parts.items():
        wool(D.objects[name],rng,count,length)
