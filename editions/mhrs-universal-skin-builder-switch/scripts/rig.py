"""Offline stable PMX retargeting onto the pl279 MESH skin palette (NumPy)."""
from collections import Counter
import re
import struct
import unicodedata

import numpy as np


def _order(parents):
    """Parents need not precede children in either file."""
    if any(p < -1 or p >= len(parents) for p in parents):
        raise ValueError('invalid parent index')
    done = set()
    for i in range(len(parents)):
        path = {}
        while i != -1 and i not in done:
            if i in path:
                raise ValueError('cyclic bone parent graph')
            path[i] = None
            i = int(parents[i])
        done.update(path)
        yield from reversed(path)


def skeleton(mesh):
    """Full bone order, root=-1. MESH stores row-vector matrices on disk."""
    sk = mesh.offs['skeleton']
    n = mesh.full_count
    if not 0 < n <= 65535:
        raise ValueError('missing MESH skeleton')
    h, local, g, inv = struct.unpack_from('<4Q', mesh.b, sk + 16)
    parents = np.frombuffer(mesh.b, '<u2', n*8, h).reshape(n, 8)[:, 1].astype(np.int32)
    parents[parents == 65535] = -1
    list(_order(parents))

    def matrices(offset):
        return np.frombuffer(mesh.b, '<f4', n*16, offset).reshape(n, 4, 4).transpose(0, 2, 1).astype(float)

    world, inverse = matrices(g), matrices(inv)
    if not np.allclose(world[:, 3], [0, 0, 0, 1], atol=1e-5):
        raise ValueError('non-affine world bind')
    if not np.allclose(world @ inverse, np.eye(4), atol=1e-3):
        raise ValueError('invalid MESH inverse bind')
    if local:
        # Convert each on-disk matrix once, then compose in column convention.
        accumulated = matrices(local)
        child = parents >= 0
        accumulated[child] = world[parents[child]] @ accumulated[child]
        if not np.allclose(accumulated, world, rtol=1e-5, atol=2e-5):
            raise ValueError('inconsistent MESH local and world binds')
    return parents, world, inverse


_BODY = {
    'Waist_00': '腰 下半身 hips pelvis waist lowerbody',
    'Spine_00': '上半身 upperbody spine spine0',
    'Spine_01': '上半身2 上半身3 upperbody2 chest spine1 spine2 upperchest 胸',
    'Neck_00': '首 脖子 颈 neck', 'Head_00': '頭 头 head',
}
_LIMB = {
    'Arm_00': '肩 shoulder clavicle', 'Arm_01': '腕 上腕 大臂 arm upperarm',
    'Arm_02': 'ひじ 肘 小臂 前腕 elbow forearm lowerarm', 'Arm_03': '手首 手腕 手 wrist hand',
    'Leg_00': '足 大腿 upleg upperleg thigh leg', 'Leg_01': 'ひざ 膝 小腿 knee calf shin lowerleg',
    'Leg_02': '足首 脚踝 脚 foot ankle', 'Leg_03': 'つま先 足先 脚尖 toe toes toebase',
}
_FINGERS = ['親指 拇指 thumb', '人指 人差指 人差し指 食指 index', '中指 middle',
            '薬指 无名指 ring', '小指 pinky little']


def _clean(name):
    s = unicodedata.normalize('NFKC', name or '').lower()
    return re.sub(r'[\s_.:+\-]', '', s).removeprefix('mixamorig')


