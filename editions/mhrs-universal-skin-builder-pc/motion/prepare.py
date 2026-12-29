from pathlib import Path as P
import sys,json,struct,shutil,hashlib,math
sys.path.insert(0,str(P(__file__).resolve().parents[1]/'scripts'))
import pmx_parse
import numpy as np
if not __debug__:raise RuntimeError('禁止关闭断言')
src=P('fitted/Claude.pmx');raw=src.read_bytes();profile=json.loads(P('profile.json').read_bytes())
assert hashlib.sha256(raw).hexdigest()==profile['fitted_sha256']
d=pmx_parse.parse(src)[0]; report=json.loads(P('fitted_build/candidate/physics_report.json').read_bytes());B=d['bones']
hair={a['source'] for a in report['plan']['assignments'] if a['part']=='hair'}
heads=[i for i,b in enumerate(B) if b['name']==profile['head']];assert len(heads)==1 and hair
head=heads[0];assert head not in hair
def leg(side):
    def point(name):return np.array(next(b['pos'] for b in B if b['name']==side+name+'D'))
    hip,knee=point('足'),point('ひざ');length=np.linalg.norm(hip-knee)
    def matches(label):return [r for r in d['rigid_bodies'] if r['mode']==0 and r['shape']==2 and r['bone']>=0 and B[r['bone']]['name']==side+label+'D' and r['size'][0]>0]
    thigh=matches('足');shin=matches('ひざ');assert thigh and shin
    assert all(abs(r['size'][1]-length)<.05 and np.linalg.norm(np.array(r['pos'])-(hip+knee)/2)<length*.13 for r in thigh)
    for group in (thigh,shin):
        assert len({tuple(r['size']) for r in group})==1 and all(r['size'][1]>0 and .04<r['size'][0]/r['size'][1]<.55 for r in group)
    return dict(hip=hip.tolist(),knee=knee.tolist(),thigh_ids=[r['index'] for r in thigh],shin_ids=[r['index'] for r in shin],ratio=thigh[0]['size'][0]/length,lower_ratio=shin[0]['size'][0]/shin[0]['size'][1])
legs=dict(L=leg('左'),R=leg('右'));print(legs)
assert raw[8]==8 and raw[14]==2;off=17
for _ in range(4):off+=4+struct.unpack_from('<i',raw,off)[0]
off+=4;out=bytearray(raw[:off]);n=0;locked=[];changed=[];types={}
for i,row in enumerate(d['weights']):
    k=off+32+16*raw[10];kind=raw[k];end=k+1+[2,8,24,44,24][kind];y=d['positions'][3*i+1]
    if any(b in hair for b,w in row) and all(b in hair or b==head for b,w in row):
        # Smooth head attachment across scalp, bangs and nape. Preserve relative strand contributions.
        drop=profile['scalp_y']-y
        t=min(1.,max(0.,drop/profile['strand_length']));gain=(.26+.25*t)*min(1.,max(0.,drop/profile['fade']))
        row2=[(b,w*gain) for b,w in row if b in hair and w*gain>1e-6][:3]
        if not row2:locked.append(i)
        row2.append((head,1-sum(w for b,w in row2)));row2 += [(-1,0)]*(4-len(row2));types[kind]=types.get(kind,0)+1
        out.extend(raw[off:k]);out.extend(struct.pack('<B4h4f',2,*(b for b,w in row2),*(w for b,w in row2)));changed.append(i)
    else:out.extend(raw[off:end])
    out.extend(raw[end:end+4]);off=end+4
out.extend(raw[off:]);dest=P('source2');dest.mkdir();pm=dest/'Claude.pmx';pm.write_bytes(out)
dd=pmx_parse.parse(pm)[0];assert all(dd[k]==d[k] for k in ['faces','positions','bones','uvs','normals','rigid_bodies','joints']);assert all(dd['weights'][i]==[[head,1.]] for i in locked)
print('types',types,'changed',len(changed),'locked',len(locked));np.savez('mask.npz',changed=changed,locked=locked)
assert 0<len(locked)<len(changed)
for name in ['textures','PBR']:
    if (src.parent/name).is_dir():shutil.copytree(src.parent/name,dest/name)
P('source_audit.json').write_text(json.dumps(dict(legs=legs,changed=len(changed),locked=len(locked),original_types=types,source_sha256=hashlib.sha256(out).hexdigest()),indent=2))
