"""Pose-conditioned regularization of quantized weights, using final bind coordinates."""
import numpy as np
from diagnose import _Rig, POSES
from rig import _pack, _region


def incompatible(names):
    # The clavicle and neck are anatomical neighbours at the collar seam.
    regions=['trunk' if x.endswith('_Arm_00') or x=='Neck_00' else _region(x) for x in names]
    return np.array([[a!=b and 'trunk' not in (a,b) and not(a.endswith('leg') and b.endswith('leg')) for a in regions] for b in regions])


def improve(pos,tri,j,w,mesh,report,cut=1.15,power=1.2,iterations=18,projection=6,cloth=None,materials=None,normals=None,hosiery=None,dense=0.):
    import seams
    ids=np.unique(j[w>0]); names=[mesh.skin_bone_names[k] for k in ids]; bad=incompatible(names)
    source=np.zeros((len(pos),len(ids)),float); row,col=np.nonzero(w)
    np.add.at(source,(row,np.searchsorted(ids,j[row,col])),w[row,col]/255.)
    xyz,first,weld,count=seams.groups(pos.astype('<f4'),tri,source,materials,normals)
    xyz=xyz.astype(float); W=np.zeros((len(xyz),len(ids)),float)
    np.add.at(W,weld,source);W/=count[:,None];del source
    report['final_seam_duplicates']=int(len(pos)-len(xyz))
    f=weld[np.asarray(tri).reshape(-1,3)]; pairs=np.sort(np.vstack([f[:,[0,1]],f[:,[1,2]],f[:,[2,0]]]),axis=1)
    a,b=np.unique(pairs[pairs[:,0]!=pairs[:,1]],axis=0).T
    valid=(xyz[a]!=xyz[b]).any(axis=1);a,b=a[valid],b[valid]
    sk=_Rig(mesh); full=sk.palette[ids]
    report['relax']=dict(cut=cut,power=power,iterations=iterations,projection=projection,garment=cloth is not None)
    if cloth is not None:
        import garment
        eligible=garment.attach(W,xyz,f,a,b,names,sk,cloth,report)
        if dense:garment.dense_support(W,xyz,a,b,names,eligible,report,dense)
        if hosiery is not None:garment.stabilize_band(W,xyz,f,names,sk,hosiery,eligible,report)
    def fix_boundaries():
        dom=W.argmax(1); cross=bad[dom[a],dom[b]]
        if not cross.any(): return False
        # Never invent a torso anchor for a remote limb. Only keep a seam
        # if both endpoints already have the same supported trunk influence.
        u,v=a[cross],b[cross]; torso=np.array([k in ('Waist_00','Spine_00','Spine_01') for k in names])
        shared=np.minimum(W[u],W[v])*torso
        unsafe=shared.max(1)<.20
        if unsafe.any():
            k=int(np.flatnonzero(unsafe)[0]);x,y=u[k],v[k]
            raise ValueError(f'incompatible anatomy: {names[dom[x]]}@{first[x]} vs {names[dom[y]]}@{first[y]}; check source weights')
        proposals={}
        for x,y,k in zip(u,v,shared.argmax(1)):
            for i in (x,y):
                if proposals.setdefault(i,k)!=k:raise ValueError('incompatible competing torso anchors')
        for i,k in proposals.items():
            if W[i,k]<.51:
                W[i]*=.49/(1.-W[i,k]);W[i,k]=.51
        report['supported_boundary_adjustments']=report.get('supported_boundary_adjustments',0)+len(proposals)
        return True
    fix_boundaries()
    W**=power; W/=W.sum(1,keepdims=True)
    mats=np.stack([sk.fk(p)[1][full] for p in POSES.values() if p])
    orig=W.copy(); length=np.linalg.norm(xyz[a]-xyz[b],axis=1)
    # Inverse length weighted Jacobi projection. Only a narrow active band is changed.
    changed=np.zeros(len(W),bool)
    for iteration in range(iterations):
        active=np.zeros(len(a),bool)
        for i in range(0,len(a),8192):
            s=slice(i,i+8192); active[s]=(W[a[s]]!=W[b[s]]).any(1)
        sl=np.flatnonzero(active); u,v=a[sl],b[sl]
        mid=np.column_stack([.5*(xyz[u]+xyz[v]),np.ones(len(u))]); d=W[u]-W[v]
        risk=np.zeros(len(u))
        for mat in mats:
            delta=np.einsum('ijk,ik->ij',(d@mat.reshape(len(ids),12)).reshape(-1,3,4),mid)
            risk=np.maximum(risk,np.linalg.norm(delta,axis=1))
        risk/=length[sl]; mask=risk>cut
        if not mask.any(): break
        u,v=u[mask],v[mask]; priority=np.minimum(10,risk[mask])
        target=np.r_[u,v]; factor=np.tile(priority,2)
        row,idx=np.unique(target,return_inverse=True); idx=idx.reshape(-1)
        values=np.zeros_like(W[row]); np.add.at(values,idx,W[np.r_[v,u]]*factor[:,None])
        W[row]=W[row]*.48+.52*values/np.bincount(idx,weights=factor)[:,None]; changed[row]=True
    fix_boundaries()
    if cloth is not None and projection:
        _,jj,ww=_pack(W,ids);W.fill(0);r,k=np.nonzero(ww);W[r,np.searchsorted(ids,jj[r,k])]=ww[r,k]/255.
        garment.project(W,xyz,a,b,mats,eligible,projection,report)
    _,outj,outw=_pack(W,ids)
    dom=np.searchsorted(ids,outj[:,0]); cross=bad[dom[a],dom[b]]
    report.update(regularized_vertices=int(changed[weld].sum()),max_weight_delta=float(abs(W-orig).max()),final_conflict_edges=int(cross.sum()))
    if cross.any(): raise ValueError('unresolved conflicting anatomical weights')
    return outj[weld],outw[weld]


