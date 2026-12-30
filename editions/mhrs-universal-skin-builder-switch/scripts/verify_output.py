#!/usr/bin/env python3
"""Reopen both containers. Never use a previous PASS as evidence."""
import argparse, json, os, struct, tempfile, zipfile
from pathlib import Path
from core.hashutil import sha_bytes,sha_file
from core.gate import evaluate
import pak_io
import release_guard as guard

PLATFORM='NSW'
EDITION='—switch'
LAYOUT='BC7-GOB'
PREFIX='natives/'+PLATFORM+'/'
MOD='player/mod/f/pl279/'
MESH=MOD+'f_wst279.mesh.2109148288'
MDF=MOD+'f_wst279.mdf2.23'
AUX=['f_'+x+'279.mesh.2109148288' for x in ('arm','body','helm','leg')]+['f_helm279.user.2','f_shadow.mesh.2109148288']


def must(ok,msg):
    if not ok: raise ValueError(msg)


def safe_out(path):
    p=Path(path).resolve()
    must(not set(x.lower() for x in p.parts)&{'mods','romfs','game','saves','save','reframework','.dsh','natives'},'不允许写入游戏、配置或加载目录')
    return p


def template_path(value=None):
    here=Path(__file__).resolve().parents[1]
    explicit=value or os.environ.get('MHRS_PL279_TEMPLATE')
    paths=[Path(explicit)] if explicit else [here/'template',here/'assets/template_pl279_nsw']
    for path in paths:
        path=path.expanduser().resolve(); manifest=path/'manifest.json'
        expected={}
        if manifest.is_file() and not (path/Path(MESH).name).is_file():
            ref=json.loads(manifest.read_text('utf-8')); must(ref['report'].get('platform')==PLATFORM,'模板登记平台不符'); path=Path(ref['source']).expanduser().resolve(); expected=ref['report']['files']
        inventory=path/'pl279.inventory.json'
        if inventory.is_file():
            entry=json.loads(inventory.read_text('utf-8'))
            must(entry.get('platform')==PLATFORM,'内置模板平台不符')
            must(entry.get('slot')=='f/pl279' and not inventory.is_symlink(),'模板槽位或清单异常')
            bundled=entry['files']
            must(set(bundled)==set(AUX+[Path(MESH).name,Path(MDF).name,'f_wst279.chain.48','f_wst279_drv.jcns.21']),'内置模板清单不完整')
            for n in AUX+[Path(MESH).name,Path(MDF).name]:
                if expected:must(expected.get(n)==bundled[n],'模板登记冲突：'+n)
            expected=bundled
        if not (path/Path(MESH).name).is_file() and not expected: continue
        for name in (list(bundled) if inventory.is_file() else AUX+[Path(MESH).name,Path(MDF).name]):
            f=path/name
            must(f.is_file() and not f.is_symlink() and 0<f.stat().st_size<100000000,'参考模板缺失或异常：'+name)
            if expected: must(sha_file(f)==expected.get(name),'参考模板与登记时不同：'+name)
        return path
    raise ValueError('未找到本地 pl279 模板，请用 --template 指定 template_pl279_nsw 目录或清单目录')


def containers(pak,archive,manifest):
    paths=manifest['files']; must(0<len(paths)<=256,'empty or excessive resources')
    guard.destinations(paths)
    must(all(f.is_file() and not f.is_symlink() for f in (pak,archive)),'regular container files required')
    index={}
    for name in paths:
        must(name.startswith(PREFIX) and '\\' not in name and ':' not in name and '..' not in name and Path(name).as_posix()==name,'full NSW path required')
        h=pak_io.path_hash(name); must(h not in index,'duplicate hash'); index[h]=name
    out={}; size=pak.stat().st_size
    must(size<800*1024**2,'PAK too large')
    with pak.open('rb') as f, zipfile.ZipFile(archive) as z:
        guard.entries(z)
        must(len(z.namelist())==len(paths) and set(z.namelist())==set(paths),'ZIP paths mismatch')
        magic,version,count,res=struct.unpack('<4sIII',f.read(16)); must((magic,version,count,res)==(b'KPKA',4,len(paths),0),'PAK header')
        rows=[struct.unpack('<6Q',f.read(48)) for _ in paths]; offset=f.tell()
        must([r[0] for r in rows]==sorted(index),'PAK full path hash/order')
        for h,start,c,n,flags,extra in rows:
            name=index[h]; info=z.getinfo(name)
            must(start==offset and 0<c==n==info.file_size and start+n<=size and flags==extra==0,'PAK range or size: '+name)
            data=f.read(n); offset+=n
            must(len(data)==n and sha_bytes(data)==paths[name] and z.read(info)==data,'PAK/ZIP/content mismatch: '+name)
            out[name[len(PREFIX):]]=data
        must(offset==size,'PAK trailing data')
    return out


