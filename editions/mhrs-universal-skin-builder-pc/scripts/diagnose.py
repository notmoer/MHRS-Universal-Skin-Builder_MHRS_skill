"""CPU diagnostics for decoded pl279 LOD0 meshes and their decoded albedos.

No source/preview image fallback. The caller resolves MDF/TEX references and
verifies CHAIN topology; the overlay here shows MESH bones, not a physics sim.
"""
from pathlib import Path
import hashlib

import numpy as np
from PIL import Image, ImageDraw

# Original stress tests. Radians about bind-world axes, inherited by children.
# Do not tune the poses, baseline, or caps using the candidate under test.
POSES = {
    'idle': {},
    'arm_raise': {'L_Arm_01': (0, 0, .55), 'R_Arm_01': (0, 0, -.55)},
    'cross_arms': {'L_Arm_01': (0, -1.22, -.55), 'R_Arm_01': (0, 1.22, .69),
                   'L_Arm_02': (0, -1.48, 0), 'R_Arm_02': (0, 1.48, 0)},
    'bend': {'Spine_00': (.20, 0, 0), 'Spine_01': (.15, 0, 0)},
    'turn': {'Waist_00': (0, .60, 0), 'Spine_00': (0, .30, 0)},
    'squat': {'L_Leg_00': (-1.05, 0, .12), 'R_Leg_00': (-1.05, 0, -.12),
              'L_Leg_01': (1.65, 0, 0), 'R_Leg_01': (1.65, 0, 0),
              'L_Leg_02': (-.60, 0, 0), 'R_Leg_02': (-.60, 0, 0), 'Spine_00': (.40, 0, 0)},
    'run': {'L_Leg_00': (-.85, 0, 0), 'R_Leg_00': (.55, 0, 0),
            'L_Leg_01': (.52, 0, 0), 'R_Leg_01': (1.18, 0, 0),
            'L_Arm_01': (0, .65, -1.36), 'R_Arm_01': (0, .85, 1.36),
            'Spine_00': (.30, .25, 0)},
    'roll': {'Waist_00': (1.10, 0, 0), 'Spine_00': (.6, 0, 0), 'Spine_01': (.42, 0, 0),
             'Neck_00': (.50, 0, 0), 'L_Leg_00': (-1.4, 0, 0), 'R_Leg_00': (-1.4, 0, 0),
             'L_Leg_01': (1.75, 0, 0), 'R_Leg_01': (1.75, 0, 0)},
    'draw': {'Spine_01': (0, .43, 0), 'R_Arm_01': (0, 1.17, .89),
             'R_Arm_02': (0, 1.11, 0), 'L_Arm_01': (0, -.35, -1.16)},
    'slash': {'Waist_00': (0, -.52, 0), 'Spine_01': (.29, -.48, 0),
              'R_Arm_01': (0, 1.82, -.43), 'R_Arm_02': (0, .37, 0),
              'L_Leg_00': (-.48, 0, .18), 'L_Leg_01': (.57, 0, 0)},
    'sheathe': {'Spine_00': (.22, .33, 0), 'R_Arm_01': (0, 1.36, .65),
                'R_Arm_02': (0, 1.52, 0), 'L_Arm_01': (0, -.7, -1.03),
                'L_Arm_02': (0, -.75, 0)},
}
CAPS = {'mean': .25, 'max': 3.0}
EPS = 1e-9


def _rotation(x, y, z):
    a, b, c = np.cos((x, y, z))
    s, t, u = np.sin((x, y, z))
    return (np.array([[c, -u, 0], [u, c, 0], [0, 0, 1]]) @
            np.array([[b, 0, t], [0, 1, 0], [-t, 0, b]]) @
            np.array([[1, 0, 0], [0, a, -s], [0, s, a]]))


