"""Build PMX diffuse atlases and optional same-stem companion maps."""
from collections import defaultdict
from pathlib import Path
import math
import re
import unicodedata

import numpy as np
from PIL import Image, ImageChops


SUFFIXES = {
    'N': ('n', 'normal', 'nrm', 'normalmap', '法线', '法線'),
    'ALP': ('alp', 'alpha', 'opacity', 'alphamap', '不透明度'), 'NRMR': ('nrmr',),
    'R': ('roughness', 'rough', 'r','粗糙度'), 'EMI': ('emi', 'emissive', 'emission', 'e','自发光'),
    'GLOSS': ('gloss','glossiness','smoothness','光滑度'),
    'CMM': ('cmm', 'colormask', 'mask'), 'MRA': ('mra',), 'ORM': ('orm',), 'RMA': ('rma',),
}
ROUGHNESS = ('R','MRA','ORM','RMA','GLOSS','NRMR')
BASE = re.compile(r'[_ .-](?:albedo|base[_ .-]?colou?r|albd|diffuse|diff|d|漫反射|基础色)$')
EXT = {'.png', '.jpeg', '.jpg', '.bmp', '.tga', '.dds', '.webp', '.tif', '.tiff'}
NEUTRAL = {'ALBD': (255,255,255,255), 'ALP': (255,255,255,255),
           'NRMR': (128,128,255,192), 'EMI': (0,0,0,255), 'CMM': (0,0,0,255)}


def _norm(s):
    return unicodedata.normalize('NFC', s).casefold()


def _directory(path, cache):
    if path not in cache:
        if not path.is_dir():
            raise ValueError('missing PMX texture directory: '+path.name)
        entries = defaultdict(list)
        for p in sorted(path.iterdir()):
            entries[_norm(p.name)].append(p)
        cache[path] = entries
    return cache[path]


def safe_path(root, text, cache=None):
    cache = {} if cache is None else cache
    text = text.replace('\\', '/')
    parts = Path(text).parts
    if not parts or ':' in text or '\0' in text or text.startswith('/') or '..' in parts:
        raise ValueError(f'unsafe PMX texture path: {text!r}')
    p = root
    for part in parts:
        matches = _directory(p, cache).get(_norm(part), ())
        if len(matches) != 1:
            raise ValueError(f'missing/ambiguous PMX texture: {text!r}')
        entry = matches[0]
        if entry.is_symlink() or not entry.resolve().is_relative_to(root):
            raise ValueError(f'unsafe PMX texture path: {text!r}')
        p = entry
    if not p.is_file():
        raise ValueError(f'not a texture file: {text!r}')
    return p


def _maps(root, src, cache=None):
    cache = {} if cache is None else cache
    stem = BASE.sub('', _norm(src.stem))
    found = defaultdict(list)
    for paths in _directory(src.parent, cache).values():
        for p in paths:
            if p == src or p.suffix.lower() not in EXT:
                continue
            name = _norm(p.stem)
            if not name.startswith(stem) or name[len(stem):len(stem)+1] not in ('_', ' ', '.', '-'):
                continue
            key = re.sub(r'[_ .-]', '', name[len(stem)+1:])
            for kind, names in SUFFIXES.items():
                if key in names:
                    found[kind].append(p)
    maps = {k: safe_path(root, str(v[0].relative_to(root)), cache) for k, v in found.items() if len(v)==1}
    return maps, sorted(k for k, v in found.items() if len(v)>1)


def _read(path, wh, mode):
    with Image.open(path, formats=('BMP','PNG','JPEG','TGA','DDS','WEBP','TIFF','GIF')) as im:
        if im.width * im.height > 33554432:
            raise ValueError(f'oversized image: {path.name}')
        if mode == 'NRMR':
            # RGBA resizing normally premultiplies by alpha. Here A is roughness.
            if 'A' not in im.getbands():
                raise ValueError('NRMR requires a roughness alpha channel: '+path.name)
            return Image.merge('RGBA', [p.resize(wh, Image.Resampling.LANCZOS)
                                        for p in im.convert('RGBA').split()])
        return im.convert(mode).resize(wh, Image.Resampling.LANCZOS)


