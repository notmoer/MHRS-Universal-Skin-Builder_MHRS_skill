"""Template-only secondary skinning. No PMX solver or skeleton expansion."""
from collections import defaultdict, Counter
import json
import numpy as np
import diagnose
from core.hashutil import sha_bytes,sha_file

PARTS=('hair','skirt','breast')
ANCHOR=dict(zip(PARTS,('Head_00','Waist_00','Spine_01')))
ASSETS=('f_wst279.chain.48','f_wst279_drv.jcns.21')
FILES=('physics_report.json','physics_trace.npz','physics_weights.png')


def check(ok,msg):
    if not ok: raise ValueError('template physics: '+msg)


def request(value):
    if value=='auto':return []
    names=[k.strip() for k in value.split(',')]
    check(names and len(set(names))==len(names) and set(names)<=set(PARTS),'仅支持 auto 或 hair,skirt,breast 的非重复子集')
    return names


def load(ref,folder,backend='auto',audit=None):
    import chain50
    files={}
    for name in ASSETS:
        p=folder/name
        check(p.is_file() and not p.is_symlink() and 0<p.stat().st_size<2**20,'缺少或异常：'+name)
        files[name]=p.read_bytes()
    return files,chain50.decode(ref,*files.values(),backend=backend,audit=audit)


def candidates(data,rows):
    import parts50
    labels=parts50.classify(rows)
    entries=[(v,k,float(x)) for v,row in enumerate(data['weights']) for k,x in row if x>0 and k in labels]
    check(entries,'无可识别的带权源部位骨')
    v,k,w=zip(*entries)
    return dict(vertex=np.array(v,'<i4'),bone=np.array(k,'<i4'),weight=np.array(w,'<f8'))


def region(part,p):
    x,y,z=p.T
    if part=='hair':return (abs(x)<.65)&(y>-.48)&(y<1.15)&(abs(z)<1.1)
    if part=='skirt':return (y<.22)&(y> -1.2)&(abs(x)<1.1)&(abs(z)<1.2)
    return (y>.14)&(y<.405)&(z>.012)&(z<.36)&(abs(x)<.205)&(abs(x)>.002)


def micro_guard(pos,tri):
    # A float32 edge below 1 micron is ill-conditioned for a multi-bone split.
    # Anchor just these endpoints, fading back along real connected edges.
    a=tri.ravel(); b=tri[:,[1,2,0]].ravel()
    lengths=np.linalg.norm(pos[a].astype(float)-pos[b],axis=1)
    tiny=(lengths>0)&(lengths<1.e-6)
    dist=np.full(len(pos),.035); dist[a[tiny]]=0;dist[b[tiny]]=0
    for _ in range(32):
        left=dist[a]; right=dist[b];fwd=left+lengths<right;rev=right+lengths<left
        if not (fwd.any() or rev.any()):break
        np.minimum.at(dist,b[fwd],left[fwd]+lengths[fwd]);np.minimum.at(dist,a[rev],right[rev]+lengths[rev])
    return dist/.035