class _Rig:
    def __init__(self, mesh):
        import rig
        parents, bind, inverse = rig.skeleton(mesh)
        self.names = list(mesh.bone_names)
        self.idx = {k: i for i, k in enumerate(self.names)}
        self.parents = np.asarray(parents, dtype=np.int64)
        self.bind = np.asarray(bind, dtype=float)
        self.inverse = np.asarray(inverse, dtype=float)
        n = len(self.names)
        if (self.parents.shape != (n,) or np.any(self.parents < -1) or np.any(self.parents >= n)
                or self.bind.shape != (n, 4, 4) or self.inverse.shape != self.bind.shape
                or not np.allclose(self.bind @ self.inverse, np.eye(4), atol=1e-4, rtol=0)):
            raise ValueError('invalid hierarchy or inverse bind')
        self.order = []
        todo = set(range(n))
        while todo:
            ready = [i for i in todo if self.parents[i] not in todo]
            if not ready:
                raise ValueError('parent cycle')
            self.order.extend(ready)
            todo.difference_update(ready)
        self.palette = np.asarray(mesh.skin_to_full, dtype=np.int64)
        if (len(self.palette) != mesh.skin_count or len(set(self.palette)) != mesh.skin_count
                or np.any(self.palette < 0) or np.any(self.palette >= n)):
            raise ValueError('invalid palette')
        self.local = self.bind.copy()
        child = self.parents >= 0
        self.unbind = np.linalg.inv(self.bind)
        # A rounded, independently stored inverse is a file-integrity check,
        # not the inverse of the double precision FK reference.  Quantify its
        # residual and reject inconsistent files before computing relative FK.
        self.inverse_residual=float(np.max(np.abs(self.bind @ self.inverse-np.eye(4))))
        if self.inverse_residual>1e-5:raise ValueError('inverse bind residual exceeds precision budget')
        self.local[child] = self.unbind[self.parents[child]] @ self.bind[child]

    def fk(self, pose):
        local = self.local.copy()
        for name, angles in pose.items():
            i = self.idx[name]
            # Axis conversion guards against rotated bone frames (especially limbs).
            r = self.unbind[i, :3, :3] @ _rotation(*angles) @ self.bind[i, :3, :3]
            local[i, :3, :3] = local[i, :3, :3] @ r
        world = np.empty_like(local)
        for i in self.order:
            p = self.parents[i]
            world[i] = local[i] if p < 0 else world[p] @ local[i]
        return world, (world @ self.unbind)[:, :3, :]


def _length(p, a, b):
    d = p[a] - p[b]
    return np.sqrt(np.einsum('ij,ij->i', d, d))