def _inputs(data, root):
    paths = data['textures']
    cache, dirs = {}, {}
    for mi, mat in enumerate(data['materials']):
        count = mat['face_vertex_count']
        if count < 0 or count % 3:
            raise ValueError('invalid PMX material index range')
        if not count:
            continue
        ti = mat['tex_index']
        if not -1 <= ti < len(paths):
            raise ValueError('invalid PMX texture index')
        if ti not in cache:
            src = safe_path(root, paths[ti], dirs) if ti >= 0 else None
            maps, ambiguous = _maps(root, src, dirs) if src else ({}, [])
            cache[ti] = src, maps, ambiguous
        src, maps, ambiguous = cache[ti]
        diffuse = np.asarray(mat['diffuse'], dtype=float)
        if diffuse.shape != (4,) or not np.isfinite(diffuse).all():
            raise ValueError('invalid PMX diffuse')
        rgba = tuple(int(x) for x in np.rint(np.clip(diffuse, 0, 1)*255))
        yield mi, count//3, src, rgba, maps, ambiguous


def _eye_policy(name, src):
    if not src:
        return None
    label = name + ' ' + src.stem
    if re.search(r'眼镜|眼鏡|眼罩|glasses|eyepatch', label, re.I):
        return None
    if not re.search(r'睫|眉|まつげ|まつ毛|まゆ|アイライン|lash|brow|瞳|眼|虹膜|虹彩|巩膜|鞏膜|白目|黒目|目玉|^目 |eye|iris|pupil|sclera', label, re.I):
        return None
    if re.search(r'高光|ハイライト|highlight|glint|catchlight', label, re.I):
        return ('highlight', 0)
    if re.search(r'睫|眉|眼线|眼線|まつげ|まつ毛|まゆ|アイライン|lash|brow|eyeliner', label, re.I):
        return ('line', 7)
    return ('eye', 2)


def _clean_eye(image, info):
    role, cutoff = info['eye_policy']
    alpha = image.getchannel('A')
    hist = alpha.histogram()
    # Require both a near-transparent background and a visible core.
    removed = 0
    if cutoff and sum(hist[:cutoff+1])*100 >= image.width*image.height and sum(hist[64:]):
        removed = sum(hist[1:cutoff+1])
        if removed:
            image.putalpha(alpha.point([0 if a <= cutoff else a for a in range(256)]))
    info['eye_audit'] = dict(role=role, cutoff_u8=cutoff, zero_before=hist[0],
                             cleared_pixels=removed, zero_after=hist[0]+removed,
                             tile_pixels=image.width*image.height,
                             materials=[rec['material'] for _,rec in info['ranges']])


