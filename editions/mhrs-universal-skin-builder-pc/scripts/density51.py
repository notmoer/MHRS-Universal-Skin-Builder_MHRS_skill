"""Deterministic local edge collapse on the PMX intermediate, never the source file."""
import re
import numpy as np
import seams

PROTECT=re.compile(r'脸|臉|眼|目元|眉|睫|瞳|口腔|嘴|指甲|手指|顔|face|eyelash|eyebrow|iris|pupil|fingers?|nails?',re.I)
HAIR=re.compile(r'发丝|髪|髮絲|頭髮|头发|^发\s*/|\bhair\b',re.I)

def tags(data,pattern):
    return np.array([bool(pattern.search(m['name']+' '+m.get('en_name',''))) for m in data['materials']])

def edges(f):
    return f.ravel(),f[:,[1,2,0]].ravel()

def cross2(a,b):return a[:,0]*b[:,1]-a[:,1]*b[:,0]

def collapse(p,n,uv,f,mat,dom,protect,budget):
    # Only collapse interior manifold edges. At most one endpoint of each
    # triangle may move per pass. Keep the complete target vertex (incl. skin).
    nv=len(p);u,v=edges(f);lo=np.minimum(u,v);hi=np.maximum(u,v)
    code=lo.astype(np.int64)*nv+hi;order=code.argsort(kind='stable');key=code[order]
    start=np.flatnonzero(np.r_[True,key[1:]!=key[:-1]]);cnt=np.diff(np.r_[start,len(key)])
    border=order[start[cnt!=2]];locked=protect.copy();locked[u[border]]=True;locked[v[border]]=True
    pair=start[cnt==2];i=order[pair];j=order[pair+1]
    seam=(mat[i//3]!=mat[j//3])|(u[i]!=v[j]);locked[u[i[seam]]]=True;locked[v[i[seam]]]=True
    a=u[i];b=v[i];good=(~locked[a])&(~locked[b])&(a!=b)&(dom[a]==dom[b])
    a,b=a[good],b[good]
    delta=p[a]-p[b];dot=(n[a]*n[b]).sum(1);duv=np.linalg.norm(uv[a]-uv[b],axis=1)
    cost=(delta*delta).sum(1)*(1+25*np.maximum(0.,1-dot)+8*duv)
    rank=np.argsort(np.where((dot>.60)&(duv<.30),cost,np.inf),kind='stable');rank=rank[np.isfinite(cost[rank])&(dot[rank]>.60)&(duv[rank]<.30)]
    a,b=a[rank],b[rank];idx=np.arange(len(a));best=np.full(nv,len(a),dtype=np.int64)
    np.minimum.at(best,a,idx);np.minimum.at(best,b,idx);win=(best[a]==idx)&(best[b]==idx)
    a,b=a[win],b[win];degree=np.bincount(u,minlength=nv);swap=degree[a]>degree[b];a,b=np.where(swap,b,a),np.where(swap,a,b)
    # Distinct collapses may not change the same triangle. Link condition:
    # exactly two common neighbours, no duplicate surviving triangle.
    priority=np.full(nv,len(a),dtype=np.int64);priority[a]=np.arange(len(a));best=priority.copy()
    np.minimum.at(best,u,priority[v]);np.minimum.at(best,v,priority[u]);keep=best[a]==priority[a];a,b=a[keep],b[keep]
    remap=np.arange(nv);remap[a]=b;which=remap!=np.arange(nv)
    around=which[u];other=v[around];target=remap[u[around]]
    links=np.minimum(target,other).astype('i8')*nv+np.maximum(target,other)
    found=np.searchsorted(key,links);shared=key[np.minimum(found,len(key)-1)]==links
    common=np.bincount(u[around][shared],minlength=nv);bad=common!=2
    changed=which[f].any(1);old=f[changed];new=remap[old]
    live=(new[:,0]!=new[:,1])&(new[:,1]!=new[:,2])&(new[:,2]!=new[:,0]);old=old[live];new=new[live]
    def area(coords,t,fn):return fn(coords[t[:,1]]-coords[t[:,0]],coords[t[:,2]]-coords[t[:,0]])
    x,y=area(p,old,np.cross),area(p,new,np.cross);xx=(x*x).sum(1);yy=(y*y).sum(1)
    fail=((x*y).sum(1)<=.45*np.sqrt(xx*yy))|(yy<.0025*xx)
    s,t=area(uv,old,cross2),area(uv,new,cross2);fail|=(np.abs(s)>1.e-13)&(s*t<=0)
    bad[old[fail].ravel()]=True
    # Reject tetrahedral and repeated surviving faces around a changed vertex.
    if len(new):
        def triple_key(tri):
            key3=np.sort(tri.astype(np.int64),axis=1)
            return (key3[:,0]*nv+key3[:,1])*nv+key3[:,2]
        keys=triple_key(new)
        _,inv,counts=np.unique(keys,return_inverse=True,return_counts=True)
        duplicate=(counts[inv.reshape(-1)]>1)|np.isin(keys,triple_key(f[~changed]))
        bad[old[duplicate].ravel()]=True
    ok=np.flatnonzero(~bad[a])[:budget];a,b=a[ok],b[ok]
    remap=np.arange(nv);remap[a]=b;out=remap[f]
    keept=~((out[:,0]==out[:,1])|(out[:,1]==out[:,2])|(out[:,2]==out[:,0]))
    if len(f)-int(keept.sum())!=2*len(a):raise ValueError('减面发现重复索引面或非流形折叠')
    return out[keept],keept,len(a)

def reduce(data,mode='if_needed',target=260000,tri_limit=490000,adaptive=False):
    nv=len(data['weights']);nt=len(data['faces'])//3
    rec=dict(mode=mode,before=[nv,nt],after=[nv,nt],budget=[target,tri_limit],passes=[],applied=False)
    if mode=='never' or (mode=='if_needed' and nv<=target and nt<=tri_limit):
        if nv>450000 or nt>1500000:raise ValueError('超出原始构建上限，请启用 --decimate if_needed')
        return rec
    if mode=='always':target=min(target,max(3,int(nv*.8)))
    rec['budget']=[target,tri_limit]
    p,n,uv=[np.asarray(data[k],float).reshape(nv,w) for k,w in [('positions',3),('normals',3),('uvs',2)]]
    f=np.asarray(data['faces'],np.int32).reshape(-1,3);mat=seams.material_ids(data)
    if f.min()<0 or f.max()>=nv or not all(np.isfinite(x).all() for x in (p,n,uv)):raise ValueError('减面前网格索引或坐标异常')
    if any(not 0<=k<len(data['bones']) for row in data['weights'] for k,w in row if w>0):raise ValueError('减面前骨骼索引异常')
    protected=np.zeros(nv,bool);protected[f[tags(data,PROTECT)[mat]]]=True
    dom=np.fromiter((row[0][0] for row in data['weights']),np.int32,nv)
    digit=np.array([bool(re.search('Finger|指',b['name'],re.I)) for b in data['bones']]);protected|=digit[dom]
    before=np.bincount(mat,minlength=len(data['materials']));protected[f[before[mat]<64]]=True
    active=nv;rec['protected_vertices']=int(protected.sum())
    for _ in range(36):
        need=max(active-target,(len(f)-tri_limit+1)//2)
        if need<=0:break
        f,mask,removed=collapse(p,n,uv,f,mat,dom,protected,need)
        mat=mat[mask];active-=removed;rec['passes'].append(removed)
        if not removed:break
    vi,idx=np.unique(f,return_inverse=True);idx=idx.ravel();after=np.bincount(mat,minlength=len(before))
    if not np.array_equal(before>0,after>0) or not len(vi):raise ValueError('材质丢失，拒绝减面结果')
    if len(vi)>450000 or len(f)>1500000:raise ValueError(f'保护边界后仍有 {len(vi)} 顶点 / {len(f)} 面，需先分区简化')
    if len(vi)==nv:raise ValueError('没有可安全折叠的内部边，未删减材质或保护区')
    if adaptive and target<len(vi)<=300000 and len(f)<=tri_limit:
        rec['requested_budget']=[target,tri_limit];target=300000
        rec.update(budget=[target,tri_limit],adjustment='protected_vertex_floor')
    if len(vi)>target or len(f)>tri_limit:raise ValueError(f'保护后剩余 {len(vi)} 顶点 / {len(f)} 面，未达到预算 {target}/{tri_limit}；请提高预算，不能强删衣片')
    data.update(positions=p[vi].ravel(),normals=n[vi].ravel(),uvs=uv[vi].ravel(),faces=idx,weights=[data['weights'][i] for i in vi])
    start=0
    for item,count in zip(data['materials'],after):
        item.update(face_start=start,face_vertex_count=int(count)*3);start+=3*int(count)
    data['meta'].update(vertex_count=len(vi),face_index_count=len(idx),triangle_count=len(f))
    rec.update(applied=True,after=[len(vi),len(f)],target_met=len(vi)<=target and len(f)<=tri_limit,materials_before=before.tolist(),materials_after=after.tolist())
    return rec

def hair_support(data,targets):
    tri=np.asarray(data['faces']).reshape(-1,3);flag=tags(data,HAIR)[seams.material_ids(data)]
    head=next((i for i,b in enumerate(data['bones']) if targets[i]=='Head_00' and re.fullmatch(r'(?:J_Bip_C_)?Head(?:_00)?|頭|头',b['name'],re.I)),None)
    if head is None or not flag.any():return 0
    valid=np.zeros(len(data['weights']),bool);valid[tri[flag]]=True;valid[tri[~flag]]=False
    count=0
    for i in np.flatnonzero(valid):
        row=data['weights'][i];spill=sum(w for k,w in row if targets[k] in ('Spine_00','Spine_01','Waist_00'))
        if not spill or any(targets[k] not in ('Head_00','Spine_00','Spine_01','Waist_00') for k,w in row):continue
        keep=[(k,w) for k,w in row if targets[k]=='Head_00' and k!=head]
        keep.append((head,spill+sum(w for k,w in row if k==head)))
        data['weights'][i]=sorted(keep,key=lambda pair:-pair[1]);count+=1
    return count