def build_plan(rows,pos,ref,chains,required,trace,tri):
    """Choose whole strands by fitted support, not by bone numbers."""
    import parts50
    labels=parts50.classify(rows); enabled=set(required or PARTS)
    v,k,w=(trace[x] for x in ('vertex','bone','weight'))
    check(v.shape==k.shape==w.shape and v.ndim==1 and len(v)>0 and v.dtype.kind==k.dtype.kind=='i' and len(v)<=4*len(pos),'源权重轨迹形状错误')
    check(v.min()>=0 and v.max()<len(pos) and k.min()>=0 and k.max()<len(rows) and np.all(np.isfinite(w)&(w>0)&(w<=1.00001)),'源权重越界')
    check(set(np.unique(k))==set(labels) and all(rows[i]['weighted_vertices']==n for i,n in Counter(k.tolist()).items()),'源骨识别与轨迹不一致')
    den=np.bincount(k,w,minlength=len(rows)); centers=np.stack([np.bincount(k,w*a,minlength=len(rows)) for a in pos[v].T],axis=1)/np.maximum(den[:,None],1e-20)
    sk=diagnose._Rig(ref); world={n:sk.bind[i,:3,3] for i,n in enumerate(sk.names)}
    palette={n:i for i,n in enumerate(ref.skin_bone_names)}
    eligible={i:p for i,p in labels.items() if p in enabled and region(p,centers[i:i+1])[0]}
    children=Counter(rows[i]['parent'] for i in eligible)
    strands=defaultdict(list); distance={}
    for i,p in eligible.items():
        root=i; length=0.
        while True:
            parent=rows[root]['parent']
            if eligible.get(parent)!=p or children[parent]>1:break
            length+=float(np.linalg.norm(centers[root]-centers[parent]));root=parent
        strands[root].append(i);distance[i]=length
    mapping={}; assignments=[]
    for root,ids in sorted(strands.items()):
        part=eligible[root]; ids.sort(key=distance.get); span=max(distance[i] for i in ids)
        c=centers[ids].mean(axis=0); a=centers[root]; side=np.sign(c[0]); pivot=.016 if part!='breast' else .001
        def score(chain):
            xyz=np.stack([world[x] for x in chain['bones']]); t=xyz.mean(axis=0)
            if abs(c[0])>pivot and t[0]*side < -.005:return float('inf')
            if part=='breast' and side*t[0]<=0:return float('inf')
            angle=0.
            if part=='skirt':
                u,b=c[[0,2]],t[[0,2]];angle=.09*(1.-float(u@b)/max(1.e-8,float(np.linalg.norm(u)*np.linalg.norm(b))))
            return np.linalg.norm(a-xyz[0])+.5*np.linalg.norm(c-t)+angle+.15*abs(span-np.linalg.norm(xyz[0]-xyz[-1]))
        choices=[q for q in chains if q['part']==part and q['skin']]
        choice=min(choices,key=score)
        if not np.isfinite(score(choice)):continue
        names=choice['skin']; count=len(names)
        for i in ids:
            depth=distance[i]/span if span>1.e-6 else .5
            u=depth*(count-1); j=int(u); frac=u-j
            bones={names[j]:1-frac}
            if frac>0:bones[names[j+1]]=frac
            gain={'hair':.24+.52*depth,'skirt':.15+.48*depth,'breast':.46}[part]
            mapping[i]=(part,[(palette[n],ratio*gain) for n,ratio in bones.items()],side)
            assignments.append(dict(source=i,name=rows[i]['name'],part=part,root=root,chain=choice['id'],targets=bones,gain=gain))
    # Keep the residual with the exact homologous support bone. No nearest-bone recovery.
    by_vertex=defaultdict(Counter); valid={p:region(p,pos) for p in PARTS}
    fade=micro_guard(pos,tri)
    for vi,bi,wt in zip(v.tolist(),k.tolist(),w.tolist()):
        if bi not in mapping:continue
        p,pairs,side=mapping[bi]
        if not valid[p][vi] or (p=='breast' and pos[vi,0]*side<=0):continue
        for dest,coeff in pairs:by_vertex[vi][p,dest]+=wt*coeff*float(fade[vi])
    check(by_vertex,'没有匹配的空间区域：'+str(required))
    return dict(assignments=assignments,recognized=dict(Counter(labels.values())),required=required,eligible=len(by_vertex),micro_pinned=sum(int(fade[i]==0) for i in by_vertex)),by_vertex


def split(ref,plan,j,w):
    """Split only the anchor share after garment repair. Preserve all other bytes."""
    _,by_vertex=plan; jj=j.copy();ww=w.copy();stats=Counter();idx={k:ref.skin_bone_names.index(n) for k,n in ANCHOR.items()}
    count=(w>0).sum(axis=1)
    for vi,weights in by_vertex.items():
        parts={p for p,b in weights}
        if len(parts)!=1:stats['ambiguous']+=1;continue
        p=next(iter(parts)); cols=np.flatnonzero((j[vi]==idx[p])&(w[vi]>0))
        if len(cols)!=1:stats['no_anchor']+=1;continue
        col=cols[0]; total=int(w[vi,col]); pairs=[(b,round(total*ratio)) for (_,b),ratio in weights.items() if round(total*ratio)>0]
        if not pairs or sum(x for b,x in pairs)>=total:stats['precision']+=1;continue
        if int(count[vi])+len(pairs)>6:stats['capacity']+=1;continue
        slots=np.flatnonzero(w[vi]==0)
        for slot,(dest,amount) in zip(slots,pairs):
            jj[vi,slot]=dest;ww[vi,slot]=amount;ww[vi,col]-=amount
        stats[p]+=1
    # Keep descending weights for runtimes that use only the leading influences.
    order=np.argsort(-ww.astype('i2'),axis=1,kind='stable')
    return np.take_along_axis(jj,order,axis=1),np.take_along_axis(ww,order,axis=1),dict(stats)