def layout(data, pmx, channels, size):
    """Assign each unique source/tint to an atlas, keeping adjacent PMX ranges separate."""
    faces = np.asarray(data['faces'], dtype=np.int64).reshape(-1,3)
    verts = np.asarray(data['uvs'], dtype=np.float32).reshape(-1,2)
    if not len(faces) or faces.min() < 0 or faces.max() >= len(verts) or not np.isfinite(verts).all():
        raise ValueError('invalid PMX UV/index')
    uv = verts[faces]
    slots = np.empty(len(faces), np.int32)
    root = Path(pmx).parent.resolve()
    buckets = [{} for _ in channels]
    groups = {}
    report = []
    cur = 0
    for mi, count, src, rgba, maps, ambiguous in _inputs(data, root):
        pm=data['materials'][mi];power=pm.get('spec_strength',0);fallback=None
        rough_source=next((c for c in ROUGHNESS if c in maps),None)
        if not rough_source and data.get('infer_roughness') and not set(ambiguous).intersection(ROUGHNESS):
            if math.isfinite(power) and 0<power<=10000 and max(pm.get('specular',[0]))>0:
                fallback=round(255*math.sqrt(2/(power+2)))
        eye_policy = _eye_policy(pm['name'], src)
        key = src, rgba, fallback, eye_policy
        if key not in groups:
            alpha = rgba[3] < 255 or 'ALP' in maps
            # Prioritize explicit alpha tests for opacity maps. Balance the other
            # draws across the opaque shader slots before sharing any atlas.
            candidates = [i for i, ch in enumerate(channels) if ('ALP' in ch) == alpha]
            sl = min(candidates or range(len(channels)), key=lambda i: (len(buckets[i]), i))
            groups[key] = sl
            buckets[sl][key] = dict(src=src, rgba=rgba, maps=maps, ranges=[],pmx_rough=fallback,
                                    eye_policy=eye_policy)
        sl = groups[key]
        if cur+count > len(uv):
            raise ValueError('PMX material range exceeds mesh')
        slots[cur:cur+count] = sl
        rec = dict(material=mi, name=data['materials'][mi]['name'], slot=sl, faces=count,
                   source=str(src.relative_to(root)) if src else None, diffuse=rgba,
                   optional={k:str(p.relative_to(root)) for k,p in maps.items()},
                   normal='N' if 'N' in maps else 'NRMR' if 'NRMR' in maps else 'neutral',
                   roughness_alternates=[k for k in ROUGHNESS if k in maps and k!=rough_source],
                   roughness=rough_source or ('approx_specular' if fallback is not None else 'neutral'),roughness_u8=fallback,
                   ambiguous=ambiguous, unmatched=sorted(set(SUFFIXES)-maps.keys()-set(ambiguous)))
        report.append(rec)
        buckets[sl][key]['ranges'].append((slice(cur,cur+count),rec))
        cur += count
    if cur != len(uv):
        raise ValueError('incomplete PMX material coverage')
    audit=data.setdefault('_slot_audit',{})
    raw=uv.copy()
    for attempt in range(13):
        uv=raw.copy()
        _place(uv,buckets,size)
        loads,draws=_measure(faces,uv,slots,len(channels),data.get('_slot_flip',False))
        if not attempt:audit.update(before=loads,before_draws=draws,moves=[])
        audit.update(after=loads,after_draws=draws)
        if draws<=len(channels):break
        if attempt==12:raise ValueError('材质重排次数耗尽：'+str(loads))
        srcslot=max(range(len(loads)),key=loads.__getitem__)
        options=[]
        for key,entry in buckets[srcslot].items():
            ix=np.concatenate([np.arange(s.start,s.stop) for s,_ in entry['ranges']])
            cost=len(np.unique(faces[ix]))
            for dst,load in enumerate(loads):
                if dst==srcslot or ('ALP' in channels[dst])!=('ALP' in channels[srcslot]):continue
                if load+cost>65535:continue
                # Prefer one move clearing the excess with the least atlas churn.
                missing=max(0,loads[srcslot]-cost-65000)
                options.append(((missing,cost if not missing else -cost,load,dst),key,dst))
        if not options:raise ValueError('无兼容材质槽可迁移；需分区：'+str(loads))
        _,key,dst=min(options,key=lambda opt:opt[0])
        entry=buckets[srcslot].pop(key);buckets[dst][key]=entry
        for s,rec in entry['ranges']:
            slots[s]=dst;rec['slot']=dst
        audit['moves'].append(dict(source=srcslot,destination=dst,materials=[rec['name'] for _,rec in entry['ranges']]))
    return uv, slots, [list(b.values()) for b in buckets], report