def _map(bones, palette, overrides=None, audit=None):
    aliases = {}
    for key, words in _BODY.items():
        for w in words.split():
            aliases[w] = key
    for side, labels in [('L', ('左', 'left', 'l')), ('R', ('右', 'right', 'r'))]:
        # The left hand can have an unskinned metacarpal between middle and ring.
        # Number actual deformers, not full skeleton indices or hardcoded offsets.
        digits = sorted(k for k in palette if re.fullmatch(side + r'_Finger_\d+', k))
        local = dict(_LIMB)
        if len(digits) == 15:
            for finger, words in enumerate(_FINGERS):
                for joint in range(3):
                    num = joint if finger == 0 else joint + 1
                    terms = [w + str(num) for w in words.split()]
                    terms += ['hand' + w + str(joint+1) for w in words.split() if w.isascii()]
                    local[digits[3*finger+joint][2:]] = ' '.join(terms)
        for key, words in local.items():
            for word in words.split():
                for label in labels:
                    aliases[label+word] = aliases[word+label] = side+'_'+key
    aliases.update({_clean(k): k for k in palette if re.fullmatch(r'[LR]_(Arm|Leg|Finger)_\d+|(?:Waist|Head|Neck|Spine)_\d+', k)})
    parents = [int(b['parent']) for b in bones]
    targets = [None]*len(bones)
    anchors, rank = {}, {}
    from aliases42 import resolve
    matches=resolve(bones,palette,aliases,_clean)
    if overrides is not None:
        if not isinstance(overrides,dict):raise ValueError('bone-map must be an object')
        for source,dest in overrides.items():
            idx=[i for i,b in enumerate(bones) if source==b['name']]
            if not source or len(idx)!=1:raise ValueError('unknown or ambiguous PMX bone: '+source)
            if not isinstance(dest,str) or dest not in palette or dest not in aliases.values():raise ValueError('invalid anatomical target: '+str(dest))
            if dest in [k for k,r,_ in matches if r==-1]:raise ValueError('duplicate anchor: '+dest)
            matches[idx[0]]=(dest,-1,'override')
    candidates = {}
    for i,(key,priority,reason) in enumerate(matches):
        if key is None:continue
        targets[i]=key
        # Prefer an exact template label over equally ranked aliases, never
        # over an explicit override. Do not select a limb pivot by PMX order.
        score = (priority, _clean(bones[i]['name']) != _clean(key))
        if key not in rank or score < rank[key]:
            rank[key],candidates[key] = score,[i]
        elif score == rank[key]:
            candidates[key].append(i)
    ambiguous = {}
    for key,ids in candidates.items():
        # Multiple spinal segments intentionally collapse onto one target.
        # Names-only probes cannot disambiguate positions; check during fit.
        if len(ids)>1 and key.startswith(('L_', 'R_', 'Head_')) and all('pos' in bones[i] for i in ids):
            points = np.asarray([bones[i]['pos'] for i in ids],float)
            if not np.allclose(points,points[0],rtol=0,atol=1e-6):
                ambiguous[key]=ids
                continue
        anchors[key]=ids[0]
    # A hand twist helper at the wrist is a follower, never a new fit anchor.
    for i,(key,priority,reason) in enumerate(matches):
        hit=re.fullmatch(r'([左右])手[捩捻]\d*',_clean(bones[i]['name']))
        if not hit or reason!='helper':continue
        side='L' if hit[1]=='左' else 'R';elbow=side+'_Arm_02';wrist=side+'_Arm_03'
        if key!=elbow or elbow not in anchors or wrist not in anchors or anchors[elbow]==i:continue
        verts=[bones[k].get('pos') for k in (i,anchors[wrist],anchors[elbow])]
        if any(p is None for p in verts):continue
        helper,hand,forearm=np.asarray(verts,float);span=np.linalg.norm(hand-forearm)
        if span>1e-8 and np.linalg.norm(helper-hand)<=span*.005:
            targets[i]=wrist; matches[i]=(wrist,priority,'wrist_coincident')
    required = ['Waist_00', 'Head_00', 'Spine_00'] + [s+'_'+part+'_%02d'%i
                for s in 'LR' for part, start in [('Arm', 1), ('Leg', 0)] for i in range(start, start+3)]
    missing = sorted(set(required)-anchors.keys())
    import leg_guard
    leg_guard.helpers(bones,anchors,targets,matches)
    counts = Counter()
    for i in _order(parents):
        if targets[i]:
            counts['named'] += 1
        elif matches[i][2] in ('conflict','not_in_palette'):
            # A contrary name or absent deformer is not an accessory. Leave
            # it unresolved: positive weights must fail before any reduction.
            counts['unmapped'] += 1
        elif parents[i] >= 0 and targets[parents[i]]:
            targets[i] = targets[parents[i]]
            counts['parent'] += 1
        else:
            counts['unmapped'] += 1
    if audit is not None:
        audit.update(missing=missing,counts=dict(counts),ambiguous_anchors=ambiguous,
                     blocked_bones=[i for i,m in enumerate(matches) if m[2] in ('conflict','not_in_palette')],
                     bones=[dict(index=i,name=b['name'],en_name=b.get('en_name',''),flags=int(b.get('flags',0)),target=targets[i],parent=parents[i],anchor=anchors.get(targets[i])==i,match=matches[i][2],route='direct' if matches[i][0] else 'parent' if targets[i] else 'unmapped') for i,b in enumerate(bones)])
    if ambiguous:raise ValueError('ambiguous PMX anchors: '+', '.join(sorted(ambiguous))+'; see bone_map.json / --bone-map')
    if missing:raise ValueError('missing PMX or template humanoid anchors: '+', '.join(missing)+'; see bone_map.json / --bone-map')
    return targets, anchors, counts


