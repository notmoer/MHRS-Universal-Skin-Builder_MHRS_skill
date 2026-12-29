"""Run on either release, with an external pl279 reference template. No model or disk edits."""
import sys, json, argparse
from pathlib import Path
import numpy as np

def replay(root, template=None, control=None):
    sys.path.insert(0,str(root/'scripts'))
    import diagnose as d,rig,garment,relax,verify_output as v
    from mesh_v4 import V4Mesh
    m=V4Mesh((v.template_path(template)/Path(v.MESH).name).read_bytes())
    sk=d._Rig(m);ref=d._Scene([m],sk);out={}
    def record(k,good,result):out[k]={'ok':bool(good),'observed':result}
    source=m
    if control:
        import zipfile
        with zipfile.ZipFile(control) as z:source=V4Mesh(z.read(v.PREFIX+v.MESH))
    for label in (['normal','all_head'] if control else ['all_head']):
        s=d._Scene([source],sk)
        if label=='all_head':s.b[:]=sk.idx['Head_00']
        r={'poses':{},'failed':[]};d._poses(r,ref,s,sk)
        record(label,r['poses_ok']==(label=='normal'),{'poses_ok':r['poses_ok'],'errors':r['failed'][:4]})
    xyz=np.array([[0,0,0],[1,0,0],[0,1,0],[0,0,0],[-1,0,0],[0,-1,0]],float);faces=np.arange(6).reshape(2,3)
    names=['Head_00','L_Leg_02'];src=dict(zip(names,np.array([[0,1.,0],[0,0.,0]])));weights=np.repeat(np.eye(2),3,axis=0)
    w=rig._smooth(weights,xyz,faces,names,src,~np.eye(2,dtype=bool),{})
    record('overlap_source',np.allclose(weights,w),w[[0,3]].tolist())
    pal=list(m.skin_bone_names)
    ids=[pal.index(x) for x in ['Spine_00','Waist_00']];_,j,q=rig._pack(weights,ids)
    jj,ww=relax.improve(xyz,faces,j,q,m,{})
    record('overlap_final',np.array_equal(j,jj) and np.array_equal(ww,q),[pal[k] for k in jj[[0,3],0]])
    for case,orphan in [('missing_weight',[(2,1.)]),('lost_partial',[(2,.99),(0,.01)])]:
        try:
            W,_=rig._weights([orphan]+[[(0,1.)]]*20,names+[None],names,src,np.zeros((21,3)),{})
            record(case,False,W[0].tolist())
        except ValueError as e:record(case,'unmapped' in str(e),str(e))
    labels=['指甲','Toenail','Skin_Armor','Pants','Gloves','Cape','Scarf','Stockings','マント','Cloth1','Material.001']
    mask=garment.cloth_mask({'materials':[{'name':k,'face_vertex_count':3} for k in labels]})
    record('skin_protection',not mask[:3].any(),mask[:3].tolist()); record('clothing_recall',mask[3:-1].all() and not mask[-1],np.array(labels)[~mask].tolist())
    names=['L_Arm_02','R_Leg_01','Spine_01'];_,j,q=rig._pack(np.eye(3),[pal.index(k) for k in names])
    try:
        jj,ww=relax.improve(xyz[:3],faces[:1],j,q,m,{})
        record('cross_body_bridge',False,[pal[k] for k in jj[:,0]])
    except ValueError as e:record('cross_body_bridge','incompatible' in str(e),str(e))
    return out

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[1]);p.add_argument('--template');p.add_argument('--control',type=Path);args=p.parse_args()
    report=replay(args.root.resolve(),args.template,args.control);print(json.dumps(report,ensure_ascii=False,indent=2));raise SystemExit(0 if all(k['ok'] for k in report.values()) else 1)
