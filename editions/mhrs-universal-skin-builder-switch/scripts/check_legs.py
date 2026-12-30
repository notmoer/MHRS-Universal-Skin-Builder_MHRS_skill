"""Summarize the output of an independent verification; never changes it."""
import argparse
import json
import math
from pathlib import Path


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


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('root',type=Path);ap.add_argument('--both',action='store_true');a=ap.parse_args()
    try:
        def load(name):return json.loads((a.root/name).read_bytes())
        p=load('pipeline_report.json');v=load('verification.json');m=load('candidate/manifest.json')
        if m['source_sha256']!=p['input']['sha256'] or m.get('leg_seams')!=p['rig'].get('leg_seams'):
            raise ValueError('不同源模型或接缝记录')
        skipped=p.get('leg_review',{}).get('status')=='SKIPPED'
        if skipped and m.get('leg_review')!=p['leg_review']:raise ValueError('清单中的接缝跳过记录不一致')
        result=check(p,v,a.both and not skipped,allow_skipped=skipped)
        if (a.root/'recheck.json').is_file():
            r=load('recheck.json')
            if check(p,r,a.both and not skipped,allow_skipped=skipped)!=result or r['pak_sha256']!=v['pak_sha256'] or r['zip_sha256']!=v['zip_sha256']:
                raise ValueError('独立复验不一致')
        if skipped:
            print(json.dumps(dict(status='SKIPPED',rings=result,reason=p['leg_review']['reason'],runtime='UNVERIFIED'),ensure_ascii=False));return 2
        print(json.dumps(dict(status='OFFLINE_PASS',rings=result,runtime='UNVERIFIED')));return 0
    except (KeyError,ValueError,TypeError,OSError,AttributeError,OverflowError) as exc:
        print(json.dumps(dict(status='REVIEW_REQUIRED',reason=str(exc)),ensure_ascii=False));return 2


if __name__=='__main__':raise SystemExit(main())
