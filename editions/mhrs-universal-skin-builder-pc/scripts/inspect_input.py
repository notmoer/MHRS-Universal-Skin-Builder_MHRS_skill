#!/usr/bin/env python3
"""Inspect input archive/model without executing it; identify candidates; produce real ModelIR."""
import argparse, json, sys, zipfile
from pathlib import Path
HERE=Path(__file__).resolve().parent; sys.path.insert(0,str(HERE))
from core.archive import inspect_zip, extract_zip_safe
from core.ir import from_pmx, validate_ir, write_ir
from core.hashutil import sha_file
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
def main():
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
if __name__=='__main__': sys.exit(main())
