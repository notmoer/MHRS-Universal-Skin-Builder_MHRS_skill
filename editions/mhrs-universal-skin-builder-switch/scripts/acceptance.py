#!/usr/bin/env python3
"""Self-generated positive/negative regression suite for the dev core; no private model copied."""
import argparse, json, sys, subprocess, tempfile, zipfile
from pathlib import Path
HERE=Path(__file__).resolve().parent; S=HERE.parent; sys.path.insert(0,HERE)
from core.config import load_config
from core.gate import evaluate
def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--work',required=True); ap.add_argument('--template',required=True); ap.add_argument('--source',required=True); ap.add_argument('--all',action='store_true'); ap.add_argument('--json'); a=ap.parse_args()
    checks={}; failures=[]
    def chk(name,cond,detail=None):
        checks[name]={'ok':bool(cond),'detail':detail}
        if not cond: failures.append(name)
    # gate: motion failure must not publish
    st={'structure_status':'PASS','skin_status':'PASS','material_status':'PASS','physics_status':'PASS','motion_status':'FAIL','preview_status':'PASS','runtime':'UNVERIFIED','deformation_pass':False}
    g=evaluate(st); chk('gate_rejects_motion_failure', not g['publishable'] and g['ok'] is False, g)
    st2={'structure_status':'PASS','skin_status':'PASS','material_status':'PASS','physics_status':'PASS','motion_status':'PASS','preview_status':'PASS','runtime':'UNVERIFIED'}
    chk('gate_allows_complete_unverified', evaluate(st2)['publishable'])
    # zip traversal
    with tempfile.TemporaryDirectory() as td:
        z=Path(td)/'bad.zip'
        with zipfile.ZipFile(z,'w') as zz: zz.writestr('../escape.txt','x')
        from core.archive import inspect_zip
        chk('zip_traversal_rejected', not inspect_zip(z)['ok'])
    # config and force stable contradiction
    try: load_config(None,True,'stable',None,None); ok=False
    except Exception: ok=True
    chk('stable_blocked_when_required',ok)
    from verify_output import safe_out
    root=safe_out(a.work); root.mkdir(parents=True,exist_ok=True)
    td=Path(tempfile.mkdtemp(dir=root,prefix='acceptance_'))
    cmd=[sys.executable,'-B',str(HERE/'run_pipeline.py'),'--input',a.source,'--template',a.template]
    r=subprocess.run(cmd+['--out',str(td/'dynamic'),'--require-physics','--physics','hybrid'],capture_output=True,text=True)
    chk('dynamic_not_silently_downgraded',r.returncode==3 and not (td/'dynamic/candidate').exists())
    if a.all:
        r=subprocess.run(cmd+['--choice','3','--out',str(td/'stable')],capture_output=True,text=True)
        chk('pmx_pipeline',r.returncode==0 and (td/'stable/candidate/Pl279Skin—switch.pak').is_file(),r.stdout[-800:])
        r=subprocess.run([sys.executable,'-B',str(HERE/'verify_output.py'),'--template',a.template,'--root',str(td/'stable')],capture_output=True,text=True)
        chk('readback',r.returncode==0,r.stdout[-800:])
    out={'ok':not failures,'checks':checks,'failures':failures,'runtime':'UNVERIFIED','root':str(td)}
    txt=json.dumps(out,ensure_ascii=False,indent=2)
    if a.json: Path(a.json).write_text(txt,encoding='utf-8')
    print(txt); return 0 if out['ok'] else 1
if __name__=='__main__': sys.exit(main())
