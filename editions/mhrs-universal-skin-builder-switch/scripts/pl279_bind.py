"""Transfer anatomical skin from the fitted pl279 reference before local physics."""
import hashlib
import numpy as np
from scipy.spatial import cKDTree


def surface(mesh, parents):
    palette=list(mesh.skin_bone_names)
    body=[s for s in palette if not s.startswith('MhBone_')]
    lookup={s:i for i,s in enumerate(body)}
    redirect=[]
    for i in mesh.skin_to_full:
        i=int(i)
        while i>=0 and mesh.bone_names[i] not in lookup:
            i=parents[i]
        if i<0:raise ValueError('pl279: local bone without anatomical parent')
        redirect.append(lookup[mesh.bone_names[i]])
    skin=mesh.streams[4].view('u1')
    if skin.shape!=(mesh.nverts,16) or not (skin[:,8:].sum(1)==255).all() or skin[:,:8].max()>=len(palette):
        raise ValueError('pl279: invalid reference skin')
    weights=np.zeros((len(skin),len(body)),np.float32)
    for k in range(8):
        np.add.at(weights,(np.arange(len(skin)),np.asarray(redirect)[skin[:,k]]),skin[:,8+k]/255.)
    return body,weights


def interpolate(points,coords,donor):
    """Distance kernel on the target surface. Bound temporary storage on dense inputs."""
    if not len(coords):raise ValueError('pl279: no donors in anatomical region')
    tree=cKDTree(coords);count=min(24,len(coords));cols=np.flatnonzero(donor.any(axis=0))
    result=np.zeros((len(points),donor.shape[1]),np.float32)
    distance=np.zeros(len(points))
    for i in range(0,len(points),4096):
        sl=slice(i,i+4096)
        d,index=tree.query(points[sl],k=list(range(1,count+1)))
        distance[sl]=d[:,0]
        factors=1/(d*d+.000225)**1.5
        factors*=np.maximum(0,1-(d/(d[:,-1:]+.0001))**2)**2
        factors/=factors.sum(1,keepdims=True)
        result[sl,cols]=np.einsum('ij,ijk->ik',factors,donor[index[:,:,None],cols])
    return result,distance


def aligned_zones(pos, prior, pivots):
    """Resolve torso/upper arm boundaries in the fitted rest frame."""
    zones=prior.copy()
    for side in ('L_', 'R_'):
        keys=[side+'Arm_%02d'%k for k in (1,2)]
        if not all(k in pivots for k in keys):continue
        start,end=(pivots[k] for k in keys)
        axis=end-start; span=np.linalg.norm(axis)
        if span<1.e-8:raise ValueError('degenerate fitted arm')
        t=(pos-start)@(axis/span)/span
        radius=np.linalg.norm(pos-start-t[:,None]*axis,axis=1)/span
        label=side+'arm'
        zones[(prior=='torso')&(t>.14)&(t<1.05)&(radius<.34)]=label
        zones[(prior==label)&(t<-.08)&(t>-.40)&(radius<.43)]='torso'
    return zones


def ribbon_support(pos,tri,data,fit_names,fit_weights,pivots,names,out):
    # Detached strips may extend past the hand. Select the forearm by their
    # fitted attachment, never the nearest fingertip at the free end.
    import garment,seams,re
    if not data.get('materials'):return 0
    flags=np.array([bool(re.search(r'衣带|衣帶|飘带|飄帶|缎带|ribbon|streamer|リボン',
                   m['name']+' '+m.get('en_name',''),re.I)) for m in data['materials']])
    if not flags.any():return 0
    ok=flags[seams.material_ids(data)]
    keep=np.zeros(len(pos),bool);keep[tri[ok]]=True;keep[tri[~ok]]=False
    g=garment.islands(len(pos),tri.ravel(),tri[:,[1,2,0]].ravel())
    ids=np.flatnonzero(keep);ids=ids[np.argsort(g[ids],kind='stable')];count=0
    size=np.bincount(g)
    for s in np.split(ids,np.flatnonzero(np.diff(g[ids]))+1):
        if len(s)<3 or size[g[s[0]]]!=len(s):continue
        for side in ('L_', 'R_'):
            elbow,wrist=side+'Arm_02',side+'Arm_03'
            if elbow not in fit_names or elbow not in names or wrist not in pivots:continue
            if fit_weights[s,fit_names.index(elbow)].min()<.90:continue
            origin=pivots[elbow];axis=pivots[wrist]-origin;span=np.linalg.norm(axis)
            if span<1e-8:continue
            t=(pos[s]-origin)@axis/span**2
            radial=np.linalg.norm(pos[s]-origin-t[:,None]*axis,axis=1)/span
            if not np.any((t>=0)&(t<.9)&(radial<.43)) or t.max()<1.:continue
            out[s]=0;out[s,names.index(elbow)]=1;count+=len(s)
    return count


