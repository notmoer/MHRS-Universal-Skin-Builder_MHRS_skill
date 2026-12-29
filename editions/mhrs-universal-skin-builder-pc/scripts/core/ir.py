"""Versioned neutral model IR + PMX bridge adapter (real JSON/NumPy material)."""
import json, hashlib
from pathlib import Path
IR_VERSION='1.0'

def _f32_list(a):
    import numpy as np
    a=np.asarray(a,dtype=np.float32)
    if not np.isfinite(a).all(): raise ValueError('non-finite numeric data')
    return a.tolist()

def validate_ir(ir):
    import numpy as np
    issues=[]
    for k in ('vertices','faces','bones','materials','weights'):
        if k not in ir: issues.append('missing '+k)
    if issues: return issues
    v=np.asarray(ir['vertices'],np.float64); b=np.asarray(ir['bones']['positions'],np.float64)
    f=np.asarray(ir['faces'],np.int64)
    if v.ndim!=2 or v.shape[1]!=3: issues.append('vertices must be (N,3)')
    if b.ndim!=2 or b.shape[1]!=3: issues.append('bones.positions must be (B,3)')
    if f.ndim!=2 or f.shape[1]!=3: issues.append('faces must be (T,3)')
    if len(v) and not np.isfinite(v).all(): issues.append('vertices non-finite')
    if len(b) and not np.isfinite(b).all(): issues.append('bones non-finite')
    if len(f) and (f.min()<0 or f.max()>=len(v)): issues.append('faces out of range')
    parents=ir['bones'].get('parents',[])
    for i,p in enumerate(parents):
        if p is None: continue
        seen=set(); cur=i
        while cur is not None:
            if cur in seen: issues.append('bone parent cycle'); break
            seen.add(cur); cur=parents[cur]
    if len(ir['weights'])!=len(v): issues.append('weights length mismatch')
    return issues

def from_pmx(path):
    """Produce a real PMX ModelIR subset using local parser; explicit capabilities/loss."""
    from pmx_parse import parse
    import numpy as np
    data,checks=parse(str(path))
    v=(len(data['positions'])//3); 
    ir={
      'ir_version':IR_VERSION,
      'source':{'path':'','sha256':hashlib.sha256(Path(path).read_bytes()).hexdigest(),'format':'pmx'},
      'units':{'scale':'source_units','handedness':'unknown_pending_calibration'},
      'vertices':np.asarray(data['positions'],dtype=np.float32).reshape(-1,3).tolist(),
      'normals':np.asarray(data['normals'],dtype=np.float32).reshape(-1,3).tolist(),
      'uvs':np.asarray(data['uvs'],dtype=np.float32).reshape(-1,2).tolist(),
      'faces':[list(map(int,row)) for row in np.asarray(data['faces'],np.int64).reshape(-1,3)],
      'bones':{
        'ids':list(range(len(data['bones']))),
        'names':[b['name'] for b in data['bones']],
        'parents':[b.get('parent') if b.get('parent',-1)>=0 else None for b in data['bones']],
        'positions':_f32_list([b.get('pos',[0,0,0]) for b in data['bones']]),
        'flags':[b.get('flags',0) for b in data['bones']],
      },
      'weights':[
        [[int(bi), float(wt)] for bi,wt in ws if wt>0] for ws in data['weights']
      ],
      'materials':[{
        'id':i,'name':m.get('name',''),'tex_index':m.get('tex_index',-1),
        'diffuse':m.get('diffuse',[1,1,1,1]),'face_vertex_count':m.get('face_vertex_count',0)
      } for i,m in enumerate(data['materials'])],
      'textures':list(data.get('textures',[])),
      'physics':{
        'rigid_bodies':data.get('rigid_bodies',[]),
        'joints':data.get('joints',[]),
      },
      'capabilities':{'skeleton':True,'skinning':True,'physics_source_data':True,'pbr_maps':False,'pose_retarget_verified':False,'physics_rebuild_verified':False},
      'unsupported_features':['pmx_sdef_qdef_exact','morph_animation_authoring','source_pbr_semantic_mapping_not_verified'],
      'parser_checks':checks,
    }
    issues=[]
    if len(ir['vertices'])!=len(ir['weights']): issues=['vertex/weight count mismatch']
    ir['ir_issues']=issues
    return ir

def write_ir(ir,out):
    import numpy as np
    out=Path(out); out.mkdir(parents=True,exist_ok=True)
    arrays={}
    order=['vertices','normals','uvs','faces','weights']
    (out/'model_ir.json').write_text(json.dumps(ir,ensure_ascii=False),encoding='utf-8')
    for k in ('vertices','normals','uvs','faces'):
        v=ir[k]
        if k=='vertices' and v and isinstance(v[0],list):
            np.savez_compressed(out/'arrays.npz',vertices=np.asarray(v,np.float32))
    return out

def load_ir_dir(path):
    d=json.loads((Path(path)/'model_ir.json').read_text(encoding='utf-8')); return d
