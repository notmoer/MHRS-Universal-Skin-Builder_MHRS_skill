#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""PMX 2.0/2.1 解析器（只读）。
用法: python3 parsempx.py <model.pmx> <model_raw.json>
输出: 顶点/法线/UV/权重(顶4归一)/面/材质/贴图/骨骼，以及自检报告。
"""
import sys, os, json, struct, math

class Reader:
    def __init__(self, data):
        self.d = data
        self.p = 0
    def unpack(self, fmt, n):
        v = struct.unpack_from(fmt, self.d, self.p)
        self.p += n
        return v
    def u8(self): return self.unpack('<B', 1)[0]
    def i8(self): return self.unpack('<b', 1)[0]
    def u16(self): return self.unpack('<H', 2)[0]
    def i32(self): return self.unpack('<i', 4)[0]
    def f32(self): return self.unpack('<f', 4)[0]
    def vec3(self): return self.unpack('<3f', 12)
    def vec4(self): return self.unpack('<4f', 16)

def read_text(r, enc):
    n = r.i32()
    if n < 0 or n > min(4*1024**2,len(r.d)-r.p): raise ValueError('invalid PMX string length')
    if n == 0:
        return ''
    raw = r.d[r.p:r.p + n]
    r.p += n
    return raw.decode('utf-16-le' if enc == 0 else 'utf-8', errors='replace')

def idx(r, size, signed=True, unsigned=False):
    if size == 1:
        return r.u8() if unsigned else r.i8()
    if size == 2:
        return r.u16() if unsigned else r.unpack('<h', 2)[0]
    if size == 4:
        return r.unpack('<I', 4)[0] if unsigned else r.i32()
    raise ValueError('bad index size %d' % size)

def parse_bone_en(r, enc, is_second_text):
    """骨骼/若干段落的英文名读取，带缺省启发式。
    返回 (name, en, has_en)。
    启发式：下一 i32 若为 0（空串）或 >=2 且 <=200 且偶/合法短文本则当作 en 长度，
    否则该 i32 属于坐标（缺省 en 字段），回退 4 字节。
    """
    if not is_second_text:
        return read_text(r, enc), '', False
    save = r.p
    n = r.i32()
    ok = False
    if n == 0:
        ok = True
        r.p = save + 4
        en = ''
    elif 2 <= n <= 200:
        # 尝试按编码解析，且随后读完应仍在文件内
        if r.p + n <= len(r.d):
            raw = r.d[r.p:r.p + n]
            if enc == 0:
                if n % 2 == 0:
                    try:
                        s = raw.decode('utf-16-le')
                        # 不应包含大量控制/替换字符
                        if all(ord(c) >= 32 or c in '\r\n\t' for c in s):
                            ok = True
                    except Exception:
                        ok = False
            else:
                try:
                    s = raw.decode('utf-8')
                    if all(ord(c) >= 32 or c in '\r\n\t' for c in s):
                        ok = True
                except Exception:
                    ok = False
    if ok:
        if n == 0:
            return r.d[r.p:r.p].decode() or '', '', True
        raw = r.d[r.p:r.p + n]
        r.p += n
        s = raw.decode('utf-16-le' if enc == 0 else 'utf-8', errors='replace')
        return s, s, True
    # 缺省英文名：回退，由调用者继续读
    r.p = save
    return '', '', False

def parse(path,allow_dense=False):
    with open(path, 'rb') as f:
        data = f.read()
    r = Reader(data)
    magic = data[:4]
    if magic != b'PMX ':
        raise ValueError('not PMX: %r' % magic)
    r.p = 4
    ver = r.f32()
    gcount = r.u8()
    if gcount!=8 or round(ver,4) not in (2.0,2.1): raise ValueError('unsupported PMX header')
    globals_ = list(r.unpack('<%dB' % gcount, gcount))
    if globals_[0]>1 or globals_[1]>4 or any(n not in (1,2,4) for n in globals_[2:]): raise ValueError('invalid PMX global parameters')
    # 规范固定 8 个全局参数
    enc = globals_[0]
    add_uv = globals_[1]
    v_idx_sz = globals_[2]
    t_idx_sz = globals_[3]
    m_idx_sz = globals_[4]
    b_idx_sz = globals_[5]
    mo_idx_sz = globals_[6]
    rg_idx_sz = globals_[7]
    warnings = []

    info = {
        'name': read_text(r, enc),
        'en_name': read_text(r, enc),
        'comment': read_text(r, enc),
        'comment_en': read_text(r, enc),
    }

    # 顶点
    vcount = r.i32()
    if not 0<vcount<=(900000 if allow_dense else 450000): raise ValueError('vertex count out of range')
    deform_counts = [0]*5
    positions = []
    normals = []
    uvs = []
    weights = []  # list of [(bone, weight)] top4 normalized
    for i in range(vcount):
        pos = r.vec3()
        nor = r.vec3()
        uv = r.unpack('<2f', 8)
        for _ in range(add_uv):
            r.unpack('<4f', 16)
        wtype = r.u8()
        if wtype>4: raise ValueError('invalid skinning type')
        deform_counts[wtype]+=1
        if wtype == 0:  # BDEF1
            b0 = idx(r, b_idx_sz)
            ws = [(b0, 1.0)] if b0 >= 0 else []
        elif wtype == 1:  # BDEF2
            b0 = idx(r, b_idx_sz); b1 = idx(r, b_idx_sz); w0 = r.f32()
            if (b0<0 and w0>0) or (b1<0 and w0<1):raise ValueError('invalid BDEF2 positive influence at vertex %d'%i)
            ws = []
            if b0 >= 0: ws.append((b0, w0))
            if b1 >= 0: ws.append((b1, 1.0 - w0))
        elif wtype == 2 or wtype == 4:  # BDEF4 / QDEF
            bs = [idx(r, b_idx_sz) for _ in range(4)]
            wsf = list(r.unpack('<4f', 16))
            if any(not math.isfinite(w) or w<0 or (b<0 and w>0) for b,w in zip(bs,wsf)): raise ValueError('invalid BDEF4 weight')
            ws = [(b, w) for b, w in zip(bs, wsf) if b >= 0 and w > 0]
        elif wtype == 3:  # SDEF
            b0 = idx(r, b_idx_sz); b1 = idx(r, b_idx_sz); w0 = r.f32()
            if (b0<0 and w0>0) or (b1<0 and w0<1):raise ValueError('invalid SDEF positive influence at vertex %d'%i)
            r.unpack('<9f', 36)  # C, R0, R1
            ws = []
            if b0 >= 0: ws.append((b0, w0))
            if b1 >= 0: ws.append((b1, 1.0 - w0))
        else:
            raise ValueError('unknown weight type %d at vertex %d' % (wtype, i))
        r.f32()  # edge scale
        if any(not math.isfinite(w) or not 0<=w<=1.00001 for b,w in ws): raise ValueError('invalid weight')
        ws = [(b, w) for b, w in ws if w > 0]
        ws.sort(key=lambda x: -x[1])
        s = sum(w for _, w in ws)
        if s <= 0:
            ws = []
        else:
            ws = [(b, w / s) for b, w in ws]
        positions.append(pos)
        normals.append(nor)
        uvs.append(uv)
        weights.append(ws)

    # 面索引
    fcount = r.i32()
    if not 0<fcount<=(5400000 if allow_dense else 4500000) or fcount%3: raise ValueError('invalid face count')
    faces = [idx(r, v_idx_sz, unsigned=True) for _ in range(fcount)]

    # 贴图
    tcount = r.i32()
    if not 0<=tcount<=8192: raise ValueError('texture count')
    textures = [read_text(r, enc) for _ in range(tcount)]

    # 材质
    mcount = r.i32()
    if not 0<mcount<=4096: raise ValueError('material count')
    materials = []
    for i in range(mcount):
        name = read_text(r, enc)
        en = read_text(r, enc)
        diffuse = r.vec4()
        specular = r.vec3()
        spec_strength = r.f32()
        ambient = r.vec3()
        draw_flags = r.u8()
        edge_color = r.vec4()
        edge_size = r.f32()
        tex_index = idx(r, t_idx_sz)
        sphere_index = idx(r, t_idx_sz)
        sphere_mode = r.u8()
        shared_toon = r.u8()
        if shared_toon == 1:
            toon_index = r.u8()
        else:
            toon_index = idx(r, t_idx_sz)
        memo = read_text(r, enc)
        face_vertex_count = r.i32()
        materials.append({
            'name': name, 'en_name': en,
            'diffuse': list(diffuse), 'specular': list(specular),
            'spec_strength': spec_strength, 'ambient': list(ambient),
            'draw_flags': draw_flags, 'edge_color': list(edge_color),
            'edge_size': edge_size, 'tex_index': tex_index,
            'sphere_index': sphere_index, 'sphere_mode': sphere_mode,
            'shared_toon': shared_toon, 'toon_index': toon_index,
            'memo': memo, 'face_vertex_count': face_vertex_count,
        })

    # 骨骼
    bcount = r.i32()
    if not 0<bcount<=16384: raise ValueError('bone count')
    bones = []
    for i in range(bcount):
        name = read_text(r, enc)
        # 英文名启发式：先读 en，若缺失则退回
        save = r.p
        en = ''
        has_en = False
        n = r.i32()
        if n == 0:
            has_en = True
            en = ''
        elif 2 <= n <= 200 and r.p + n <= len(data):
            raw = data[r.p:r.p + n]
            try:
                if enc == 0:
                    ok = (n % 2 == 0)
                    if ok:
                        s = raw.decode('utf-16-le')
                        ok = all(ord(c) >= 32 or c in '\r\n\t' for c in s)
                else:
                    s = raw.decode('utf-8')
                    ok = all(ord(c) >= 32 or c in '\r\n\t' for c in s)
            except Exception:
                ok = False
            if ok:
                has_en = True
                r.p += n
                en = s
        if not has_en:
            r.p = save
            warnings.append('bone[%d] %s: missing en name, heuristic fallback' % (i, name))
        pos = r.vec3()
        parent = idx(r, b_idx_sz)
        layer = r.i32()
        flags = r.u16()
        tail_index = None
        tail_offset = None
        if flags & 0x0001:
            tail_index = idx(r, b_idx_sz)
        else:
            tail_offset = r.vec3()
        ik = None
        append_parent = append_weight = fixed_axis = local_axis = external_parent = None
        if flags & 0x0300:
            append_parent = idx(r,b_idx_sz); append_weight = r.f32()
        if flags & 0x0400: fixed_axis=list(r.vec3())
        if flags & 0x0800: local_axis=[list(r.vec3()),list(r.vec3())]
        if flags & 0x2000: external_parent = r.i32()
        if flags & 0x0020:
            target = idx(r, b_idx_sz)
            loop = r.i32()
            limit = r.f32()
            link_count = r.i32()
            links = []
            for _ in range(link_count):
                lb = idx(r, b_idx_sz)
                lim = r.u8()
                if lim == 1:
                    mn = r.vec3(); mx = r.vec3()
                    links.append({'bone': lb, 'limit': True, 'min': list(mn), 'max': list(mx)})
                else:
                    links.append({'bone': lb, 'limit': False})
            ik = {'target': target, 'loop': loop, 'limit': limit, 'links': links}
        # 实测本模型 0x0010+0x0800 不附加额外 12 字节（以骨段对齐校验为准）
        bones.append({
            'name': name, 'en_name': en, 'pos': [pos[0], pos[1], pos[2]],
            'parent': parent, 'layer': layer, 'flags': flags,
            'tail_index': tail_index, 'tail_offset': list(tail_offset) if tail_offset else None,
            'ik': ik, 'append_parent': append_parent, 'append_weight': append_weight,
            'fixed_axis': fixed_axis, 'local_axis': local_axis,
            'external_parent': external_parent,
        })
    bones_end = r.p

    # 变形（morph）— 解析以校验偏移
    morph_count = r.i32()
    morphs = []
    for i in range(morph_count):
        name = read_text(r, enc); en = read_text(r, enc)
        panel = r.u8(); mtype = r.u8()
        cnt = r.i32()
        if mtype == 0 or mtype == 9:  # group / flip
            for _ in range(cnt):
                idx(r, mo_idx_sz); r.f32()
        elif mtype == 1:  # vertex
            for _ in range(cnt):
                idx(r, v_idx_sz, unsigned=True); r.unpack('<3f', 12)
        elif mtype == 2:  # bone
            for _ in range(cnt):
                idx(r, b_idx_sz); r.unpack('<7f', 28)
        elif 3 <= mtype <= 7:  # UV
            for _ in range(cnt):
                idx(r, v_idx_sz, unsigned=True); r.unpack('<4f', 16)
        elif mtype == 8:  # material
            for _ in range(cnt):
                idx(r, m_idx_sz); r.i8()
                r.unpack('<4f3f f 3f 4f f 4f 4f 4f'.replace(' ', ''), 4 * 4 + 3 * 4 + 4 + 3 * 4 + 4 * 4 + 4 + 4 * 4 * 3)
        elif mtype == 10:  # impulse
            for _ in range(cnt):
                idx(r, rg_idx_sz); r.i8(); r.unpack('<6f', 24)
        else:
            raise ValueError('unknown morph type %d' % mtype)
        morphs.append({'name': name, 'en_name': en, 'type': mtype, 'count': cnt})
    morphs_end = r.p

    # 显示枠（display frames）
    frame_count = r.i32()
    for i in range(frame_count):
        read_text(r, enc); read_text(r, enc)
        special = r.u8()
        n = r.i32()
        for _ in range(n):
            ftype = r.u8()
            if ftype == 0:
                idx(r, b_idx_sz)
            else:
                idx(r, mo_idx_sz)
    frames_end = r.p

    # 刚体
    rigid_count = r.i32()
    rigid_bodies = []
    for i in range(rigid_count):
        rname = read_text(r, enc); ren = read_text(r, enc)
        bone = idx(r, b_idx_sz)
        group = r.u8(); mask = r.u16()
        shape = r.u8()
        vals = list(r.unpack('<14f', 56))
        mode = r.u8()
        # PMX 刚体 14 float: size3, pos3, rot3, mass, move_atten, rot_atten, reaction, friction
        rigid_bodies.append({
            'index': i, 'name': rname, 'en_name': ren, 'bone': bone,
            'group': group, 'mask': mask, 'shape': shape,
            'size': [round(x, 5) for x in vals[0:3]],
            'pos': [round(x, 5) for x in vals[3:6]],
            'rot': [round(x, 5) for x in vals[6:9]],
            'mass': round(vals[9], 5),
            'move_atten': round(vals[10], 5),
            'rot_atten': round(vals[11], 5),
            'reaction': round(vals[12], 5),
            'friction': round(vals[13], 5),
            'mode': mode,
        })
    rigid_end = r.p

    # 关节
    joint_count = r.i32()
    joints = []
    for i in range(joint_count):
        jname = read_text(r, enc); jen = read_text(r, enc)
        jtype = r.u8()
        if jtype != 0: raise ValueError('unsupported PMX joint type %s'%jtype)
        a = idx(r, rg_idx_sz); b = idx(r, rg_idx_sz)
        vals = list(r.unpack('<24f', 96))
        joints.append({
            'index': i, 'name': jname, 'en_name': jen, 'type': jtype,
            'rigid_a': a, 'rigid_b': b,
            'pos': [round(x, 5) for x in vals[0:3]], 'rot': [round(x, 5) for x in vals[3:6]],
            'move_min': vals[6:9], 'move_max': vals[9:12],
            'rot_min': vals[12:15], 'rot_max': vals[15:18],
            'move_spring': vals[18:21], 'rot_spring': vals[21:24],
        })
    if ver>2.05 and r.p<len(data) and r.i32()!=0: raise ValueError('PMX soft body unsupported')
    end = r.p

    # 自检
    parent_ok = True
    parent_bad = []
    for i, b in enumerate(bones):
        if b['parent'] < -1 or b['parent'] >= bcount or b['parent'] == i:
            parent_ok = False
            parent_bad.append((i, b['name'], b['parent']))
    # 材质面数总和应等于 fcount
    mat_faces_sum = sum(m['face_vertex_count'] for m in materials)
    checks = {
        'file_size': len(data),
        'final_offset': end,
        'offset_consumed_all': end == len(data),
        'bones_end': bones_end,
        'morphs_end': morphs_end,
        'frames_end': frames_end,
        'rigid_end': rigid_end,
        'parent_indices_valid': parent_ok,
        'parent_bad': parent_bad,
        'material_face_vertices_sum': mat_faces_sum,
        'face_index_count': fcount,
        'material_sum_matches': mat_faces_sum == fcount,
        'morph_count': morph_count,
        'frame_count': frame_count,
        'rigid_count': rigid_count,
        'joint_count': joint_count,
        'warnings': warnings[:20],
        'warning_count': len(warnings),
    }
    if end != len(data):
        raise ValueError('offset mismatch: end=%d file=%d (bones_end=%d)' % (end, len(data), bones_end))

    # 材质面区间（按材质顺序累加）
    mat_ranges = []
    off = 0
    for mi, m in enumerate(materials):
        mat_ranges.append([off, off + m['face_vertex_count']])
        off += m['face_vertex_count']

    # 包围盒
    if vcount:
        xs = [p[0] for p in positions]; ys = [p[1] for p in positions]; zs = [p[2] for p in positions]
        bmin = [min(xs), min(ys), min(zs)]; bmax = [max(xs), max(ys), max(zs)]
    else:
        bmin = bmax = [0, 0, 0]
    center = [(bmin[k] + bmax[k]) / 2 for k in range(3)]
    radius = math.sqrt(sum(((bmax[k] - bmin[k]) / 2) ** 2 for k in range(3)))

    # 使用的贴图索引（材质 tex_index 与 sphere？仅基础 tex）
    used_tex = sorted({m['tex_index'] for m in materials if 0 <= m['tex_index'] < tcount})

    # 顶点权重中实际引用的骨骼
    used_bones = set()
    for ws in weights:
        for b, w in ws:
            if 0 <= b < bcount:
                used_bones.add(b)

    # 输出：扁平化减小体积
    out = {
        'meta': {
            'name': info['name'], 'en_name': info['en_name'], 'comment': info['comment'],
            'version': ver, 'encoding': 'utf-16le' if enc == 0 else 'utf-8',
            'add_uv': add_uv, 'global': globals_, 'morph_count':morph_count,
            'vertex_count': vcount, 'face_index_count': fcount, 'triangle_count': fcount // 3,
            'bone_count': bcount, 'material_count': mcount, 'texture_count': tcount,
            'used_texture_indices': used_tex, 'used_bone_count': len(used_bones),
            'bbox_min': bmin, 'bbox_max': bmax, 'center': center, 'radius': radius,
            'checks': checks, 'deform_counts':deform_counts,
        },
        'positions': [v for p in positions for v in p],
        'normals': [v for n in normals for v in n],
        'uvs': [v for u in uvs for v in u],
        'faces': faces,
        'weights': weights if allow_dense and vcount>450000 else [[[b, w] for b, w in ws] for ws in weights],
        'textures': textures,
        'materials': [{
            'name': m['name'], 'en_name': m['en_name'],
            'diffuse': [round(x, 5) for x in m['diffuse']],
            'alpha': m['diffuse'][3],  # Do not round tiny positive values to hidden.
            'specular':m['specular'],'spec_strength':m['spec_strength'],
            'sphere_mode':m['sphere_mode'],'toon_index':m['toon_index'],
            'tex_index': m['tex_index'],
            'draw_flags': m['draw_flags'],
            'face_start': mat_ranges[i][0],
            'face_vertex_count': m['face_vertex_count'],
        } for i, m in enumerate(materials)],
        'rigid_bodies': rigid_bodies,
        'joints': joints,
        'bones': [{
            'name': b['name'], 'en_name': b['en_name'],
            'pos': [round(x, 5) for x in b['pos']],
            'parent': b['parent'], 'flags': b['flags'], 'layer': b['layer'],
        } for b in bones],
    }
    for i, m in enumerate(out['materials']):
        m['face_start'] = mat_ranges[i][0]
    return out, checks

def main():
    if len(sys.argv) < 3:
        print('usage: parsempx.py <model.pmx> <out.json>'); sys.exit(2)
    src, dst = sys.argv[1], sys.argv[2]
    out, checks = parse(src)
    with open(dst, 'w', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False, separators=(',', ':'))
    print(json.dumps({'meta': out['meta']}, ensure_ascii=False, indent=1))

if __name__ == '__main__':
    main()
