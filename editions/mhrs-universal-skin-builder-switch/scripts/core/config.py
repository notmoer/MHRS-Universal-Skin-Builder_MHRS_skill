"""Config validation and merge: explicit CLI > user JSON > defaults."""
import copy, json, re
from pathlib import Path
DEFAULTS = {
  'target': {'game':'MHRS','platform':'NSW','gender':'female','slot':'pl279'},
  'input': {'format':'auto','detect_main_model':True,'allow_external_paths':False},
  'rig': {'mapping':'semantic_spatial','preserve_fingers':True,'weight_slots':8,'max_nonzero':6},
  'fit': {'mode':'balanced','preserve_face':True,'width':1.0},
  'relax': {'cut':1.15,'power':1.2,'iterations':18,'projection':6,'garment':'auto'},
  'physics': {'mode':'stable','preserve_source_chains':False,'require_physics':False,'allow_silent_fallback':False},
  'materials': {'detect_pbr':True,'unique_namespace':True,'prefer_explicit_references':True},
  'quality': {'preset':'balanced','auto_lod':False,'auto_decimate':'if_needed'},
  'validation': {'check_physics':True,'check_motion':True,'check_pak':True,'block_on_failure':True},
  'output': {'pak':True,'zip':True,'preview':True,'report':True,'auto_install':False},
}
ALLOWED_KEYS = {k:set(v) for k,v in DEFAULTS.items()}
ENUMS = {
 'fit': {'mode': {'original','compatible','balanced','custom'}},
 'relax': {'garment':{'auto','off','on'}},
 'physics': {'mode': {'native','template','hybrid','stable'}, 'require_physics': {'auto','true','false',True,False}},
 'quality': {'preset': {'ultra','high','balanced','low','custom'}, 'auto_decimate': {'if_needed','never','always'}},
 'validation': {'check_physics':{True,False}, 'check_motion':{True,False}, 'check_pak':{True,False}, 'block_on_failure':{True,False}},
 'target': {'game':{'MHRS'}, 'platform':{'NSW'}, 'gender':{'female'}, 'slot':{'pl279'}},
}

def _merge(base, over):
    if over is None: return copy.deepcopy(base)
    if not isinstance(over, dict): raise ValueError('config must be object')
    out=copy.deepcopy(base)
    for k,v in over.items():
        if k not in out: raise ValueError('unknown config section: %s' % k)
        if not isinstance(v,dict): raise ValueError('section must be object: %s' % k)
        for kk,vv in v.items():
            if kk not in out[k]: raise ValueError('unknown config key: %s.%s' % (k,kk))
            _validate_key(k,kk,vv); out[k][kk]=copy.deepcopy(vv)
    return out

def _validate_key(sec,key,val):
    ranges={'width':(.8,1.2),'cut':(.1,5.),'power':(.5,3.),'iterations':(1,80),'projection':(0,24)}
    if key in ranges:
        lo,hi=ranges[key]
        if type(val) not in (int,float) or not lo<=val<=hi or (key in ('iterations','projection') and type(val)!=int):
            raise ValueError('invalid %s.%s (range %s..%s)'%(sec,key,lo,hi))
    rules=ENUMS.get(sec,{})
    if key in rules and val not in rules[key]: raise ValueError('invalid %s.%s=%r' % (sec,key,val))
    if key in ('weight_slots','max_nonzero') and (not isinstance(val,int) or isinstance(val,bool)): raise ValueError('%s must be int' % key)
    if sec=='rig' and key=='weight_slots' and val!=8: raise ValueError('weight_slots fixed at 8 in this build')
    if sec=='rig' and key=='max_nonzero' and not (1<=val<=8): raise ValueError('max_nonzero out of range')
    if key in ('detect_main_model','allow_external_paths','preserve_fingers','preserve_face','preserve_source_chains','allow_silent_fallback','detect_pbr','unique_namespace','prefer_explicit_references','auto_lod','pak','zip','preview','report','auto_install'):
        if not isinstance(val,bool): raise ValueError('%s must be bool' % key)
    if sec=='input' and key=='allow_external_paths' and val: raise ValueError('external paths are not allowed')
    if sec=='output' and key=='auto_install' and val: raise ValueError('auto_install is not allowed')
    if sec=='physics' and key=='mode' and val=='stable' and str(CURRENT_CLI.get('require_physics',''))=='true': raise ValueError('stable physics forbidden when --require-physics')
CURRENT_CLI={}

def load_config(path=None, cli_require=None, cli_physics=None, cli_quality=None, cli_fit=None, relax=None):
    global CURRENT_CLI
    CURRENT_CLI={'require_physics': 'true' if cli_require else ''}
    user={}
    if path:
        user=json.loads(Path(path).read_text(encoding='utf-8'))
    cfg=_merge(DEFAULTS,user)
    if relax: cfg=_merge(cfg,{'relax':{k:v for k,v in relax.items() if v is not None}})
    if cli_physics: _validate_key('physics','mode',cli_physics); cfg['physics']['mode']=cli_physics
    if cli_require: cfg['physics']['require_physics']='true'
    if cli_physics=='stable' and cli_require: raise ValueError('stable physics forbidden when --require-physics')
    if cli_quality: _validate_key('quality','preset',cli_quality); cfg['quality']['preset']=cli_quality
    if cli_fit: _validate_key('fit','mode',cli_fit); cfg['fit']['mode']=cli_fit
    if not cfg['fit']['preserve_face']:raise ValueError('preserve_face must be true')
    if cfg['fit']['mode']!='custom' and cfg['fit']['width']!=1.:raise ValueError('width requires custom fit')
    if cfg['fit']['mode']=='custom' and 'width' not in user.get('fit',{}):raise ValueError('custom fit requires fit.width')
    return cfg
