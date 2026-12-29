"""STM pl279 CHAIN48 experiments. No game paths or packaging entry points."""
import hashlib
import json
import math
from collections import Counter
from itertools import combinations
from pathlib import Path
import struct

import chain50
import pak_io
from mesh_v4 import V4Mesh
import rig


CHAIN = 'f_wst279.chain.48'
MESH = 'f_wst279.mesh.2109148288'
JCNS = 'f_wst279_drv.jcns.21'
EXPERIMENT = 'skirt_chain48.experiment.bin'
REPORT = 'chain_report.json'
BASE = 13000
LINKS = 13008
LINK = struct.Struct('<QIIffBBH4B')
COL = struct.Struct('<fi')
SPHERE, CAPSULE = 1, 2


def _require(ok, message):
    if not ok:
        raise ValueError('pl279 CHAIN48: ' + message)


def _sha(blob):
    return hashlib.sha256(blob).hexdigest()


def _load(template):
    files = {}
    for name, expected in ((CHAIN, chain50.CHAIN_SHA256), (MESH, chain50.MESH_SHA256),
                           (JCNS, chain50.JCNS_SHA256)):
        path = template / name
        _require(not path.is_symlink() and path.is_file(), 'invalid template file: ' + name)
        files[name] = path.read_bytes()
        _require(_sha(files[name]) == expected, 'SHA256 mismatch: ' + name)
    mesh = V4Mesh(files[MESH])
    groups = chain50.decode(mesh, files[CHAIN], files[JCNS], backend='builtin')
    _, world, _ = rig.skeleton(mesh)
    skirt = {}
    for g in groups:
        if g['part'] != 'skirt':
            continue
        idx = g['id']
        ptr = 944 + 112 * idx
        start, = struct.unpack_from('<Q', files[CHAIN], ptr + 8)
        end_hash, _, group_filter = struct.unpack_from('<III', files[CHAIN], ptr + 24)
        nodes = []
        for i, name in enumerate(g['bones']):
            off = start + i * 80
            radius, flags = COL.unpack_from(files[CHAIN], off + 32)
            shape = files[CHAIN][off + 61]
            _require(math.isfinite(radius) and radius >= 0 and shape in range(4), 'node fields')
            pos = world[mesh.name_to_idx[name], :3, 3].tolist()
            nodes.append(dict(name=name, offset=off, radius=radius, shape=shape,
                              filter=flags, bind=pos))
        skirt[idx] = dict(id=idx, end_hash=end_hash, group_filter=group_filter, nodes=nodes)
    _require(set(skirt) == set(range(19, 30)), 'skirt group identity')
    _require(len(files[CHAIN]) == BASE and files[CHAIN][76] == 0, 'unexpected Link table')
    return files[CHAIN], mesh, skirt


def _colliders(source, mesh):
    names = {}
    for name in mesh.bone_names:
        names.setdefault(pak_io._murmur(name), []).append(name)
    records = []
    for off in (784, 864):
        a, b, r, end, _, shape, _, _, flags = struct.unpack_from('<IIfffBBHi', source, off + 52)
        records.append(dict(offset=off, hashes=[a, b], joints=[names.get(a, []), names.get(b, [])],
                            radius=r, end_radius=end, shape=shape, filter=flags))
    return records


def _contact(mesh, skirt):
    """Evidence of connected template fabric: two distinct LOD0 triangle edges.

    Use unique dominant influences only. Never weld by position or angle: seams,
    panels on different layers, and a slit must not become edges by proximity.
    """
    by_name = {n['name']: i for i, g in skirt.items() for n in g['nodes']}
    palette = [by_name.get(name) for name in mesh.skin_bone_names]
    joints, weights = mesh.joint_usage()
    owners = []
    for j, w in zip(joints.tolist(), weights.tolist()):
        high = max(w)
        owners.append(palette[j[w.index(high)]] if high and w.count(high) == 1 else None)
    edges = set()
    for group in mesh.lods[0]:
        for model in group['models']:
            start, count = model['ibs'], model['ic']
            faces = mesh.indices[start:start + count].reshape(-1, 3) + model['vbs']
            for face in faces.tolist():
                for a, b in combinations(sorted(face), 2):
                    if owners[a] is not None and owners[b] is not None and owners[a] != owners[b]:
                        edges.add((a, b))
    return Counter(tuple(sorted((owners[a], owners[b]))) for a, b in edges)


