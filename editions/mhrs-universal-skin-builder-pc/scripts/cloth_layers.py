"""Conservative skirt edit guard in fitted metres. No face removal or reweighting."""
import numpy as np

import garment
import skirt_pose as sp


RANGE = .006       # Search locally, not across a whole skirt or an opposite panel.
EPS = .000002      # Float32 readback / coincident-corner tolerance, metres.


def _matches(x, tri, si, other):
    """Return corresponding triangles, aligned corners, and winding classification.

    A close centroid is only a broad-phase hint. Require a bijection on all three
    corners, locally parallel surfaces and near-normal offsets at every non-seam
    corner. Tangential neighbours, e.g. adjacent coplanar trim, are not lining.
    """
    from scipy.spatial import cKDTree
    t = x[tri]
    n = sp._normals(t)
    center = t.mean(1)
    tree = cKDTree(center[other])
    selected = np.zeros(len(t),bool); selected[si] = True
    out = []
    queries = 0
    for start in range(0,len(si),2048):
        ids = si[start:start+2048]
        count = tree.query_ball_point(center[ids],RANGE,return_length=True)
        queries += int(count.sum())
        if queries > 3000000 or count.sum() > 250000:
            raise ValueError('dense cloth pairing; no partial edit')
        near = cKDTree(center[ids]).sparse_distance_matrix(tree,RANGE,output_type='ndarray')
        a,b = ids[near['i']],other[near['j']]
        cosine = sp._dot(n[a],n[b])
        keep = ((a<b) | ~selected[b]) & (np.abs(cosine)>=.95)
        a,b = a[keep],b[keep]
        if not len(a):
            continue
        d2 = np.sum((t[a,:,None]-t[b,None,:])**2,axis=-1)
        order = d2.argmin(2)
        valid = (np.diff(np.sort(order,axis=1),axis=1)>0).all(1)
        mapped = np.take_along_axis(tri[b],order,axis=1)
        delta = x[mapped]-t[a]
        dist = np.linalg.norm(delta,axis=2)
        gap = sp._dot(delta,n[a,None])
        valid &= (dist.max(1)<=RANGE) & ((np.abs(gap)>=.94*dist) | (dist<=EPS)).all(1)
        valid &= (gap.min(1)>=-EPS) | (gap.max(1)<=EPS)
        # Kind -1: coincident reverse; 0: coincident duplicate; 1: spaced pair.
        kind = np.where(dist.max(1)>EPS,1,np.where(cosine[keep]<0,-1,0))
        if valid.any():
            out.append(np.column_stack((a,b,mapped,kind))[valid])
    if not out:
        return np.empty((0,6),np.int64)
    rows = np.concatenate(out)
    return rows[np.lexsort((rows[:,1],rows[:,0]))]


