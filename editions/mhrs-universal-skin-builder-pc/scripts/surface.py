"""PMX surface conversion for a supplied pl279 MDF2.23 shader template."""
from pathlib import Path
from hashlib import sha256
import re
import struct

from PIL import Image

if __package__:
    from . import tex_build, tex_io
else:
    import tex_build, tex_io


MDF = 'player/mod/f/pl279/f_wst279.mdf2.23'
MAT = struct.Struct('<Q8I5Q')
TEX = struct.Struct('<QIIQQ')
PROP = struct.Struct('<QIIIHH')
CHANNELS = {'BaseDielectricMap':'ALBD', 'NRMR_NRRTMap':'NRMR', 'AlphaMap':'ALP',
            'UserColorchangeMap':'CMM', 'EmissiveMap':'EMI'}
EXTERNAL = {'FurVelocityMap':'MasterMaterial/Textures/NullFurVelocity.tex',
            'FxMap':'MasterMaterial/Textures/NullFurVelocity.tex',
            'FurTex':'MasterMaterial/Textures/Fur_MSK1.tex'}


def _check(ok, reason):
    if not ok:
        raise ValueError(reason)


def _hash(text, encoding='utf-16le'):
    """RE Engine property labels carry both narrow and wide Murmur3 IDs."""
    buf = text.encode(encoding)
    h = mask = 0xffffffff
    for i in range(0, len(buf), 4):
        chunk = buf[i:i+4]
        k = int.from_bytes(chunk, 'little') * 0xcc9e2d51 & mask
        h ^= ((k << 15) | (k >> 17)) * 0x1b873593 & mask
        if len(chunk) == 4:
            h = (((h << 13) | (h >> 19)) * 5 + 0xe6546b64) & mask
    h ^= len(buf)
    h = (h ^ (h >> 16)) * 0x85ebca6b & mask
    h = (h ^ (h >> 13)) * 0xc2b2ae35 & mask
    return h ^ (h >> 16)


def _parse(blob, template=False):
    _check(len(blob) >= 576 and blob[:16] == struct.pack('<4sHHQ', b'MDF\0',1,7,0),
           'expected pl279 MDF2.23 header v1, seven materials')
    rows = [MAT.unpack_from(blob, 16+80*i) for i in range(7)]
    tex = 576
    prop = tex + 32*sum(r[4] for r in rows)
    strings = prop + 24*sum(r[3] for r in rows)
    start = data = rows[0][12]
    _check(strings < start < len(blob) and (template or start % 16 == 0), 'bad MDF string pool')

    def text(p):
        _check(strings <= p < start and p % 2 == 0, 'MDF string pointer')
        for end in range(p, min(start-1, p+4096), 2):
            if blob[end:end+2] == bytes(2):
                _check(end > p, 'empty MDF label')
                return blob[p:end].decode('utf-16le')
        raise ValueError('unterminated MDF label')

    def label(p, wide, narrow):
        s = text(p)
        _check(template or (wide, narrow) == (_hash(s), _hash(s, 'utf8')), 'MDF label hash')
        return s

    materials = []
    for row in rows:
        nm, nh, nbytes, pc, tc, g1, g2, shader, flags, pp, tp, g, dp, mmtr = row
        _check((g1,g2,pp,tp,g,dp) == (0,0,prop,tex,strings,data), 'MDF table pointers')
        _check(0 < pc <= 512 and tc == 8 and nbytes > 0 and data+nbytes <= len(blob), 'MDF table bounds')
        name, shader_path = text(nm), text(mmtr)
        _check(template or _hash(name) == nh, 'MDF material hash')
        _check(shader_path.lower().endswith('.mmtr') and '..' not in shader_path and ':' not in shader_path
               and not shader_path.startswith(('/', '\\')), 'bad shader path')
        refs, props = {}, []
        for _ in range(tc):
            p, wh, ah, ref, extra = TEX.unpack_from(blob, tex)
            key = label(p, wh, ah)
            path = text(ref).replace('\\', '/')
            if key in EXTERNAL:
                _check(path == EXTERNAL[key], 'unsupported external texture')
            refs[key] = (path, extra)
            tex += 32
        _check(refs.keys() == CHANNELS.keys() | EXTERNAL.keys(), 'unsupported MDF shader bindings')
        for _ in range(pc):
            p, wh, ah, offset, count, flag = PROP.unpack_from(blob, prop)
            key = label(p, wh, ah)
            _check(count and offset % 4 == 0 and offset+count*4 <= nbytes, 'invalid MDF property '+key)
            if key.casefold() == 'usenrrt':
                _check(count == 1 and struct.unpack_from('<f',blob,data+offset)[0] == 0.0,
                       'unsupported UseNRRT for NRMR: '+name)
            props.append((key,offset,count,flag))
            prop += 24
        materials.append(dict(name=name, shader=shader, flags=flags, mmtr=shader_path,
                              refs=refs, props=props, block=blob[data:data+nbytes]))
        data += nbytes
    _check(len({m['name'] for m in materials}) == 7 and data == len(blob), 'MDF names or property length')
    return materials