def verify(root,template,preview,backend='auto'):
    import numpy as np, geometry, surface, diagnose
    from mesh_v4 import V4Mesh
    from PIL import Image
    man=guard.manifest(root)
    must(man.get('platform')==PLATFORM and man.get('texture_layout')==LAYOUT,'成品平台或贴图格式不匹配：'+PLATFORM)
    must(man['physics'] in ('stable','template') and man['slot']=='pl279','manifest mode')
    physical=man['physics']=='template';extra=set();physics=None
    if physical:
        import physics50 as phy
        extra={MOD+n for n in phy.ASSETS}
    else:must('template_physics' not in man,'unexpected physics manifest')
    pak,=root.glob('*.pak'); archive,=root.glob('*.zip')
    blobs=containers(pak,archive,man)
    must(MESH in blobs and MDF in blobs,'missing mesh or material')
    for n in AUX:
        must(blobs.get(MOD+n)==(template/n).read_bytes(),'auxiliary mismatch: '+n)
        if '.mesh.' in n: must(blobs[MOD+n][:4]==b'MESH','auxiliary magic')
    must(all(n in {MESH,MDF} or n in extra or n in {MOD+x for x in AUX} or (n.startswith('textures/') and n.endswith('.tex.28')) for n in blobs),'unexpected resource')
    ref=V4Mesh((template/Path(MESH).name).read_bytes()); geometry.validate(ref)
    m=V4Mesh(blobs[MESH]); faces=geometry.validate(m)
    if not physical:
        import physics50
        physics50.check_no_lua(root)
        stream=m.streams[4]
        used=np.unique(stream[:,:8][stream[:,8:]>0])
        must(not any(m.skin_bone_names[i].startswith('MhBone_') for i in used),'无物理成品混入局部物理骨正权重')
        must(not any('.chain.' in f or '.jcns.' in f for f in blobs),'无物理成品混入物理资源')
    must(m.b[4:8]==ref.b[4:8] and m.offs==ref.offs and m.b[m.offs['skeleton']:m.offs['g']]==ref.b[ref.offs['skeleton']:ref.offs['g']],'skeleton, palette or material table changed')
    must(faces==man['triangles'] and m.nverts==man['vertices'],'face/vertex count')
    nt=m.streams[1].view('i1').astype(float)
    must((np.abs(nt[:,7])==127).all() and all(np.allclose(np.linalg.norm(nt[:,a:a+3],axis=1),127,atol=1) for a in (0,4)),'normal/tangent length or handedness')
    must(np.max(abs((nt[:,:3]*nt[:,4:7]).sum(1)))<300,'non-orthogonal tangent')
    for i,mat in enumerate(surface._parse(blobs[MDF])):
        key=struct.unpack_from('<H',m.b,m.offs['materials']+2*i)[0]
        offset=struct.unpack_from('<Q',m.b,m.offs['strings']+8*key)[0]
        must(m.b[offset:].split(b'\0',1)[0].decode('utf8')==mat['name'],'mesh/MDF material name')
    import material_audit
    atlases,materials=material_audit.verify(blobs,template,m,man)
    must(len(atlases)==m.mat_count and materials['ok'] and materials['status']=='PASS','atlas audit')
    trace=root/'source_map.npz'; must(sha_file(trace)==man['source_map'],'source mapping changed')
    with np.load(trace,allow_pickle=False) as z:
        m.source_vertices=z['vertices']; fi=z['faces']
        must(m.source_vertices.shape==(m.nverts,) and m.source_vertices.min()>=0 and m.source_vertices.max()<man['source_vertices'] and np.array_equal(np.sort(fi),np.arange(faces)),'invalid source map')
    import bone_export
    bones=bone_export.verify(root,m,man)
    import source_rig
    bones['source']=source_rig.verify(root,man,m)
    import pl279_bind
    bones['template_binding']=pl279_bind.verify_binding(ref,man,json.loads((root.parent/'bone_map.json').read_bytes()))
    if physical:
        audit={}
        assets,chains=phy.load(ref,template,backend,audit)
        must(all(blobs.get(MOD+n)==b for n,b in assets.items()),'模板 CHAIN/JCNS 缺失或不一致')
        physics=phy.verify(root,m,ref,chains,man)
        physics['chain_backend']=audit
    test=diagnose.check([m],ref,atlases,preview)
    with np.load(trace,allow_pickle=False) as z:
        must(('skirt_bake' in man)==('skirt_faces' in z),'skirt bake map mismatch')
        if 'skirt_bake' in man:
            import leg_collision
            must(physical and not man['template_physics']['manual'],'unexpected skirt bake')
            test['skirt_bake']=leg_collision.recheck(m,fi,z,man['skirt_bake'])
    review=man.get('leg_review',{})
    if review.get('status')=='SKIPPED':
        sides={g['side'] for g in man.get('leg_seams',[])}
        must(physical and review.get('decision')=='skip' and sides<{'L','R'} and
             review.get('sides')==sorted(sides) and review.get('missing_sides')==sorted({'L','R'}-sides),
             '接缝跳过记录与实际侧别不符')
        test['leg_review']=review
    if 'leg_seams' in man:
        import leg_guard
        test['leg_seams']=leg_guard.check(m,m.source_vertices,man['leg_seams'])
    if 'waist_seams' in man['template_binding']:
        import seams
        test['waist_seams']=seams.check_waist(m,m.source_vertices,man['template_binding']['waist_seams'])
    with Image.open(preview) as im: im.verify()
    anatomy=test.get('articulation',{})
    skin_ok=anatomy.get('ok') is True and len(anatomy.get('probes',{}))==4
    motion=(skin_ok and test['poses_ok'] and len(test['poses'])==11 and all(v['ok'] for v in test['poses'].values()))
    st=dict(physics_mode='stable',physics_status='NOT_APPLICABLE',structure_status='PASS',skin_status='PASS' if skin_ok else 'FAIL',material_status='PASS',motion_status='PASS' if motion else 'FAIL',preview_status='PASS' if test['preview_ok'] else 'FAIL',deformation_pass=bool(test['ok'] and skin_ok),runtime='UNVERIFIED')
    if physical:st.update(physics_mode='template',require_physics=True,physics_status='PASS' if physics['ok'] else 'FAIL')
    st['material_status']=materials['status']
    gate=evaluate(st)
    integrity=dict(status='PASS',manifest_sha256=sha_file(root/'manifest.json'),
                   unique_destinations=len(blobs),prefix=PREFIX,installed_conflicts='NOT_CHECKED')
    return dict(ok=gate['ok'],platform=PLATFORM,texture_layout=LAYOUT,gate=gate,runtime='UNVERIFIED',diagnostics=test,bones=bones,physics=physics,materials=materials,integrity=integrity,files=len(blobs),triangles=faces,vertices=m.nverts,pak_sha256=sha_file(pak),zip_sha256=sha_file(archive))