class _Scene:
    def __init__(self, meshes, skeleton):
        self.meshes = meshes
        positions, influences, faces, materials = [], [], [], []
        self.ranges = []
        nv = nf = 0
        for part, mesh in enumerate(meshes):
            sk = _Rig(mesh)
            if (sk.names != skeleton.names or any(not np.array_equal(a, b) for a, b in (
                    (sk.parents, skeleton.parents), (sk.palette, skeleton.palette),
                    (sk.bind, skeleton.bind), (sk.inverse, skeleton.inverse)))):
                raise ValueError(f'part {part}: inconsistent skeleton or palette')
            xyz = mesh.streams[0].view('<f4').reshape(mesh.nverts, 3)
            skin = mesh.streams[4]
            if skin.shape != (len(xyz), 16) or not np.isfinite(xyz).all():
                raise ValueError(f'part {part}: bad position or skin stream')
            positions.append(xyz)
            influences.append(skin)
            before = nf
            for group, g in enumerate(mesh.lods[0]):
                for model, m in enumerate(g['models']):
                    off, count, base, mat = (int(m[k]) for k in ('ibs', 'ic', 'vbs', 'mat'))
                    if not count:
                        continue
                    if (min(off, count, base, mat) < 0 or off + count > len(mesh.indices)
                            or count % 3 or mat >= mesh.mat_count):
                        raise ValueError(f'part {part}: invalid LOD0 model')
                    idx = mesh.indices[off:off+count].astype(np.int64).reshape(-1, 3)
                    if idx.min() < 0 or idx.max() > 65535 or idx.max()+base >= mesh.nverts:
                        raise ValueError(f'part {part}: vertex out of range')
                    faces.append(idx + base + nv)
                    materials.append(np.full(len(idx), mat, np.int32))
                    self.ranges.append((nf, part, group, model, nv, base, off))
                    nf += len(idx)
            if nf == before:
                raise ValueError(f'part {part}: no triangles')
            nv += mesh.nverts
        self.p = np.concatenate(positions).astype(float)
        self.t = np.concatenate(faces)
        self.mat = np.concatenate(materials)
        self.used = np.zeros(nv, dtype=bool)
        self.used[self.t] = True
        skin = np.concatenate(influences)
        w = skin[:, 8:]
        if ((w[self.used].sum(1) != 255).any() or ((w[self.used] > 0).sum(1) > 6).any()):
            raise ValueError('expected <=6 influences summing to 255')
        v, k = np.nonzero((w > 0) & self.used[:, None])
        j = skin[v, k].astype(np.int64)
        if np.any(j >= len(skeleton.palette)) or np.any(j < 0):
            raise ValueError('skin joint out of range')
        self.v, self.b = v, skeleton.palette[j]
        self.coeff = np.column_stack((self.p[v], np.ones(len(v)))) * (w[v, k, None] / 255.)
        self.heat = w.max(1) / 255.
        # All three directed edges per triangle. Exclude only truly zero lengths;
        # never round away tiny edges (frequently the largest stretch outliers).
        a, b = self.t.ravel(), self.t[:, [1, 2, 0]].ravel()
        rest = _length(self.p, a, b)
        self.edge = np.flatnonzero(rest > 0)
        self.a, self.b_end, self.rest = a[self.edge], b[self.edge], rest[self.edge]
        if not len(self.edge):
            raise ValueError('no nonzero rest edges')

    def lbs(self, transforms):
        xyz = np.einsum('nij,nj->ni', transforms[self.b], self.coeff)
        return np.column_stack([np.bincount(self.v, weights=c, minlength=len(self.p)) for c in xyz.T])

    def measure(self, p):
        r = _length(p, self.a, self.b_end) / self.rest
        e = np.abs(r - 1.)
        if not np.isfinite(e).all():
            raise ValueError('nonfinite deformation')
        i = int(e.argmax())
        face, side = divmod(int(self.edge[i]), 3)
        start, part, group, model, nv, base, off = next(row for row in reversed(self.ranges) if row[0] <= face)
        edge = np.array([self.a[i], self.b_end[i]])
        ids = edge - nv
        worst = dict(part=part, group=group, model=model, face=face-start,
                     index_offset=off+3*(face-start), side=side, vertices=ids.tolist(),
                     model_vertices=(ids-base).tolist(), scene_vertices=edge.tolist(),
                     rest_length=float(self.rest[i]), r=float(r[i]), e=float(e[i]))
        src = getattr(self.meshes[part], 'source_vertices', None)
        if src is not None:
            worst['source_vertices'] = [int(src[x]) for x in ids]
        return dict(r=_stats(r), e=_stats(e), worst=worst, edges=len(e),
                    zero_rest_edges=int(self.t.size-len(e)), triangles=len(self.t),
                    max_displacement=float(np.linalg.norm((p-self.p)[self.used], axis=1).max()))


def _stats(values):
    p95, p99 = np.percentile(values, (95, 99))
    return dict(mean=float(values.mean()), p95=float(p95), p99=float(p99), max=float(values.max()))


def _articulation(scene,sk):
    """Orthogonal to edge stretch: reject a rigid puppet and immobile distal limbs."""
    failures=[]; probes={}; coverage={}
    mass=np.bincount(scene.b,weights=scene.coeff[:,3],minlength=len(sk.names))
    threshold=max(1.,float(scene.used.sum())*.0001)
    required=['Head_00','Spine_00']+[s+'_'+k for s in 'LR' for k in ('Arm_01','Arm_02','Leg_00','Leg_01')]
    for name in required:
        weight=float(mass[sk.idx[name]])
        coverage[name]=weight
        if weight<threshold:failures.append('insufficient_support:'+name)
    # Probe elbows and knees separately.  A rotation in the raw joint frame
    # must drive points near the *correct side* of the forearm or shin.
    for side in 'LR':
        for part,index,angle in [('Arm',2,(0.,.45,0.)),('Leg',1,(.45,0.,0.))]:
            name=f'{side}_{part}_{index:02d}'; tip=f'{side}_{part}_{index+1:02d}'
            if tip not in sk.idx:continue
            k=sk.idx[name]; joint=sk.bind[k,:3,3]; axis=sk.bind[sk.idx[tip],:3,3]-joint
            span=float(np.linalg.norm(axis))
            if span<=EPS:continue
            rel=scene.p-joint; t=(rel@axis)/(span*span)
            near=scene.used & (t>.28) & (t<1.05) & (np.linalg.norm(rel-t[:,None]*axis,axis=1)<.45*span)
            # Exclude skirts and nearby torso vertices when measuring response,
            # but require real local support in the geometric segment.
            local=np.bincount(scene.v[scene.b==k],weights=scene.coeff[scene.b==k,3],minlength=len(scene.p))
            sample=near & (local>=.35)
            _,mat=sk.fk({name:angle}); delta=scene.lbs(mat)[sample]-scene.p[sample]
            expected=scene.p[sample]@mat[k,:,:3].T+mat[k,:,3]-scene.p[sample]
            denom=float((expected**2).sum()); ratio=float((delta*expected).sum()/denom) if denom>EPS else 0.
            probes[name]=dict(points=int(sample.sum()),response=ratio)
            if sample.sum()<3 or not .30<=ratio<=1.05:failures.append('limb_response:'+name)
    return dict(ok=not failures,failures=failures,support=coverage,minimum_support=threshold,probes=probes)


