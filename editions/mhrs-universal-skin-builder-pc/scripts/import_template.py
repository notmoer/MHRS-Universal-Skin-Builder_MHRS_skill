#!/usr/bin/env python3
"""Read-only template import/validation into W-managed manifest (no copying private assets)."""
import argparse, json, sys, shutil
from pathlib import Path
HERE=Path(__file__).resolve().parent; sys.path.insert(0,str(HERE))
from core.hashutil import hash_tree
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
    return {'ok':not issues,'issues':issues,'files':hashes,'kind':'reference','slot':'pl279','platform':'STM','gender':'female'}
def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--source',required=True); ap.add_argument('--out',required=True); ap.add_argument('--kind',default='reference'); ap.add_argument('--validate',action='store_true'); a=ap.parse_args()
    rep=validate_template(a.source)
    out=Path(a.out); out.mkdir(parents=True,exist_ok=True)
    (out/'manifest.json').write_text(json.dumps({'source':str(a.source),'kind':a.kind,'report':rep},ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'ok':rep['ok'],'issues':rep['issues'],'manifest':str(out/'manifest.json')},ensure_ascii=False))
    return 0 if rep['ok'] else 1
if __name__=='__main__': sys.exit(main())
