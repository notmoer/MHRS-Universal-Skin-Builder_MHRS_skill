#!/usr/bin/env python3
"""MHRS Universal Skin Builder: offline production and diagnostics."""
import argparse
import json
import math
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'scripts'))
from core.archive import inspect_zip, extract_zip_safe
from core.ir import from_pmx, validate_ir, write_ir
from core.hashutil import hash_tree, sha_file
from check_reports import load

def select_pmx(root):
    import numpy as np
    try: import pmx_parse
    except Exception: pmx_parse=None
    cands=[]
    for p in sorted(root.rglob('*.pmx')):
        try:
            if p.is_symlink() or not p.resolve().is_relative_to(root.resolve()): raise ValueError('unsafe model path')
            # light prefilter then real parse
            if pmx_parse:
                d,_=pmx_parse.parse(str(p))
                v=len(d['positions'])//3; f=len(d['faces'])//3; bones=len(d['bones'])
                score=max(0,v)*max(0,bones)/1e6 + f*0.001
                cands.append({'path':str(p),'rel':p.relative_to(root).as_posix(),'vertices':v,'triangles':f,'bones':bones,'score':round(float(score),3)})
        except Exception as e: cands.append({'path':str(p),'rel':p.relative_to(root).as_posix(),'error':str(e)})
    cands.sort(key=lambda x:x.get('score',-1),reverse=True)
    return cands


def inspect_main():
    ap=argparse.ArgumentParser(); ap.add_argument('--input',required=True); ap.add_argument('--select'); ap.add_argument('--json'); a=ap.parse_args()
    inp=Path(a.input); workdir=None
    if not inp.exists(): print(json.dumps({'ok':False,'issues':['input not found']})); return 2
    if inp.suffix.lower()=='.zip':
        zr=inspect_zip(inp)
        if not zr['ok']:
            print(json.dumps({'ok':False,'issues':zr['issues']},ensure_ascii=False)); return 2
        import tempfile
        temp=tempfile.TemporaryDirectory(); app=Path(temp.name); extract_zip_safe(inp,app); workdir=app
    elif inp.is_dir(): workdir=inp
    else: workdir=inp.parent
    cands=select_pmx(workdir) if workdir else []
    if inp.is_file() and inp.suffix.lower()!='.zip': cands=[c for c in cands if Path(c['path']).resolve()==inp.resolve()]
    selected=None
    if a.select:
        for c in cands:
            if c.get('rel')==a.select: selected=c
        if not selected: print(json.dumps({'ok':False,'issues':['--select not found'],'candidates':cands},ensure_ascii=False)); return 2
    elif len(cands)==1: selected=cands[0]
    elif len(cands)>1:
        top=cands[0].get('score',0); second=cands[1].get('score',0)
        if top>0 and top>=second*2: selected=cands[0]
        else:
            if not a.json: print(json.dumps({'ok':False,'need_selection':True,'candidates':cands,'issues':['multiple candidate PMX; choose with --select']},ensure_ascii=False)); return 2
    if not selected:
        out={'ok':False,'issues':['no supported model found (only PMX implemented; other formats BLOCKED)'],'candidates':cands}
    else:
        p=Path(selected['path']); ir=from_pmx(p); issues=validate_ir(ir)
        out={'ok':not issues,'selected':selected,'issues':issues,'capabilities':ir['capabilities'],'unsupported_features':ir['unsupported_features']}
        if a.json:
            jp=Path(a.json); jp.parent.mkdir(parents=True,exist_ok=True); jp.write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
            irout=jp.parent/'model_ir'; write_ir(ir,irout)
    print(json.dumps(out,ensure_ascii=False)); return 0 if out['ok'] else (2 if out.get('need_selection') else 1)


REQUIRED=['f_wst279.mesh.2109148288','f_wst279.mdf2.23','f_wst279.chain.48']
def validate_template(src):
    issues=[]; src=Path(src)
    if not src.is_dir(): return {'ok':False,'issues':['template directory missing']}
    hashes=hash_tree(src)
    for f in REQUIRED:
        if f not in hashes: issues.append('missing required template file: '+f)
    import mesh_v4
    if 'f_wst279.mesh.2109148288' in hashes:
        try:
            m=mesh_v4.V4Mesh((src/'f_wst279.mesh.2109148288').read_bytes())
            from geometry import validate
            validate(m)
        except Exception as e: issues.append('mesh parse: %s'%e)
    return {'ok':not issues,'issues':issues,'files':hashes,'kind':'reference','slot':'pl279','platform':'NSW','gender':'female'}


def template_main():
    ap=argparse.ArgumentParser(); ap.add_argument('--source',required=True); ap.add_argument('--out',required=True); ap.add_argument('--kind',default='reference'); ap.add_argument('--validate',action='store_true'); a=ap.parse_args()
    a.source=Path(a.source).expanduser().resolve()
    rep=validate_template(a.source)
    out=Path(a.out); out.mkdir(parents=True,exist_ok=True)
    with (out/'manifest.json').open('x',encoding='utf-8') as f:
        json.dump({'source':str(a.source),'kind':a.kind,'report':rep},f,ensure_ascii=False,indent=2)
    print(json.dumps({'ok':rep['ok'],'issues':rep['issues'],'manifest':str(out/'manifest.json')},ensure_ascii=False))
    return 0 if rep['ok'] else 1