def _poses(report, reference, scene, sk):
    report['bind_check']={'inverse_residual':sk.inverse_residual,'relative_fk':'float64'}
    anatomy=_articulation(scene,sk);report['articulation']=anatomy
    report['failed'].extend(anatomy['failures'])
    worst = None
    for name, pose in POSES.items():
        world, transforms = sk.fk(pose)
        baseline = reference.measure(reference.lbs(transforms))
        p = scene.lbs(transforms)
        row = scene.measure(p)
        failed = [f'e.{k}>baseline' for k, x in row['e'].items() if x > baseline['e'][k] + EPS]
        failed.extend(f'e.{k}>=cap' for k, cap in CAPS.items() if row['e'][k] >= cap)
        if name=='idle' and max(row['max_displacement'],baseline['max_displacement'])>EPS:
            failed.append('rest_drift')
        if name != 'idle' and row['max_displacement'] <= EPS:
            failed.append('no_motion')
        row.update(baseline=baseline, ok=not failed, failed=failed, rotations_rad=pose)
        report['poses'][name] = row
        report['failed'].extend(name+':'+item for item in failed)
        if worst is None or row['e']['max'] > worst[0]:
            worst = row['e']['max'], name, p, world, row['worst']['scene_vertices']
    report['poses_ok'] = anatomy['ok'] and len(report['poses']) == 11 and all(v['ok'] for v in report['poses'].values())
    report['worst_pose'] = worst[1]
    return worst


_SIZE = 384
_BG = (25, 32, 46)


def _project(p, center, scale, view):
    x, y, z = (p - center).T
    u, depth = ((x, z), (-x, -z), (-z, x), (z, -x))[view]
    return np.column_stack((_SIZE/2 + u*scale, _SIZE/2 - y*scale, depth))