def seam_transition(data,pos,j,w,sk):
    """Refine quantized support on an existing seam-aware joint retry.

    Only redistribute existing influences. A chart group is one unknown; keep
    actual source vertices separate, including their UV and normal streams.
    """
    groups,pivot=data['_waist']
    root=np.arange(len(pos));fixed=np.zeros(len(pos),bool)
    for ids,anchor in zip(groups,pivot):
        root[ids]=ids[0];fixed[ids]=anchor
    for ids,_ in data.get('_cuff_lock',[]):fixed[ids]=True
    ids,rev=np.unique(root,return_inverse=True);rev=rev.reshape(-1)
    p=pos[ids].astype('<f4').astype(float);bones=j[ids].copy();values=w[ids].copy()
    names=np.asarray(sk.names)[sk.palette]
    # Only adjacent anatomical joints already blended by the template.
    allowed=np.isin(names,['Waist_00','Spine_00','Spine_01','Neck_00','Head_00']+
                    [side+bone for side in ('L_','R_') for bone in ('Arm_00','Leg_00','Leg_01','Leg_02','Leg_03')])
    active=allowed[bones[:,0]] & allowed[bones[:,1]] & (values[:,1]>0) & ~fixed[ids]
    active &= ~np.any((~allowed[bones]) & (values>0),axis=1)
    if data.get('_part_rows'):
        import parts50
        dynamic=parts50.classify(data['_part_rows'])
        for i in np.flatnonzero(active):
            if any(b in dynamic and wt>0 for b,wt in data['weights'][ids[i]]):active[i]=False
    tri=rev[np.asarray(data['faces']).reshape(-1,3)]
    edges=np.sort(np.stack((tri.ravel(),tri[:,[1,2,0]].ravel()),axis=1),axis=1)
    edges,count=np.unique(edges[active[edges].any(1)],axis=0,return_counts=True)
    lengths=np.linalg.norm(p[edges[:,0]]-p[edges[:,1]],axis=1)
    keep=lengths>1.e-7;edges,count,lengths=edges[keep],count[keep],lengths[keep]
    if not len(edges):return 0
    # Greedy independent sets avoid simultaneous incompatible edge updates.
    adj={i:[] for i in np.flatnonzero(active)}
    for a,b in edges:
        if active[a]:adj[a].append(b)
        if active[b]:adj[b].append(a)
    color=np.full(len(p),-1,int)
    for i,other in adj.items():
        if not other:continue
        taken=set(color[other]);c=0
        while c in taken:c+=1
        color[i]=c
    blocks=[]
    for c in range(color.max()+1):
        rows=np.flatnonzero(color==c);take=(color[edges]==c).any(1)
        a,b=edges[take].T;u=np.where(color[a]==c,a,b);v=np.where(u==a,b,a)
        blocks.append((rows,u,v,np.searchsorted(rows,u),lengths[take,None],count[take,None]))
    z=values[:,1].astype(float);initial=z.copy();total=values[:,:2].sum(1)
    terms=[];point=np.c_[p,np.ones(len(p))]
    for name,low,high,factor in (('roll',.031,.247,1.),('squat',.024,.171,1.75),('run',.109,.26,.18),('bend',.03,.15,.18)):
        matrices=sk.fk(POSES[name])[1][sk.palette];q=np.zeros_like(p)
        for c in range(8):
            q+=np.einsum('ijk,ik->ij',matrices[bones[:,c]],point)*values[:,c,None]/255
        delta=np.einsum('ijk,ik->ij',matrices[bones[:,1]]-matrices[bones[:,0]],point)/255
        terms.append((q-z[:,None]*delta,delta,low,high,factor))
    for step in (24,12,6,4,3,2,1,1,1):
        for rows,u,v,index,length,mult in blocks:
            candidates=np.clip(z[rows,None]+step*np.arange(-2,3),0,total[rows,None])
            cost=.12*((candidates-initial[rows,None])/255)**2
            for q,D,low,high,factor in terms:
                base=q[u]-q[v]-D[v]*z[v,None]
                strain=abs(np.linalg.norm(base[:,None,:]+candidates[index,:,None]*D[u,None,:],axis=2)/length-1)
                loss=strain+8*np.maximum(strain-.32,0)**2+.12*(strain>low)+.70*(strain>high)
                np.add.at(cost,index,loss*mult*factor)
            z[rows]=candidates[np.arange(len(rows)),cost.argmin(1)]
    changed=z!=initial
    values[changed,1]=z[changed];values[changed,0]=total[changed]-z[changed]
    rank=np.argsort(-values.astype(int),axis=1,kind='stable')
    sel=changed[rev];idx=rev[sel]
    j[sel]=np.take_along_axis(bones[idx],rank[idx],axis=1)
    w[sel]=np.take_along_axis(values[idx],rank[idx],axis=1)
    j[w==0]=0
    return int(sel.sum())