def _align(a, b):
    """Shortest swing plus axial scale, preserving transverse thickness."""
    la, lb = np.linalg.norm(a), np.linalg.norm(b)
    if min(la, lb) < 1e-8:
        raise ValueError('degenerate limb segment')
    u, v = a/la, b/lb
    x, y, z = np.cross(u, v)
    K = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
    c = u @ v
    if c < -0.999999:
        p = np.cross(u, np.eye(3)[np.argmin(abs(u))])
        rot = 2*np.outer(p, p)/(p@p)-np.eye(3)
    else:
        rot = np.eye(3)+K+K@K/(1+c)
    return rot @ (np.eye(3)+(lb/la-1)*np.outer(u, u))


def _fit(src, dst, report,mode='balanced',width=1.):
    required={'Head_00'}|{side+'_'+key for side in 'LR' for key in ('Leg_00','Leg_02','Arm_01')}
    for label,mapping in [('source',src),('template',dst)]:
        missing=sorted(required-set(mapping))
        if missing:raise ValueError('missing '+label+' anchors: '+', '.join(missing))
    def mid(points, key):
        return (points['L_'+key]+points['R_'+key])/2

    origin, goal = mid(src, 'Leg_00'), mid(dst, 'Leg_00')
    dy = (src['Head_00']-mid(src, 'Leg_02'))[1]
    if not dy > 1e-6 or not mid(src, 'Leg_02')[1] < origin[1] < src['Head_00'][1]:
        raise ValueError('expected upright Y-up humanoid')
    scale = (dst['Head_00']-mid(dst, 'Leg_02'))[1]/dy
    sx = np.sign((src['L_Arm_01']-src['R_Arm_01'])[0]*(dst['L_Arm_01']-dst['R_Arm_01'])[0])
    if not sx or not scale > 0:
        raise ValueError('invalid bind orientation')
    toes = [(src[k]-src[k[:-1]+'2'])[2]*(dst[k]-dst[k[:-1]+'2'])[2] for k in src if k.endswith('Leg_03')]
    axis = np.array([sx, 1., 1. if toes and sum(toes)>0 else -1.])
    base = np.diag(axis*scale)
    off = goal-base@origin
    # Fit the torso between the hip centre and shoulder centre. Do not use
    # lower-body PMX control pivots as anatomical hip joints.
    trunk = _align(base@(mid(src,'Arm_01')-origin), mid(dst,'Arm_01')-goal) @ base
    if mode=='original': trunk=base.copy()
    elif mode=='compatible':
        span=lambda pts:abs(pts['L_Arm_01'][0]-pts['R_Arm_01'][0])
        width=float(np.clip(span(dst)/(scale*span(src)),.85,1.15))
    elif mode!='custom' and mode!='balanced':raise ValueError('unknown fit mode')
    trunk=trunk@np.diag([width,1.,1.])
    report.update(fit_mode=mode,trunk_width=width)
    matrices = {k:(trunk, goal-trunk@origin) for k in src}
    for k in ('Head_00', 'Neck_00'):
        if k in src:
            matrices[k] = base, dst[k]-base@src[k]
    for side in 'LR':
        for part, start in [('Arm', 1), ('Leg', 0)]:
            chain = [side+'_'+part+'_%02d'%i for i in range(start, start+3)]
            for a, b in zip(chain, chain[1:]):
                A = _align(base@(src[b]-src[a]), dst[b]-dst[a]) @ base
                matrices[a] = A, dst[a]-A@src[a]
            end = chain[-1]
            # Preserve foot pitch (high heel vs flat footwear). For hands the
            # entire forearm swing is inherited before fitting individual digits.
            if part == 'Leg':
                A = base
            matrices[end] = A, dst[end]-A@src[end]
            toe = side+'_Leg_03'
            if part=='Leg' and toe in src:
                matrices[toe] = matrices[end]
        fingers = sorted(k for k in dst if k.startswith(side+'_Finger_'))
        wrist = side+'_Arm_03'
        for i, k in enumerate(fingers):
            if k not in src:
                continue
            A = matrices[wrist][0]
            if i%3 < 2 and i+1 < len(fingers) and fingers[i+1] in src:
                child = fingers[i+1]
                delta = A@(src[child]-src[k])
                target = dst[child]-dst[k]
                if .5*np.linalg.norm(delta)<np.linalg.norm(target)<1.8*np.linalg.norm(delta):
                    A = _align(delta, target)@A
            elif i%3==2 and fingers[i-1] in src:
                A = matrices[fingers[i-1]][0]
            matrices[k] = A, dst[k]-A@src[k]
    errors = {k:float(np.linalg.norm(A@src[k]+t-dst[k])) for k,(A,t) in matrices.items()}
    report.update(scale=float(scale), axis=axis.tolist(), offset=off.tolist(),
                  anchor_error=errors, anchors=len(src))
    return matrices