def _plan(mesh, skirt, allowed_pairs):
    if allowed_pairs is not None:
        _require(isinstance(allowed_pairs, (set, frozenset)) and all(
            isinstance(p, tuple) and len(p) == 2 and p[0] < p[1]
            and all(type(i) is int and i in skirt for i in p) for p in allowed_pairs),
            'expected ordered skirt group pairs')
    evidence = _contact(mesh, skirt)
    plans, blocked = [], []
    for a, b in sorted(set(evidence) | (allowed_pairs or set())):
        left, right = skirt[a]['nodes'], skirt[b]['nodes']
        row = dict(pair=[a, b], template_edges=evidence[a, b])
        reason = None
        if allowed_pairs is not None and (a, b) not in allowed_pairs:
            reason = 'not_source_whitelisted'
        elif evidence[a, b] < 2:
            reason = 'insufficient_template_edges'
        elif len(left) != len(right):
            reason = 'unequal_chain_lengths'
        elif skirt[a]['group_filter'] != skirt[b]['group_filter']:
            reason = 'different_group_filters'
        elif any(x['filter'] != y['filter'] or not x['filter'] for x, y in zip(left, right)):
            reason = 'inconsistent_node_filters'
        samples = []
        if reason is None:
            for x, y in zip(left, right):
                d = math.dist(x['bind'], y['bind'])
                # Midpoint sphere no larger than either original radius; a
                # quarter of the bind distance is a heuristic, not game data.
                radius = min(x['radius'], y['radius'], d / 4)
                if not math.isfinite(d) or radius <= 0:
                    reason = 'invalid_bind_gap_or_radius'
                    break
                radius, = struct.unpack('<f', struct.pack('<f', radius))
                samples.append(dict(radius=radius, filter=x['filter'], distance=d,
                                    residual_gap=max(0., d/2-x['radius']-radius)
                                    + max(0., d/2-y['radius']-radius)))
        if reason:
            blocked.append(dict(row, reason=reason))
        else:
            plans.append(dict(row, collisions=samples))
    return plans, blocked


def _encode(source, skirt, plans):
    data = bytearray(source)
    for group in skirt.values():
        for node in group['nodes'][:-1]:
            _require(node['shape'] == SPHERE and node['radius'] > 0, 'not an active Sphere')
            data[node['offset'] + 61] = CAPSULE
    if plans:
        data[76] = len(plans)
        data.extend(bytes(LINKS - BASE))
        start = LINKS + LINK.size * len(plans)
        collisions = bytearray()
        for row in plans:
            a, b = row['pair']
            data.extend(LINK.pack(start + len(collisions), skirt[a]['end_hash'], skirt[b]['end_hash'],
                                  .5, 1., 0, 1, 1, len(row['collisions']), 0, 0, 0))
            for sample in row['collisions']:
                collisions.extend(COL.pack(sample['radius'], sample['filter']))
        data.extend(collisions)
    return bytes(data)


