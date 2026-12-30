"""Measure each input PMX independently; no template or example positions copied."""
import json
from pathlib import Path
import numpy as np
from bone_export import require,encode
from core.hashutil import sha_file,sha_bytes
import rig

FILE='source_skeleton.json'
SAMPLE=Path(__file__).resolve().parents[1]/'assets/bone_samples/measurements.json'


def _replay_mapping(rows,mesh):
    """Re-resolve bilingual names, controls and helpers from the saved PMX rows."""
    bones=[dict(name=r['name'],en_name=r.get('en_name',''),parent=r['parent'],pos=r['pmx'],flags=r['flags']) for r in rows]
    overrides={r['name']:r['target'] for r in rows if r['match']=='override'}
    audit={}
    rig._map(bones,mesh.skin_bone_names,overrides,audit)
    for src,new in zip(rows,audit['bones']):
        require(all(src[k]==new[k] for k in ('target','anchor','route','match')),
                '源骨映射复算不符 '+str(src['index']))


def measure(rows,mesh,digest,alignment):
    require(isinstance(rows,list) and 0<len(rows)<=16384,'源骨数量无效')
    points=np.asarray([r['pmx'] for r in rows],float)
    require(points.shape==(len(rows),3) and np.isfinite(points).all(),'源骨坐标无效')
    _,world,_=rig.skeleton(mesh)
    target={k:world[i,:3,3] for i,k in enumerate(mesh.bone_names)}
    dst={mesh.bone_names[i]:world[i,:3,3] for i in mesh.skin_to_full}
    anchors={};seen=set();values=[]
    for i,row in enumerate(rows):
        p=row['parent'];key=row['target']
        require(row['index']==i and type(p) is int and -1<=p<len(rows) and p!=i,'源骨层级错误')
        require(key is None or (key in dst and not key.startswith('MhBone_')),'目标骨不在人体蒙皮表')
        require(type(row['weighted_vertices']) is int and row['weighted_vertices']>=0,'源骨带权顶点数量异常')
        if row['anchor']:
            require(key is not None and key not in anchors,'重复的拟合锚点');anchors[key]=i
        path=set();cursor=i
        while cursor!=-1 and cursor not in seen:
            require(cursor not in path and type(cursor) is int and 0<=cursor<len(rows),'父链循环或越界')
            path.add(cursor);cursor=rows[cursor]['parent']
        seen.update(path)
    def mid(table,name):return (table['L_'+name]+table['R_'+name])/2
    src={k:points[i] for k,i in anchors.items()}
    def height(table):return float((table['Head_00']-mid(table,'Leg_02'))[1])
    require(height(src)>1e-6 and height(target)>0,'模型比例无效')
    scale=height(target)/height(src)
    require(alignment['space']=='aligned_rest_m','拟合坐标系错误')
    if any('flags' in r for r in rows):
        require(all(type(r.get('flags')) is int for r in rows),'源骨标志不完整')
        _replay_mapping(rows,mesh)
    fit={};matrices=rig._fit(src,dst,fit,alignment['mode'],alignment['width'])
    # Reconstruct the same per-segment maps used by rig.convert. For an
    # unmapped zero-weight control, only the global frame is defined.
    base=(np.diag(np.asarray(fit['axis'])*fit['scale']),np.asarray(fit['offset']))
    aligned=[]
    for i,row in enumerate(rows):
        key=row['target']
        require(key in matrices or not row['weighted_vertices'],'带权骨缺少拟合矩阵')
        A,t=matrices.get(key,base);aligned.append(A@points[i]+t)
    aligned=np.asarray(aligned);require(np.isfinite(aligned).all(),'对齐坐标异常')
    for i,row in enumerate(rows):
        p=row['parent'];delta=points[i]-points[p] if p!=-1 else None
        # PMX rest positions use model axes, not the game's rotated local axes.
        values.append(dict(row,parent_vector_pmx=None if p==-1 else delta.tolist(),aligned_m=aligned[i].tolist(),
                      parent_vector_m=None if p==-1 else (aligned[i]-aligned[p]).tolist(),
                      parent_distance_m=None if p==-1 else float(np.linalg.norm(aligned[i]-aligned[p]))))
    pairs=json.loads(SAMPLE.read_bytes());segments={}
    for name,(a,b) in pairs.items():
        length=float(np.linalg.norm(src[b]-src[a]))*scale;goal=float(np.linalg.norm(target[b]-target[a]))
        require(length>0 and goal>0,'骨段长度异常 '+name)
        fitted=float(np.linalg.norm(aligned[anchors[b]]-aligned[anchors[a]]))
        require(fitted>0,'拟合后骨段长度异常 '+name)
        segments[name]=dict(start=a,end=b,source_m=length,aligned_m=fitted,target_m=goal,difference_m=fitted-goal)
    return dict(format='PMX-RIG-2',alignment=alignment,source_sha256=digest,mesh_sha256=sha_bytes(mesh.b),scale_m_per_unit=scale,bone_count=len(rows),weighted_bones=sum(row['weighted_vertices']>0 for row in rows),anchor_count=len(anchors),segments=segments,bones=values)

def export(stage,data,mapping,mesh,digest):
    log=json.loads(mapping.read_bytes());audit=log['bones'];require(len(audit)==len(data['bones']),'源骨映射数量不符')
    rows=[]
    for b,r in zip(data['bones'],audit):
        require(b['name']==r['name'] and b['parent']==r['parent'] and b.get('en_name','')==r.get('en_name','')
                and b.get('flags',0)==r.get('flags'),'源骨索引与映射不符')
        rows.append(dict(r,pmx=list(b['pos'])))
    record=measure(rows,mesh,digest,log['alignment']);path=stage/FILE;path.write_bytes(encode(record))
    return dict(sha256=sha_file(path),map_sha256=sha_file(mapping),count=len(rows))

def verify(root,manifest,mesh):
    spec=manifest['source_rig'];path=root/FILE;mapping=root.parent/'bone_map.json'
    require(not path.is_symlink() and path.stat().st_size<64*1024**2 and sha_file(path)==spec['sha256'],'源骨骼文件不匹配')
    require(not mapping.is_symlink() and sha_file(mapping)==spec['map_sha256'],'骨骼映射不匹配')
    doc=json.loads(path.read_bytes());log=json.loads(mapping.read_bytes());audit=log['bones']
    require(len(audit)==len(doc['bones'])==spec['count'],'源骨骼数量不符')
    if manifest.get('template_binding',{}).get('method')=='pl279_surface_v2':
        require(all('flags' in row for row in audit),'缺少源骨标志')
    rows=[dict(r,pmx=entry['pmx']) for entry,r in zip(doc['bones'],audit)]
    computed=measure(rows,mesh,manifest['source_sha256'],log['alignment'])
    require(doc==computed,'逐骨坐标、比例或映射复算不符')
    return dict(ok=True,**{k:doc[k] for k in ('bone_count','weighted_bones','anchor_count','scale_m_per_unit','segments')})