def _region(key):
    if key.startswith(('L_', 'R_')):
        return key[:2]+('leg' if '_Leg_' in key else 'arm')
    return 'head' if key.startswith(('Head', 'Neck')) else 'trunk'


def reduce_skeleton(rows, targets, names):
    """Build a separate fit rig: discard unused controls and merge followers.

    Never renumber PMX rows in-place: the physics and audit paths need source IDs.
    Unmapped/invalid positive weights must fail before any merge or pruning.
    """
    active=set(); output=[]; used=set(); merged=0
    index={key:i for i,key in enumerate(names)}
    for v,row in enumerate(rows):
        acc={}
        for b,w in row:
            if not 0<=b<len(targets) or not np.isfinite(w) or w<0:
                raise ValueError('invalid PMX weight at vertex %d'%v)
            if not w:continue
            key=targets[b]
            if key not in index:
                raise ValueError(f'unmapped positive weight: vertex={v}, bone={b}, weight={w:.7g}; see bone_map.json / --bone-map')
            used.add(b);active.add(key);merged+=int(key in acc)
            acc[key]=acc.get(key,0.)+float(w)
        output.append([(index[k],value) for k,value in acc.items()])
    return output,dict(source_bones=len(targets),unused_controls=len(targets)-len(used),
                       weighted_source_bones=len(used),fit_targets=len(active),
                       folded_bones=len(used)-len(active),merged_influences=merged,
                       target_names=sorted(active),original_modified=False)


