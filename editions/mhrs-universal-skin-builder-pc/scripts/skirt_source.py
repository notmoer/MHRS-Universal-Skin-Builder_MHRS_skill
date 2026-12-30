"""PMX adjacency -> template pair allowlist. No mutation or guessed closures."""
from collections import Counter, defaultdict
from itertools import combinations
import math, json, re
from pathlib import Path
import run_pipeline as base
import numpy as np
from mesh_v4 import V4Mesh
import physics50, geometry


def pair(a,b):
    return (min(a,b),max(a,b))


def adjacent(roots, faces, weights, rigid, joints):
    """Require repeated cross-strand mesh support AND explicit physical ties."""
    def root(i):
        w=Counter()
        for b,v in weights[i]:
            if b in roots: w[roots[b]]+=v
        # A tied seam is not evidence for either strip. PMX influence order
        # must not determine which links become eligible.
        if w:
            top=max(w.values())
            if top>=.35 and sum(top-x<=1e-6 for x in w.values())==1:
                return max(w,key=w.get)
    owner={i:root(i) for i in set(faces)}
    edges=defaultdict(set); ties=defaultdict(set)
    for j in range(0,len(faces),3):
        for i,k in combinations(faces[j:j+3],2):
            a,b=owner[i],owner[k]
            if a is not None and b is not None and a!=b: edges[pair(a,b)].add(pair(i,k))
    for j in joints:
        i,k=j['rigid_a'],j['rigid_b']
        if not (0<=i<len(rigid) and 0<=k<len(rigid)):continue
        u,v=rigid[i]['bone'],rigid[k]['bone']
        if u in roots and v in roots and roots[u]!=roots[v]:
            ties[pair(roots[u],roots[v])].add(pair(u,v))
    return edges,ties


def run(template,pmx,out,exclude=()):
    ref=V4Mesh((template/Path(base.MESH).name).read_bytes());geometry.validate(ref)
    _,d=base.select(pmx,out,None,ref.skin_bone_names,{})
    if len(d['weights'])>260000 or len(d['faces'])>490000*3:
        raise ValueError('专用分支保留源点号，不支持需自动减面的模型')
    pos,_,_,_,_=base.adapt(d,ref,base.DEFAULTS,out,{}, {})
    rows=json.loads((out/'bone_map.json').read_bytes())['bones']
    audit={};_,chains=physics50.load(ref,template,audit=audit)
    trace=physics50.candidates(d,rows)
    plan,_=physics50.build_plan(rows,pos.astype('<f4'),ref,chains,['skirt'],trace,np.asarray(d['faces']).reshape(-1,3))
    assignments=plan['assignments']; by={r['source']:r for r in assignments}
    materials=[]; mask=set(); kept=[]
    for m in d['materials']:
        a=m['face_start']; f=d['faces'][a:a+m['face_vertex_count']]; ids=set(f)
        if re.search('装饰|飾|饰品|ornament|decor|ribbon|accessor',m['name'],re.I):continue
        ok={v for v in ids if sum(w for b,w in d['weights'][v] if b in by)>=.35}
        if len(ok)>=12:
            materials.append(dict(name=m['name'],supported=len(ok),vertices=len(ids)))
            mask.update(ok);kept.extend(f)
    active=Counter(k for i in mask for k,x in d['weights'][i] if k in by and x>.02)
    roots={k:by[k]['root'] for k,n in active.items() if n>=2}
    groups=defaultdict(list)
    for k,r in roots.items():groups[r].append(k)
    groups={r:g for r,g in groups.items() if len(g)>=2}
    roots={k:r for k,r in roots.items() if r in groups}
    if not groups:raise ValueError('未识别有连续权重证据的裙链，禁止生成 Link')
    edges,ties=adjacent(roots,kept,d['weights'],d['rigid_bodies'],d['joints'])
    dest={r:by[g[0]]['chain'] for r,g in groups.items()}
    ids=trace['bone'];weights=trace['weight'];verts=trace['vertex']
    totals=np.bincount(ids,weights,minlength=len(rows))
    centers=np.stack([np.bincount(ids,weights*coord,minlength=len(rows)) for coord in pos[verts].T],axis=1)
    centers/=np.maximum(totals[:,None],1e-20)
    def strand(r):
        x,_,z=np.mean(centers[groups[r]],axis=0)
        return dict(root=r,name=d['bones'][r]['name'],chain=dest[r],nodes=len(groups[r]),angle_deg=round(math.degrees(math.atan2(z,x)),3))
    strands=sorted(map(strand,groups),key=lambda r:r['angle_deg'])
    allowed=set(); records=[]
    for a,b in sorted(set(edges)|set(ties)):
        target=pair(dest[a],dest[b]);ne=len(edges[a,b]);nt=len(ties[a,b])
        reason=('same_target' if target[0]==target[1] else 'excluded' if target in exclude else
                'mesh_evidence_missing' if ne<3 else 'joint_evidence_missing' if nt<2 else 'supported')
        if reason=='supported':allowed.add(target)
        records.append(dict(source=[a,b],mesh_edges=ne,physical_ties=nt,target=target,reason=reason))
    result=dict(vertices=len(d['weights']),triangles=len(d['faces'])//3,bones=len(rows),rigids=len(d['rigid_bodies']),
                joints=len(d['joints']),materials=materials,skirt_vertices=len(mask),strands=strands,
                topology=records,allowed_pairs=sorted(allowed),backend=audit,excluded_pairs=sorted(exclude),
                hidden=d['_hidden_removed'],target_chains=sorted(set(dest.values())),publishable=False)
    base.dump(out/'source_report.json',result)
    return result
