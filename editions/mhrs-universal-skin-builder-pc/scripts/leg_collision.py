"""Conservative post-fit skirt/leg correction. Keep the accepted base on rejection."""
import numpy as np
import skirt_pose as sp
import diagnose, geometry, repair, seams


def _propose(x,tri,si,before,limit):
    """Metric falloff at contacts, locked charts and skinny/degenerate faces."""
    from scipy.spatial import cKDTree
    allowed=np.zeros(len(x),bool);allowed[tri[si]]=True
    selected=np.zeros(len(tri),bool);selected[si]=True
    allowed[tri[~selected]]=False
    hot=np.unique(tri[np.unique([f for row in before['poses'].values() for f in row['skirt_face_ids']])])
    ids=np.flatnonzero(allowed)
    if not len(ids):return x
    direction=x[ids].copy();direction[:,1]=0
    direction/=np.linalg.norm(direction,axis=1,keepdims=True).clip(.08)
    radius=cKDTree(x[hot]).query(x[ids],distance_upper_bound=.085)[0]
    direction*=np.clip(1-radius/.085,0,1)[:,None]
    pinned=~allowed
    faces=tri[si];a=x[faces]
    def lengths(t):return np.linalg.norm(t-t[:,[1,2,0]],axis=2)
    old=lengths(a);normal=sp._normals(a)
    # Freeze all copies of a coordinate near a fragile face, never split a UV seam.
    for _ in range(8):
        clearance=cKDTree(x[pinned]).query(x[ids],distance_upper_bound=.055)[0]
        y=x.copy();y[ids]=(x[ids]+direction*np.clip(clearance/.055,0,1)[:,None]*limit).astype('<f4')
        b=y[faces];changed=np.any(b!=a,axis=(1,2))
        bad=changed&((np.abs(lengths(b)-old)>.20*old+1e-6).any(1)|(sp._dot(normal,sp._normals(b))<.8))
        if not bad.any():return y
        pinned[faces[bad]]=True
    return x


def _islands(x,y,faces,baseline,trial):
    """Keep only independent, coordinate-welded regions improving without regressions."""
    import garment
    points,rev=np.unique(x,axis=0,return_inverse=True);rev=rev.ravel()
    moving=np.zeros(len(points),bool);moving[rev[np.any(y!=x,axis=1)]]=True
    f=rev[faces];u=f.ravel();v=f[:,[1,2,0]].ravel();both=moving[u]&moving[v]
    labels=garment.islands(len(points),u[both],v[both]).ravel()+1
    labels[~moving]=0
    group=labels[f].max(1)
    changes=np.array([np.bincount(group,weights=trial[k]-baseline[k],minlength=len(points)+1) for k in baseline])
    keep=(changes<=0).all(0)&(changes<0).any(0);keep[0]=False
    return np.where(keep[labels[rev],None],y,x),int(keep.sum())


def recheck(mesh,fi,z,info):
    sk=diagnose._Rig(mesh);tri=diagnose._Scene([mesh],sk).t[np.argsort(fi)]
    si,li=z['skirt_faces'],z['leg_faces'];src=mesh.source_vertices
    ids,old=z['moved'],z['original'];pos=mesh.streams[0].view('<f4').astype(float)
    if not all(a.ndim==1 and a.dtype.kind in 'iu' and len(a)>0 and a.min()>=0 and a.max()<len(tri) and len(np.unique(a))==len(a) for a in (si,li)) or np.intersect1d(si,li).size:
        raise ValueError('bad skirt/leg selection')
    if not (ids.ndim==1 and ids.dtype.kind in 'iu' and len(ids)==len(np.unique(ids))==info['moved'] and len(ids)>0 and np.isin(ids,src).all() and old.shape==(len(ids),3) and np.isfinite(old).all()):
        raise ValueError('bad skirt delta')
    lookup=np.full(int(src.max())+1,-1,int);lookup[ids]=np.arange(len(ids));idx=lookup[src];changed=idx>=0
    origin=pos.copy();origin[changed]=old[idx[changed]]
    skin=mesh.streams[4];j,w=skin[:,:8],skin[:,8:]
    legs=np.array([n.startswith(('L_Leg_','R_Leg_')) for n in mesh.skin_bone_names])
    outside=np.ones(len(tri),bool);outside[si]=False
    peak=float(np.linalg.norm(origin-pos,axis=1).max()*1000)
    if (changed[tri[outside]].any() or (legs[j[changed]]*w[changed]).any() or not 0<peak<=2 or abs(peak-info['peak_mm'])>1e-6 or not sp._safe_change(origin,pos,tri[si])):
        raise ValueError('unsafe baked skirt')
    def measure(p):return sp._evaluate(sk,(p,None,j,w,{}),tri,si,li)[0]
    a,b=measure(origin),measure(pos)
    rows={k:[a['poses'][k]['pairs'],b['poses'][k]['pairs']] for k in a['poses']}
    if not (info['applied'] and sp.improves(a,b) and rows==info['poses'] and [a['total_pairs'],b['total_pairs']]==[info['before'],info['after']]):
        raise ValueError('skirt replay mismatch')
    return dict(ok=True,poses=rows,before=a['total_pairs'],after=b['total_pairs'],peak_mm=peak,moved=len(ids),runtime='UNVERIFIED')