def _weights(rows, targets, names, src, xyz, report):
    ids = {key:i for i,key in enumerate(names)}
    weights = np.zeros((len(rows), len(names)), np.float32)
    for v, row in enumerate(rows):
        for b,w in row:
            if not 0 <= b < len(targets) or not np.isfinite(w) or w < 0:
                raise ValueError('invalid PMX weight at vertex %d'%v)
            if w>0 and (not targets[b] or targets[b] not in ids):
                raise ValueError(f'unmapped positive weight: vertex={v}, bone={b}, weight={w:.7g}; see bone_map.json / --bone-map')
            if w>0:
                weights[v, ids[targets[b]]] += w
    empty = weights.sum(1) == 0
    report['fallback_vertices'] = int(empty.sum())
    if empty.any():
        raise ValueError('unmapped vertex without valid positive influence: '+str(int(np.flatnonzero(empty)[0])))
    weights /= weights.sum(1,keepdims=True)
    regions = [_region(k) for k in names]
    # Only remove remote, incompatible influences. Preserve pelvis/thigh,
    # shoulder/chest, neck and other intentional joint blends.
    conflict = np.array([[a!=b and 'trunk' not in (a,b) and not
                           (a.endswith('leg') and b.endswith('leg')) for a in regions] for b in regions])
    bad = conflict[weights.argmax(1)] & (weights > 0)
    report['cross_region_vertices_repaired'] = int(bad.any(1).sum())
    weights[bad] = 0
    weights /= weights.sum(1,keepdims=True)
    return weights, conflict


def _smooth(weights, xyz, faces, names, src, conflict, report,materials=None,normals=None):
    """Weld UV duplicates for skinning only. Relax abrupt weight steps whose
    lever arm is large relative to edge length. Don't diffuse across islands.
    """
    import seams
    coord,first,weld,count=seams.groups(xyz,faces,weights,materials,normals)
    W = weights[first].copy()
    others = np.flatnonzero(count[weld] > 1)
    W[weld[others]] = 0
    np.add.at(W, weld[others], weights[others])
    W /= count[:, None]
    report['seam_duplicates'] = int(len(xyz)-len(coord))
    t = weld[faces]
    edges = np.concatenate((t[:,[0,1]], t[:,[1,2]], t[:,[2,0]]))
    edges.sort(axis=1)
    a,b = np.unique(edges[edges[:,0]!=edges[:,1]],axis=0).T
    lengths = np.linalg.norm(coord[a]-coord[b], axis=1)
    nonzero=lengths>0; a,b,lengths=a[nonzero],b[nonzero],lengths[nonzero]
    dominant = W.argmax(1)
    report['cross_region_edges_before'] = int(conflict[dominant[a],dominant[b]].sum())
    # Work only on the neighbourhood of existing transitions, in small chunks.
    active = np.zeros(len(a), bool)
    for lo in range(0,len(a),8192):
        sl = slice(lo,lo+8192)
        active[sl] = np.any(W[a[sl]] != W[b[sl]],axis=1)
    pivots = np.array([src[k] for k in names])
    height = src['Head_00'][1]-src['L_Leg_02'][1]
    changed = np.zeros(len(coord),bool)
    for iteration in range(14):
        indices = np.flatnonzero(active)
        bad = np.zeros(len(a),bool)
        for lo in range(0,len(indices),4096):
            sl = indices[lo:lo+4096]
            u,v = a[sl],b[sl]
            d = W[u]-W[v]
            # For adjacent bones the relative pivot is normally the distal
            # endpoint. min distance approximates it without favouring a side.
            centre = (coord[u]+coord[v])/2
            ra = np.linalg.norm(centre-pivots[d.argmax(1)],axis=1)
            rb = np.linalg.norm(centre-pivots[d.argmin(1)],axis=1)
            lever = np.minimum(ra,rb)
            risk = .5*np.abs(d).sum(1)*lever
            bad[sl] = risk > .74*lengths[sl]+height*.0009
        if not bad.any():
            break
        u,v = a[bad], b[bad]
        selected, ii = np.unique(np.r_[u,v],return_inverse=True)
        ii = ii.reshape(-1)
        average = np.zeros_like(W[selected])
        np.add.at(average, ii, W[np.r_[v,u]])
        W[selected] = .5*W[selected]+.5*average/np.bincount(ii)[:,None]
        changed[selected] = True
        active[:] = False
        mask = np.zeros(len(coord),bool)
        mask[selected] = True
        active = mask[a] | mask[b]
    dominant = W.argmax(1)
    report['cross_region_edges'] = int(conflict[dominant[a],dominant[b]].sum())
    report['smoothed_vertices'] = int(changed[weld].sum())
    report['regions'] = dict(Counter(_region(names[i]) for i in dominant[weld]))
    return W[weld]