def probes(mesh,chains,required):
    sk=diagnose._Rig(mesh);scene=diagnose._Scene([mesh],sk); results={}
    used=set(np.array(sk.names)[np.unique(scene.b)]); allowed={n for q in chains if q['part'] in PARTS for n in q['skin']}
    check(not {n for n in used if n.startswith('MhBone_') and n not in allowed},'使用未声明物理骨')
    for part in PARTS:
        active=[q for q in chains if q['part']==part and used.intersection(q['skin'])]
        if not active:continue
        check(not required or part in required,'未授权部位 '+part)
        if part=='breast':check(len(active)==2,'胸部需要双侧有效权重')
        names=sorted(used.intersection(n for q in active for n in q['skin']))
        influence=np.isin(scene.b,[sk.idx[n] for n in names]); vertices=np.unique(scene.v[influence])
        check(len(vertices)>=3 and region(part,scene.p[vertices]).all(),'部位范围异常 '+part)
        for q in active:
            if part=='breast':
                sel=scene.v[np.isin(scene.b,[sk.idx[n] for n in q['skin']])]
                check(len(set(sel))>=3 and np.all(scene.p[sel,0]*sk.bind[sk.idx[q['bones'][0]],0,3]>0),'胸部左右串绑')
        # Small controlled FK excitation. Not an emulator for the engine's solver.
        rotations={q['bones'][0]:(.07,0.,.035) for q in active}
        move=scene.lbs(sk.fk(rotations)[1]); d=np.linalg.norm(move-scene.p,axis=1)
        outside=scene.used.copy();outside[vertices]=False
        check(np.isfinite(d).all() and (d[vertices]>1e-5).sum()>=3 and d[outside].max(initial=0)<1e-7,'部位运动不足或串扰 '+part)
        error=abs(diagnose._length(move,scene.a,scene.b_end)/scene.rest-1.)
        check(np.isfinite(error).all() and error.mean()<diagnose.CAPS['mean'] and error.max()<diagnose.CAPS['max'],'部位扰动拉伸超限 '+part)
        results[part]=dict(vertices=len(vertices),chains=[q['id'] for q in active],bones=names,probe_peak_mm=round(1000*float(d[vertices].max()),5),probe_edge_p99=round(float(np.percentile(error,99)),6),probe_edge_max=round(float(error.max()),5))
    missing=set(required)-set(results)
    check(results and not missing,'无可用物理或指定部位缺失：'+str(sorted(missing)))
    return results


def heatmap(mesh,chains,path):
    from PIL import Image,ImageDraw
    p=mesh.streams[0].view('<f4').astype(float);s=mesh.streams[4];colors=[(43,205,213),(255,177,75),(245,112,165)]
    out=Image.new('RGB',(960,810),(14,22,37));draw=ImageDraw.Draw(out)
    for view,(a,b) in enumerate(((0,2),(2,0))):
        xy=p[:,[a,1]]*[1,-1]; xy-=.5*(xy.min(0)+xy.max(0));xy*=min([448,710]/np.maximum(np.ptp(xy,axis=0),1e-6));xy+=[240+480*view,402]
        draw.text((18+480*view,15),['FRONT   /   X Y','SIDE   /   Z Y'][view],fill='white',font_size=17)
        draw.point(list(map(tuple,xy)),fill=(65,80,100))
        for i,part in enumerate(PARTS):
            inds=[mesh.skin_bone_names.index(n) for q in chains if q['part']==part for n in q['skin']]
            weights=(np.isin(s[:,:8],inds)*s[:,8:]).sum(1)
            for step in range(1,6):
                pts=xy[weights>(step-1)*39]
                if len(pts):draw.point(list(map(tuple,pts)),fill=tuple(round(c*(.42+.116*step)) for c in colors[i]))
            draw.text((22+310*i,770),f'{part.upper()}   {np.count_nonzero(weights)} vertices',fill=colors[i],font_size=17)
    out.save(path)


def report(mesh,chains,plan,stats,digest):
    active=probes(mesh,chains,plan['required'])
    return dict(format='PL279-TEMPLATE-1',runtime='UNVERIFIED',source_sha256=digest,mesh_sha256=sha_bytes(mesh.b),active=active,inactive=sorted(set(PARTS)-set(active)),transfer=stats,chains=chains,plan=plan,probe='FK 0.07/0/0.035 rad; not a solver or collision test')


DRAPE='Pl279Motion.lua'


