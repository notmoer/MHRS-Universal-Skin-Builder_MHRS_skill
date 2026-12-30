"""Match actual paired UV seam edges, not coincident positions alone."""
import numpy as np


def groups(xyz,faces,weights,materials=None,normals=None):
    n=len(xyz); tri=np.asarray(faces,dtype=np.int64).reshape(-1,3)
    _,pos,count=np.unique(xyz,axis=0,return_inverse=True,return_counts=True)
    pos=pos.reshape(-1); duplicate=count[pos]>1
    parent=np.arange(n)
    material=np.zeros(len(tri),dtype=int) if materials is None else np.asarray(materials)
    if material.shape!=(len(tri),):raise ValueError('wrong material count for seam analysis')
    # At a UV split both endpoints have a corresponding directed edge on the
    # other chart. Ignore non-manifold edges and point-only contacts.
    u=tri.ravel(); v=tri[:,[1,2,0]].ravel(); take=(duplicate[u]|duplicate[v])&(pos[u]!=pos[v])
    i=np.flatnonzero(take); a=pos[u[i]]; b=pos[v[i]]
    key=np.minimum(a,b)*np.int64(n)+np.maximum(a,b)
    order=key.argsort(kind='stable'); key=key[order]; i=i[order]
    start,cnt=np.unique(key,return_index=True,return_counts=True)[1:]; start=start[cnt==2]
    left,right=i[start],i[start+1]
    keep=(pos[u[left]]==pos[v[right]])&(material[left//3]==material[right//3])
    left,right=left[keep],right[keep]
    for x,y in zip(left,right):
        pairs=((u[x],v[y]),(v[x],u[y]))
        if all(a==b for a,b in pairs):continue
        if any(np.abs(weights[a]-weights[b]).sum()>.10 for a,b in pairs):continue
        if normals is not None and any(normals[a]@normals[b]<.7 for a,b in pairs):continue
        for a,b in pairs:
            while parent[a]!=a:a=parent[a]
            while parent[b]!=b:b=parent[b]
            parent[max(a,b)]=min(a,b)
    while np.any(parent!=parent[parent]):parent=parent[parent]
    # Continue in coordinate order to make unchanged charts deterministic.
    first=np.flatnonzero(parent==np.arange(n)); first=first[np.argsort(pos[first],kind='stable')]
    reverse=np.empty(n,dtype=int);reverse[first]=np.arange(len(first));weld=reverse[parent]
    return xyz[first],first,weld,np.bincount(weld,minlength=len(first))


def material_ids(data):
    if 'materials' not in data:return None
    counts=[m['face_vertex_count'] for m in data['materials']]
    if any(c<0 or c%3 for c in counts) or sum(counts)!=np.size(data['faces']):raise ValueError('invalid material face ranges')
    return np.repeat(np.arange(len(counts)),np.asarray(counts,dtype=int)//3)


def waist_pairs(xyz, pos, normal, faces, allowed, center, span, scale):
    """Find chart boundaries which were one curve before segment fitting.

    Use PMX geometry as evidence, but measure all displacements in fitted metres.
    Never weld an isolated contact, a second shell or an ambiguous third edge.
    """
    from scipy.spatial import cKDTree
    if not np.isfinite([scale,span]).all() or min(scale,span)<=0:
        raise ValueError('invalid waist frame')
    x,y,z=((pos-center)/span).T
    use=allowed & (abs(x)<.40) & (abs(z)<.32) & (y>-.48) & (y<.35)
    f=np.asarray(faces).reshape(-1,3)
    edges=np.stack([f.ravel(),f[:,[1,2,0]].ravel()],1)
    _,idx,count=np.unique(np.sort(edges,1),axis=0,return_index=True,return_counts=True)
    index=idx[count==1]
    index=index[use[edges[index]].all(1)]
    edge=edges[index]
    if not len(edge):return []
    # In source space only tolerate export round-off (10 micrometres).
    raw=xyz[edge]*scale
    distances,near=cKDTree(raw.mean(1)).query(raw.mean(1),3,distance_upper_bound=1.e-5)
    valid=(near[:,1]<len(edge))&(near[:,2]==len(edge))
    i=np.flatnonzero(valid);k=near[i,1]
    # A zero-distance tie need not return the query edge first.
    k=np.where(i==k,near[i,0],k)
    take=(i<k)&valid[k];i,k=i[take],k[take]
    a,b=edge[i],edge[k,::-1]
    same=np.linalg.norm(raw[i]-raw[k,::-1],axis=2).max(1)<=1.e-5
    close=np.linalg.norm(pos[a]-pos[b],axis=2).max(1)<=min(.004,.009*span)
    facing=(normal[a]*normal[b]).sum(2).min(1)>-.25
    # Do not attach two overlapping panels with their interiors on the same side.
    third=f[index//3]
    axis=pos[a[:,1]]-pos[a[:,0]]
    n1=np.cross(axis,pos[third[i]].mean(1)-pos[a].mean(1))
    n2=np.cross(axis,pos[third[k]].mean(1)-pos[b].mean(1))
    good=same & close & facing & ((n1*n2).sum(1)<0)
    adj={}
    for left,right in zip(a[good],b[good]):
        u,v=[tuple(sorted((int(m),int(n)))) for m,n in zip(left,right)]
        if u==v:continue
        adj.setdefault(u,set()).add(v);adj.setdefault(v,set()).add(u)
    groups={};seen=set()
    for root in sorted(adj):
        if root in seen:continue
        stack=[root];arc=set()
        while stack:
            node=stack.pop()
            if node in arc:continue
            arc.add(node);stack.extend(adj[node]-arc)
        seen.update(arc)
        if len(arc)<3 or any(len(adj[v])>2 for v in arc):continue
        for u,v in sorted(arc):
            if u==v:continue
            group=groups.get(u,{u}) | groups.get(v,{v})
            for q in group:groups[q]=group
    # A chart corner can be split a second time. Only include copies on
    # matching reverse edges connected to a confirmed multi-edge arc.
    for left,right in zip(a[good],b[good]):
        for u,v in zip(left,right):
            u,v=int(u),int(v)
            if u==v or (u not in groups and v not in groups):continue
            group=groups.get(u,{u}) | groups.get(v,{v})
            for q in group:groups[q]=group
    return [sorted(group) for u,group in sorted(groups.items()) if u==min(group)]


def align_waist(data, xyz, pos, normal, faces, names, weights, pivots, report):
    data.pop('_waist',None)
    plan=report['waist_seams']=dict(status='NOT_APPLICABLE',groups=[])
    if not {'Waist_00','L_Leg_00','L_Leg_01'}<=pivots.keys():return
    span=float(np.linalg.norm(pivots['L_Leg_00']-pivots['L_Leg_01']))
    center=pivots['Waist_00']
    anatomical=np.array([k in ('Waist_00','Spine_00','Spine_01','L_Leg_00','R_Leg_00') for k in names])
    allowed=weights[:,anatomical].sum(1)>.90
    for ids,_ in data.get('_cuff_lock',[]):allowed[ids]=False
    if data.get('_part_rows'):
        import parts50
        parts=parts50.classify(data['_part_rows'])
        for i in np.flatnonzero(allowed):
            if any(w>0 and parts.get(b) in ('breast','skirt','hair') for b,w in data['weights'][i]):allowed[i]=False
    groups=waist_pairs(xyz,pos,normal,faces,allowed,center,span,report['scale'])
    if not groups:return
    # Ordinary same-panel UV splits already have a continuity pass in groups().
    # Only activate the waist pass with a material transition or a skin break.
    material=material_ids(data)
    if material is not None:
        tags=np.full(len(pos),-1,int)
        tags[faces.ravel()]=np.repeat(material,3)
        def split(ids):
            return (len(set(tags[ids]))>1 or
                    len({tuple(sorted((b,float(v)) for b,v in data['weights'][i] if v>0)) for i in ids})>1)
        if not any(split(ids) for ids in groups):
            plan['reason']='continuous_uv_only'
            return
    fitted=pos.copy();pivot=[]
    for group in groups:
        mean=pos[group].mean(0);fitted[group]=mean
        pivot.append(bool(.06*span<mean[1]-center[1]<.155*span and
                          np.max(weights[group,names.index('Waist_00')])>.4))
    def area(p):
        a,b,c=p.astype('<f4').astype(float)[faces.T]
        return np.cross(b-a,c-a)
    old,new=area(pos),area(fitted)
    if ((np.linalg.norm(old,axis=1)>1.e-10)&((old*new).sum(1)<=0)).any():
        raise ValueError('waist seam: unsafe triangle after alignment')
    plan.update(status='PAIRED',groups=groups,max_move_mm=float(np.linalg.norm(pos-fitted,axis=1).max()*1000))
    pos[:]=fitted
    data['_waist']=(groups,pivot)


def lock_waist(data,j,w,ref):
    groups,pivot=data['_waist'];waist=list(ref.skin_bone_names).index('Waist_00')
    for ids,anchor in zip(groups,pivot):
        totals=np.bincount(j[ids].ravel(),weights=w[ids].ravel(),minlength=len(ref.skin_bone_names))
        if anchor:
            totals[:]=0;totals[waist]=1
        top=np.argsort(-totals,kind='stable')[:6];values=totals[top]
        if values.sum()<=0:raise ValueError('waist seam: empty support')
        packed=np.rint(values*255/values.sum()).astype(int);packed[0]+=255-int(packed.sum())
        j[ids]=0;w[ids]=0
        j[ids,:len(top)]=np.where(packed,top,0);w[ids,:len(top)]=packed


def check_waist(mesh,source,plan):
    """Recheck every UV/draw duplicate from the actual output, not source estimates."""
    import diagnose
    groups=plan['groups']
    if not groups and plan['status']=='NOT_APPLICABLE':return dict(status='NOT_APPLICABLE',groups=0)
    if not groups or plan['status']!='PAIRED':raise ValueError('waist seam: invalid record')
    lookup={}
    for i,src in enumerate(source):lookup.setdefault(int(src),[]).append(i)
    pairs=[];seen=set()
    for group in groups:
        if len(group)<2 or any(type(i) is not int or i not in lookup for i in group) or len(set(group))!=len(group) or seen.intersection(group):
            raise ValueError('waist seam: ambiguous source map')
        seen.update(group);ids=[v for i in group for v in lookup[i]]
        pairs.extend((ids[0],v) for v in ids[1:])
    a,b=np.asarray(pairs).T
    for stream in (0,4):
        if not np.array_equal(mesh.streams[stream][a],mesh.streams[stream][b]):
            raise ValueError('waist seam: detached position or weights')
    sk=diagnose._Rig(mesh);scene=diagnose._Scene([mesh],sk);gaps={}
    poses=dict(diagnose.POSES,split={'L_Leg_00':(-.8,0,.68),'R_Leg_00':(-.7,0,-.68)},
               raise_L={'L_Leg_00':(-1.65,0,.25)},raise_R={'R_Leg_00':(-1.65,0,-.25)})
    for key,pose in poses.items():
        p=scene.lbs(sk.fk(pose)[1]);gaps[key]=float(np.linalg.norm(p[a]-p[b],axis=1).max()*1000)
    if not all(np.isfinite(v) and v<=1.e-6 for v in gaps.values()):raise ValueError('waist seam: pose separation')
    return dict(status='VERIFIED',groups=len(groups),pairs=len(pairs),max_mm=gaps)