def _path(model_id, sl, ch):
    return f'textures/pl279/{model_id}/s{sl}_{ch}.tex'


def _repack(header, materials, model_id):
    tex = 16 + MAT.size*len(materials)
    prop = tex + TEX.size*sum(len(m['refs']) for m in materials)
    strings = prop + PROP.size*sum(len(m['props']) for m in materials)
    b = bytearray(strings)
    b[:16] = header
    pool = {}

    def add(s):
        if s not in pool:
            pool[s] = len(b)
            b.extend((s+'\0').encode('utf-16le'))
        return pool[s]

    headers = []
    for sl, m in enumerate(materials):
        headers.append((add(m['name']), _hash(m['name']), len(m['block']), len(m['props']), len(m['refs']),
                        0, 0, m['shader'], m['flags'], prop, tex, strings, add(m['mmtr'])))
        for key, (path, extra) in m['refs'].items():
            if key in CHANNELS:
                path = _path(model_id, sl, CHANNELS[key])
            TEX.pack_into(b, tex, add(key), _hash(key), _hash(key,'utf8'), add(path), extra)
            tex += TEX.size
        for key, off, count, flag in m['props']:
            PROP.pack_into(b, prop, add(key), _hash(key), _hash(key,'utf8'), off, count, flag)
            prop += PROP.size
    b.extend(bytes(-len(b) % 16))
    for sl, (row, m) in enumerate(zip(headers, materials)):
        MAT.pack_into(b, 16+80*sl, *row[:-1], len(b), row[-1])
        b.extend(m['block'])
    return bytes(b)


def ordered_materials(raw, m):
    # MDF order need not match MESH (link by name, not by list position).
    by_name={row['name']:row for row in _parse(raw, template=True)}
    materials=[]
    for i in range(m.mat_count):
        key=struct.unpack_from('<H',m.b,m.offs['materials']+2*i)[0]
        start=struct.unpack_from('<Q',m.b,m.offs['strings']+8*key)[0]
        label=m.b[start:m.b.index(b'\0',start)].decode('utf8')
        _check(label in by_name,'template MESH/MDF mismatch: '+label)
        materials.append(by_name.pop(label))
    _check(not by_name,'unused MDF template materials')
    return materials


