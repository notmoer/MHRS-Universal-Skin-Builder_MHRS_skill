"""pl279 LuaBoneSystem: final bind-local offsets and model-specific skin audit."""
import json, struct, zipfile, re
from pathlib import Path
import numpy as np
import rig
from core.hashutil import sha_bytes,sha_file

BASE=Path(__file__).resolve().parents[1]/'assets/bone_samples/f_shadow.json'
BASE_SHA='ac6ffc44b421ad4b076cc30080f91ed1be980cc62249917849c3eb7208d6ebab'
PARTS=tuple('f_'+p+'279.json' for p in ('helm','body','arm','wst','leg'))
AUX=('Cog','Face_Parts','L_Foot_IK','LookAt','PL_Cam','R_Foot_IK','Root')

def require(valid,message):
    if not valid:raise ValueError('LuaBoneSystem: '+message)

def encode(value):
    return (json.dumps(value,ensure_ascii=False,allow_nan=False,sort_keys=True,indent=2)+'\n').encode('utf-8')

def sample(path=BASE):
    b=path.read_bytes();require(sha_bytes(b)==BASE_SHA,'女性基准样本损坏，请重新解压技能包')
    obj=json.loads(b);require(len(obj)==72 and not set(AUX).intersection(obj),'基准骨表异常')
    return obj

def local_positions(parents,world):
    local=world.copy();use=parents>=0
    local[use]=np.linalg.solve(world[parents[use]],world[use])
    require(np.isfinite(local).all(),'局部坐标无效')
    return local

def offsets(base,local):
    missing=(set(base)|set(AUX))-set(local)
    require(not missing,'缺少目标骨 '+', '.join(sorted(missing)))
    data={}
    for k,b in base.items():
        delta=local[k]-np.array([b[c] for c in 'xyz'],float)
        require(delta.shape==(3,) and np.isfinite(delta).all(),'无效坐标 '+k)
        data[k]=dict(zip('xyz',map(float,delta)))
    for k in AUX:data[k]=dict(x=0.,y=0.,z=0.)
    return data

def calculate(mesh,source_hash):
    base=sample();parents,world,_=rig.skeleton(mesh);names=list(mesh.bone_names)
    require(len(names)==len(set(names))==len(world),'骨名或数量异常')
    computed=local_positions(parents,world)
    pos=struct.unpack_from('<Q',mesh.b,mesh.offs['skeleton']+24)[0]
    raw=np.frombuffer(mesh.b,'<f4',len(names)*16,pos).reshape(-1,4,4).transpose(0,2,1)
    residual=float(np.max(abs(computed-raw)))
    require(residual<=1e-5,'局部绑定矩阵不一致')
    local=dict(zip(names,raw[:,:3,3].astype(float)));data=offsets(base,local)
    stream=mesh.streams[4].view('u1');p=mesh.streams[0].view('<f4').astype(float)
    j,w=stream[:,:8],stream[:,8:]; require((w.sum(1)==255).all(),'权重异常')
    rows,cols=np.nonzero(w);idx=np.asarray(mesh.skin_to_full)[j[rows,cols]]
    influence=w[rows,cols].astype(float)/255.;size=len(names)
    mass=np.bincount(idx,weights=influence,minlength=size)
    count=np.bincount(idx,minlength=size)
    total=np.stack([np.bincount(idx,weights=p[rows,axis]*influence,minlength=size) for axis in range(3)],axis=1)
    bones={}
    for i,k in enumerate(names):
        bones[k]=dict(parent=names[parents[i]] if parents[i]>=0 else None,local_m=local[k].tolist(),world_m=world[i,:3,3].tolist(),influences=int(count[i]),weight_mass=round(float(mass[i]),8),skin_center_m=np.round(total[i]/mass[i],8).tolist() if mass[i]>0 else None)
    report=dict(slot='f/pl279',runtime='UNVERIFIED',source_sha256=source_hash,mesh_sha256=sha_bytes(mesh.b),sample_sha256=BASE_SHA,method='local_bind_minus_f_shadow',parts=list(PARTS),base_count=len(base),zero_helpers=list(AUX),keys_per_part=len(data),mesh_bones=size,weighted_bones=int((mass>0).sum()),matrix_residual=residual,max_offset_m=max(float(np.linalg.norm(list(q.values()))) for q in data.values()),bones=bones)
    return data,report

def folder(stem,digest):
    clean=re.sub(r'[^\w\-·]+','_',stem).strip('_-')[:36] or 'Model'
    return clean+'_pl279_'+digest[:10]

def export(stage,mesh,stem,digest):
    data,report=calculate(mesh,digest);sub=folder(stem,digest);fn=stage/'bones'/sub;fn.mkdir(parents=True)
    raw=encode(data)
    for part in PARTS:(fn/part).write_bytes(raw)
    (stage/'bones_report.json').write_bytes(encode(report))
    return dict(folder=sub,offsets_sha256=sha_bytes(raw),report_sha256=sha_file(stage/'bones_report.json'))

