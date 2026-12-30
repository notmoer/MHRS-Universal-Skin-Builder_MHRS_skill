"""Offline pl279 material audit. No game files or external installs assumed."""
from hashlib import sha256
from pathlib import Path
import re

if __package__:
    from . import surface
else:
    import surface


def _require(ok, message):
    if not ok:
        raise ValueError(message)


def verify(blobs, template, mesh, manifest):
    """Reopen generated dependencies against the template and the pre-encode plan.

    The caller has already verified the platform, container pair and mesh bounds.
    Each edition uses its own tex_io.decode; never infer a codec from the input.
    """
    plan = manifest.get('material_plan')
    _require(isinstance(plan, dict), 'missing material_plan')
    size = plan.get('size')
    _require(type(size) is int and 8 <= size <= surface.tex_io.LIMIT and not size & (size-1),
             'invalid planned atlas size')
    source = manifest.get('source_sha256')
    _require(isinstance(source, str) and re.fullmatch('[0-9a-f]{64}',source), 'invalid material source digest')
    model_id = source[:12]
    raw = (Path(template)/Path(surface.MDF).name).read_bytes()
    _require(sha256(raw).hexdigest()==plan.get('template_sha256'), 'MDF template digest mismatch')
    ordered = surface.ordered_materials(raw, mesh)
    # Only a name-based permutation, regenerated table metadata/IDs and the five
    # per-slot texture references are allowed. This also checks opaque padding.
    candidate = blobs.get(surface.MDF)
    _require(candidate is not None, 'missing '+surface.MDF)
    rows = surface._parse(candidate)
    _require(candidate==surface._repack(raw[:16], ordered, model_id),
             'unexpected MDF shader, properties, order or texture binding: '+surface.MDF)
    digest = sha256(candidate).hexdigest()
    _require(digest==plan.get('mdf_sha256'), 'MDF plan digest mismatch')
    counts = [0]*len(rows)
    draws = []
    for lod, groups in enumerate(mesh.lods):
        for group, section in enumerate(groups):
            for i, draw in enumerate(section['models']):
                sl, ic = draw['mat'], draw['ic']
                _require(0<=sl<len(rows) and ic>0 and ic%3==0, 'invalid material draw')
                counts[sl] += ic//3
                draws.append(dict(lod=lod, group=group, draw=i, slot=sl, name=rows[sl]['name'], faces=ic//3))
    _require(any(counts) and counts==plan.get('slot_faces'), 'MESH/MDF slot face count mismatch')
    textures = {}
    atlases = surface.decode(blobs, model_id, textures)
    targets = plan.get('textures')
    _require(isinstance(targets,dict) and textures.keys()==targets.keys(), 'material_plan texture inventory mismatch')
    for path, item in textures.items():
        edge = size if counts[item['slot']] else 8
        allowed = (edge,) if item['channel']=='ALBD' else (8,edge)
        w, h = item['size']
        _require(w==h and w in allowed, 'invalid atlas extent: '+path)
        _require(targets[path]==dict(size=item['size'],sha256=item['sha256']), 'atlas plan mismatch: '+path)
    slots = []
    external = set()
    for sl, (row, original) in enumerate(zip(rows,ordered)):
        selectors = [k for k,_,_,_ in row['props'] if k.casefold()=='usenrrt']
        _require(len(selectors)==1, 'expected one UseNRRT selector: '+row['name'])
        links = []
        external.add(row['mmtr'])
        for key, (path, _) in row['refs'].items():
            bundled = key in surface.CHANNELS
            if not bundled:
                external.add(path)
            links.append(dict(semantic=key, previous=original['refs'][key][0], logical=path,
                              target=path+'.28', status='STAGED' if bundled else 'EXTERNAL_UNVERIFIED'))
        slots.append(dict(slot=sl, name=row['name'], faces=counts[sl], shader=row['shader'],
                          flags=row['flags'], mmtr=row['mmtr'], use_nrrt=0, packing='NRMR',
                          property_count=len(row['props']), properties_sha256=sha256(row['block']).hexdigest(),
                          bindings=links))
    return atlases, dict(ok=True, status='PASS', scope='staged_and_template_only',
                         runtime='UNVERIFIED', external_status='INCOMPLETE', external=sorted(external),
                         mdf=surface.MDF, mdf_sha256=digest, template_sha256=plan['template_sha256'],
                         model_id=model_id, draws=draws, slots=slots, textures=textures,
                         texture_count=len(textures), mip_count=sum(t['mips'] for t in textures.values()))