def _raster(q, scene, uv, atlases):
    """Orthographic pixel-centre samples; Z increases towards the observer.

    Vectorize fragments, not full-screen grids per face. All parts and slots
    share one depth buffer. Nearest nonzero alpha is composited over the matte.
    """
    size = _SIZE
    depth = np.full(size*size, -np.inf)
    rgb = np.full((size*size, 3), _BG, np.uint8)
    heat = np.zeros(size*size)
    slots = np.full(size*size, -1, np.int32)
    xy = q[scene.t, :2]
    lo = np.ceil(xy.min(1)-.5).clip(0, size).astype(np.int64)
    hi = np.floor(xy.max(1)-.5).clip(-1, size-1).astype(np.int64)
    width, height = (hi-lo+1).T
    x, y = xy[:, 0].T
    dx, dy = (xy[:, 1]-xy[:, 0]).T
    ex, ey = (xy[:, 2]-xy[:, 0]).T
    det = dx*ey - dy*ex
    areas = np.where(abs(det) > 1e-12, width*height, 0)
    ends = np.cumsum(areas)
    if ends[-1] > 120_000_000:
        raise ValueError('excessive raster work')
    for start in range(0, int(ends[-1]), 131072):
        sample = np.arange(start, min(start+131072, ends[-1]))
        f = np.searchsorted(ends, sample, side='right')
        offset = sample - ends[f] + areas[f]
        ix = lo[f, 0] + offset % width[f]
        iy = lo[f, 1] + offset // width[f]
        sx, sy = ix+.5-x[f], iy+.5-y[f]
        b = (sx*ey[f] - sy*ex[f])/det[f]
        c = (sy*dx[f] - sx*dy[f])/det[f]
        a = 1.-b-c
        hit = (a >= -1e-10) & (b >= -1e-10) & (c >= -1e-10)
        if not hit.any():
            continue
        pixel = iy[hit]*size+ix[hit]
        f = f[hit]
        t = scene.t[f]
        weights = np.column_stack((a[hit], b[hit], c[hit]))
        z = np.einsum('ij,ij->i', q[t, 2], weights)
        coord = np.einsum('ijk,ij->ik', uv[t], weights).clip(0, 1)
        rgba = np.empty((len(t), 4), dtype=np.uint8)
        mat = scene.mat[f]
        for slot in np.unique(mat):
            use = mat == slot
            tex = atlases[slot]
            h, w = tex.shape[:2]
            tx, ty = np.minimum((coord[use]*[w, h]).astype(np.int64), [w-1, h-1]).T
            rgba[use] = tex[ty, tx]
        visible = (rgba[:, 3] != 0) & (z > depth[pixel])
        np.maximum.at(depth, pixel[visible], z[visible])
        keep = np.flatnonzero(visible & (depth[pixel] == z))
        if len(keep):
            # One deterministic winner even for coplanar seams.
            keep = keep[np.unique(pixel[keep], return_index=True)[1]]
            target = pixel[keep]
            alpha = rgba[keep, 3:4] / 255.
            rgb[target] = np.rint(rgba[keep, :3]*alpha + (1.-alpha)*_BG)
            heat[target] = np.einsum('ij,ij->i', scene.heat[t[keep]], weights[keep])
            slots[target] = mat[keep]
    mask = slots >= 0
    if not mask.any():
        raise ValueError('empty textured view')
    hot = rgb.copy()
    h = heat[mask]
    hot[mask] = np.column_stack((255*h, 225*(1.-abs(2*h-1)), 255*(1.-h)))
    summary = {str(int(i)): int((slots == i).sum()) for i in np.unique(slots[mask])}
    shape = (size, size, 3)
    return Image.fromarray(rgb.reshape(shape)), Image.fromarray(hot.reshape(shape)), summary


def _dynamic(name):
    return 'MhBone' in name or 'Waist_S' in name


def _overlay(img, sk, screen):
    draw = ImageDraw.Draw(img)
    for dynamic in (False, True):
        for i, parent in enumerate(sk.parents):
            if parent < 0 or _dynamic(sk.names[i]) != dynamic:
                continue
            end = tuple(screen[i, :2])
            draw.line([tuple(screen[parent, :2]), end], fill='#ffc044' if dynamic else '#40e5fa', width=1)
            if dynamic and not _dynamic(sk.names[parent]):
                x, y = end
                draw.ellipse((x-2, y-2, x+2, y+2), fill='#ff4774')


def _proximity(scene, sk, p, world):
    """Flag accessory vertices deep inside conservative limb/head proxies only."""
    dynamic = np.array([_dynamic(s) for s in sk.names])
    selected = np.unique(scene.v[dynamic[scene.b]])
    flagged = np.zeros(len(selected), dtype=bool)
    for start, end, radius in [('Head_00', 'Neck_00', .055),
                               ('L_Leg_00', 'L_Leg_01', .057), ('R_Leg_00', 'R_Leg_01', .057),
                               ('L_Arm_01', 'L_Arm_02', .035), ('R_Arm_01', 'R_Arm_02', .035)]:
        a, b = (world[sk.idx[n], :3, 3] for n in (start, end))
        axis = b-a
        rel = p[selected]-a
        along = np.einsum('ij,j->i', rel, axis) / max(float(axis@axis), 1e-12)
        flagged |= np.linalg.norm(rel - np.clip(along, 0., 1.)[:, None]*axis, axis=1) < radius
    return selected[flagged]


