"""Static, topology-aware fallback for short, joined outfits. No mesh edits."""
import re
import unicodedata
from collections import Counter
import numpy as np
import garment, seams, rig

def mixed_materials(materials):
    result=[]
    for item in materials:
        label=unicodedata.normalize('NFKC',item['name']+' '+item.get('en_name','')).casefold()
        result.append(bool(re.search(r'皮肤|皮膚|肌|skin|body',label) and
            re.search(r'装|裝|袜|襪|鞋|裙|服|靴|衣|靴下|sock|boot|shoe|uniform|cloth|skirt|outfit|stocking',label) and
            not re.search(r'眼|脸|顔|髪|发丝|face|hair|eye|睫|眉',label)))
    return np.array(result,dtype=bool)

def detect(data,p,mat,hot):
    f=np.asarray(data['faces']).reshape(-1,3)
    cloth=garment.cloth_mask(data,expanded=True)&np.isin(mat,hot)
    mixed=mixed_materials(data['materials'])[mat]&np.isin(mat,hot)
    a=f.ravel();b=f[:,[1,2,0]].ravel();length=np.linalg.norm(p[a]-p[b],axis=1)
    risk=(length>0)&(length<.005)&cloth.repeat(3)
    return dict(short_edges=int(risk.sum()),mixed_ids=np.unique(mat[mixed]).tolist(),
                wear_ids=np.unique(mat[cloth]).tolist(),eligible=bool(cloth.any() and risk.sum()>=24 and mixed.any()))