def check(pipeline, verified, both=False, *, allow_skipped=False):
    from diagnose import POSES
    diag=verified['diagnostics']
    if not (pipeline['ok'] and pipeline['stage']=='PUBLISH' and pipeline['publishable'] and
            verified['ok'] and verified['gate']['publishable'] and
            pipeline['platform']==verified['platform'] and set(diag['poses'])==set(POSES) and
            all(v['ok'] for v in diag['poses'].values())):
        raise ValueError('模型或姿态未通过')
    rows=diag.get('leg_seams',{})
    groups=pipeline['rig'].get('leg_seams',[])
    if allow_skipped and pipeline.get('leg_review',{}).get('status')=='SKIPPED':
        if diag.get('leg_review')!=pipeline['leg_review']:raise ValueError('接缝跳过记录不一致')
        if not groups and not rows:return {}
    if not groups or len(rows)!=len(groups):raise ValueError('没有完整接缝证据')
    result={}
    for i,group in enumerate(groups):
        side=group['side'];key=side+str(i);row=rows[key];values=row['max_mm']
        if not (side in ('L','R') and row['ok'] and row['pairs']==len(group['pairs'])>=8 and
                row['min_support']==255 and set(values)==set(POSES)|{'stance'} and
                all(math.isfinite(x) and 0<=x<=.1 for x in values.values())):
            raise ValueError('接缝证据异常：'+key)
        result[key]=dict(pairs=row['pairs'],worst_mm=max(values.values()),recovered=group['recovered'])
    if both and {k[0] for k in result}!={'L','R'}:raise ValueError('缺少另一侧证据')
    return result


def legs_main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('root',type=Path);ap.add_argument('--both',action='store_true');a=ap.parse_args()
    try:
        def read_report(name):return load(a.root,name)
        p=read_report('pipeline_report.json');v=read_report('verification.json');m=read_report('candidate/manifest.json')
        if m['source_sha256']!=p['input']['sha256'] or m.get('leg_seams')!=p['rig'].get('leg_seams'):
            raise ValueError('不同源模型或接缝记录')
        skipped=p.get('leg_review',{}).get('status')=='SKIPPED'
        if skipped and m.get('leg_review')!=p['leg_review']:raise ValueError('清单中的接缝跳过记录不一致')
        result=check(p,v,a.both and not skipped,allow_skipped=skipped)
        if (a.root/'recheck.json').is_file():
            r=read_report('recheck.json')
            if check(p,r,a.both and not skipped,allow_skipped=skipped)!=result or r['pak_sha256']!=v['pak_sha256'] or r['zip_sha256']!=v['zip_sha256']:
                raise ValueError('独立复验不一致')
        if skipped:
            print(json.dumps(dict(status='SKIPPED',rings=result,reason=p['leg_review']['reason'],runtime='UNVERIFIED'),ensure_ascii=False));return 2
        print(json.dumps(dict(status='OFFLINE_PASS',rings=result,runtime='UNVERIFIED')));return 0
    except (KeyError,ValueError,TypeError,OSError,AttributeError,OverflowError) as exc:
        print(json.dumps(dict(status='REVIEW_REQUIRED',reason=str(exc)),ensure_ascii=False));return 2


STAGES = {'CONFIG','TEMPLATE','INPUT','DECIMATE','RIG','PHYSICS','MATERIAL','BLENDER',
          'SEARCH','BUILD','VERIFY','PREVIEW','BUNDLE','PUBLISH','AWAIT_CHOICE','AWAIT_SEAM_CHOICE','WAIT_BLEND'}


def summarize(root):
    report = load(root,'pipeline_report.json')
    if not report:
        raise ValueError('missing report')
    history = load(root,'repair_report.json')
    stage = report.get('stage')
    choice = report.get('choice')
    version = (ROOT/'VERSION').read_text(encoding='utf-8').strip()
    return dict(platform='NSW',version=version, python='%d.%d'%sys.version_info[:2],
                stage=stage if isinstance(stage,str) and stage in STAGES else 'UNKNOWN',
                choice=choice if type(choice) is int and choice in (1,2,3) else None,
                publishable=report.get('publishable') is True,
                failed_counts=[len(t['failures']) if isinstance(t.get('failures'),list) else None
                               for t in history.get('attempts',[])[:32] if isinstance(t,dict)])


def bug_main():
    ap=argparse.ArgumentParser();ap.add_argument('root',type=Path);args=ap.parse_args()
    try: print(json.dumps(summarize(args.root),indent=2))
    except (ValueError,TypeError,KeyError,AttributeError,OSError,RecursionError):
        ap.exit(2,'Missing or invalid reports. Use the original build output directory.\n')

def main():
    commands = {
        'build': 'run_pipeline', 'verify': 'verify_output', 'skirt': 'run_skirt',
        'doctor': 'doctor', 'reports': 'check_reports', 'template': template_main,
        'inspect': inspect_main, 'legs': legs_main, 'bug': bug_main, 'regress': 'release_guard',
    }
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('command', choices=commands, help='Use COMMAND --help for options.')
    parser.add_argument('--version', action='version', version=(ROOT/'VERSION').read_text(encoding='utf-8').strip())
    command = parser.parse_args(sys.argv[1:2]).command
    target = commands[command]
    if isinstance(target, str):
        from importlib import import_module
        target = import_module(target).main
    original = sys.argv
    try:
        sys.argv = [original[0] + ' ' + command, *original[2:]]
        return target()
    finally:
        sys.argv = original


if __name__ == '__main__':
    raise SystemExit(main())
