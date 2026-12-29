"""Conservative post-fit skirt/leg correction. Keep the accepted base on rejection."""
import numpy as np
import skirt_pose as sp
import diagnose, geometry, repair, seams


def adjust(data,ref,pos,norm,j,w,uv,slots,flip,base,info,ctx):
    tri=np.asarray(data['faces'],np.int64).reshape(-1,3)
    si,li,_=sp._select(data,ref,j,w)
    info.update(skirt_faces=len(si),leg_faces=len(li),status='NO_PAIR',applied=False)
    if not len(si):return base
    # Stockings can be the only visible leg surface; include only leg-weighted faces.
    import garment
    leg_keys=np.array([n in ('L_Leg_00','R_Leg_00','L_Leg_01','R_Leg_01') for n in ref.skin_bone_names])
    leg_vertices=(leg_keys[j]*w).sum(1)>=128
    covered=garment.hosiery_mask(data) & (leg_vertices[tri].sum(1)>=2)
    li=np.union1d(li,np.flatnonzero(covered))
    info['leg_faces']=len(li)
    if not len(li):return base
    # A material can contain both the skirt and bare thighs. Never push the latter.
    legs=np.array([n.startswith(('L_Leg_','R_Leg_')) for n in ref.skin_bone_names])
    protected=(legs[j]*w).sum(1)>0
    si=si[~protected[tri[si]].any(1)]
    info['eligible_faces']=len(si)
    if not len(si):return base
    sk=diagnose._Rig(ref)
    initial=np.asarray(pos,dtype='<f4').astype(float)
    def measure(p):return sp._evaluate(sk,(p,norm,j,w,{}),tri,si,li)[0]
    before=measure(initial)
    info.update(before=before['total_pairs'],after=before['total_pairs'],trials=[],status='NO_CROSSING')
    if not before['total_pairs']:return base
    info['status']='NO_SAFE_IMPROVEMENT'
    direction=sp._direction(initial,tri,si,li,before)
    direction[protected]=0
    # Template space is metres. Cap the largest movement to 2 mm.
    peak=float(np.linalg.norm(direction,axis=1).max())
    if not np.isfinite(peak) or peak<1e-9:return base
    for mm in (2.,1.,.5):
        new=(initial+direction*(mm*.001/peak)).astype('<f4').astype(float)
        trial={'mm':mm};info['trials'].append(trial)
        if not sp._safe_change(initial,new,tri[si]):trial['reject']='shape';continue
        after=measure(new);trial['pairs']=after['total_pairs']
        if not sp.improves(before,after):trial['reject']='pose';continue
        try:
            import physics50
            trace=dict(ctx['trace'],xyz=new.astype('<f4'))
            plan=physics50.build_plan(ctx['rows'],trace['xyz'],ref,ctx['chains'],ctx['required'],trace,tri)
            skin=trace['base']
            jj,ww,stats=physics50.split(ref,plan,skin[:,:8],skin[:,8:])
            if not (np.array_equal(jj,j) and np.array_equal(ww,w)):
                trial['reject']='skin_changed';continue
            blob,src,fi=geometry.make(ref,data,new,norm,j,w,uv,slots,flip)
            checked=repair.evaluate(sk,diagnose._Scene([ref],sk),blob,src,fi,seams.material_ids(data),data['materials'])
            if not checked['ok']:trial['reject']=checked['failures'];continue
        except ValueError as exc:
            trial['reject']=str(exc);continue
        ctx.update(trace=trace,plan=plan,stats=stats)
        info.update(status='IMPROVED',applied=True,after=after['total_pairs'],
                    poses={k:[before['poses'][k]['pairs'],after['poses'][k]['pairs']] for k in before['poses']})
        return blob,src,fi
    return base