def _pack(weights, palette, stats=None):
    """Largest remainder: preserve exactly 255 units using <=6 influences."""
    weights = np.asarray(weights)
    palette = np.asarray(palette)
    if (weights.ndim != 2 or palette.shape != (weights.shape[1],) or not len(palette)
            or palette.dtype.kind not in 'iu' or palette.min()<0 or palette.max()>255
            or len(np.unique(palette))!=len(palette)):
        raise ValueError('invalid skin palette')
    if not np.isfinite(weights).all() or (weights<0).any():
        raise ValueError('invalid skin weights')
    idx = np.argsort(-weights, axis=1, kind='stable')[:,:6]
    val = np.take_along_axis(weights,idx,axis=1).astype(float)
    kept = val.sum(1,keepdims=True)
    if (kept<=0).any() or not np.isfinite(kept).all():
        raise ValueError('invalid skin weight total')
    if stats is not None:
        total = weights.sum(1,dtype=float)
        lost = np.maximum(0.,1.-kept[:,0]/total)
        stats.update(limit=6,vertices=len(weights),pruned_vertices=int(((weights>0).sum(1)>6).sum()),
                     discarded_mass=float(lost.sum()),max_discarded_fraction=float(lost.max(initial=0)))
    val /= kept
    val *= 255
    parts = np.floor(val).astype(int)
    rank = np.argsort(np.argsort(parts-val,axis=1,kind='stable'),axis=1)
    parts += rank < (255-parts.sum(1,keepdims=True))
    j = np.zeros((len(idx),8),dtype=np.uint8)
    w = np.zeros_like(j)
    j[:,:idx.shape[1]] = palette[idx]
    w[:,:idx.shape[1]] = parts
    j[w==0] = 0
    if not (w.sum(1)==255).all():raise ValueError('skin quantization failed')
    if stats is not None:
        stats['rounded_to_zero']=int(((val>0)&(parts==0)).sum())
    return idx, j, w


def _orientation(pos, norm, tri):
    a,b,c = tri.T
    cross = np.cross(pos[b]-pos[a],pos[c]-pos[a])
    dots = np.einsum('ij,ij->i',cross,norm[a]+norm[b]+norm[c])
    return int(np.sign(np.sign(dots).sum()))


def _reference(mesh):
    groups = mesh.lods[0]
    tri = np.concatenate([mesh.indices[m['ibs']:m['ibs']+m['ic']].reshape(-1,3)+m['vbs']
                          for g in groups for m in g['models'] if m['ic']])
    return _orientation(mesh.streams[0].view('<f4'),mesh.streams[1].view('i1')[:,:3].astype(float),tri)


