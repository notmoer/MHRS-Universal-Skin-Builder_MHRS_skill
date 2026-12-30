"""Isolated PMX + texture workflow. No game installation or changes to original gates."""
import argparse,json,sys,shutil,subprocess,os,math
from pathlib import Path as P
import numpy as np
from scipy.spatial import cKDTree
import run_pipeline as b, skirt_io, skirt_pose as sp, rig, mesh_v4, diagnose
from verify_output import MESH,must,PLATFORM,LAYOUT,template_path

S=P(__file__).resolve().parent; M=S.parent/'motion'
def read(p):return json.loads(P(p).read_bytes())

def validate(profile,digest):
    must(profile['source_sha256']==digest,'源 PMX 指纹不符；禁止跨模型套用预设')
    must(profile['name'] in ('Claude','Custom'),'预设名错误')
    if profile['name']=='Claude':must(profile==read(M/'claude.json'),'内置预设有改动')
    q=profile['side_fit']
    for k in ('top','waist','width','hem','scale','unit','center_z'):must(math.isfinite(q[k]),'无效坐标')
    must(q['top']>q['waist']>q['hem'] and q['width']>0 and q['unit']>0 and 0<q['scale']<=.15,'修正参数越界')
    must(math.isfinite(profile['scalp_y']) and all(0<profile[k]<1e4 for k in ('fade','strand_length')),'发根参数越界')

def guard(pairs):
    must(set(pairs)==set(diagnose.POSES) and len(pairs)==11,'姿态不全')
    must(all(type(n) is int and n>=0 for vals in pairs.values() for n in vals),'计数错误')
    must(all(a>=b for a,b in pairs.values()) and any(a>b for a,b in pairs.values()),'存在退化或没有改善')

def fit(src,root,profile):
    ref=mesh_v4.V4Mesh((template_path()/P(MESH).name).read_bytes());sk=diagnose._Rig(ref)
    def parse(path):return b.select(path,root,None,ref.skin_bone_names,None)[1]
    d=parse(src);T=np.array(d['faces']).reshape(-1,3);X=np.array(d['positions']).reshape(-1,3)
    F=rig.convert(d,ref);si,li,_=sp._select(d,ref,*F[2:4]);must(len(si)>0 and len(li)>0,'缺裙面或腿面')
    V=np.unique(T[si]);other=np.unique(T[np.setdiff1d(np.arange(len(T)),si)])
    mix=V[F[3][V,0]!=255];must(len(mix)>0,'缺混合蒙皮过渡区')
    q=profile['side_fit'];u=q['unit'];vert=X[V];a,h,c=vert.T
    dist=cKDTree(X[other]).query(vert)[0]/u;md=cKDTree(X[mix]).query(vert)[0]/u
    env=np.clip((q['top']-h)/(q['top']-q['waist']),0,1)*np.clip((h-q['hem'])/(2.25*u),0,1)*np.clip(dist/.6,0,1)*np.clip((md-.06)/.45,0,1)
    env*=np.exp(-((c-q['center_z'])/q['width'])**2)*np.clip((abs(a)/u-.4)/1.1,0,1)
    Q=X.copy();Q[V]=(vert+vert*np.array([1,0,0])*env[:,None]*q['scale']).astype('f4')
    must(sp._safe_change(X,Q,T[si]) and np.array_equal(X[other],Q[other]),'裙面形变或接缝不合格')
    change=Q-X;ids=np.flatnonzero(np.any(change!=0,axis=1));delta=dict(source_sha256=b.sha_file(src),space='pmx_source',vertex_count=len(X),deltas=[[int(i),*change[i].tolist()] for i in ids]);b.dump(root/'delta.json',delta)
    parent=root/'fitted';parent.mkdir();target=parent/'Claude.pmx';info=skirt_io.patch_positions(src,delta,target)
    if profile.get('fitted_sha256'):must(info['sha256']==profile['fitted_sha256'],'修正后 PMX 指纹不符')
    profile['fitted_sha256']=info['sha256'];new=parse(target);G=rig.convert(new,ref)
    must(np.array_equal(Q,np.array(new['positions']).reshape(-1,3)) and d['weights']==new['weights'] and d['faces']==new['faces'] and all(np.array_equal(F[k],G[k]) for k in (2,3)),'几何回读或权重不一致')
    before,after=[sp._evaluate(sk,model,T,si,li)[0]['poses'] for model in (F,G)]
    pairs={n:[before[n]['pairs'],after[n]['pairs']] for n in before};guard(pairs)
    info['poses']=pairs;info['total']=[sum(v[i] for v in pairs.values()) for i in (0,1)]
    for folder in ('textures','PBR'):
        path=src.parent/folder
        if not path.exists():continue
        must(not path.is_symlink() and path.is_dir(),'贴图目录无效')
        for image in path.rglob('*'):
            must(not image.is_symlink(),'拒绝贴图链接')
            if image.is_file() and image.suffix.lower()=='.png':
                dst=parent/image.relative_to(src.parent);dst.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(image,dst)
    must((parent/'textures').is_dir(),'请传入解压后的 PMX 并保留 textures/*.png')
    return info

