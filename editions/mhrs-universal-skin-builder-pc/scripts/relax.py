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
