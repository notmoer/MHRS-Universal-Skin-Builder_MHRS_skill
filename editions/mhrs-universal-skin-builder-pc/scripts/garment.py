"""Connected garment attachments and limited, support-preserving strain reduction."""
import re
import unicodedata
import numpy as np


def islands(n,a,b):
    label=np.arange(n)
    while True:
        x,y=label[a],label[b]; changed=x!=y
        if not changed.any(): break
        x,y=x[changed],y[changed]
        np.minimum.at(label,np.maximum(x,y),np.minimum(x,y))
        while np.any(label!=label[label]): label=label[label]
    return np.unique(label,return_inverse=True)[1].reshape(-1)


_SKIN=re.compile(r'指甲|趾甲|爪|皮膚|皮肤|肌|眼|睫|眉|牙|嘴|舌|頭髪|髪|头发|髮|ネイル|(?:finger|toe)?nails?|skin|hair|eyelash|eyebrow|teeth|scalp')
_WEAR=re.compile(r'服|衣|铠甲|鎧甲|護甲|护甲|甲胄|装甲|盔甲|胸甲|肩甲|腿甲|装飾|飾り|饰|裙|靴|褲|裤|襪|袜|手套|手袋|披风|披風|斗篷|围巾|圍巾|ベルト|スカート|マント|ズボン|タイツ|グローブ|ブーツ|マフラー|コート|ジャケット|シャツ|ソックス|ストッキング|(?<![a-z])(?:cloth(?:ing|es)?|garments?|outfit|costume|jacket|dress|skirt|coat|belt|accessor(?:y|ies)|armou?r|boots?|pants|trousers|shorts|gloves?|cape|cloak|scarf|scarves|stockings?|socks?|tights|sleeves?|shirts?|hoodie|shoes?)(?![a-z])')

_FABRIC=re.compile(r'雪纺|雪紡|织锦|織錦|荷叶边|荷葉邊|丝绒|絲絨|天鹅绒|棉\s*/|缎\s*/|亚麻|绸缎|蕾丝|薄纱|雪领|下摆|流苏|褶边|围腰|绶带|花边|花邊|围裙|蝴蝶结|皮革|针织')