def main():
    parser=argparse.ArgumentParser(allow_abbrev=False,description=__doc__);parser.add_argument('--input',type=P,required=True);parser.add_argument('--out',required=True);parser.add_argument('--profile',type=P,default=M/'claude.json')
    import build_choice as menu
    parser.add_argument('--choice',choices=['1','2','3']);parser.add_argument('--seam-action',choices=list(menu.SEAMS))
    args=parser.parse_args()
    for flag in ('--choice','--seam-action'):
        if sum(i.split('=',1)[0]==flag for i in sys.argv[1:])>1:parser.error('选择不可重复')
    selected=args.choice or menu.ask(menu.QUESTION,menu.MODES)
    if not selected:return menu.wait({})
    if selected!='1':
        if args.seam_action:parser.error('只有自动物理可以指定接缝操作')
        return subprocess.call([sys.executable,'-B',str(S/'run_pipeline.py'),'--input',str(args.input),'--out',args.out,'--choice',selected])
    root=b.safe_out(args.out).resolve();src=args.input.resolve()
    if any(root.is_relative_to(src.parent/k) for k in ('textures','PBR')):parser.error('输出不能写入输入贴图目录')
    if root.exists() or not __debug__:parser.error('需全新目录且不能使用 -O')
    root.mkdir(parents=True);report=dict(version='6.0.0-rc.2',platform=PLATFORM,texture_layout=LAYOUT,slot='f/pl279',ok=False,stage='INPUT',runtime_verified=False,build_status='BLOCKED')
    def step(label,program,*params):
        report['stage']=label;log=root/(label+'.log')
        with log.open('x') as out:
            subprocess.run([sys.executable,'-B',str(program),*map(str,params)],cwd=root,env={**os.environ,'MHRS_PL279_TEMPLATE':str(template)},check=True,stdin=subprocess.DEVNULL,stdout=out,stderr=subprocess.STDOUT)
    def build(name,folder):
        p=root/name
        step(name,S/'run_pipeline.py','--choice','1',*(['--seam-action',args.seam_action] if args.seam_action else []),'--decimate','never','--physics-parts','hair,skirt,breast','--quality','high','--input',root/folder/'Claude.pmx','--out',p)
        r=read(p/'pipeline_report.json');v=read(p/'verification.json');cases=v['diagnostics']['poses']
        report.setdefault('leg_reviews',{})[name]=r.get('leg_review',{})
        manifest=read(p/'candidate/manifest.json')
        must(manifest.get('platform')==PLATFORM and manifest.get('texture_layout')==LAYOUT,'外观平台或贴图布局不符')
        must(r['ok'] and v['gate']['publishable'] and set(cases)==set(diagnose.POSES) and all(t['ok'] for t in cases.values()),'原构建验证失败')
    try:
        must(src.suffix.lower()=='.pmx' and src.is_file() and src.stat().st_size<=skirt_io.LIMIT,'需解压后的 PMX')
        profile=read(args.profile);sha=b.sha_file(src);validate(profile,sha)
        for exe in ('lua5.4','luac5.4'):must(shutil.which(exe),'缺少 '+exe)
        report['stage']='TEMPLATE'
        template=template_path()
        import physics50,geometry
        ref=mesh_v4.V4Mesh((template/P(MESH).name).read_bytes());geometry.validate(ref)
        physics50.load(ref,template,'plugin')
        report['stage']='FIT';report['fit']=fit(src,root,profile);b.dump(root/'profile.json',profile)
        build('fitted_build','fitted');step('hair',M/'prepare.py');build('build2','source2')
        step('verify',S/'verify_output.py','--root',root/'build2','--require-physics','--chain-backend','plugin','--json',root/'verified.json','--preview',root/'preview.png')
        step('motion',M/'bake.py');data=read(root/'model_test.json');guard(data['poses'])
        audit=read(root/'source_audit.json');report.update(hair=audit,simulation=data,lua_sha256=b.sha_file(root/'Claude279Motion.lua'))
        must(b.sha_file(src)==sha,'源文件运行期间变化')
        if profile['name']=='Claude':
            must(data==read(M/'claude_expected.json'),'Claude 回归基线不符')
            must(audit['source_sha256']=='cc10a36a1f5b499958cfdef10a6287a0cbaf2dd10ad7718336d0e2d695d537e6' and audit['changed']==16491,'重绑结果漂移')
            must(report['lua_sha256']=='2214e8abb75e2663582661c7b6069c4003aefc3cc508bcc52a3d778628ab70b1','Lua 与 rc.2 回放不一致')
        report.update(ok=True,stage='COMPLETE',build_status='OFFLINE_PASS')
    except subprocess.CalledProcessError as e:
        child=root/report['stage']/'pipeline_report.json'
        detail=read(child) if child.is_file() else {}
        if e.returncode==4 and detail.get('stage')=='AWAIT_SEAM_CHOICE':
            report.update(child=report['stage'],leg_review=detail.get('leg_review'))
            menu.wait(report,'AWAIT_SEAM_CHOICE');b.dump(root/'motion_report.json',report);return 4
        report.update(error=detail.get('error') or str(e),suggestion=detail.get('suggestion','核对失败步骤的日志'))
    except Exception as e:report['error']=str(e) or type(e).__name__
    b.dump(root/'motion_report.json',report);print(report['stage'],report.get('error','PASS'));return 0 if report['ok'] else 3

if __name__=='__main__':sys.exit(main())