def verify(root,mesh,manifest):
    spec=manifest['bones'];sub=spec['folder'];digest=manifest['source_sha256']
    require(re.fullmatch(r'[\w·-]{1,36}_pl279_'+re.escape(digest[:10]),sub),'骨骼目录与模型不匹配')
    base=root/'bones';dest=base/sub
    require(not base.is_symlink() and not dest.is_symlink() and list(base.iterdir())==[dest],'骨骼目录混入其他套件')
    require({x.name for x in dest.iterdir()}==set(PARTS),'五件文件不完整或混入额外文件')
    expected,report=calculate(mesh,digest)
    for name in PARTS:
        path=dest/name
        require(not path.is_symlink() and path.is_file() and path.stat().st_size<128*1024,'文件异常 '+name)
        b=path.read_bytes();require(sha_bytes(b)==spec['offsets_sha256'] and b==encode(expected),'与成品骨架不匹配 '+name)
    rp=root/'bones_report.json'
    require(not rp.is_symlink() and sha_file(rp)==spec['report_sha256'] and json.loads(rp.read_bytes())==report,'成品骨骼审计不匹配')
    return dict(ok=True,folder=sub,files=len(PARTS),**{k:v for k,v in report.items() if k not in ('bones','parts')})

def bundle(stage,name,preview,verification,bone_map):
    target=stage/'delivery';target.mkdir();out=target/(name.removesuffix('—PC')+'_外观与骨骼—PC.zip')
    sources=[stage/(name+'.pak'),stage/(name+'.zip'),stage/'bones_report.json',stage/'manifest.json',stage/'source_map.npz',preview,verification,bone_map]
    sources.append(stage/'source_skeleton.json')
    sources.append(stage/'repair_report.json')
    physical=json.loads((stage/'manifest.json').read_bytes())['physics']=='template'
    if physical:
        from physics50 import FILES,DRAPE
        sources.extend(stage/n for n in FILES)
        if (stage/DRAPE).exists():sources.append(stage/DRAPE)
    sources.extend(sorted((stage/'bones').glob('*/*.json')))
    items={('candidate/'+f.relative_to(stage).as_posix() if stage in f.parents else f.name):f for f in sources}
    note='请先解压本合集，不要把合集直接当成 MOD。candidate 下 PAK 与散件 ZIP 二选一。\n用 LuaBoneSystem 时，只将 candidate/bones 下的角色文件夹（内含五个 JSON）复制到你配置的自定义存放目录，刷新后选中。同一骨架五件共用偏移，勿重复叠加。\n报告和预览不参与绑定。离线候选，未实机验证。\n'
    note='6.0.0-rc.2—PC · STM · BC7-linear\nPC：优先使用散件 ZIP（根目录 natives/STM/），交给兼容 MHRS 的 PC 模组管理器。PAK 为独立校验及兼容加载器备选，不能直接当作 NS 补丁包。\n'+note
    note+='原模型的骨骼位置、父子关系、身材比例见 candidate/source_skeleton.json。它是测量数据，不是 LuaBoneSystem 配置。\n'
    leg_status=json.loads((stage/'manifest.json').read_bytes()).get('leg_review',{}).get('status')
    if leg_status=='EXPORT_UNVERIFIED':
        note='导出当前版本：双腿接缝未完整验证，不能据此确认已修复。\n'+note
    elif leg_status=='SKIPPED':
        note='SKIPPED：按选择跳过缺失的双腿接缝及相关膝带分区、碰撞专项，不表示双腿验证通过。\n'+note
    if physical:
        info=json.loads((stage/'physics_report.json').read_bytes())
        if info.get('drape'):
            require(sha_file(stage/DRAPE)==info['drape']['sha256'],'裙摆脚本校验失败')
            note+='同轮 candidate/Pl279Motion.lua 仅用于兼容 REFramework 的环境。穿好当前外观后手动启用动态补偿；关掉再换装。勿与其他裙摆脚本叠用，专用 Motion 工程只用工程根目录脚本。双腿代理不代表接缝验证通过。\n'
        note+='模板链加权部位：'+', '.join(info['active'])+'；未启用：'+(', '.join(info['inactive']) or '无')+'。仅离线骨链扰动验证，非 PMX 求解器。详见 physics_report.json 与 physics_weights.png。\n'
    else:
        note+='无局部物理成品：保留人体动作与模板骨表，头发、裙摆、胸部随人体骨骼运动；未给 MhBone_* 分配权重，不附带 CHAIN/JCNS。无需 Blender 回传。\n'
    with zipfile.ZipFile(out,'x',zipfile.ZIP_DEFLATED,compresslevel=5) as z:
        for key,f in items.items():z.write(f,key,compress_type=zipfile.ZIP_STORED if f.suffix in ('.zip','.png','.npz') else zipfile.ZIP_DEFLATED)
        z.writestr('使用说明.txt',note.encode())
    with zipfile.ZipFile(out) as z:
        require(len(z.namelist())==len(items)+1 and z.read('使用说明.txt')==note.encode(),'交付包清单错误')
        for key,f in items.items():
            import hashlib
            with z.open(key) as stream:
                h=hashlib.sha256()
                for block in iter(lambda:stream.read(1024**2),b''):h.update(block)
            require(h.hexdigest()==sha_file(f),'交付包内容不一致 '+key)
    return dict(path='candidate/delivery/'+out.name,sha256=sha_file(out),bytes=out.stat().st_size)