def shared_panels(pos,tri,cloth,j,w,materials):
    """Coincident triangles on two cloth materials must share skin, not just xyz."""
    import rig
    faces=np.asarray(tri).reshape(-1,3)[cloth]
    if len(faces)<2:return 0
    # Match only identical fitted float32 triangles, never point contacts.
    _,vertex=np.unique(pos.astype('<f4'),axis=0,return_inverse=True);vertex=vertex.reshape(-1)
    ids=np.sort(vertex[faces],axis=1)
    _,group,count=np.unique(ids,axis=0,return_inverse=True,return_counts=True)
    match=(count[group.reshape(-1)]==2)&(np.diff(ids,axis=1)>0).all(1)
    if materials is None:return 0
    ix=np.flatnonzero(match);pairs=ix[np.argsort(group.reshape(-1)[ix])].reshape(-1,2)
    labels=np.asarray(materials)[cloth]
    pairs=pairs[labels[pairs[:,0]]!=labels[pairs[:,1]]]
    nodes=np.unique(faces[pairs]);order=nodes[np.argsort(vertex[nodes],kind='stable')]
    if not len(order):return 0
    _,start,n=np.unique(vertex[order],return_index=True,return_counts=True)
    i=start[n==2];a,b=order[i],order[i+1]
    if not len(a):return 0
    valid=(w[a]!=w[b]).any(1)|(j[a]!=j[b]).any(1);a,b=a[valid],b[valid]
    for off in range(0,len(a),2048):
        x=a[off:off+2048];y=b[off:off+2048];X=np.zeros((len(x),256))
        for v in (x,y):np.add.at(X,(np.arange(len(x))[:,None],j[v]),w[v])
        _,jj,ww=rig._pack(X,range(256));j[x]=j[y]=jj;w[x]=w[y]=ww
    return len(a)


def bind(mesh,parents,pos,normal,tri,data,fit_names,fit_weights,pivots,report):
    import rig,seams,relax,parts50
    names,donor=surface(mesh,parents)
    coords=mesh.streams[0].view('<f4').astype(float)
    # The PMX partition separates touching layers; it never supplies the final blend.
    def zone(key):
        if '_Leg_' in key:return key[:2]+'leg'
        if '_Arm_' in key or '_Finger_' in key:return key[:2]+'arm'
        return 'head' if key in ('Head_00','Neck_00') else 'torso'
    def regions(labels,w):return np.array([zone(n) for n in labels])[w.argmax(1)]
    origin=regions(names,donor);prior=regions(fit_names,fit_weights)
    zones=aligned_zones(pos,prior,pivots)
    out=np.zeros((len(pos),len(names)),np.float32);dist=np.zeros(len(pos))
    counts={}
    for group in np.unique(zones):
        use=zones==group;eligible=origin==group
        if group=='torso':eligible|=np.isin(np.array(names)[donor.argmax(1)],['L_Arm_00','R_Arm_00','Neck_00'])
        out[use],dist[use]=interpolate(pos[use],coords[eligible],donor[eligible])
        counts[str(group)]=dict(vertices=int(use.sum()),donors=int(eligible.sum()),
                                distance_p95_mm=float(np.percentile(dist[use],95)*1000))
    ribbons=ribbon_support(pos,tri,data,fit_names,fit_weights,pivots,names,out)
    # Only character-specific attachment regions may receive additional local physics.
    rows=data.get('_part_rows',[]);parts=parts50.classify(rows)
    masks={};anchors={'hair':'Head_00','skirt':'Waist_00','breast':'Spine_01'}
    if parts:
        for part,bone in anchors.items():
            ids={i for i,v in parts.items() if v==part}
            if not ids:continue
            mask=np.array([sum(weight for b,weight in row if b in ids)>=.50 for row in data['weights']])
            mask &= zones==('head' if part=='hair' else 'torso')
            out[mask]=0;out[mask,names.index(bone)]=1
            masks[part]=int(mask.sum())
    for points,bone in data.get('_cuff_lock',[]):
        out[points]=0;out[points,names.index(bone)]=1
    if not np.all(np.isfinite(out)) or not np.allclose(out.sum(1),1,atol=1e-5):
        raise ValueError('pl279: incomplete transfer')
    report['template_binding']=dict(method='pl279_surface_v1',reference_sha256=hashlib.sha256(mesh.b).hexdigest(),
        reference_vertices=int(mesh.nverts),reference_skin_sha256=hashlib.sha256(mesh.streams[4].tobytes()).hexdigest(),
        space='aligned_rest_m',rezoned=int((prior!=zones).sum()),ribbon_vertices=ribbons,
        body_bones=len(names),zones=counts,local_mounts=masks,source_body_weight_copy=False,
        distance_p95_mm=float(np.percentile(dist,95)*1000),vertices=len(pos))
    out=rig._smooth(out,pos,tri,names,pivots,relax.incompatible(names),report,seams.material_ids(data),normal)
    for points,bone in data.get('_cuff_lock',[]):
        out[points]=0;out[points,names.index(bone)]=1
    _,j,w=rig._pack(out,[mesh.skin_bone_names.index(n) for n in names])
    return j,w


def verify_binding(ref,manifest,audit):
    record=manifest.get('template_binding')
    if not isinstance(record,dict) or record!=audit.get('template_binding'):
        raise ValueError('pl279: missing or inconsistent binding record')
    counts=record.get('zones',{})
    if not (record.get('method')=='pl279_surface_v1' and record.get('source_body_weight_copy') is False
            and record.get('reference_sha256')==hashlib.sha256(ref.b).hexdigest()
            and record.get('reference_skin_sha256')==hashlib.sha256(ref.streams[4].tobytes()).hexdigest()
            and record.get('reference_vertices')==ref.nverts
            and record.get('body_bones')==sum(not k.startswith('MhBone_') for k in ref.skin_bone_names)
            and counts and all(q['donors']>0 and q['vertices']>0 for q in counts.values())
            and sum(q['vertices'] for q in counts.values())==record['vertices']==manifest['source_vertices']):
        raise ValueError('pl279: binding template or vertex population changed')
    return record