class Guard:
    def __init__(self,x,tri,si,li):
        self.tri = tri
        self.si = si
        self.other = np.setdiff1d(np.arange(len(tri)),li)
        rows = _matches(x,tri,si,self.other)
        self.pair = rows[:,:2]
        self.left = tri[rows[:,0]]
        self.right = rows[:,2:5]
        self.kind = rows[:,5]
        # Weld only for choosing a displacement. Never merge geometry, UVs or skin.
        _,rev = np.unique(x,axis=0,return_inverse=True)
        self.weld = rev.ravel()
        self.group = garment.islands(int(self.weld.max())+1,
            self.weld[self.left.ravel()],self.weld[self.right.ravel()])[self.weld]
        self.size = np.bincount(self.group)
        # Only referenced vertices survive export. Count locked skirt positions
        # (not output vertex indices) so material/UV splits cannot change replay.
        fixed = np.zeros(len(x),bool)
        outside = np.ones(len(tri),bool); outside[si] = False
        fixed[tri[outside]] = True
        self.locked = self.propagate(fixed)
        self.info = dict(method='corner_normal_v1',range_mm=RANGE*1000,tolerance_mm=EPS*1000,
            reverse_pairs=int((self.kind<0).sum()),duplicate_pairs=int((self.kind==0).sum()),
            matched_pairs=int((self.kind>0).sum()),
            locked_vertices=int(len(np.unique(self.weld[tri[si]][self.locked[tri[si]]]))),
            nonleg_faces=len(self.other),sample_face_pairs=self.pair[:8].tolist(),
            scope='local matched corners; moved skirt vs non-leg strict crossings; static LBS only')

    def propagate(self,pinned):
        return np.bincount(self.group[pinned],minlength=len(self.size))[self.group]>0

    def couple(self,delta,pinned):
        # A split island cannot be kept or rejected one layer at a time.
        mean = np.column_stack([np.bincount(self.group,weights=c) for c in delta.T])/self.size[:,None]
        mean[self.group[pinned]] = 0
        return mean[self.group]

    def _gaps(self,old,new,left,right):
        # Use the same oriented local axis for both versions of a given pose.
        # Winding reversal on export flips BOTH signs; the decision is invariant.
        axis = sp._normals(old[left])[:,None]
        a,b = old[right]-old[left],new[right]-new[left]
        before,after = sp._dot(a,axis),sp._dot(b,axis)
        length = np.linalg.norm(a,axis=2)
        drift = np.linalg.norm(b-a,axis=2)
        bad = ((before>EPS)&(after<=EPS)) | ((before < -EPS)&(after >= -EPS))
        bad |= drift > EPS + .20*length
        return bad.any(1)

    def _new_hits(self,old,new,tri,moved):
        # Compare exact face identities, not just totals. Shared-edge contacts
        # are seams. An isolated shared point does not excuse a strict crossing.
        a = new[tri[moved]]
        b = new[tri[self.other]]
        near = ((b.max(1)>=a.min((0,1))) & (b.min(1)<=a.max((0,1)))).all(1)
        hits = sp.pairs(a,b[near])
        i,j = moved[hits[:,0]],self.other[near][hits[:,1]]
        shared = (self.weld[self.tri[i]][:,:,None]==self.weld[self.tri[j]][:,None,:]).any(2).sum(1)
        i,j = i[shared<2],j[shared<2]
        fresh = ~sp.crossings(old[tri[i]],old[tri[j]])
        return np.unique(np.sort(np.column_stack((i[fresh],j[fresh])),axis=1),axis=0)

    def check(self,sk,x,y,j,w):
        changed = np.any(x!=y,axis=1)
        moved = self.si[changed[self.tri[self.si]].any(1)]
        if not len(moved) or self.locked[changed].any():
            return dict(ok=False,reason='unmoved or locked layer')
        # Validate the weld even on readback, where one source index can become
        # several output vertices. Never accept a split UV seam or paired edit.
        delta = y-x
        if np.any(np.linalg.norm(delta-self.couple(delta,self.locked),axis=1)>EPS):
            return dict(ok=False,reason='split coupled displacement')
        ids,inv = np.unique(self.tri[self.other],return_inverse=True)
        tri = np.zeros_like(self.tri); tri[self.other] = inv.reshape(-1,3)
        left = np.searchsorted(ids,self.left); right = np.searchsorted(ids,self.right)
        def samples():
            yield 'bind',x[ids],y[ids]
            for (name,old),(key,new) in zip(sp._posed(sk,x,j,w,ids),sp._posed(sk,y,j,w,ids)):
                if name!=key:
                    raise ValueError('layer pose mismatch')
                yield name,old,new
        result = dict(ok=True,moved_faces=len(moved),poses={},matched_samples=3*len(left))
        for name,old,new in samples():
            gap = self._gaps(old,new,left,right)
            hits = self._new_hits(old,new,tri,moved)
            result['poses'][name] = dict(gap_failures=int(gap.sum()),new_crossings=len(hits))
            if gap.any() or len(hits):
                result.update(ok=False,failed_pose=name,gap_faces=self.pair[gap][:8].tolist(),
                              crossing_faces=hits[:8].tolist())
                break
        return result