def cloth_mask(data,expanded=False):
    counts=[];flags=[]
    for item in data['materials']:
        counts.append(item['face_vertex_count']//3)
        tag=unicodedata.normalize('NFKC',item['name']+' '+item.get('en_name',''))
        tag=re.sub(r'(?<=[a-z])(?=[A-Z])',' ',tag).casefold()
        sleeve=re.search(r'袖|カフス|スリーブ|(?<![a-z])(?:cuffs?|wristbands?|(?:long|short|puff)sleeves?)(?![a-z])',tag)
        collar=re.search(r'立领|领座|翻领|衣领|立領|領座|翻領|内衬|內襯|襟|(?<![a-z])(?:collars?|lapels?|lining)(?![a-z])',tag)
        extra=expanded and re.search(r'下装|下裝|上装|上裝|鞋|靴下|パンツ|くつ|サンダル|(?<![a-z])(?:footwear|heels?|sandals?|sneakers?|leggings?|bottoms?|trunks?|outerwear)(?![a-z])',tag)
        flags.append(not _SKIN.search(tag) and '发丝' not in tag and bool(_WEAR.search(tag) or _FABRIC.search(tag) or sleeve or collar or extra))
    return np.repeat(flags,counts)


def hosiery_mask(data):
    flags=[]
    for item in data['materials']:
        label=unicodedata.normalize('NFKC',item['name']+' '+item.get('en_name','')).casefold()
        flags.append(bool(re.search(r'袜|襪|靴下|タイツ|ソックス|ストッキング|stockings?|socks?|hosiery|tights',label)))
    return cloth_mask(data) & np.repeat(flags,[m['face_vertex_count']//3 for m in data['materials']])


def stabilize_band(W,xyz,f,keys,sk,mask,eligible,report):
    """Fade pelvis spill only along an isolated high-density upper stocking band."""
    report['hosiery_adjusted']=0
    if 'Waist_00' not in keys or not np.any(mask):return
    zone=eligible.copy();zone[f[~mask]]=False
    faces=f[mask];u=faces.ravel();v=faces[:,[1,2,0]].ravel()
    pelvis=keys.index('Waist_00'); dom=W.argmax(1)
    for side in 'LR':
        thigh=side+'_Leg_00';knee=side+'_Leg_01'
        if thigh not in keys or knee not in sk.idx:continue
        k=keys.index(thigh); origin=sk.bind[sk.idx[thigh],:3,3]
        axis=sk.bind[sk.idx[knee],:3,3]-origin;span=np.linalg.norm(axis)
        if span<1e-8:continue
        t=((xyz-origin)@axis)/(span*span)
        radial=np.linalg.norm(xyz-origin-t[:,None]*axis,axis=1)
        valid=zone & (dom==k) & (W[:,k]>=.55) & (W[:,k]+W[:,pelvis]>.99999) & (radial<.42*span)
        valid &= (t>.22)&(t<.90)
        edges=valid[u]&valid[v];length=np.linalg.norm(xyz[u]-xyz[v],axis=1)
        short=edges&(length>0)&(length<span*.005)&(np.abs(W[u,pelvis]-W[v,pelvis])>0)
        if not short.any():continue
        # Restrict correction to connected bands with evidence of a discontinuity.
        labels=islands(len(W),u[edges],v[edges]); valid &= np.isin(labels,labels[u[short]])
        fade=np.clip((t[valid]-.22)/.23,0,1);amt=W[valid,pelvis]*fade*fade*(3-2*fade)
        W[valid,k]+=amt;W[valid,pelvis]-=amt
        report['hosiery_adjusted']+=int((amt>0).sum())


def attach(W,xyz,f,a,b,keys,sk,mask,report):
    # A shared seam must agree across all materials. Never freeze fingers, skin,
    # or a continuous garment spanning a limb. Use template-relative dimensions.
    if len(mask)!=len(f): raise ValueError('garment face count mismatch')
    eligible=np.zeros(len(W),bool);eligible[f[mask]]=True;eligible[f[~mask]]=False
    group=islands(len(W),a,b); order=np.argsort(group,kind='stable')
    span=np.linalg.norm(sk.bind[sk.idx['L_Leg_00'],:3,3]-sk.bind[sk.idx['L_Leg_01'],:3,3])
    changed=0;frozen=0; rows=[]
    for s in np.split(order,np.flatnonzero(np.diff(group[order]))+1):
        if len(s)<3 or not eligible[s].all() or np.ptp(xyz[s],axis=0).max()>.75*span: continue
        mean=W[s].mean(0); k=mean.argmax()
        if mean[k]<.43 or mean[k]>.99999 or any('Finger' in keys[u] for u in np.flatnonzero(mean)):continue
        if any(mean[i]>.12 and mean[j]>.12 for i,name in enumerate(keys) if name.startswith('L_') for j,other in enumerate(keys) if other.startswith('R_')):continue
        # A short sleeve / boot can still bridge an elbow or knee. Don't rigidify
        # pieces covering both sides of a hinge with strong weights at both ends.
        if any(min(mean[i],mean[j])>.20 for i,name in enumerate(keys) if name.endswith(('Leg_00','Arm_01')) for j,other in enumerate(keys) if other==name[:-1]+str(int(name[-1])+1)):continue
        rows.append({'bone':keys[k],'vertices':len(s),'confidence':round(float(mean[k]),4)})
        W[s]=0;W[s,k]=1;changed+=len(s);frozen+=1
    report.update(rigid_pieces=frozen,rigid_welded_vertices=changed,attachments=rows)
    return eligible


def dense_support(W,xyz,a,b,keys,eligible,report,amount):
    """Reduce high-frequency trunk spill on dense, isolated flowing panels."""
    trunk=[i for i,n in enumerate(keys) if n in ('Waist_00','Spine_00','Spine_01')]
    if not trunk:return
    group=islands(len(W),a,b);order=np.argsort(group,kind='stable');changes=0;parts=0
    # Do not propagate through a shared body seam or across a hinge.
    for s in np.split(order,np.flatnonzero(np.diff(group[order]))+1):
        if len(s)<12 or not eligible[s].all():continue
        X=W[s][:,trunk];support=X.sum(1)
        if support.min()<.99999 or not np.any(X.max(1)<.99999):continue
        mean=X.mean(0);primary=mean.argmax()
        if mean[primary]<.47 or np.ptp(xyz[s,1])>1.25:continue
        # Retain the per-vertex variation and blend only the local island.
        # Preserve the original spine profile on panels spanning upper torso.
        strength=amount if xyz[s,1].max()<.21 else min(.55,amount)
        if xyz[s,1].min()<.03 and xyz[s,1].max()>.25:continue
        # On one-sided hanging panels the weak, near-constant spine blend
        # also shears the surface on every turn. Bias the common support
        # toward the existing dominant joint, without removing the gradient.
        if mean[primary]>=.60 and strength>.90:
            mean=mean**2.5;mean/=mean.sum()
        W[np.ix_(s,trunk)]=X*(1-strength)+mean*strength;changes+=len(s);parts+=1
    report.update(dense_panels=parts,dense_vertices=changes,dense_blend=amount)

def project(W,xyz,a,b,mats,eligible,steps,report):
    # Minimise cubic relative edge strain across FK poses. Project each gradient
    # onto the simplex tangent of *existing* influences, then apply a trust bound.
    moving=eligible & ((W>0).sum(1)>1)
    selected=moving[a]|moving[b]; a,b=a[selected],b[selected]
    if not len(a) or not steps:return
    length=np.linalg.norm(xyz[a]-xyz[b],axis=1)
    base=W.copy(); support=(W>0)&moving[:,None];active=np.flatnonzero(support.any(0))
    if not len(active):return
    X=W[:,active].copy(); S=support[:,active]; initial=X.copy()
    used=np.flatnonzero(W.any(0)); full=np.column_stack([xyz,np.ones(len(xyz))]); deg=np.maximum(1,S.sum(1))
    for it in range(steps):
        grad=np.zeros_like(X); D=np.zeros(len(X))
        for mat in mats:
            dest=np.einsum('ijk,ik->ij',(W[:,used]@mat[used].reshape(len(used),12)).reshape(-1,3,4),full)
            d=dest[a]-dest[b];new=np.maximum(np.linalg.norm(d,axis=1),1e-10)
            err=new/length-1.; r=d/new[:,None]; tw=abs(err)
            for ix,sign in ((a,1),(b,-1)):
                ind=np.flatnonzero(moving[ix])
                for start in range(0,len(ind),4096):
                    sl=ind[start:start+4096];i=ix[sl]
                    J=np.einsum('nij,nj->ni',(np.einsum('ni,kij->nkj',r[sl],mat[active])),full[i])*(sign/length[sl,None])
                    J=(J-((J*S[i]).sum(1)/deg[i])[:,None])*S[i]
                    np.add.at(grad,i,J*(tw[sl]*err[sl])[:,None]);np.add.at(D,i,tw[sl]*(J*J).sum(1))
        X-=.42*(grad+.025*(X-initial))/(D+.025)[:,None]
        X=np.maximum(X,0); den=X[moving].sum(1,keepdims=True)
        if np.any(den<=0):raise ValueError('invalid projected weights')
        X[moving]/=den
        delta=X-initial; X=initial+delta*np.minimum(1.,.25/np.maximum(abs(delta).max(1,keepdims=True),1e-9))
        W[:,active]=X
    report.update(projected_vertices=int((abs(W-base).max(1)>.5/255).sum()),projection_max_delta=float(abs(W-base).max()))
