#!/usr/bin/env python3
"""Offline side branch for pl279. Never produce or approve a game package."""
from pathlib import Path
import argparse, json, tempfile, sys, gc
from run_pipeline import dump,template_path,safe_out,sha_file,must
import skirt_io,skirt_source
from verify_output import PLATFORM, LAYOUT

def excluded(text):
    a,b=sorted(map(int,text.split(':')))
    if not 19<=a<b<=29:raise argparse.ArgumentTypeError('请输入两条不同的裙链组编号，例如 19:20')
    return a,b

def assess(first,second):
    must(len(first['poses'])==11 and first['poses'].keys()==second['poses'].keys(),'专项姿态集不完整')
    for item in [first,second]:
        vals=[v['pairs'] for v in item['poses'].values()]
        must(all(type(v) is int and v>=0 for v in vals) and sum(vals)==item['total_pairs'],'相交计数不一致')
    return [k for k,r in first['poses'].items() if second['poses'][k]['pairs']>r['pairs']]

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--input',type=Path,required=True);p.add_argument('--out',required=True)
    p.add_argument('--template');p.add_argument('--select');p.add_argument('--exclude',type=excluded,action='append',default=[])
    p.add_argument('--mode',choices=['source','chain','full'],default='full')
    p.add_argument('--export-pmx',action='store_true',help='只在点位差分复测通过后写新的 PMX，不带贴图')
    p.add_argument('--choice',choices=['1','2','3'])
    a=p.parse_args()
    if a.mode!='source':
        import build_choice as menu
        selected=a.choice or menu.ask(menu.QUESTION,menu.MODES)
        if not selected:return menu.wait({})
        if selected!='1':p.error('未执行双腿碰撞，请用普通制作入口选择手绘或静态')
    out=safe_out(a.out)
    if out.exists():p.error('请指定全新的输出路径')
    if a.export_pmx and a.mode!='full':p.error('导出需要 full')
    out.mkdir(parents=True,exist_ok=False)
    report=dict(version='6.0.0-rc.5',mode=a.mode,platform=PLATFORM,texture_layout=LAYOUT,slot='f/pl279',build_status='BLOCKED',
                publishable=False,runtime_verified=False,analysis_ok=False,stage='INPUT',chain_simulated=False)
    try:
        with tempfile.TemporaryDirectory(dir=out) as td:
            tmp=Path(td);inp=a.input.resolve();pmx,name=skirt_io.load(inp,tmp,a.select)
            report.update(input_sha256=sha_file(inp),pmx_sha256=sha_file(pmx),member=name)
            report['stage']='SOURCE';template=template_path(a.template);src=out/'source';src.mkdir()
            data=skirt_source.run(template,pmx,src,set(a.exclude))
            report.update(source_strands=len(data['strands']),supported_vertices=data['skirt_vertices'],allowed_pairs=data['allowed_pairs'])
            if a.mode!='source':
                report['stage']='CHAIN48';import skirt_chain
                cd=out/'chain';cd.mkdir();gc.collect()
                result=skirt_chain.run(template,cd,allowed_pairs=set(map(tuple,data['allowed_pairs'])))
                report['chain']={k:result.get(k) for k in ('links_created','collisions_created','capsules_created','readback_ok')}
                must(result['readback_ok'],'实验链回读失败')
            if a.mode=='full':
                report['stage']='POSE';import skirt_pose
                pd=out/'pose';pd.mkdir();gc.collect();pose=skirt_pose.run(template,pmx,pd)
                first,last=pose['before'],pose['after'] or pose['before'];must(first,'没有可检测的腿部或裙摆面')
                worse=assess(first,last)
                report.update(pose_status=pose['status'],poses=len(first['poses']),pairs_before=first['total_pairs'],
                              pairs_after=last['total_pairs'] if pose['after'] else None,worse_poses=worse,residual=last['total_pairs']>0)
                if pose.get('delta_file'):
                    must(not worse and first['total_pairs']>last['total_pairs'],'有姿态恶化或无改善，拒绝导出')
                    report['stage']='REPLAY';delta=json.loads((pd/'pose_delta.json').read_bytes())
                    dst=tmp/'geometry_only.pmx';info=skirt_io.patch_positions(pmx,delta,dst)
                    replay=out/'replay';replay.mkdir();gc.collect();check=skirt_pose.run(template,dst,replay,search=False)
                    observed=check['before'];assess(last,observed)
                    must(all(v['pairs']==observed['poses'][k]['pairs'] for k,v in last['poses'].items()),'差分写回后姿态未复现，拒绝导出')
                    report['geometry_replay']=info;info['exported']=a.export_pmx
                    if a.export_pmx:
                        with (out/dst.name).open('xb') as f:f.write(dst.read_bytes())
                        must(sha_file(out/dst.name)==info['sha256'],'导出校验失败')
            must(sha_file(inp)==report['input_sha256'],'运行期间输入变更')
            report.update(stage='ANALYZED',analysis_ok=True)
    except Exception as e:
        report['error']=str(e) or type(e).__name__
    report['artifacts']={f.relative_to(out).as_posix():sha_file(f) for f in sorted(out.rglob('*')) if f.is_file()}
    dump(out/'skirt_report.json',report);print(json.dumps({k:v for k,v in report.items() if k!='artifacts'},ensure_ascii=False))
    return 0 if report['analysis_ok'] else 3

if __name__=='__main__':sys.exit(main())