def _preview(scene, sk, atlases, worst, path):
    uv = np.concatenate([m.streams[2].view('<f2').reshape(m.nverts, 2) for m in scene.meshes]).astype(float)
    if not np.isfinite(uv).all() or (uv[scene.used] < 0).any() or (uv[scene.used] > 1).any():
        raise ValueError('invalid atlas UV')
    for slot in np.unique(scene.mat):
        if slot >= len(atlases):
            raise ValueError(f'missing atlas slot {slot}')
        tex = atlases[slot]
        if (not isinstance(tex, np.ndarray) or tex.ndim != 3 or tex.shape[2] != 4 or
                tex.dtype != np.uint8 or not tex.size or not np.any(tex[:, :, 3])):
            raise ValueError(f'invalid or transparent atlas slot {slot}')
    size = _SIZE
    panel = Image.new('RGB', (4*size, 2*(size+26)), '#101724')
    draw = ImageDraw.Draw(panel)
    counts = {}

    def tile(i, label, img):
        x, y = i%4*size, i//4*(size+26)
        panel.paste(img, (x, y+26))
        draw.text((x+10, y+6), label, fill='#cfe8ff')

    def frame(p):
        a, b = p[scene.used].min(0), p[scene.used].max(0)
        return (a+b)*.5, .91*size/max(float((b-a).max()), 1e-8)

    center, scale = frame(scene.p)
    for i, view in enumerate(('FRONT +Z', 'BACK -Z', 'LEFT +X', 'RIGHT -X')):
        q = _project(scene.p, center, scale, i)
        img, heat, counts[view] = _raster(q, scene, uv, atlases)
        tile(i, view, img)
        if i == 0:
            tile(6, 'MAX WEIGHT   blue 0 / red 1', heat)
            _overlay(img, sk, _project(sk.bind[:, :3, 3], center, scale, i))
            tile(5, 'BONES   gold: dynamic / pink: anchor', img)
    head = sk.bind[sk.idx['Head_00'], :3, 3] + np.array([0., .09, 0.])
    face, _, counts['FACE'] = _raster(_project(scene.p, head, size/.42, 0), scene, uv, atlases)
    tile(4, 'FACE   Head_00', face)
    err, name, p, world, edge = worst
    q = _project(p, *frame(p), 0)
    img, _, counts['WORST'] = _raster(q, scene, uv, atlases)
    risk = _proximity(scene, sk, p, world)
    pen = ImageDraw.Draw(img)
    if len(risk):
        pen.point([tuple(x) for x in q[risk, :2]], fill='#ff43bd')
    pen.line([tuple(x) for x in q[edge, :2]], fill='#ff3131', width=3)
    x, y = q[edge, :2].mean(0)
    pen.ellipse((x-6, y-6, x+6, y+6), outline='#ffe65b', width=2)
    tile(7, f'{name}   e={err:.4g}   pink: proxy contacts ({len(risk)})', img)
    path.parent.mkdir(parents=True, exist_ok=True)
    panel.save(path, format='PNG')
    with Image.open(path) as saved:
        if saved.format != 'PNG' or saved.size != panel.size:
            raise ValueError('bad preview encoding')
        saved.verify()
    return dict(file=path.name, sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                size=list(panel.size), visible_pixels_by_slot=counts,
                source='LOD0 MESH + decoded RGBA TEX slots; V down, nearest alpha over matte',
                rig_overlay='MESH hierarchy only, not CHAIN verification',
                contacts='dynamic vertices vs limb/head capsule proxies in worst pose; not collision certification',
                proxy_contact_count=len(risk), proxy_contact_scene_vertices=risk[:64].tolist())


def check(meshes, template, atlases, preview_path):
    """Validate all eleven poses and write one diagnostic contact sheet."""
    report = dict(ok=False, poses_ok=False, preview_ok=False, poses={}, preview={}, failed=[],
                  runtime='UNVERIFIED', metric='r=L_pose/L_rest, e=abs(r-1), all nonzero triangle edges',
                  gate='e mean/p95/p99/max <= same-pose template + floating epsilon; strict caps',
                  caps=dict(CAPS), epsilon=EPS)
    try:
        if not meshes:
            raise ValueError('no finished meshes')
        sk = _Rig(template)
        reference = _Scene([template], sk)
        scene = _Scene(meshes, sk)
        report['template_sha256'] = hashlib.sha256(template.b).hexdigest()
        worst = _poses(report, reference, scene, sk)
    except Exception as exc:
        report['failed'].append(f'poses: {type(exc).__name__}: {exc}')
        return report
    try:
        report['preview'] = _preview(scene, sk, atlases, worst, Path(preview_path))
        report['preview_ok'] = True
    except Exception as exc:
        report['failed'].append(f'preview: {type(exc).__name__}: {exc}')
    report['ok'] = report['poses_ok'] and report['preview_ok'] and not report['failed']
    return report
