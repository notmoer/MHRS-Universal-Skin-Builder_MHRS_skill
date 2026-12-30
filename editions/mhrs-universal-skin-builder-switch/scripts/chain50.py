"""Read the fixed NSW pl279 CHAIN48 topology. JCNS21 is opaque, SHA256 only."""
import hashlib
import math
import struct

import pak_io
import rig


MESH_SHA256 = '85211769534e51d989a167047f4fd0a8fb2e387942f6eee379ee4a80602c0640'
CHAIN_SHA256 = 'ad1380967d4ff825b61416a76401f267c94182d630c3d4ba20602f9e74c44c72'
JCNS_SHA256 = 'dd2fad6acdf1b5b57e8692f70832dcb3d36e543e298978c57b611ce447dbebe5'

# Independent topology checks, in file order (not numeric bone order). The
# numbers are MhBone name suffixes, NOT skeleton or vertex palette indices.
_ENDS = (152, 155, 161, 164, 166, 168, 177, 182, 171, 174, 158, 188, 180,
         185, 190, 192, 194, 196, 198, 205, 208, 211, 214, 217, 220, 222,
         230, 228, 226, 234, 242, 200, 202)
_PARENTS = ('Head_00',) * 19 + (
    'MhBone_203', 'MhBone_206', 'L_Waist_S_01', 'MhBone_212', 'MhBone_215',
    'R_Waist_S_01', 'L_Waist_S_03', 'R_Waist_S_03', 'L_Waist_S_04',
    'L_Waist_S_04', 'R_Waist_S_04', 'Waist_00', 'Spine_01', 'Spine_01')
_UNSKINNED = {'MhBone_152', 'MhBone_209', 'MhBone_223'}
_SETTINGS = (2,) * 9 + (1,) + (0,) * 21 + (3, 3)


def _check_mesh(ref):
    if (ref.full_count, ref.skin_count) != (182, 141):
        raise ValueError('pl279 MESH skeleton/palette counts')
    sk, = struct.unpack_from('<Q', ref.b, 48)
    names = ref.bone_names
    palette = list(struct.unpack_from('<141H', ref.b, sk + 48))
    if (sk != ref.offs['skeleton'] or len(names) != 182 or len(set(names)) != 182
            or ref.name_to_idx != {name: i for i, name in enumerate(names)}
            or len(set(palette)) != 141 or max(palette) >= len(names)
            or ref.skin_to_full != palette
            or ref.full_to_skin != {bone: i for i, bone in enumerate(palette)}
            or ref.skin_bone_names != [names[i] for i in palette]):
        raise ValueError('pl279 MESH bone map or skin palette mismatch')
    parents, world, _ = rig.skeleton(ref)  # includes graph and bind validation
    return parents, world


def _check_path(group, bones, positions):
    # Independent design check for this pinned template only: within each
    # group the recorded name suffixes are contiguous, not palette indices.
    # Never infer the actual hierarchy or anchor from this naming convention.
    end = _ENDS[group]
    if bones != [f'MhBone_{n}' for n in range(end-len(bones)+1, end+1)]:
        raise ValueError(f'CHAIN48 group {group}: ordered parent path mismatch')
    for a, b in zip(positions, positions[1:]):
        step = math.dist(a, b)
        if not math.isfinite(step) or step <= 1e-8:
            raise ValueError(f'CHAIN48 group {group}: invalid bind segment')


def _groups(chain):
    """Check the 112-byte group records and contiguous name/node blocks."""
    if len(chain) < 112 or chain[:8] != b'\x30\0\0\0chan':
        raise ValueError('invalid CHAIN48 header')
    # The unused offset at +48 is aligned past EOF. Never dereference it.
    table, unused, settings, data_end = struct.unpack_from('<4Q', chain, 40)
    groups, nsettings = struct.unpack_from('<BB', chain, 72)
    if ((table, groups, settings, nsettings) != (944, 33, 112, 4)
            or (data_end, unused, len(chain)) != (12816, 13008, 13000)):
        raise ValueError('invalid pl279 CHAIN48 tables')
    cursor = table + groups * 112
    for i in range(groups):
        ptr, nodes, setting, count, hash32 = struct.unpack_from('<QQIII', chain, table + i * 112)
        # Each name occupies a padded 32-byte cell, each node 80 bytes.
        if (ptr != cursor or nodes != ptr + 32 or not 2 <= count <= 8
                or nodes + count * 80 > data_end or setting != _SETTINGS[i]):
            raise ValueError(f'CHAIN48 group {i}: invalid offsets, count or setting')
        cell = chain[ptr:nodes].decode('utf-16-le')
        name, terminator, _ = cell.partition('\0')
        if not terminator or name != f'MhBone_{_ENDS[i]}' or pak_io._murmur(name) != hash32:
            raise ValueError(f'CHAIN48 group {i}: terminal name/hash mismatch')
        yield i, name, count, setting
        cursor = nodes + count * 80
    if cursor != data_end:
        raise ValueError('CHAIN48 node block length mismatch')


def decode(ref, chain: bytes, jcns: bytes, backend='auto', audit=None) -> list[dict]:
    """Validate the original V4Mesh and both sidecars; return root-to-tip chains."""
    for label, blob, digest in (('MESH', ref.b, MESH_SHA256), ('CHAIN48', chain, CHAIN_SHA256),
                                ('JCNS21', jcns, JCNS_SHA256)):
        if not isinstance(blob, (bytes, bytearray)) or hashlib.sha256(blob).hexdigest() != digest:
            raise ValueError(f'pl279 {label} SHA256 mismatch')
    parents, world = _check_mesh(ref)
    used = set()
    result = []
    import local_chain
    groups=local_chain.select(chain,backend,_groups,pak_io._murmur,audit if audit is not None else {})
    for i, end, count, setting in groups:
        index = ref.name_to_idx.get(end, -1)
        bones = []
        for _ in range(count):
            if index < 0 or index in used:
                raise ValueError(f'CHAIN48 group {i}: missing or shared node')
            used.add(index)
            bones.append(ref.bone_names[index])
            index = int(parents[index])
        bones.reverse()
        if index < 0 or ref.bone_names[index] != _PARENTS[i]:
            raise ValueError(f'CHAIN48 group {i}: parent/node count mismatch')
        _check_path(i, bones, world[[ref.name_to_idx[n] for n in bones], :3, 3])
        parent = ref.bone_names[index]
        skin = [b for b in bones if ref.name_to_idx[b] in ref.full_to_skin]
        if not skin or skin != [b for b in bones if b not in _UNSKINNED]:
            raise ValueError(f'CHAIN48 group {i}: skin palette mismatch')
        if parent == 'Head_00':
            part = 'hair'
        elif parent == 'Spine_01':
            part = 'breast'
        elif parent == 'Waist_00':
            if bones != [f'MhBone_{k}' for k in range(235, 243)]:
                raise ValueError('CHAIN48 tail topology mismatch')
            part = 'tail'
        else:
            part = 'skirt'
        result.append(dict(id=i, part=part, bones=bones, skin=skin, setting=setting, parent=parent))
    if len(used) != 89:
        raise ValueError('pl279 CHAIN48 bone count mismatch')
    return result
