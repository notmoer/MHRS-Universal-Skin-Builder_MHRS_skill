"""A .blend is a paint layer, never a source of executable instructions."""
import json,shutil,subprocess,hashlib
from pathlib import Path
from collections import defaultdict,Counter
import numpy as np
import seams,diagnose
from physics50 import check,PARTS,ANCHOR,region

def guide(chains,required):
    lines=['PL279 —switch | 手动局部物理 • 本工程不是成品','选中 PL279_PAINT → 权重绘制。关闭自动归一化，保留已锁定的基础组。只绘制下列 MhBone_* 组。',
           '权重表示划拨对应支撑骨的比例：0.3 表示转移 30%。单点同部位总和必须小于 1，留出支撑权重；建议从 0.15~0.4 渐变。',
           '头发须有 Head_00 支撑，裙摆须有 Waist_00，胸部须有 Spine_01 且两侧都画。每点最终最多 6 个非零权重。',
           '勿改顶点顺序、拓扑、位置、骨架及基础组。分色材质只供选区定位，成品使用原 PMX 和原贴图。',
           '不要添加刚体、布料、动画或额外骨骼。另存 .blend 后重新运行即可继续处理；换设备时请同时附原模型包和原拟合设置。',
           '请说：已添加完成，按手绘权重转换，不再自动分配。','可用链，按根→末端顺序：']
    for q in chains:
        if q['part'] in (required or PARTS):lines.append('%s #%02d  %s'%(q['part'],q['id'],' → '.join(q['skin'])))
    return '\n'.join(lines)+'\n'

def invoke(work,mode):
    exe=shutil.which('blender');check(exe,'手动分支需要本地 Blender 4.0+，没有自动安装或转静态')
    script=Path(__file__).with_name('blend_worker.py').resolve()
    cmd=[exe,'-b','--factory-startup','--disable-autoexec','--python-exit-code','9','--python',str(script),'--',mode,str(work.resolve())]
    r=subprocess.run(cmd,cwd=work,capture_output=True,timeout=240)
    check(not r.returncode,'Blender '+mode+' 失败：'+(r.stdout+r.stderr).decode('utf8','replace')[-900:])

def prepare(work,out,ref,data,pos,j,w,flip,digest,chains,required,returned):
    xyz=pos.astype('<f4');tri=np.asarray(data['faces'],'<i4').reshape(-1,3)
    if flip:tri=tri[:,[0,2,1]]
    base=np.column_stack([j,w]);sk=diagnose._Rig(ref)
    def convert(points):return (points[:,[0,2,1]]*[1,-1,1]).tolist()
    ident=hashlib.sha256(digest.encode()+xyz.tobytes()+tri.tobytes()+base.tobytes()).hexdigest()
    paint={n:q['part'] for q in chains if q['part'] in (required or PARTS) for n in q['skin']}
    spec=dict(project=ident,xyz=convert(xyz),tri=tri.tolist(),names=sk.names,palette=list(ref.skin_bone_names),
              parents=sk.parents.tolist(),heads=convert(sk.bind[:,:3,3]),base=base.tolist(),paint=paint,
              material_ids=seams.material_ids(data).tolist(),materials=[m['name'] for m in data['materials']],guide=guide(chains,required))
    (work/'project.json').write_text(json.dumps(spec,allow_nan=False))
    if returned is None:
        invoke(work,'create');file=work/'pl279.blend'
        check(file.is_file() and file.stat().st_size>4096,'未生成 Blender 工程')
        shutil.copyfile(file,work/'return.blend');invoke(work,'extract')
        check(json.loads((work/'paint.json').read_bytes())==[],'空白工程已混入物理权重')
        (out/'手动添加与回传.txt').write_text(spec['guide'],encoding='utf8')
        shutil.copyfile(file,out/file.name)
        return dict(project=ident,blend=file.name,sha256=hashlib.sha256(file.read_bytes()).hexdigest(),instructions='手动添加与回传.txt',paint_groups=len(paint))
    check(returned.suffix.lower()=='.blend' and returned.is_file() and not returned.is_symlink() and 0<returned.stat().st_size<=512*1024**2,'需回传本技能的 .blend 工程，最大 512 MiB')
    shutil.copyfile(returned,work/'return.blend');invoke(work,'extract')
    painted=json.loads((work/'paint.json').read_bytes());check(painted,'未找到手绘物理权重，不会自动代画')
    v,b,wt=zip(*painted);trace=dict(xyz=xyz,vertex=np.asarray(v,'<i4'),bone=np.asarray(b,'<i4'),weight=np.asarray(wt,'<f8'))
    return dict(trace=trace,chains=chains,plan=manual_plan(xyz,ref,chains,required,trace),manual=True)

def manual_plan(pos,ref,chains,required,trace):
    v,b,w=(trace[k] for k in ('vertex','bone','weight'))
    check(v.shape==b.shape==w.shape and v.ndim==1 and 0<len(v)<=6*len(pos) and v.dtype.kind==b.dtype.kind=='i','手绘轨迹格式错误')
    check(v.min()>=0 and v.max()<len(pos) and np.all(np.isfinite(w)&(w>0)&(w<1)),'手绘点越界或未保留基础权重')
    valid={p:region(p,pos) for p in PARTS}
    targets={ref.skin_bone_names.index(n):q['part'] for q in chains if q['part'] in (required or PARTS) for n in q['skin']}
    layers=defaultdict(Counter);parts=Counter()
    for i,k,x in zip(v.tolist(),b.tolist(),w.tolist()):
        p=targets.get(k);check(p and valid[p][i],f'物理组越界：顶点 {i}，调色板 {k}')
        check((p,k) not in layers[i],'重复的手绘记录');layers[i][p,k]=x;parts[p]+=1
    for i,weights in layers.items():
        check(len({p for p,k in weights})==1 and sum(weights.values())<1,f'顶点 {i} 跨部位或权重总和达到 1')
    check(set(required)<=set(parts),'缺少指定的手绘部位')
    return dict(mode='MANUAL_PAINT',required=required,recognized=dict(parts),eligible=len(layers)),layers

def check_transfer(plan,stats,j,w,ref):
    if plan[0].get('mode')!='MANUAL_PAINT':return
    for i,pairs in plan[1].items():
        for part,k in pairs:
            check(np.any((j[i]==k)&(w[i]>0)),f'手绘顶点 {i} 未保留 {ref.skin_bone_names[k]}：检查 {ANCHOR[part]} 支撑、6 槽限制和权重精度')
    check(sum(stats.get(p,0) for p in PARTS)==len(plan[1]),'手绘转移不完整')
