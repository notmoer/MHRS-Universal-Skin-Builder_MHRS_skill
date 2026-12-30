"""Offline checks on the effective install paths and a pair of local builds."""
import argparse
import json
import stat
import unicodedata
from pathlib import Path

from core.hashutil import sha_file


def destinations(names):
    seen = set()
    devices = {'aux', 'prn', 'nul', 'con'} | {f'{p}{n}' for p in ('com','lpt') for n in range(1,10)}
    for name in names:
        parts = unicodedata.normalize('NFC', name).casefold().split('/')
        if (any(not s or s.endswith(('.', ' ')) or s.split('.')[0] in devices for s in parts)
                or any(ord(c) < 32 or c in '\\:*?"<>|' for c in name)):
            raise ValueError('invalid install path: ' + name)
        key = tuple(parts)
        if key in seen:
            raise ValueError('duplicate install destination: ' + name)
        seen.add(key)
    for key in seen:
        if any(key[:i] in seen for i in range(1, len(key))):
            raise ValueError('file/directory collision: ' + '/'.join(key))


def entries(archive):
    for item in archive.infolist():
        if (item.orig_filename != item.filename or item.flag_bits & 1 or
                item.external_attr & (0x400 | 0x10) or
                stat.S_IFMT(item.external_attr >> 16) not in (0, stat.S_IFREG)):
            raise ValueError('non-regular ZIP member: ' + item.filename)


def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate JSON key: ' + key)
        result[key] = value
    return result


def manifest(root):
    f = root/'manifest.json'
    if f.is_symlink() or not f.is_file() or f.stat().st_size > 64*1024**2:
        raise ValueError('invalid manifest')
    return json.loads(f.read_bytes(), object_pairs_hook=unique)


def snapshot(root):
    """Read back both containers, then bind the reports to this local build."""
    import check_reports as reports
    import verify_output as verify
    summary, status = reports.summary(root)
    if status or summary['verdict'] != 'REPORT_OK':
        raise ValueError('invalid baseline or candidate: '+summary['verdict'])
    root = root.resolve()
    c = root/'candidate'
    p = reports.load(root, 'pipeline_report.json')
    v = reports.load(root, 'verification.json')
    m = manifest(c)
    if (c.is_symlink() or p['platform'] != verify.PLATFORM or v['platform'] != verify.PLATFORM
            or m['platform'] != verify.PLATFORM or m['slot'] != 'pl279'
            or m['source_sha256'] != p['input']['sha256'] or m['source_map'] != sha_file(c/'source_map.npz')):
        raise ValueError('platform/source mismatch')
    pak, = c.glob('*.pak')
    archive, = c.glob('*.zip')
    blobs=verify.containers(pak, archive, m)
    if 'integrity' in v and v['integrity']['manifest_sha256'] != sha_file(c/'manifest.json'):
        raise ValueError('manifest digest mismatch')
    diag = v['diagnostics']
    hit = p.get('leg_collision', {})
    if hit.get('applied') and (hit != m.get('skirt_bake') or hit['poses'] != diag['skirt_bake']['poses']):
        raise ValueError('inconsistent baked collisions')
    return dict(source=m['source_sha256'], platform=m['platform'], layout=m['texture_layout'],
                mode=m['physics'], choice=p['local_physics'], config=p['config'], files=m['files'],
                poses=sorted(diag['poses']), probes=sorted(diag['articulation']['probes']),
                active=sorted((v.get('physics') or {}).get('active',{})),
                seams=p['leg_review']['status'], waist=diag.get('waist_seams',{}).get('status'),
                counts=[m['vertices'],m['triangles']], region=[hit.get('skirt_faces'),hit.get('leg_faces')],
                collision=hit, pak=v['pak_sha256'], source_map=m['source_map'],
                mesh=blobs[verify.MESH], trace=c/'source_map.npz')


