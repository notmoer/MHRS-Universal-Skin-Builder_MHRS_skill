"""Only run inside Blender, factory startup with automatic script execution off."""
import json,sys,math
from pathlib import Path
import bpy
from mathutils import Vector,Matrix

mode,folder=sys.argv[sys.argv.index('--')+1:]
folder=Path(folder)
spec=json.loads((folder/'project.json').read_bytes())
names=spec['names']; palette=spec['palette']; paint=spec['paint']
xyz=spec['xyz']; triangles=spec['tri']; parents=spec['parents']; heads=spec['heads']
tails=[]
for i,h in enumerate(heads):
    tip=next((Vector(heads[j]) for j,p in enumerate(parents) if p==i and (Vector(heads[j])-Vector(h)).length>.0001),None)
    if tip is None:
        d=Vector(h)-Vector(heads[parents[i]])
        tip=Vector(h)+(d.normalized() if d.length>.0001 else Vector((0,0,1)))*.017
    tails.append(tip)

def require(ok,msg):
    if not ok:raise ValueError('PL279: '+msg)

def create():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene=bpy.context.scene
    arm=bpy.data.armatures.new('pl279');rig=bpy.data.objects.new('PL279_RIG',arm)
    scene.collection.objects.link(rig);rig.show_in_front=True;arm.display_type='STICK'
    bpy.context.view_layer.objects.active=rig;rig.select_set(True)
    bpy.ops.object.mode_set(mode='EDIT')
    for i,n in enumerate(names):
        bone=arm.edit_bones.new(n);bone.head=heads[i];bone.tail=tails[i];bone.use_deform=n in palette
    for n,p in zip(names,parents):
        if p>=0:arm.edit_bones[n].parent=arm.edit_bones[names[p]]
    bpy.ops.object.mode_set(mode='OBJECT')
    if hasattr(arm,'collections'):
        for tag in ('hair','skirt','breast','base'):
            coll=arm.collections.new(tag)
            for bone in arm.bones:
                if paint.get(bone.name,'base')==tag:coll.assign(bone)
    mesh=bpy.data.meshes.new('pl279_fitted');mesh.from_pydata(xyz,[],triangles);mesh.update()
    obj=bpy.data.objects.new('PL279_PAINT',mesh);scene.collection.objects.link(obj)
    obj['pl279_project']=spec['project'];obj.parent=rig
    obj.modifiers.new('pl279','ARMATURE').object=rig
    for i,label in enumerate(spec['materials']):
        mat=bpy.data.materials.new('%03d %s'%(i,label));mesh.materials.append(mat)
        mat.diffuse_color=(*[.30+.55*((i*m+3)%13)/13 for m in (5,7,11)],1.)
    mesh.polygons.foreach_set('material_index',spec['material_ids'])
    for n in palette:
        g=obj.vertex_groups.new(name=n);g.lock_weight=n not in paint
    grouped={}
    for i,row in enumerate(spec['base']):
        for b,w in zip(row[:8],row[8:]):
            if w:grouped.setdefault((b,w),[]).append(i)
    for (b,w),ids in grouped.items():obj.vertex_groups[b].add(ids,w/255,'REPLACE')
    obj.vertex_groups.active_index=palette.index(next(iter(paint)))
    rig.select_set(False);obj.select_set(True);bpy.context.view_layer.objects.active=obj
    scene.tool_settings.use_auto_normalize=False
    bpy.data.texts.new('README_局部物理.txt').write(spec['guide'])
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type=='VIEW_3D':
                area.spaces.active.region_3d.view_distance=2.4
                area.spaces.active.shading.color_type='MATERIAL'
    bpy.context.preferences.filepaths.save_version=0
    bpy.ops.wm.save_as_mainfile(filepath=str(folder/'pl279.blend'),compress=False)

def extract():
    bpy.ops.wm.open_mainfile(filepath=str(folder/'return.blend'),load_ui=False,use_scripts=False)
    obj=bpy.data.objects.get('PL279_PAINT');rig=bpy.data.objects.get('PL279_RIG')
    require(obj and rig and obj.get('pl279_project')==spec['project'],'模型或拟合参数不匹配')
    require(len(bpy.data.objects)==2 and not bpy.data.libraries and not bpy.data.actions and not obj.data.shape_keys,'不支持额外对象、外部库、动画或形态键')
    require(obj.parent==rig and len(obj.modifiers)==1 and obj.modifiers[0].type=='ARMATURE' and obj.modifiers[0].object==rig,'请保留原绑定')
    require(all(o.matrix_world==Matrix.Identity(4) for o in (obj,rig)),'物体变换改变')
    bones=rig.data.bones
    require(set(bones.keys())==set(names),'不支持新增、删除或改名骨骼')
    for i,n in enumerate(names):
        b=bones[n];p=parents[i]
        require((b.parent.name if b.parent else None)==(names[p] if p>=0 else None) and (b.head_local-Vector(heads[i])).length<1e-5 and (b.tail_local-tails[i]).length<1e-5,'骨架挂点改变 '+n)
    mesh=obj.data
    require(len(mesh.vertices)==len(xyz) and len(mesh.polygons)==len(triangles),'顶点或面数改变')
    require(all(list(face.vertices)==t for face,t in zip(mesh.polygons,triangles)),'拓扑或顶点顺序改变')
    group_names=[g.name for g in obj.vertex_groups];require(set(group_names)==set(palette),'请勿增删或改名顶点组')
    rows=[];lookup={n:i for i,n in enumerate(palette)}
    for v,point,row in zip(mesh.vertices,xyz,spec['base']):
        require((v.co-Vector(point)).length<1e-6,'位置改变：顶点 '+str(v.index))
        base={b:w for b,w in zip(row[:8],row[8:]) if w}
        for g in v.groups:
            n=group_names[g.group];b=lookup[n];w=g.weight
            require(math.isfinite(w) and 0<=w<=1,'非法权重')
            if n in paint:
                if w>0:rows.append([v.index,b,w])
            else:require(abs(w*255-base.pop(b,0))<.001,'基础权重被修改：'+n)
        require(not base,'缺少基础权重')
    (folder/'paint.json').write_text(json.dumps(rows,allow_nan=False))

if mode=='create':create()
elif mode=='extract':extract()
else:raise ValueError(mode)