def _lua(value):
    if isinstance(value,dict):return '{'+','.join(k+'='+_lua(v) for k,v in value.items())+'}'
    if isinstance(value,list):return '{'+','.join(map(_lua,value))+'}'
    if isinstance(value,str):return json.dumps(value)
    check(np.isfinite(value),'non-finite motion coefficient')
    return '%.9g'%value


def _leg_ratios(mesh,sk):
    # Estimate the surface in the middle of each segment, excluding skirt skin.
    stream=mesh.streams[4];xyz=mesh.streams[0].view('<f4');ratios={};evidence={}
    def at(n):return sk.bind[sk.idx[n],:3,3]
    for side in 'LR':
        ratios[side]=[]
        for i in (0,1):
            name=side+'_Leg_0'+str(i);start=at(name);axis=at(side+'_Leg_0'+str(i+1))-start
            length=np.linalg.norm(axis);check(.16<length<.84,'leg length')
            use=(stream[:,0]==mesh.skin_bone_names.index(name))&(stream[:,8]>=160)
            p=xyz[use]-start;t=p@axis/(axis@axis)
            d=np.linalg.norm(p-t[:,None]*axis,axis=1)/length
            d=d[(t>.2)&(t<.75)&(d>.035)&(d<.35)]
            measured=len(d)>=16
            ratio=float(np.clip(np.percentile(d,90),.12,.25 if not i else .20)) if measured else (.16 if not i else .13)
            ratios[side].append(ratio)
            evidence[name]=dict(samples=len(d),radius_mm=round(float(length*ratio*1000),2),
                                method='skin_p90' if measured else 'estimated_proxy')
    return ratios,evidence


def skirt_samples(mesh,sk,report):
    """Sample actual skinned fabric, including both sides of wide back panels."""
    def at(name):return sk.bind[sk.idx[name],:3,3]
    def unit(x):return x/np.linalg.norm(x)
    def vec(x):return dict(zip('xyz',map(float,x)))
    o=at('Waist_00');x=unit(at('L_Leg_00')-at('R_Leg_00'))
    z=unit(np.cross(x,at('Spine_00')-o));axes=np.stack([x,np.cross(z,x),z],1)
    xyz=mesh.streams[0].view('<f4');skin=mesh.streams[4];samples=[]
    active=set(report['active']['skirt']['bones'])
    for i in sk.order:
        n=sk.names[i]
        if n not in active:continue
        chain=next(g for g in report['chains'] if n in g['skin'] and g['part']=='skirt')
        rest=(at(n)-o)@axes
        ids,cols=np.nonzero((skin[:,:8]==mesh.skin_bone_names.index(n))&(skin[:,8:]>0))
        p=(xyz[ids]-o)@axes;w=skin[ids,cols+8];center=np.average(p,0,weights=w)
        if np.linalg.norm(center[[0,2]])<.005:center=rest
        check(np.linalg.norm(center[[0,2]])>.001,'invalid skirt direction')
        # Keep the original six stratified samples. Add the nearest true fabric
        # point per thigh/height band, not an average inside a hollow skirt.
        cloud=[];extra=[]
        for sub in np.array_split(np.argsort(p[:,1]),min(len(p),6)):
            target=np.average(p[sub],0,weights=w[sub]);k=sub[np.linalg.norm(p[sub]-target,axis=1).argmin()]
            cloud.append(vec(p[k]))
        rear=rest[2]<-.01 or center[2]<-.01
        for side in 'LR':
            a,b=[(at(side+'_Leg_0'+str(t))-o)@axes for t in (0,1)]
            axis=b-a;t=(p-a)@axis/(axis@axis);dist=np.linalg.norm(p-a-t[:,None]*axis,axis=1)
            for low in (0.,.25,.5,.75):
                ok=(t>=low)&(t<low+.25)&(w>=max(1,w.max()*.12))
                if rear:ok &= p[:,2]<0
                sub=np.flatnonzero(ok)
                if len(sub):
                    v=vec(p[sub[dist[sub].argmin()]])
                    if v not in extra and v not in cloud:extra.append(v)
        samples.append(dict(name=n,kind='skirt',depth=(chain['bones'].index(n)+1)/len(chain['bones']),
                            phase=.12*(chain['id']%4),x=center[0],z=center[2],rest=vec(rest),cloud=cloud,
                            thigh=extra,rear=int(rear)))
    check(active=={q['name'] for q in samples} and samples,'incomplete skirt coverage')
    return samples


