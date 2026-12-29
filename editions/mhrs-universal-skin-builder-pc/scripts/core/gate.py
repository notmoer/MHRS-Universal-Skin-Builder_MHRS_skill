"""Publication gate: offline mandatory checks must pass before any installable output moves."""
import json, os
from pathlib import Path
STATUS = ['INSPECT','IMPORT','NORMALIZE','MAP','FIT','PHYSICS','MATERIAL','MESH','STAGE','READBACK','MOTION','PREVIEW','VERIFY','PUBLISH']

def evaluate(status):
    errors=[]; warnings=[]
    required=['structure_status','skin_status','material_status','physics_status','motion_status','preview_status']
    for k in required:
        if k=='physics_status' and status.get(k)=='NOT_APPLICABLE' and status.get('physics_mode')=='stable' and not status.get('require_physics'): continue
        if status.get(k)!='PASS': errors.append('%s=%s' % (k,status.get(k)))
    if status.get('require_physics') and status.get('physics_status')!='PASS': errors.append('physics required but %s' % status.get('physics_status'))
    if status.get('motion_status') not in ('PASS','NOT_APPLICABLE'): errors.append('motion not verified')
    if status.get('runtime') not in ('UNVERIFIED','PASS'): errors.append('runtime invalid')
    if status.get('deformation_pass') is False: errors.append('deformation_pass=false')
    ok=not errors
    return {'ok':ok,'publishable':ok and status.get('runtime') in ('UNVERIFIED','PASS'),
            'runtime':status.get('runtime','UNVERIFIED'),'errors':errors,'warnings':warnings,
            'statuses':status}

def publish(staging_installable, release_dir, status):
    """Only move installable artifacts when all mandatory checks passed; never delete old release."""
    import shutil
    from datetime import datetime
    ev=evaluate(status)
    if not ev['publishable']:
        return ev|{'published':False,'reason':'publication gate failed'}
    release=Path(release_dir); release.mkdir(parents=True,exist_ok=True)
    dest=release/('published_'+datetime.now().strftime('%Y%m%d_%H%M%S'))
    dest.mkdir(parents=True,exist_ok=False)
    for src in Path(staging_installable).iterdir():
        if src.is_file(): shutil.copy2(src,dest/src.name)
    ev.update({'published':True,'destination':str(dest)})
    return ev