def main():
    p=argparse.ArgumentParser(); p.add_argument('--root',required=True,type=Path); p.add_argument('--template'); p.add_argument('--json'); p.add_argument('--preview'); p.add_argument('--require-physics',action='store_true')
    p.add_argument('--chain-backend',choices=('auto','plugin','builtin'),default='auto'); a=p.parse_args()
    try:
        root=a.root.resolve(); root=root/'candidate' if (root/'candidate').is_dir() else root
        if a.require_physics or a.chain_backend!='auto':must(json.loads((root/'manifest.json').read_bytes())['physics']=='template','静态候选没有动态物理')
        with tempfile.TemporaryDirectory() as tmp:
            image=safe_out(a.preview) if a.preview else Path(tmp)/'preview.png'; must(not image.exists(),'preview exists')
            rep=verify(root,template_path(a.template),image,a.chain_backend)
        text=json.dumps(rep,ensure_ascii=False,allow_nan=False,indent=2)
    except Exception as e:
        rep={'ok':False,'runtime':'UNVERIFIED','error':type(e).__name__+': '+str(e)}; text=json.dumps(rep,ensure_ascii=False)
    if a.json:
        with safe_out(a.json).open('x',encoding='utf8') as f: f.write(text)
    print(json.dumps({k:v for k,v in rep.items() if k!='diagnostics'},ensure_ascii=False)); return 0 if rep['ok'] else 3
if __name__=='__main__': raise SystemExit(main())
