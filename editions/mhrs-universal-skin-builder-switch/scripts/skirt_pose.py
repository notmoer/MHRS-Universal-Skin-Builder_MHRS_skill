"""Offline PMX / pl279 skirt-vs-leg intersection review; never publishes assets."""
from pathlib import Path
import hashlib
import json
import re

import numpy as np
from PIL import Image, ImageDraw


def _dot(a, b):
    return np.sum(a * b, axis=-1)


def _normals(t):
    n = np.cross(t[:, 1]-t[:, 0], t[:, 2]-t[:, 0])
    return n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-30)


def _interval(t, d, axis):
    # Project both ends of the triangle/plane cut onto the common line.
    q = _dot(t, axis[:, None, :])
    e = d[:, [1, 2, 0]]
    active = (d*e <= 0) & (d != e)
    w = np.divide(d, d-e, out=np.zeros_like(d), where=active)
    x = q + w*(q[:, [1, 2, 0]]-q)
    return np.where(active, x, np.inf).min(1), np.where(active, x, -np.inf).max(1)


def crossings(a, b, eps=1e-8):
    """Strict, noncoplanar interior crossings. Each row is a pair of triangles."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    na, nb = _normals(a), _normals(b)
    da = _dot(a-b[:, :1], nb[:, None, :])
    db = _dot(b-a[:, :1], na[:, None, :])
    axis = np.cross(na, nb)
    length = np.linalg.norm(axis, axis=1)
    mask = ((da.min(1) < -eps) & (da.max(1) > eps) &
            (db.min(1) < -eps) & (db.max(1) > eps) & (length > 1e-10))
    ids = np.flatnonzero(mask)
    unit = axis[ids] / length[ids, None]
    lo, hi = _interval(a[ids], da[ids], unit)
    lo2, hi2 = _interval(b[ids], db[ids], unit)
    mask[ids] = np.minimum(hi, hi2)-np.maximum(lo, lo2) > eps
    return mask


def _cells(lo, hi, origin, scale):
    start = np.clip(np.floor((lo-origin)*scale), 0, 31).astype(np.int64)
    end = np.clip(np.floor((hi-origin)*scale), 0, 31).astype(np.int64)
    span = end-start+1
    sizes = span.prod(1)
    if sizes.sum() > 2500000:
        raise ValueError('AABB grid capacity exceeded; split dense model for review')
    idx = np.repeat(np.arange(len(span)), sizes)
    offset = np.arange(len(idx)) - np.repeat(sizes.cumsum()-sizes, sizes)
    rest, x = np.divmod(offset, span[idx, 0])
    z, y = np.divmod(rest, span[idx, 1])
    key = start[idx] @ np.array([1, 32, 1024]) + x + 32*y + 1024*z
    perm = np.argsort(key, kind='stable')
    return idx[perm], np.bincount(key, minlength=32768)


def pairs(a, b):
    """Full AABB cell join, then exact plane cuts, without a scipy dependency."""
    empty = np.empty((0, 2), dtype=np.int64)
    if not len(a) or not len(b):
        return empty
    al, ah, bl, bh = a.min(1), a.max(1), b.min(1), b.max(1)
    origin = np.minimum(al.min(0), bl.min(0))
    scale = 31.99 / np.maximum(np.maximum(ah.max(0), bh.max(0))-origin, 1e-8)
    ai, ac = _cells(al, ah, origin, scale)
    bi, bc = _cells(bl, bh, origin, scale)
    ends = (ac*bc).cumsum()
    if ends[-1] > 20000000:
        raise ValueError('dense collision cells; inspection stopped, no partial counts')
    start_a, start_b = ac.cumsum()-ac, bc.cumsum()-bc
    hits = []
    for i in range(0, int(ends[-1]), 100000):
        k = np.arange(i, min(i+100000, ends[-1]))
        c = np.searchsorted(ends, k, side='right')
        u, v = np.divmod(k-ends[c]+ac[c]*bc[c], bc[c])
        x, y = ai[start_a[c]+u], bi[start_b[c]+v]
        ok = np.ones(len(x), bool)
        for j in range(3):
            ok &= (al[x, j] <= bh[y, j]) & (bl[y, j] <= ah[x, j])
        x, y = x[ok], y[ok]
        if len(x):
            hit = crossings(a[x], b[y])
            if hit.any():
                hits.append(x[hit]*len(b)+y[hit])
    if not hits:
        return empty
    return np.column_stack(np.divmod(np.unique(np.concatenate(hits)), len(b)))


SKIRT = re.compile(r'裙|skirt|スカート|petticoat|(?:^|\s)qun[ _\d.-]', re.I)
TRIM = re.compile(r'装饰|飾|饰|飘带|ribbon|trim|frill|lace|qun(?:hua|shi)|bow|裤|パンツ', re.I)
SKIN = re.compile(r'身体|肌|皮肤|素体|腿|body|skin|thigh|(?:^|\W)legs?(?:$|\W)', re.I)


def _label(item):
    return (item['name']+' '+item.get('en_name','')).strip()


def _select(data, ref, j, w):
    tri = np.asarray(data['faces'], np.int64).reshape(-1, 3)
    is_leg = np.array([bool(re.fullmatch(r'[LR]_Leg_0[01]', n)) for n in ref.skin_bone_names])
    leg_vertex = (is_leg[j]*w).sum(1) >= 64
    bone = np.array([bool(SKIRT.search(_label(b)) and not TRIM.search(_label(b)))
                     for b in data['bones']])
    linked = np.array([sum(value for b, value in row if bone[b]) >= .10 for row in data['weights']])
    skirt = np.zeros(len(tri), bool)
    leg = np.zeros_like(skirt)
    details = []
    for i, mat in enumerate(data['materials']):
        name = _label(mat)
        start, size = mat['face_start']//3, mat['face_vertex_count']//3
        r = slice(start, start+size)
        basis = 'ignored'
        if TRIM.search(name):
            basis = 'excluded trim / pants'
        elif SKIRT.search(name):
            skirt[r] = True
            basis = 'skirt material'
        elif SKIN.search(name) and not re.search('上衣|裙|甲|服|cloth|armor|shoe|boot', name, re.I):
            leg[r] = leg_vertex[tri[r]].sum(1) >= 2
            basis = 'skin material + thigh/shin weight'
        elif re.search('下装|dress|lower|ワンピース', name, re.I):
            skirt[r] = linked[tri[r]].any(1)
            basis = 'garment + skirt bone weight'
        details.append(dict(id=i, name=name, basis=basis, skirt_faces=int(skirt[r].sum()),
                            leg_faces=int(leg[r].sum())))
    return np.flatnonzero(skirt), np.flatnonzero(leg), details


def _picture(draw, n, name, a, b, hit):
    x, y = (n%3)*330, (n//3)*270
    draw.text((x+8,y+6), f'{name}   {len(hit)} pairs', fill='#f2f6ff')
    pts = np.concatenate([a,b]).reshape(-1,3)
    center = (pts.min(0)+pts.max(0))/2
    scale = 142/max(1e-8, np.ptp(pts,axis=0).max())
    for i, axis in enumerate([0,2]):
        def project(group):
            q = (group-center)[:, :, [axis,1]]*[scale,-scale] + [x+81+i*164,y+131]
            return q.round().astype(int).tolist()
        for obj, color in [(b,'#547395'),(a,'#33847b'),(b[np.unique(hit[:,1])],'#ffc267'),
                           (a[np.unique(hit[:,0])],'#ff475c')]:
            for p,q,r in project(obj):
                draw.line(p+q+r+p, fill=color)
        draw.text((x+60+i*164,y+225),['XY','ZY'][i],fill='#adbcd8')


def _posed(skel, pos, j, w, ids):
    """Use identical quantized LBS for both leg and inter-layer checks."""
    import diagnose
    if len(diagnose.POSES) != 11 or np.any(w.sum(1)!=255) or np.any((w>0).sum(1)>6):
        raise ValueError('unexpected pose set or weights')
    v,k = np.nonzero(w[ids])
    src = ids[v]
    bones = skel.palette[j[src,k]]
    coeff = np.column_stack([pos[src],np.ones(len(v))])*(w[src,k,None]/255.)
    for name, pose in diagnose.POSES.items():
        transforms = skel.fk(pose)[1]
        points = np.einsum('nij,nj->ni', transforms[bones], coeff)
        p = np.column_stack([np.bincount(v, weights=c, minlength=len(ids)) for c in points.T])
        if not np.isfinite(p).all():
            raise ValueError('nonfinite posed coordinates')
        yield name, p


def _evaluate(skel, fitted, tri, si, li, visualize=False, per_face=None):
    pos, _, j, w, _ = fitted
    ids, inv = np.unique(np.vstack([tri[si],tri[li]]), return_inverse=True)
    fa, fb = np.split(inv.reshape(-1,3), [len(si)])
    stats = {}
    img = None
    if visualize:
        img = Image.new('RGB',(990,1080),'#101926')
        draw = ImageDraw.Draw(img)
        draw.multiline_text((677,880),'PMX / pl279  |  static LBS\n\nBlue: legs     Teal: skirt\nGold / red: crossing triangles\n\nXY + ZY wireframe projections\nNo physics simulation',fill='#ccd5e3')
    for i,(name,p) in enumerate(_posed(skel,pos,j,w,ids)):
        a,b = p[fa],p[fb]
        hit = pairs(a,b)
        if per_face is not None:
            per_face[name] = np.bincount(hit[:,0], minlength=len(si))
        sf, lf = np.unique(si[hit[:,0]]), np.unique(li[hit[:,1]])
        stats[name] = dict(pairs=len(hit), skirt_faces=len(sf), leg_faces=len(lf),
                           skirt_face_ids=sf.tolist(), leg_face_ids=lf.tolist())
        if visualize:
            _picture(draw,i,name,a,b,hit)
    return dict(total_pairs=sum(x['pairs'] for x in stats.values()), poses=stats), img


def improves(old, new):
    return (new['total_pairs'] < old['total_pairs'] and old['poses'].keys()==new['poses'].keys()
            and all(new['poses'][k]['pairs'] <= v['pairs'] for k,v in old['poses'].items()))


def _direction(xyz, tri, si, li, before):
    # Freeze shared vertices and exact position duplicates used by other parts.
    selected = np.zeros(len(tri),bool)
    selected[si] = True
    allowed = np.zeros(len(xyz),bool)
    allowed[tri[si]] = True
    allowed[tri[~selected]] = False
    _, inv = np.unique(xyz, axis=0, return_inverse=True)
    inv = inv.ravel()
    locked = np.zeros(int(inv.max())+1,bool)
    locked[inv[~allowed]] = True
    allowed &= ~locked[inv]
    hot = np.unique([i for p in before['poses'].values() for i in p['skirt_face_ids']]).astype(int)
    amount = np.zeros(len(locked),float)
    amount[inv[tri[hot]]] = 1.
    face = inv[tri[si]]
    a,b = face.ravel(),face[:,[1,2,0]].ravel()
    for factor in (.90,.73,.52,.32,.14):
        cur = amount.copy()
        np.maximum.at(amount,a,cur[b]*factor)
        np.maximum.at(amount,b,cur[a]*factor)
    body = xyz[np.unique(tri[li])]
    center = (body.min(0)+body.max(0))/2
    shift = xyz-center
    shift[:,1] = 0.
    return shift*(amount[inv]*allowed)[:,None]


def _safe_change(xyz, new, face):
    a,b = xyz[face], new[face]
    changed = np.any(a!=b,axis=(1,2))
    a,b = a[changed],b[changed]
    if not len(a):
        return False
    def lengths(t):
        return np.linalg.norm(t-t[:,[1,2,0]],axis=2)
    old, after = lengths(a),lengths(b)
    ok = (np.abs(after-old) <= .20*old + 1e-6).all()
    return bool(ok and (_dot(_normals(a),_normals(b)) >= .8).all())


def _save(path, obj):
    with path.open('x',encoding='utf8') as f:
        json.dump(obj,f,ensure_ascii=False,allow_nan=False,indent=2)


def run(template: Path, pmx: Path, out: Path, *, search=True) -> dict:
    """Return diagnostics only; out must be an existing, empty directory."""
    import diagnose, rig, run_pipeline, geometry
    from mesh_v4 import V4Mesh
    template, pmx, out = map(Path,(template,pmx,out))
    if not out.is_dir() or out.is_symlink() or any(out.iterdir()):
        raise ValueError('pose output must be a fresh empty directory')
    if pmx.suffix.lower()!='.pmx' or not pmx.is_file():
        raise ValueError('PMX file required')
    blob = (template/'f_wst279.mesh.2109148288').read_bytes()
    ref = V4Mesh(blob)
    geometry.validate(ref)
    skel = diagnose._Rig(ref)
    digest = hashlib.sha256(pmx.read_bytes()).hexdigest()
    _,data = run_pipeline.select(pmx,out,None,ref.skin_bone_names,None)
    xyz = np.asarray(data['positions'],float).reshape(-1,3)
    tri = np.asarray(data['faces'],np.int64).reshape(-1,3)
    fitted = rig.convert(data,ref)
    si,li,detail = _select(data,ref,fitted[2],fitted[3])
    report = dict(status='UNAVAILABLE', source_sha256=digest, template_sha256=hashlib.sha256(blob).hexdigest(),
                  method='strict_triangle_crossings', stage='rig.convert / static LBS before relax',
                  face_index='zero-based visible PMX triangle after strip_hidden', materials=detail,
                  skirt_faces=len(si),leg_faces=len(li),before=None,after=None,delta_file=None,
                  trials=[],recommendations=[],runtime_verified=False,publishable=False)
    advice = report['recommendations']
    if not len(si) or not len(li):
        advice.append('未识别到可配对的裙摆与腿部真实面；检查材质名、裙骨权重及腿部是否被删面。不可视为零穿模。')
        _save(out/'pose_report.json',report)
        return report
    before,img = _evaluate(skel,fitted,tri,si,li,True)
    img.save(out/'pose_before.png')
    report.update(before=before,status='CROSSINGS' if before['total_pairs'] else 'NO_STRICT_CROSSINGS')
    if before['total_pairs'] and search:
        worst = max(before['poses'],key=lambda k:before['poses'][k]['pairs'])
        advice.append(f'优先检查 {worst} 的红色裙面与金色腿面；核对蒙皮、裙片开叉和腿部碰撞过滤。')
        shift = _direction(xyz,tri,si,li,before)
        best, delta, picked = before, None, None
        # Isolate local changes, rather than letting a better idle stance hide a worse run.
        center = np.median(xyz[np.unique(tri[si])],axis=0)
        ext = np.maximum(np.ptp(xyz[np.unique(tri[si])],axis=0),1e-8)
        def fields():
            for factor in (.025,.0125,.005,.002,.001):
                yield 'whole',factor,shift
            for axis in (0,2):
                for sign in (-1,1):
                    fade=np.clip(.5+sign*3*(xyz[:,axis]-center[axis])/ext[axis],0,1)
                    for factor in (.005,.002,.001):
                        yield ('x' if axis==0 else 'z')+str(sign),factor,shift*fade[:,None]
            # Stay clear of all skin transitions, fading toward homogeneous patches.
            j,w=fitted[2:4]
            rigid=(w[:,0]==255)
            edge=tri[si];safe=rigid.copy()
            safe[edge[np.ptp(j[edge,0],axis=1)>0]]=False
            _,inv=np.unique(xyz,axis=0,return_inverse=True);inv=inv.ravel()
            mask=np.ones(inv.max()+1);mask[inv[~safe]]=0.
            a=inv[edge].ravel();b=inv[edge[:,[1,2,0]]].ravel()
            for depth in range(5):
                prev=mask.copy();np.minimum.at(mask,a,prev[b]+.19);np.minimum.at(mask,b,prev[a]+.19)
            field=shift*mask[inv,None]
            for factor in (.03,.02,.01,.006):
                yield 'rigid',factor,field
            for axis in (0,2):
                for sign in (-1,1):
                    fade=np.clip(.5+sign*3*(xyz[:,axis]-center[axis])/ext[axis],0,1)
                    for factor in (.025,.0125):
                        yield 'rigid_'+('x' if axis==0 else 'z')+str(sign),factor,field*fade[:,None]
        for region,factor,field in fields():
            proposed = (xyz+factor*field).astype('<f4').astype(float)
            trial = dict(region=region,factor=factor, safe_shape=_safe_change(xyz,proposed,tri[si]))
            report['trials'].append(trial)
            if not trial['safe_shape']:
                continue
            candidate = rig.convert(dict(data,positions=proposed.ravel()),ref)
            if not (np.array_equal(fitted[2],candidate[2]) and np.array_equal(fitted[3],candidate[3])):
                trial['rejected']='skin_changed'
                continue
            result,_ = _evaluate(skel,candidate,tri,si,li)
            trial.update(total_pairs=result['total_pairs'],counts={k:v['pairs'] for k,v in result['poses'].items()})
            if improves(before,result) and result['total_pairs'] < best['total_pairs']:
                best, delta, picked = result, proposed-xyz, candidate
                report['selected']=dict(region=region,factor=factor)
        if delta is not None:
            final,after_img = _evaluate(skel,picked,tri,si,li,True)
            if best!=final or not improves(before,final):
                raise ValueError('non-reproducible improvement')
            ids = np.flatnonzero(np.any(delta!=0,axis=1))
            after_img.save(out/'pose_after.png')
            payload = dict(source_sha256=digest,vertex_count=len(xyz),space='pmx_source',
                           deltas=[[int(i),*delta[i].tolist()] for i in ids])
            _save(out/'pose_delta.json',payload)
            report.update(status='IMPROVED',after=final,delta_file='pose_delta.json',changed_vertices=len(ids))
            advice.append('仅在副本套用差分，复核接缝、法线、贴合度、残余交叉并重新走完整验证。')
        else:
            advice.append('未找到逐姿态不退化的安全差分；请手工复核，未输出差分。')
    advice.append('静态采样不涵盖共面、完全包含、动态物理或实机渲染；不能代替原验证。')
    _save(out/'pose_report.json',report)
    return report