def convert(data, mesh,fit=None,overrides=None,audit=None):
    """Return PMX-order xyz, normal, palette joints, byte weights and diagnostics."""
    parents, world, _ = skeleton(mesh)
    if not 1 <= len(mesh.skin_to_full) <= 256:
        raise ValueError('invalid skin palette size')
    dst = {mesh.bone_names[i]:world[i,:3,3] for i in mesh.skin_to_full}
    xyz = np.asarray(data['positions'],float).reshape(-1,3)
    normal = np.asarray(data['normals'],float).reshape(-1,3)
    faces = np.asarray(data['faces'],np.int64).reshape(-1,3)
    bones = data['bones']
    points = np.asarray([b['pos'] for b in bones],float)
    if (not len(xyz) or not len(faces) or len(normal)!=len(xyz) or len(data['weights'])!=len(xyz)
            or faces.min()<0 or faces.max()>=len(xyz) or points.shape!=(len(bones),3)
            or not all(np.isfinite(x).all() for x in (xyz, normal, points))):
        raise ValueError('invalid PMX geometry')
    targets, anchors, counts = _map(bones,dst,overrides,audit)
    if audit is not None:
        uses=Counter(b for row in data['weights'] for b,wt in row if wt>0)
        for row in audit['bones']:row['weighted_vertices']=uses[row['index']]
        audit['unmapped_weighted']=[row['index'] for row in audit['bones'] if row['weighted_vertices'] and not row['target']]
    src = {k:points[i] for k,i in anchors.items()}
    report = dict(mode='stable', runtime='UNVERIFIED', bone_mapping=dict(counts))
    fit=fit or {}
    matrices = _fit(src,dst,report,fit.get('mode','balanced'),fit.get('width',1.))
    if audit is not None:
        audit['alignment']=dict(mode=report['fit_mode'],width=report['trunk_width'],space='aligned_rest_m')
    names = [n for n in dst if n in matrices]
    fit_rows,reduction=reduce_skeleton(data['weights'],targets,names)
    report['skeleton_reduction']=reduction
    if audit is not None:audit['skeleton_reduction']=reduction
    weights, conflict = _weights(fit_rows,names,names,src,xyz,report)
    data.pop('_cuff_lock',None)
    if not overrides and data.get('_leg_auto',False):
        import leg_guard
        paired=bool(audit and any(row['match']=='paired_hip_helper' for row in audit['bones']))
        leg_guard.align(data,xyz,faces,weights,names,src,report,paired)
    import seams
    weights = _smooth(weights,xyz,faces,names,src,conflict,report,seams.material_ids(data),normal)
    for points,bone in data.get('_cuff_lock',[]):
        weights[points]=0;weights[points,names.index(bone)]=1
    palette = {mesh.bone_names[i]:j for j,i in enumerate(mesh.skin_to_full)}
    idx,j,w = _pack(weights,[palette[n] for n in names],report.setdefault('fit_packing',{}))
    # Fit only: source weights bend the input into the template's rest pose. Normal matrices
    # are inverse-transposed because segment fitting is not a uniform scale.
    linear = np.array([matrices[n][0] for n in names])
    shift = np.array([matrices[n][1] for n in names])
    normals = np.linalg.inv(linear).transpose(0,2,1)
    pos, norm = np.zeros_like(xyz), np.zeros_like(normal)
    for col, keys in enumerate(idx.T):
        mask = w[:,col] > 0
        ids = keys[mask]
        fraction = w[mask,col,None]/255.
        pos[mask] += fraction*(np.einsum('ijk,ik->ij',linear[ids],xyz[mask])+shift[ids])
        norm[mask] += fraction*np.einsum('ijk,ik->ij',normals[ids],normal[mask])
    ln = np.linalg.norm(norm,axis=1)
    norm[ln<1e-10] = [0.,1.,0.]
    norm /= np.linalg.norm(norm,axis=1,keepdims=True)
    if 4 in mesh.streams:
        import pl279_bind
        if audit is not None:data['_part_rows']=audit['bones']
        seams.align_waist(data,xyz,pos,norm,faces,names,weights,dst,report)
        j,w=pl279_bind.bind(mesh,parents,pos,norm,faces,data,names,weights,dst,report)
        if '_waist' in data:seams.lock_waist(data,j,w,mesh)
        report['template_binding']['waist_seams']=report['waist_seams']
        if audit is not None:audit['template_binding']=report['template_binding']
    output, reference = _orientation(pos,norm,faces), _reference(mesh)
    report.update(flip=bool(output!=reference if output and reference else np.prod(report['axis'])<0),
                  orientation=[output,reference], zero_normals=int((ln<1e-10).sum()),
                  used_palette=int(len(np.unique(j[w>0]))),max_influences=int((w>0).sum(1).max()))
    if not np.isfinite(pos).all() or not np.isfinite(norm).all():
        raise ValueError('non-finite retarget result')
    return pos, norm, j, w, report
