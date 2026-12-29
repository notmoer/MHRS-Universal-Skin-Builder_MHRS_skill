"""Local guard for split stocking/thigh boundaries. No PMX or topology edits."""
import numpy as np
import garment


def helpers(bones, anchors, targets, matches):
    # Paired hip helpers are NOT fit anchors. Never overwrite explicit mapping.
    if not {'Waist_00','L_Leg_00','R_Leg_00','L_Leg_01','R_Leg_01'} <= anchors.keys():
        return
    selected=[]
    for side in 'LR':
        ids=[i for i,b in enumerate(bones) if b['name'].lower()=='mf_bottom_bon_'+side.lower()]
        if len(ids)!=1 or targets[ids[0]]:return
        i=ids[0];hip=anchors[side+'_Leg_00'];knee=anchors[side+'_Leg_01'];waist=anchors['Waist_00']
        if bones[i]['parent']<0 or bones[i]['parent']!=bones[waist]['parent']:return
        if not all('pos' in bones[k] for k in (i,hip,knee)):return
        p,h,k=[np.asarray(bones[t]['pos']) for t in (i,hip,knee)]
        if not np.linalg.norm(p-h)<=.005*np.linalg.norm(k-h):return
        selected.append(i)
    for i in selected:
        targets[i]='Waist_00'; matches[i]=('Waist_00',9,'paired_hip_helper')


def rings(x,f,hose):
    # Require two opposite directed edges on different charts, not nearest points.
    if not hose.any() or hose.all():return
    _,p=np.unique(x,axis=0,return_inverse=True);p=p.reshape(-1)
    u=f.ravel();v=f[:,[1,2,0]].ravel();a,b=p[u],p[v]
    key=np.minimum(a,b)*np.int64(len(x))+np.maximum(a,b)
    order=key.argsort(kind='stable');start,cnt=np.unique(key[order],return_index=True,return_counts=True)[1:]
    i=start[cnt==2];l,r=order[i],order[i+1]
    ok=(hose[l//3]!=hose[r//3])&(a[l]==b[r])&(b[l]==a[r])&(a[l]!=b[l])
    adj={}; pairs={}
    for j,k in zip(l[ok],r[ok]):
        if not hose[j//3]:j,k=k,j
        for q,t,o in ((u[j],v[k],v[j]),(v[j],u[k],u[j])):
            adj.setdefault(p[q],set()).add(p[o]);pairs.setdefault(p[q],set()).add((int(q),int(t)))
    seen=set()
    for key in adj:
        if key in seen:continue
        todo=[key];group=set()
        while todo:
            i=todo.pop()
            if i in group:continue
            group.add(i);todo.extend(adj[i]-group)
        seen.update(group)
        if 8<=len(group)<=512 and all(len(adj[i])==2 for i in group):
            yield sorted(set.union(*(pairs[i] for i in group)))


def align(data,x,f,W,names,src,report,paired=False):
    if not data.get('materials') or 'Waist_00' not in names:return
    if data.get('_leg_aliases'):
        materials=[dict(m,name='stockings') if i in data['_leg_aliases'] else m for i,m in enumerate(data['materials'])]
        data_for_mask=dict(data,materials=materials)
    else:data_for_mask=data
    hose=garment.hosiery_mask(data_for_mask);waist=names.index('Waist_00')
    groups=[]; fixed=[]
    for pairs in rings(x,f,hose):
        a,b=np.asarray(pairs).T;both=np.unique([a,b])
        for side in 'LR':
            bone=side+'_Leg_00';knee=side+'_Leg_01'
            if bone not in names or knee not in src:continue
            idx=names.index(bone);axis=src[knee]-src[bone];length=np.linalg.norm(axis)
            if length<1e-6:continue
            rel=x-src[bone];t=rel@axis/(length*length)
            radius=np.linalg.norm(rel-t[:,None]*axis,axis=1)/length
            if not ((t[a]>.25)&(t[a]<.82)&(radius[a]<.36)).all():continue
            if W[a,idx].min()<.72:continue
            if (W[both,idx]+W[both,waist]).min()<.99999:continue
            if W[b,idx].min()<.55 and W[b,waist].min()<.98:continue
            if set(a)&set(b):continue
            bad=bool(W[b,waist].min()>=.98)
            if not paired and not bad:continue
            # Never propagate through the waist or to adjacent skirt islands.
            upper=f[~hose];valid=(t>.02)&(t<.85)&(radius<.35)&(W[:,idx]+W[:,waist]>.99999)
            valid &= (x[:,0]-src['Waist_00'][0])*(src[bone][0]-src['Waist_00'][0])>0
            edges=upper[:,[0,1,1,2,2,0]].reshape(-1,2);edges=edges[valid[edges].all(1)]
            # Follow paired edges across UV cuts, never lone touching points.
            import seams
            _,_,weld,_=seams.groups(x,upper,W)
            island=garment.islands(len(x),*weld[edges].T)[weld]
            band=np.flatnonzero(valid & np.isin(island,island[b]))
            if not len(band) or not valid[b].all() or t[band].min()>t[a].mean()-.015:continue
            blend=np.clip((t[band]-.035)/.19,0,1);blend=blend*blend*(3-2*blend)
            val=np.maximum(W[band,idx],blend)
            changed=int(np.count_nonzero(val>W[band,idx]+1e-6))
            W[band,waist]=1-val;W[band,idx]=val
            W[both]=0;W[both,idx]=1
            groups.append(dict(side=side,pairs=pairs,recovered=bad,band_vertices=changed))
            fixed.append((both,bone));break
    if groups:
        data['_cuff_lock']=fixed
        report['leg_seams']=groups


def lock(data,j,w,ref):
    for points,name in data.get('_cuff_lock',[]):
        key=list(ref.skin_bone_names).index(name)
        j[points]=0;w[points]=0;j[points,0]=key;w[points,0]=255


def check(mesh,source,groups,strict=True):
    import diagnose
    if not 1<=len(groups)<=32 or any(g['side'] not in ('L','R') or not 8<=len(g['pairs'])<=1024 for g in groups):
        raise ValueError('leg_seam: invalid group')
    sk=diagnose._Rig(mesh); scene=diagnose._Scene([mesh],sk)
    points={i:[] for group in groups for pair in group['pairs'] for i in pair}
    for i,v in enumerate(source):
        if v in points:points[v].append(i)
    if not points or not all(points.values()):raise ValueError('leg_seam: missing source vertices')
    result={}; poses=dict(diagnose.POSES,stance={'L_Leg_00':(0,0,.21),'R_Leg_00':(0,0,-.21)})
    for g in groups:
        side=g['side']
        if sum(len(points[a])*len(points[b]) for a,b in g['pairs'])>65536:
            raise ValueError('leg_seam: ambiguous source mapping')
        pairs=[(i,j) for a,b in g['pairs'] for i in points[a] for j in points[b]]
        u,v=np.asarray(pairs).T;skin=mesh.streams[4][np.unique([u,v])]
        key=list(mesh.skin_bone_names).index(side+'_Leg_00')
        support=np.where(skin[:,:8]==key,skin[:,8:],0).sum(1)
        gaps={}
        for name,rot in poses.items():
            p=scene.lbs(sk.fk(rot)[1]);gaps[name]=float(np.linalg.norm(p[u]-p[v],axis=1).max()*1000)
        ok=bool(min(support)==255 and max(gaps.values())<=.1)
        result[side+str(len(result))]=dict(ok=ok,pairs=len(g['pairs']),min_support=int(min(support)),max_mm=gaps)
        if strict and not ok:raise ValueError('leg_seam: cuff detached '+side)
    return result
