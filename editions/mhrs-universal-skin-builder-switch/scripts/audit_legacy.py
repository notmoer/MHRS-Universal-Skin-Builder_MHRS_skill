#!/usr/bin/env python3
import argparse, json, sys, zipfile
from pathlib import Path
HERE=Path(__file__).resolve().parent; sys.path.insert(0,str(HERE))
from core.legacy_parse import audit_legacy_pak_zip, parse_pak_v4
def pmx_inventory(p):
    import pmx_parse
    d,c=pmx_parse.parse(str(p))
    import numpy as np
    f=np.asarray(d['faces']).reshape(-1,3)
    return {'file':str(p),'vertices':len(d['positions'])//3,'triangles':len(f),'bones':len(d['bones']),'materials':len(d['materials']),'rigid_bodies':len(d.get('rigid_bodies',[])),'joints':len(d.get('joints',[])),'tri_over_uint16':int((f.max(1)>65535).sum()) if len(f) else 0,'parser_checks':c}
def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--pak'); ap.add_argument('--zip'); ap.add_argument('--pmx'); ap.add_argument('--json'); a=ap.parse_args()
    rep={'audit_ok':True,'sample_valid':None,'issues':[]}
    if a.pak and a.zip:
        try:
            r=audit_legacy_pak_zip(a.pak,a.zip); rep['pak']=r
            rep['issues']+=r.get('issues',[])+r['pak'].get('issues',[])
        except Exception as e: rep={'audit_ok':False,'sample_valid':None,'issues':['audit failed: %s'%e]}
    if a.pmx and Path(a.pmx).exists():
        try: rep['pmx']=pmx_inventory(a.pmx)
        except Exception as e: rep['pmx']={'error':str(e)}; rep['issues'].append('pmx parse: %s'%e)
    rep['sample_valid']=bool(rep['audit_ok'] and not rep['issues'])
    out=json.dumps(rep,ensure_ascii=False,indent=2)
    if a.json: Path(a.json).write_text(out,encoding='utf-8')
    print(out); return 0
if __name__=='__main__': sys.exit(main())