def drape(mesh,result,manual):
    from pathlib import Path
    if manual or 'skirt' not in result['active']:return None
    sk=diagnose._Rig(mesh);samples=skirt_samples(mesh,sk,result);ratios,evidence=_leg_ratios(mesh,sk)
    text=(Path(__file__).resolve().parents[1]/'motion/motion.in.lua').read_text(encoding='utf8')
    code=(text.replace('__SAMPLES__',_lua(samples)).replace('__RATIOS__',_lua(ratios))
          .replace('cc10a36a1f',result['source_sha256'][:10]).replace('Claude','pl279')
          .replace('hair=true,skirt=true','hair=false,skirt=true')).encode('utf8')
    result['drape']=dict(file=DRAPE,sha256=sha_bytes(code),default_enabled=False,mode='REFramework',
                         bones=len(samples),rear=[q['name'] for q in samples if q['rear']],
                         points=sum(len(q['cloud'])+len(q['thigh']) for q in samples),
                         legs=evidence,runtime='UNVERIFIED')
    return code


def export(stage,mesh,ctx,digest):
    np.savez_compressed(stage/FILES[1],**ctx['trace'])
    result=report(mesh,ctx['chains'],ctx['plan'][0],ctx['stats'],digest)
    code=drape(mesh,result,ctx.get('manual'))
    if code:(stage/DRAPE).write_bytes(code)
    (stage/FILES[0]).write_text(json.dumps(result,ensure_ascii=False,allow_nan=False,indent=2),encoding='utf8')
    heatmap(mesh,ctx['chains'],stage/FILES[2])
    names=FILES+((DRAPE,) if code else ())
    return dict(required=result['plan']['required'],manual=bool(ctx.get('manual')),files={n:sha_file(stage/n) for n in names})


def verify(root,mesh,ref,chains,man):
    spec=man['template_physics'];required=spec['required']
    check(required==[] or request(','.join(required))==required,'请求异常')
    for n in FILES:
        path=root/n
        check(not path.is_symlink() and path.stat().st_size<128*1024**2 and sha_file(path)==spec['files'][n],'审计文件不一致 '+n)
    rows=json.loads((root/'source_skeleton.json').read_bytes())['bones']
    with np.load(root/FILES[1],allow_pickle=False) as z:trace={key:z[key] for key in ('xyz','vertex','bone','weight','base')}
    pos=trace['xyz'];base=trace['base'];source=mesh.source_vertices
    check(pos.shape==(man['source_vertices'],3) and np.isfinite(pos).all() and np.array_equal(pos[source],mesh.streams[0].view('<f4')),'源点对应不符')
    check(base.shape==(len(pos),16) and base.dtype==np.uint8 and np.all(base[:,8:].sum(1)==255) and base[:,:8].max()<ref.skin_count and ((base[:,8:]>0).sum(1)<=6).all(),'基线权重无效')
    check(not any(ref.skin_bone_names[i].startswith('MhBone_') for i in np.unique(base[:,:8][base[:,8:]>0])),'基线混入物理骨')
    tri=source[diagnose._Scene([mesh],diagnose._Rig(mesh)).t]
    if spec.get('manual') is True:
        import manual50
        plan=manual50.manual_plan(pos,ref,chains,required,trace)
        check(np.isin(trace['vertex'],source).all(),'手绘点未参与成品网格')
    else:plan=build_plan(rows,pos,ref,chains,required,trace,tri)
    j,w,stats=split(ref,plan,base[:,:8],base[:,8:]);check(np.array_equal(np.column_stack([j,w])[source],mesh.streams[4]),'蒙皮回算不一致')
    if spec.get('manual') is True:manual50.check_transfer(plan,stats,j,w,ref)
    result=report(mesh,chains,plan[0],stats,man['source_sha256'])
    code=drape(mesh,result,spec.get('manual'));path=root/DRAPE
    check(set(spec['files'])==set(FILES)|({DRAPE} if code else set()),'motion manifest mismatch')
    check(not path.is_symlink() and (path.is_file() and path.stat().st_size==len(code) and
          path.read_bytes()==code and sha_bytes(code)==spec['files'][DRAPE] if code else not path.exists()),
          'skirt script differs from final skin')
    check(result==json.loads((root/FILES[0]).read_bytes()),'物理报告回算不符')
    return dict(ok=True,active=result['active'],inactive=result['inactive'],drape=result.get('drape'),runtime='UNVERIFIED')