def _verify(blob, source, skirt, plans):
    """Read from absolute offsets, then restore only allowed fields and compare every byte."""
    expected_size = (LINKS + 32 * len(plans) + 8 * sum(len(r['collisions']) for r in plans)
                     if plans else BASE)
    _require(len(blob) == expected_size, 'wrong size')
    original = bytearray(blob[:BASE])
    _require(blob[76] == len(plans) and struct.unpack_from('<Q', blob, 48)[0] == LINKS,
             'invalid Link header')
    original[76] = 0
    for group in skirt.values():
        for node in group['nodes'][:-1]:
            off = node['offset'] + 61
            _require(blob[off] == CAPSULE, 'missing Capsule')
            original[off] = SPHERE
    _require(original == source, 'unexpected change outside permitted fields')
    if plans:
        _require(not any(blob[BASE:LINKS]), 'nonzero padding')
    cursor = LINKS + 32 * len(plans)
    seen = set()
    for idx, row in enumerate(plans):
        offset = LINKS + 32 * idx
        a, b = row['pair']
        _require(a < b and (a,b) not in seen, 'duplicate or reversed Link')
        seen.add((a,b))
        _require(struct.unpack_from('<QII', blob, offset) ==
                 (cursor, skirt[a]['end_hash'], skirt[b]['end_hash']), 'wrong pointer or joint')
        _require(struct.unpack_from('<ffBBH', blob, offset + 16) == (.5, 1., 0, 1, 1),
                 'wrong Link mode or coefficients')
        count = len(row['collisions'])
        _require(blob[offset+28:offset+32] == bytes([count, 0, 0, 0]) and
                 count == len(skirt[a]['nodes']) == len(skirt[b]['nodes']), 'wrong node count')
        for j, sample in enumerate(row['collisions']):
            radius, mask = struct.unpack_from('<fi', blob, cursor)
            x, y = skirt[a]['nodes'][j], skirt[b]['nodes'][j]
            _require(0 < radius <= min(x['radius'], y['radius']) and radius == sample['radius']
                     and mask == x['filter'] == y['filter'], 'collision radius or filter mismatch')
            cursor += 8
    _require(not plans or cursor == len(blob), 'trailing bytes')


def verify(template: Path, blob: bytes, allowed_pairs=None) -> bool:
    source, mesh, skirt = _load(Path(template))
    plans, _ = _plan(mesh, skirt, allowed_pairs)
    _verify(blob, source, skirt, plans)
    return True


def run(template: Path, out: Path, allowed_pairs=None) -> dict:
    """Write one offline experiment to an existing, empty, separate directory."""
    template, out = Path(template).resolve(strict=True), Path(out)
    _require(not out.is_symlink() and out.is_dir() and not any(out.iterdir()), 'need empty directory')
    out = out.resolve(strict=True)
    _require(not out.is_relative_to(template) and not set(out.parts).intersection(
        {'candidate', 'romfs', 'mods', 'game', 'natives'}), 'prohibited output path')
    source, mesh, skirt = _load(template)
    plans, blocked = _plan(mesh, skirt, allowed_pairs)
    data = _encode(source, skirt, plans)
    _verify(data, source, skirt, plans)
    with (out / EXPERIMENT).open('xb') as f:
        f.write(data)
    readback = (out / EXPERIMENT).read_bytes()
    verify(template, readback, allowed_pairs)
    _require(readback == data, 'disk mismatch')
    report = dict(schema='pl279.chain48.experiment.v1', publishable=False, runtime_verified=False,
                  build_status='BLOCKED', readback_ok=True, source_sha256=_sha(source),
                  experiment=EXPERIMENT, experiment_sha256=_sha(readback), bytes=len(readback),
                  template_only=allowed_pairs is None, groups_reused=len(skirt), groups_created=0,
                  allowed_pairs=None if allowed_pairs is None else [list(p) for p in sorted(allowed_pairs)],
                  skirt_groups=list(skirt.values()), colliders=_colliders(source, mesh),
                  links_created=len(plans), collisions_created=sum(len(p['collisions']) for p in plans),
                  capsules_created=sum(len(g['nodes']) - 1 for g in skirt.values()),
                  terminal_spheres_kept=len(skirt), links=plans, skipped=blocked,
                  radius_policy='min(left_radius,right_radius,bind_distance/4)',
                  filter_policy='copy_equal_node_filter_no_CLSP_edit',
                  blockers=['CLSP_LEG_BITS_UNVERIFIED', 'DYNAMICS_UNVERIFIED',
                            'MODIFIED_CHAIN_NOT_ACCEPTED_BY_ORIGINAL_GATE'])
    with (out / REPORT).open('x', encoding='utf-8') as f:
        json.dump(report, f, ensure_ascii=False, indent=2, allow_nan=False)
        f.write('\n')
    return report