def rebuild(data,ref,sk,pos,norm,j,w,mat,scan,strength):
    ids=np.unique(j[w>0]);names=[ref.skin_bone_names[i] for i in ids]
    index={name:i for i,name in enumerate(names)}
    need={'Waist_00','Spine_00','Spine_01'}|{s+'_Leg_0'+str(i) for s in 'LR' for i in (0,1)}
    if not need<=set(index):return None
    source=np.zeros((len(pos),len(ids)));r,k=np.nonzero(w)
    np.add.at(source,(r,np.searchsorted(ids,j[r,k])),w[r,k]/255.)
    W=source.copy();f=np.asarray(data['faces']).reshape(-1,3)
    xyz,_,weld,_=seams.groups(pos.astype('<f4'),f,source,mat,norm)
    wf=weld[f];g=garment.islands(len(xyz),wf.ravel(),wf[:,[1,2,0]].ravel())[weld]
    kind=np.zeros(len(pos),np.int8);wear=np.isin(mat,scan['wear_ids']);mixed=np.isin(mat,scan['mixed_ids'])
    kind[f[wear]]=1;kind[f[mixed]]=2;kind[f[~(wear|mixed)]]=0
    order=np.argsort(g,kind='stable');islands=np.split(order,np.flatnonzero(np.diff(g[order]))+1)
    anchor=lambda n:sk.bind[sk.idx[n],:3,3]
    span=float(np.linalg.norm(anchor('L_Leg_00')-anchor('L_Leg_01')))
    if not .25<span<.75:return None
    y=pos[:,1];waist=anchor('Waist_00')[1];chest=anchor('Spine_01')[1]
    counts=Counter();mask=wear.copy();zone=np.zeros(len(pos),bool);trunk={'Waist_00','Spine_00','Spine_01','Neck_00','L_Leg_00','R_Leg_00'}
    # Classify before changing anything. Do not accept a bare leg as a hem,
    # or a single component shared by clothing and skin as two separate pieces.
    for s in islands:
        if len(s)<12 or not kind[s[0]] or not (kind[s]==kind[s[0]]).all():continue
        Y=y[s];lo,hi=Y.min(),Y.max();mass=source[s].mean(0)
        bones={names[i] for i in np.flatnonzero(mass>0)}
        if any('Finger' in n or 'Head' in n or 'MhBone' in n for n in bones):continue
        if kind[s[0]]==1:
            if not (lo<waist-.08*span and hi>chest+.15*span and lo>waist-.65*span):continue
            if not {'Spine_00','Spine_01','L_Leg_00','R_Leg_00'}<=bones:continue
            if any(n.endswith(('Leg_01','Leg_02','Leg_03')) for n in bones):continue
            low=s[Y<waist];legs=[index['L_Leg_00'],index['R_Leg_00']]
            if len(low)<20 or source[np.ix_(low,legs)].sum(0).min()<4:continue
            # Upper hems wrongly tied to both thighs: retain the existing arm
            # shares. Align the trunk share to a common chest transition.
            cols=[index[n] for n in sorted(trunk&bones)]
            share=source[np.ix_(s,cols)].sum(1)
            t=np.clip((Y-chest)/(.113*span)+.5,0,1)
            t=strength+(1-strength)*t
            W[np.ix_(s,cols)]=0
            W[s,index['Spine_00']]=share*(1-t);W[s,index['Spine_01']]=share*t
            counts['joined_outfit']+=len(s);counts['hem_points']=counts['hem_points']+len(low)
            continue
        # Inside skin+clothing materials only accept isolated, typed bands.
        if bones<=trunk and 'Waist_00' in bones and lo>waist-.28*span and hi<chest and hi-lo<.48*span:
            pivot='Waist_00' if mass[index['Waist_00']]>.80 else 'Spine_00'
            if pivot not in bones or mass[index[pivot]]<.35:continue
            W[s]=0;W[s,index[pivot]]=1;zone[s]=True;counts['waist_band']+=len(s);continue
        for side in 'LR':
            thigh,knee,foot=[side+'_Leg_0'+str(i) for i in range(3)]
            if not bones<={'Waist_00',thigh,knee,foot} or not bones.intersection((thigh,knee,foot)):continue
            if np.mean(pos[s,0])*anchor(thigh)[0]<=0:continue
            axis=anchor(knee)-anchor(thigh);length=np.linalg.norm(axis)
            if length<.25 or -axis[1]<.95*length:continue
            t=(Y-anchor(thigh)[1])/axis[1]
            if thigh in bones and knee in bones and foot not in bones and t.min()<.25 and 1.1<t.max()<1.6:
                if mass[index[knee]]<.10 or mass[index[thigh]]<.25:continue
                v=np.clip((t-1)/.192+.5,0,1)
                if min((v==0).sum(),(v==1).sum())<8:continue
                W[s]=0;W[s,index[thigh]]=1-v;W[s,index[knee]]=v
                counts['knee_'+side]+=len(s);zone[s]=True
            elif bones=={knee,foot}:
                main=max(bones,key=lambda n:mass[index[n]])
                if mass[index[main]]<.80 or lo<anchor(foot)[1]-.35*span or hi>anchor(knee)[1]-.15*span:continue
                # Detached shoe / shin band; leave components spanning the hinge alone.
                if lo<anchor(foot)[1]-.22*span and hi>anchor(foot)[1]+.22*span:continue
                W[s]=0;W[s,index[main]]=1;zone[s]=True;counts['ankle_'+side]+=len(s)
    if not counts['joined_outfit'] or not counts['knee_L'] or not counts['knee_R']:return None
    mask|=mixed&zone[f].all(1)
    if not np.allclose(W.sum(1),1) or not np.isfinite(W).all() or W.min()<0:raise ValueError('invalid regional weights')
    _,jj,ww=rig._pack(W,ids)
    details=dict(points=dict(counts),mixed_faces=int((mask&mixed).sum()),protected_mixed_faces=int((~mask&mixed).sum()),
                 changed_points=int((np.abs(source-W).max(1)>.5/255).sum()),profile=strength,
                 warning='裙片改为躯干支撑，鞋袜分岛跟随；需检查下蹲穿模、腰口与鞋袜接缝')
    return jj,ww,mask,details