def adjust(data,ref,pos,norm,j,w,uv,slots,flip,base,info,ctx):
    import garment
    tri=np.asarray(data['faces'],np.int64).reshape(-1,3)
    sknames={n for chain in ctx['chains'] if chain['part']=='skirt' for n in chain['skin']}
    support=(np.array([n in sknames for n in ref.skin_bone_names])[j]*w).sum(1)>0
    legs=np.array([n.startswith(('L_Leg_','R_Leg_')) for n in ref.skin_bone_names])
    protected=(legs[j]*w).sum(1)>0
    si=np.flatnonzero((support[tri].sum(1)>=2)&~protected[tri].any(1))
    _,li,_=sp._select(data,ref,j,w)
    leg_keys=np.array([n in ('L_Leg_00','R_Leg_00','L_Leg_01','R_Leg_01') for n in ref.skin_bone_names])
    strength=(leg_keys[j]*w).sum(1)
    # Mixed body/underwear names are otherwise discarded by the trim regex.
    body=np.repeat([bool(sp.SKIN.search(sp._label(m))) for m in data['materials']], [m['face_vertex_count']//3 for m in data['materials']])
    covered=(garment.hosiery_mask(data)&((strength[tri]>=128).sum(1)>=2))|(body&((strength[tri]>=64).sum(1)>=2))
    li=np.union1d(li,np.flatnonzero(covered))
    info.update(skirt_faces=len(si),leg_faces=len(li),status='NO_PAIR',applied=False)
    if not len(si) or not len(li):return base
    sk=diagnose._Rig(ref);initial=np.asarray(pos,dtype='<f4').astype(float)
    def measure(p,groups=None):return sp._evaluate(sk,(p,norm,j,w,{}),tri,si,li,per_face=groups)[0]
    baseline={};before=measure(initial,baseline)
    info.update(before=before['total_pairs'],after=before['total_pairs'],trials=[],status='NO_CROSSING',poses={k:[d['pairs']]*2 for k,d in before['poses'].items()})
    if not before['total_pairs']:return base
    info['status']='NO_SAFE_IMPROVEMENT'
    for mm in (1.999,1.,.5):
        trial={'mm':mm};info['trials'].append(trial)
        proposal=_propose(initial,tri,si,before,mm*.001)
        if not sp._safe_change(initial,proposal,tri[si]):trial['reject']='shape';continue
        per_face={};trial['all_pairs']=measure(proposal,per_face)['total_pairs']
        new,kept=_islands(initial,proposal,tri[si],baseline,per_face)
        if not kept or not sp._safe_change(initial,new,tri[si]):trial['reject']='no_safe_island';continue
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
        moved=np.flatnonzero(np.any(initial!=new,axis=1))
        ctx['bake_map']=dict(skirt_faces=si,leg_faces=li,moved=moved,original=initial[moved].astype('<f4'))
        info.update(moved=len(moved),peak_mm=float(np.linalg.norm(new-initial,axis=1).max()*1000),kept_islands=kept)
        ctx.update(trace=trace,plan=plan,stats=stats)
        info.update(status='IMPROVED',applied=True,after=after['total_pairs'],
                    poses={k:[before['poses'][k]['pairs'],after['poses'][k]['pairs']] for k in before['poses']})
        return blob,src,fi
    return base