def build(data, pmx, template, model_id, size):
    _check(re.fullmatch('[0-9a-fA-F]{12}', model_id), 'invalid model id')
    _check(isinstance(size,int) and 8 <= size <= tex_io.LIMIT and not size & (size-1), 'invalid atlas size')
    raw = (Path(template)/Path(MDF).name).read_bytes()
    from mesh_v4 import V4Mesh
    m=V4Mesh((Path(template)/'f_wst279.mesh.2109148288').read_bytes())
    materials=ordered_materials(raw,m)
    model_id = model_id.lower()
    files = {MDF: _repack(raw[:16], materials, model_id)}
    _parse(files[MDF])
    uv, slots, buckets, mapping = tex_build.layout(data, pmx, [set(CHANNELS.values())]*len(materials), size)
    report = dict(model_id=model_id, materials=mapping, size=size, external=sorted(set(EXTERNAL.values())),
                  slot_names=[m['name'] for m in materials], atlases=[],
                  notes=['PMX diffuse multiplied into base color; opacity in AlphaMap',
                         'Optional maps: unambiguous same-directory same-stem only; neutral defaults otherwise',
                         'No toon/sphere, morph, metallic or AO conversion; shader response unverified'])
    for sl, bucket in enumerate(buckets):
        base = tex_build.atlas(bucket, size, 'ALBD')
        for ch in CHANNELS.values():
            if ch == 'ALBD':
                # BaseDielectricMap's fourth channel is not PMX opacity.
                image = base.copy()
                image.putalpha(255)
            elif ch == 'ALP' and base.getchannel('A').getextrema() == (255,255):
                image = Image.new('RGBA', (8,8), 'white')
            else:
                image = tex_build.atlas(bucket, size, ch, base)
            path = _path(model_id, sl, ch)+'.28'
            fmt = 99 if ch == 'ALBD' else 98
            files[path] = tex_io.encode(image, fmt)
            report['atlases'].append(dict(slot=sl, channel=ch, path=path, fmt=fmt,
                                          size=list(image.size), bytes=len(files[path])))
    eyes = [dict(info['eye_audit'], slot=sl) for sl, bucket in enumerate(buckets)
            for info in bucket if 'eye_audit' in info]
    report['eye_cleanup'] = dict(encoding='ALP_RGBA_equal', tiles=eyes,
                                 cleared_pixels=sum(t['cleared_pixels'] for t in eyes))
    report['material_plan'] = dict(size=size, template_sha256=sha256(raw).hexdigest(),
        mdf_sha256=sha256(files[MDF]).hexdigest(),
        slot_faces=[int((slots==i).sum()) for i in range(len(materials))],
        textures={a['path']:dict(size=a['size'],sha256=sha256(files[a['path']]).hexdigest())
                  for a in report['atlases']})
    return files, uv, slots, report


def decode(files, model_id=None, inventory=None):
    """Resolve only the generated MDF's bindings. No source files are consulted."""
    _check(MDF in files, 'missing pl279 MDF')
    result, expected = [], set()
    for sl, mat in enumerate(_parse(files[MDF])):
        for key, ch in CHANNELS.items():
            path = mat['refs'][key][0]
            if model_id is None:
                match = re.fullmatch(r'textures/pl279/([0-9a-f]{12})/s0_ALBD\.tex', path)
                _check(match, 'invalid MDF texture namespace')
                model_id = match[1]
            _check(path == _path(model_id, sl, ch), f'MDF slot/channel mismatch: {sl}/{key}: {path}')
            target = path+'.28'
            expected.add(target)
            _check(target in files, f'{MDF}: {sl}/{key} missing texture {target}')
            fmt = 99 if ch == 'ALBD' else 98
            try:
                img = tex_io.decode(files[target], fmt, ch in ('ALBD','ALP'))
            except ValueError as exc:
                raise ValueError(f'{target}: {exc}') from exc
            wh = img.shape[1::-1] if ch in ('ALBD','ALP') else img
            if inventory is not None:
                inventory[target] = dict(slot=sl, semantic=key, channel=ch, fmt=fmt, size=list(wh),
                                         mips=max(wh).bit_length(), sha256=sha256(files[target]).hexdigest())
            if ch == 'ALBD':
                _check(img[...,3].min()==255, 'nonopaque BaseDielectricMap: '+target)
                result.append(img)
                dims = img.shape[:2]
            elif ch == 'ALP':
                _check(all((img[...,i]==img[...,0]).all() for i in (1,2,3)), 'AlphaMap channel mismatch: '+target)
                if img.shape[:2] == dims:
                    result[-1][...,3] = img[...,0]
                else:
                    _check(img.shape[:2] == (8,8) and img[...,0].min() >= 254, 'invalid opacity size')
                    result[-1][...,3] = 255
            else:
                _check(img in (dims[::-1], (8,8)), 'packed map dimensions')
    extra = {p for p in files if p.casefold().startswith('textures/')} - expected
    _check(not extra, 'unreferenced texture: '+str(sorted(extra)[:3]))
    return result
