from pathlib import Path as P
import json,sys,subprocess
here=P(__file__).resolve().parent
sys.path.insert(0,str(here.parent/'scripts'))
if not __debug__:raise RuntimeError('禁止关闭断言')
import numpy as np,verify_output as vo,mesh_v4,diagnose,skirt_pose as sp,run_pipeline as b,rig
def load(p):return json.loads(P(p).read_bytes())
for fn in ['verified.json','build2/verification.json']:
 r=load(fn);assert r['ok'] and r['gate']['publishable'] and len(r['diagnostics']['poses'])==11 and all(t['ok'] for t in r['diagnostics']['poses'].values())
assert load('build2/pipeline_report.json')['ok']
p=P('build2/candidate');manifest=load(p/'manifest.json');m=mesh_v4.V4Mesh(vo.containers(next(p.glob('*.pak')),next(p.glob('*.zip')),manifest)[vo.MESH]);s=diagnose._Rig(m);sk=m.streams[4];xyz=m.streams[0].view('<f4').reshape(-1,3);idx=np.load(p/'source_map.npz');ids=idx['vertices'];locked=np.load('mask.npz')['locked'];mask=np.isin(ids,locked);assert len(np.unique(ids[mask]))==len(locked) and (sk[mask,8]==255).all() and (sk[mask,0]==m.skin_bone_names.index('Head_00')).all()
active=load(p/'physics_report.json');legs=load('source_audit.json')['legs'];ratios={side:[v['ratio'],v['lower_ratio']] for side,v in legs.items()}
def lua(x):
 if isinstance(x,dict):return '{'+','.join(k+'='+lua(v) for k,v in x.items())+'}'
 if isinstance(x,list):return '{'+','.join(lua(v) for v in x)+'}'
 if isinstance(x,str):return json.dumps(x)
 return '%.9g'%x
def vec(x):return dict(zip('xyz',map(float,x)))
def basis(W):
 def pt(n):return W[s.idx[n],:3,3]
 def norm(x):return x/np.linalg.norm(x)
 origin=pt('Waist_00');x=norm(pt('L_Leg_00')-pt('R_Leg_00'));z=norm(np.cross(x,pt('Spine_00')-origin));return origin,np.stack([x,np.cross(z,x),z],1)
o,axes=basis(s.bind);samples=[]
for i in s.order:
 n=s.names[i]
 for kind in ('hair','skirt'):
  if n not in active['active'][kind]['bones']:continue
  q=next(q for q in active['chains'] if n in q['bones']);depth=(q['bones'].index(n)+1)/len(q['bones']);row=dict(name=n,kind=kind,depth=depth,phase=.12*(q['id']%4))
  if kind=='hair':
   assert q['parent']=='Head_00'
   if n==q['bones'][0]:continue
  else:
   w=((sk[:,:8]==m.skin_bone_names.index(n))*sk[:,8:]).sum(1);v=(xyz[w>0]-o)@axes;w=w[w>0];center=np.average(v,0,weights=w);cloud=[]
   for subset in np.array_split(np.argsort(v[:,1]),min(len(v),6)):
    target=np.average(v[subset],0,weights=w[subset]);k=subset[np.linalg.norm(v[subset]-target,axis=1).argmin()];cloud.append(vec(v[k]))
   row.update(x=center[0],z=center[2],rest=vec((s.bind[i,:3,3]-o)@axes),cloud=cloud)
  samples.append(row)
assert all(any(q['kind']==part for q in samples) for part in ('hair','skirt'))
code=(here/'motion.in.lua').read_text().replace('__SAMPLES__',lua(samples)).replace('__RATIOS__',lua(ratios))
if load('profile.json')['name']!='Claude':code=code.replace('Claude 279','PMX 279').replace('cc10a36a1f',load('source_audit.json')['source_sha256'][:10]).replace('Claude','PMX')
P('Claude279Motion.lua').write_text(code)
required=set(q['name'] for q in samples)|{'Waist_00','Head_00','Spine_00'}|{side+'_Leg_0'+str(i) for side in 'LR' for i in range(3)}
poses={name:{n:vec(s.fk(pose)[0][s.idx[n],:3,3]) for n in required} for name,pose in diagnose.POSES.items()};P('poses.lua').write_text('return '+lua(poses))
print('hair tips',sum(x['kind']=='hair' for x in samples),'skirt samples',sum(len(x.get('cloud',[])) for x in samples))
subprocess.run(['luac5.4','-p','Claude279Motion.lua'],check=True)
for test in ['test.lua','test_runtime.lua']:subprocess.run(['lua5.4',str(here/test)],check=True)
_,d=b.select(P('source2/Claude.pmx').resolve(),P('.'),None,m.skin_bone_names,None);F=rig.convert(d,m);si,li,_=sp._select(d,m,*F[2:4]);T=np.array(d['faces']).reshape(-1,3);faces=np.concatenate([m.indices[md['ibs']:md['ibs']+md['ic']].astype(int).reshape(-1,3)+md['vbs'] for g in m.lods[0] for md in g['models']])[np.argsort(idx['faces'])];assert np.array_equal(np.sort(ids[faces],1),np.sort(T,1))
scene=diagnose._Scene([m],s);results={};tot=[0,0];shifts=load('offsets.json')
for name,pose in diagnose.POSES.items():
 trans=s.fk(pose)[1];pts=scene.lbs(trans);before=len(sp.pairs(pts[faces[si]],pts[faces[li]]))
 for n,x in shifts[name].items():trans[s.idx[n],:3,3]+=np.array(x)
 pts=scene.lbs(trans);after=len(sp.pairs(pts[faces[si]],pts[faces[li]]));results[name]=[before,after];tot[0]+=before;tot[1]+=after
print(results,tot);P('model_test.json').write_text(json.dumps(dict(locked=len(locked),vertex_copies=int(mask.sum()),poses=results,total=tot,runtime_verified=False),indent=2))
