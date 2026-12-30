#!/usr/bin/env python3
"""Offline preflight. Never print personal paths or install dependencies."""
import argparse
import importlib
import json
from pathlib import Path
import shutil
import sys


def inspect(template=None):
    out=dict(platform='STM',texture_layout='BC7-linear',python=sys.version.split()[0],modules={},tools={'blender':bool(shutil.which('blender'))},
             core_imports='not tested',blocked=[],template='not tested',static=False,physics=False)
    if sys.version_info<(3,10):out['blocked'].append('Python>=3.10')
    for name,minimum in [('numpy',(1,24)),('PIL',(10,1)),('scipy',(1,10))]:
        try:
            m=importlib.import_module(name);version=m.__version__
            out['modules'][name]=version
            if tuple(map(int,version.split('.')[:2]))<minimum:out['blocked'].append(name+' too old')
        except Exception:
            out['modules'][name]=None;out['blocked'].append(name)
    if out['blocked']:return out
    try:
        for name in ('run_pipeline','surface','physics50','regions52','verify_output','manual50'):
            importlib.import_module(name)
        from verify_output import template_path, MESH
        from mesh_v4 import V4Mesh
        import geometry,physics50
        out['core_imports']='ok'
    except Exception as e:
        out['blocked'].append(name+':'+type(e).__name__);return out
    try:
        folder=template_path(template)
        ref=V4Mesh((folder/Path(MESH).name).read_bytes());geometry.validate(ref)
        out.update(static=True,template='base')
    except Exception as e:
        out['template']='missing' if '未找到' in str(e) else 'invalid';return out
    try:
        _,chains=physics50.load(ref,folder,'builtin')
        out.update(physics=True,template='full',groups=len(chains))
    except Exception:
        out['physical_resources']='missing or incompatible CHAIN/JCNS/mesh'
    return out


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--template');ap.add_argument('--json',type=Path)
    ap.add_argument('--require',choices=['code','static','physics','manual'],default='code');a=ap.parse_args()
    out=inspect(a.template)
    if a.require!='code' and not out['static']:out['blocked'].append('base template')
    if a.require in ('physics','manual') and not out['physics']:out['blocked'].append('physics template')
    if a.require=='manual' and not out['tools']['blender']:out['blocked'].append('Blender 4.0+')
    txt=json.dumps(out,ensure_ascii=False,indent=2)
    if a.json:
        with a.json.open('x',encoding='utf8') as f:f.write(txt+'\n')
    print(txt);return 2 if out['blocked'] else 0

if __name__=='__main__':sys.exit(main())