def _measure(faces,uv,slots,count,flip):
    from geometry import vertex_keys
    def blocks(keys):
        if len(keys)<=65535 or len(np.unique(keys,axis=0))<=65535:return 1
        mid=(len(keys)//6)*3
        return blocks(keys[:mid])+blocks(keys[mid:])
    loads=[];draws=0
    for k in range(count):
        mask=slots==k
        if not np.any(mask):loads.append(0);continue
        f,t=faces[mask],uv[mask]
        if flip:f,t=f[:,[0,2,1]],t[:,[0,2,1]]
        keys=vertex_keys(f,t);n=len(np.unique(keys,axis=0));loads.append(n)
        draws+=1 if n<=65535 else blocks(keys)
    return loads,draws


def _place(uv,buckets,size):
    for bucket in buckets:
        grid = math.ceil(math.sqrt(len(bucket)))
        if not grid:
            continue
        tile = size//grid//4*4
        pad = min(8, max(1, tile//16))
        for i, info in enumerate(bucket.values()):
            repeat = np.ones(2, dtype=int)
            for face_range, rec in info['ranges']:
                local = uv[face_range]
                # Shift the whole triangle, not individual corners. Retain 1.0
                # at a right/bottom edge and bake true cross-tile spans.
                local -= np.floor(local.min(axis=1, keepdims=True) + 1e-5)
                np.maximum(local, 0, out=local)
                if local.max() > 32:
                    raise ValueError('PMX UV repeat exceeds 32 per triangle')
                repeat = np.maximum(repeat, np.ceil(local.max(axis=(0,1))-1e-5).astype(int))
            wh = tuple(int(x) for x in (tile-2*pad)//repeat)
            if min(wh) < 2:
                raise ValueError('atlas too small for texture count or UV repeat')
            x, y = i%grid*tile, i//grid*tile
            info.update(wh=wh, xy=(x,y), pad=pad, repeat=tuple(map(int,repeat)))
            for face_range, rec in info['ranges']:
                uv[face_range] = (uv[face_range]*wh + (x+pad,y+pad))/size
                rec.update(tile=[x, y, tile], repeat=info['repeat'], padding=pad)


def _tile(info, ch):
    src, rgba, maps, wh = (info[k] for k in ('src','rgba','maps','wh'))
    if ch == 'ALBD':
        result = Image.new('RGBA', wh, rgba)
        if src:
            result = ImageChops.multiply(_read(src, wh, 'RGBA'), result)
        if 'ALP' in maps:
            result.putalpha(ImageChops.multiply(result.getchannel('A'), _read(maps['ALP'], wh, 'L')))
        if info.get('eye_policy'):
            _clean_eye(result, info)
        return result
    if ch == 'NRMR':
        mode = next((k for k in ROUGHNESS if k in maps), None)
        packed = 'NRMR' in maps and ('N' not in maps or mode=='NRMR')
        result = _read(maps['NRMR'], wh, 'NRMR') if packed else Image.new('RGBA', wh, NEUTRAL[ch])
        rough = result.getchannel('A')
        if 'N' in maps:
            result.paste(_read(maps['N'], wh, 'RGB'))
        if mode == 'GLOSS':
            rough = ImageChops.invert(_read(maps[mode],wh,'L'))
        elif mode and mode != 'NRMR':
            rough = _read(maps[mode], wh, 'RGB').getchannel(mode.index('R'))
        elif not mode and info.get('pmx_rough') is not None:
            rough = Image.new('L', wh, info['pmx_rough'])
        result.putalpha(rough)
        return result
    return _read(maps[ch], wh, 'RGB').convert('RGBA') if ch in maps else Image.new('RGBA', wh, NEUTRAL[ch])


def atlas(bucket, size, ch, base=None):
    if not bucket:
        return Image.new('RGBA', (8,8), NEUTRAL[ch])
    if ch == 'ALP':
        # Mode 6 shares A's endpoint LSB across RGBA. A=255 turns red 0 into 1.
        return Image.merge('RGBA', [base.getchannel('A')]*4)
    keys = {'N', *ROUGHNESS} if ch == 'NRMR' else {ch}
    if ch != 'ALBD' and not any(keys.intersection(t['maps']) or (ch=='NRMR' and t.get('pmx_rough') is not None) for t in bucket):
        return Image.new('RGBA', (8,8), NEUTRAL[ch])
    result = Image.new('RGBA', (size,size), NEUTRAL[ch])
    for info in bucket:
        tile = np.asarray(_tile(info, ch))
        nx, ny = info['repeat']
        pad = info['pad']
        if nx*ny > 1:
            tile = np.tile(tile, (ny,nx,1))
        padded = np.pad(tile, ((pad,pad),(pad,pad),(0,0)), mode='edge')
        result.paste(Image.fromarray(padded), info['xy'])
    return result
