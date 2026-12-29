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