def replay(s, fixed=None):
    """Measure both finished meshes on identical source faces, even after rebinding."""
    import numpy as np
    import diagnose,skirt_pose as sp
    from mesh_v4 import V4Mesh
    m=V4Mesh(s['mesh']); sk=diagnose._Rig(m)
    with np.load(s['trace'],allow_pickle=False) as z:
        src=z['vertices']; fi=z['faces']
        if not np.array_equal(np.sort(fi),np.arange(s['counts'][1])):
            raise ValueError('invalid source face map')
        tri=diagnose._Scene([m],sk).t[np.argsort(fi)]
        topology=src[tri]
        if fixed is None:
            si,li=z['skirt_faces'],z['leg_faces']
            if any(i.ndim!=1 or i.dtype.kind not in 'iu' or not len(i) or i.min()<0 or i.max()>=len(tri)
                   or len(np.unique(i))!=len(i) for i in (si,li)) or np.intersect1d(si,li).size:
                raise ValueError('bad baseline contact scope')
            if [len(si),len(li)]!=s['region']:raise ValueError('baseline region count mismatch')
        else:
            prev,si,li=fixed
            if not np.array_equal(prev,topology):raise ValueError('source topology changed')
    skin=m.streams[4]
    frame=(m.streams[0].view('<f4').astype(float),None,skin[:,:8],skin[:,8:],{})
    poses=sp._evaluate(sk,frame,tri,si,li)[0]['poses']
    if sorted(poses)!=s['poses']:raise ValueError('pose names changed')
    return {key:int(row['pairs']) for key,row in poses.items()},(topology,si,li)


def contacts(s):
    hit = s['collision']
    rows = hit.get('poses', {})
    if not rows:
        return None
    if (sorted(rows) != s['poses'] or len(rows) != 11 or
            any(len(row)!=2 or any(type(x) is not int or x<0 for x in row) for row in rows.values()) or
            any(sum(row[i] for row in rows.values()) != hit[k] for i,k in enumerate(('before','after')))):
        raise ValueError('incomplete collision measurements')
    return {k:v[1] for k,v in rows.items()}


def compare(a,b):
    differences = [k for k in ('source','platform','layout','mode','choice','config','poses','probes') if a[k]!=b[k]]
    if differences:
        raise ValueError('incomparable: '+', '.join(differences))
    errors, missing = [], []
    changes = sorted(n for n in a['files'].keys() | b['files'].keys() if a['files'].get(n)!=b['files'].get(n))
    if a['files'].keys() != b['files'].keys():
        errors.append('resource_set_changed')
    if any('/textures/' not in n and not n.endswith(('/f_wst279.mesh.2109148288','/f_wst279.mdf2.23')) for n in changes):
        errors.append('template_assets_changed')
    if not set(a['active']).issubset(b['active']):
        errors.append('lost_physics')
    for field, expected in [('seams','OFFLINE_PASS'),('waist','VERIFIED')]:
        if a[field] == expected and b[field] != expected:
            errors.append('lost_'+field)
    x,y = contacts(a),contacts(b)
    delta = {};scope='reported'
    if a['counts'] != b['counts']:
        missing.append('geometry_counts_changed')
    if x is not None and y is None:
        errors.append('lost_contacts')
    elif x is not None and y is not None:
        if 'trace' in a and a['collision'].get('applied'):
            control,region=replay(a)
            if control!=x:raise ValueError('baseline collision replay mismatch')
            y,_=replay(b,region);scope='fixed_baseline_faces'
        elif a['region'] != b['region'] or a['counts'] != b['counts']:
            missing.append('changed_collision_scope')
        if 'changed_collision_scope' not in missing:
            delta = {k:[x[k],y[k]] for k in sorted(x)}
            errors += ['more_contacts:'+k for k in delta if y[k]>x[k]]
    elif a['choice']=='yes':
        missing.append('no_baseline_contacts')
    return dict(status='REGRESSION' if errors else 'INCOMPLETE' if missing else 'NO_REGRESSION_MEASURED',
                failures=errors, incomplete=missing, changed=changes, contacts=delta,scope=scope,
                active=[a['active'],b['active']], seams=[a['seams'],b['seams']], waist=[a['waist'],b['waist']],
                pak=[a['pak'],b['pak']], runtime='UNVERIFIED')


def main():
    ap=argparse.ArgumentParser(description='Compare two offline pl279 builds (not a runtime test)')
    ap.add_argument('baseline',type=Path)
    ap.add_argument('candidate',type=Path)
    args=ap.parse_args()
    try:
        if args.baseline.samefile(args.candidate):
            raise ValueError('choose two different output directories')
        result=compare(snapshot(args.baseline),snapshot(args.candidate))
    except Exception as exc:
        result=dict(status='INCOMPLETE',reason=str(exc),runtime='UNVERIFIED')
    print(json.dumps(result,ensure_ascii=False,indent=2))
    return {'NO_REGRESSION_MEASURED':0,'INCOMPLETE':2,'REGRESSION':3}[result['status']]
