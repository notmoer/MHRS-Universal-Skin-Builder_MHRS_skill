"""Bounded local search. Every proposal starts at the original fitted PMX."""
import json
import numpy as np
import diagnose,geometry,garment,relax,seams
from mesh_v4 import V4Mesh

def write(out,doc):
    (out/'repair_report.json').write_text(json.dumps(doc,ensure_ascii=False,allow_nan=False,indent=2),encoding='utf8')

def inventory(data):
    meta=data['meta'];m=data['materials'];counts=meta['deform_counts']
    return dict(linearized=dict(SDEF=counts[3],QDEF=counts[4]),static_only=dict(rigids=len(data['rigid_bodies']),joints=len(data['joints'])),
        not_converted=dict(morphs=meta['morph_count'],additional_uv=meta['add_uv'],sphere_materials=sum(bool(x['sphere_mode']) for x in m),
        toon_materials=sum(x['toon_index']>=0 for x in m),outlines=sum(bool(x['draw_flags']&16) for x in m),double_sided_flags=sum(bool(x['draw_flags']&1) for x in m)),
        note='不合成动态物理、表情或额外 UV；不自动烘焙 AO、金属度或描边。')

def advice(stage,error):
    text=str(error).lower()
    for words,hint in [
        (('no space left','disk quota'),'先释放输出盘空间，再指定全新输出目录；不自动清理已有文件'),
        (('memoryerror','unable to allocate'),'降低贴图到 --quality balanced；高面数模型先在副本分区简化'),
        (('unsafe','路径越界'),'清理模型包中的绝对路径、上级目录引用及链接，重新导出完整相对路径包'),
        (('oversized image',),'在副本中缩小单张贴图至 33554432 像素以内，保持原图宽高比'),
        (('texture','贴图缺失'),'按 PMX 引用补齐唯一贴图，检查大小写、Unicode 和同名异图'),
        (('anchor','bone-map','anatomical target'),'按缺失骨核对左右对应，--bone-map 仅允许唯一人体目标，不将 MhBone_* 当人体锚点'),
        (('unmapped','未映射正权重'),'按原骨编号检查父链；补全对应人体锚点后重试，不将权重丢给头部'),
        (('orientation','degenerate limb','upright'),'检查站立 Y 轴、左右骨方向及重合关节，修复原模型副本'),
        (('未达到预算','安全折叠','保护边界'),'余量不足：恢复 --decimate if_needed，去掉显式点预算或提高预算，不删衣片'),
        (('材质槽','材质重排','子网格'),'检查 slot_plan 与 UV 拆点；将超限的独立贴图组在模型副本按透明类型拆分'),
        (('rest_drift','idle:'),'静止姿态异常：检查绑定矩阵、零长度边及顶点与索引对应，不继续平滑'),
        (('articulation','limb_response','insufficient_support'),'检查肘、膝同侧锚点与远端支撑，不能靠全身平滑修复'),
        (('incompatible','conflicting anatomical'),'对照提示的顶点与左右主骨，拆开错误跨肢体连接，保留共享关节过渡'),
        (('未找到手绘','手绘顶点','拟合参数不匹配','拓扑或顶点'),'使用同一源包、拟合与预算重新导出手绘工程，检查基础骨、剩余槽位、顺序和手绘权重'),
        (('chain editor','chain48','jcns'),'核对配套模板三件和插件版本；插件不可用可用 auto，结果冲突不可跳过'),
        (('physics','物理','带权部位骨'),'核对指定部位源骨、支撑骨及调色板；明确需要静态才改选 3，不自动降级'),
        (('timeout','timed out'),'检查剩余内存和输出盘；保留未完成目录，新目录复验，不发布半成品')]:
        if any(key in text for key in words):return hint
    if stage=='SEARCH' and ':e.' in text:
        return '先看 best_diagnostic 中的动作、材质及最差边；低模不要强制减面，解除手调锁后用第 3 项自动分区，仍失败时修源副本'
    return {'INPUT':'核对 PMX、贴图和主体选择','TEMPLATE':'提供同结构 pl279 模板','VERIFY':'查看 verification.json，不能用试算代替回读','SEARCH':'按失败动作、材质和源顶点修复原模型副本'}.get(stage,'核对错误和参数；使用全新输出目录重试')

def variants(args,failures,locked):
    peak=any('e.max' in x for x in failures)
    soft=dict(cut=.78,power=1.,iterations=30,projection=10)
    firm=dict(cut=1.35,power=1.65,iterations=24,projection=8)
    options=[('short_edges',soft),('joint_focus',firm)]
    if not peak:options.reverse()
    options.append(('dense_projection',dict(cut=1.,power=1.1,iterations=42,projection=16)))
    for label,params in options:
        yield label,{k:(v if k in locked else params[k]) for k,v in args.items()}

def evaluate(sk,reference,blob,src,fi,mat,materials):
    mesh=V4Mesh(blob);mesh.source_vertices=src
    scene=diagnose._Scene([mesh],sk);r={'failed':[],'poses':{}}
    diagnose._poses(r,reference,scene,sk)
    failed={};hot=set()
    for name,row in r['poses'].items():
        if row['ok']:continue
        transform=sk.fk(diagnose.POSES[name])[1];p=scene.lbs(transform)
        errors=abs(diagnose._length(p,scene.a,scene.b_end)/scene.rest-1)
        part=mat[fi[scene.edge//3]];mass=np.bincount(part,weights=errors,minlength=len(materials))
        top=[int(i) for i in np.argsort(-mass)[:4] if mass[i]>0]
        hot.update(top);hot.add(int(part[np.argmax(errors)]))
        failed[name]=dict(metrics=row['e'],baseline=row['baseline']['e'],worst=row['worst']['source_vertices'],
            edge_mm=round(float(row['worst']['rest_length'])*1000,5),worst_material=int(part[np.argmax(errors)]),
            contributors=[dict(index=i,name=materials[i]['name'],share=float(mass[i]/mass.sum())) for i in top])
    return dict(ok=bool(r['poses_ok'] and len(r['articulation']['probes'])==4),failures=r['failed'],failed_poses=failed,hot_materials=sorted(hot),articulation_ok=r['articulation']['ok'])

def record_best(doc,trial):
    if not trial.get('articulation_ok') or not trial.get('failures'):return
    n=len(trial['failures'])
    if n>=doc.get('best_diagnostic',{}).get('failed_count',10**9):return
    poses={}
    for key,item in trial.get('failed_poses',{}).items():
        poses[key]={k:item[k] for k in ('worst','edge_mm','worst_material','contributors') if k in item}
    doc['best_diagnostic']=dict(strategy=trial['strategy'],failed_count=n,failures=trial['failures'],poses=poses,note='仅作故障定位，不能交付未通过方案')

def search(data,ref,pos,norm,j,w,rg,cfg,uv,slots,out,doc,ctx=None):
    args=cfg['relax'].copy();mode=args.pop('garment');mat=seams.material_ids(data)
    skip_legs=doc.get('leg_review',{}).get('status')=='SKIPPED'
    if skip_legs:
        doc['region_scan']=dict(status='SKIPPED',eligible=False,reason='按本次选择跳过双侧膝带分区')
    simple=garment.cloth_mask(data);extra=garment.cloth_mask(data,expanded=True)
    hose=None if skip_legs else garment.hosiery_mask(data)
    if mode=='on' and not extra.any():raise ValueError('没有可识别的衣装材质')
    sk=diagnose._Rig(ref);reference=diagnose._Scene([ref],sk)
    presets=[('ordinary',None,args)] if mode!='on' else [('forced_garment',extra,args)]
    if not skip_legs and rg.get('leg_seams') and not doc['locked'] and mode=='auto' and doc['mode']=='auto':
        presets.insert(0,('cuff_focus',extra,dict(cut=1.35,power=2.0,iterations=24,projection=8)))
    if doc.get('density',{}).get('applied') and mode!='off' and simple.any() and doc['mode']=='auto':
        presets=[('density_panel',extra,dict(args,dense=.92)),('density_tight',extra,dict(args,dense=.98))]+presets
    tried=set();active=extra if mode=='on' else None;expanded=(mode=='on');tuned=False;regional=False
    while presets and len(doc['attempts'])<doc['budget']:
        label,mask,params=presets.pop(0)
        seedj,seedw=j,w;region_info=None
        if label in ('panel_rebind','panel_aligned'):
            seedj,seedw,region_info=garment.panel_rebind(pos,data['faces'],j,w,ref,mask,sk)
            if not region_info:continue
            region_info['warning']='连通衣片已重绑；请实机检查肩肘、腰带、外套下摆、鞋口及下蹲动作'
        if label.startswith('regional_'):
            import regions52
            proposal=regions52.rebuild(data,ref,sk,pos,norm,j,w,mat,doc['region_scan'],.85 if label=='regional_joined' else .9)
            if proposal is None:
                doc['region_scan']['skipped']='缺少连续躯干衣片或双侧可分区膝带';continue
            seedj,seedw,mask,region_info=proposal
        signature=(None if mask is None else mask.tobytes(),tuple(sorted(params.items())),label if region_info else '')
        if signature in tried:continue
        tried.add(signature);stats={}
        garment_ids=[] if mask is None else np.unique(mat[mask]).tolist()
        trial=dict(strategy=label,params=params,garment_ids=garment_ids,ok=False)
        doc['attempts'].append(trial);write(out,doc)
        try:
            if region_info:trial['regions']=region_info
            jj,ww=relax.improve(pos,data['faces'],seedj,seedw,ref,stats,materials=mat,normals=norm,cloth=mask,hosiery=hose if mask is not None and not region_info else None,**params)
            if mask is not None and rg.get('template_binding',{}).get('space')=='aligned_rest_m':
                import pl279_bind
                trial['paired_cloth_vertices']=pl279_bind.shared_panels(pos,data['faces'],mask,jj,ww,mat)
            if rg.get('leg_seams'):
                import leg_guard
                leg_guard.lock(data,jj,ww,ref)
            if '_waist' in data:
                tune=label=='joint_focus' and not doc['locked'] and not (ctx and ctx.get('manual'))
                if tune and mask is not None:
                    trial['seam_attachments']=garment.seam_attachments(data,mat,jj,ww,ref)
                seams.lock_waist(data,jj,ww,ref)
                trial['waist_groups']=len(data['_waist'][0])
                if tune:
                    trial['seam_transition']=relax.seam_transition(data,pos,jj,ww,sk)
            if 'dense' in params:trial['panel_fix']={k:v for k,v in stats.items() if k.startswith('dense_')}
            if ctx is not None:
                import physics50
                ctx['trace']['base']=np.column_stack([jj,ww])
                jj,ww,ctx['stats']=physics50.split(ref,ctx['plan'],jj,ww)
                if ctx.get('manual'):
                    import manual50
                    manual50.check_transfer(ctx['plan'],ctx['stats'],jj,ww,ref)
                trial['physical_transfer']=ctx['stats']
            blob,src,fi=geometry.make(ref,data,pos,norm,jj,ww,uv,slots,rg['flip'])
            trial.update(evaluate(sk,reference,blob,src,fi,mat,data['materials']))
        except ValueError as exc:
            trial['error']=str(exc);write(out,doc);raise
        if trial['ok']:
            if ctx is not None and ctx.get('collision') is not None:
                import leg_collision
                collision=ctx['collision']
                try:
                    blob,src,fi=leg_collision.adjust(data,ref,pos,norm,jj,ww,uv,slots,rg['flip'],
                                                    (blob,src,fi),collision,ctx)
                except ValueError as exc:
                    collision.update(status='REVIEW_REQUIRED',reason=str(exc),applied=False)
                trial['leg_collision']=collision
            rg.update(stats);rg['garment_materials']=[data['materials'][i]['name'] for i in garment_ids]
            doc.update(selected=label,attempt_count=len(doc['attempts']),status='PREFLIGHT_PASS');write(out,doc)
            return blob,src,fi
        record_best(doc,trial)
        if trial.get('panel_fix',{}).get('dense_vertices')==0:
            doc.setdefault('skipped',[]).extend({'strategy':x[0],'reason':'无符合条件的独立高密度衣片'} for x in presets if 'dense' in x[2])
            presets[:]=[x for x in presets if 'dense' not in x[2]]
        write(out,doc);problems=trial['failures']
        if not trial['articulation_ok'] or any(':e.' not in x or x.startswith('idle:') for x in problems):
            raise ValueError('articulation / rest failure: '+str(problems))
        if mode=='auto' and mask is None and simple.any():
            active=simple;presets.append(('garment',active,args));continue
        if doc['mode']=='off':break
        if not skip_legs and not regional and mode=='auto' and ctx is None and not doc['locked'] and pos is not None and len(pos)<=100000 and mask is not None:
            import regions52
            regional=True
            scan=doc['region_scan']=regions52.detect(data,pos,mat,trial['hot_materials'])
            if scan['eligible'] and any(k in trial['failed_poses'] for k in ('bend','squat','roll')):
                presets[:0]=[(name,mask,dict(cut=.75,iterations=24,power=1.,projection=8)) for name in ('regional_joined','regional_compact')]
        if not expanded and mode=='auto':
            expanded=True
            hot=np.isin(mat,trial['hot_materials']); additions=extra & ~simple & hot
            if additions.any():
                active=simple|additions;presets.append(('expanded_wear',active,args));continue
        if not tuned:
            tuned=True
            locked=set(doc['locked'])
            if active is None:locked.add('projection')
            if (mode=='auto' and not locked and 'skeleton_reduction' in rg
                    and pos is not None and len(pos)<=100000 and extra.any()
                    and not (ctx and ctx.get('manual')) and not rg.get('leg_seams')
                    and any(k in trial['failed_poses'] for k in ('squat','roll','bend'))):
                presets.append(('panel_rebind',extra,dict(cut=1.35,power=1.65,iterations=24,projection=8)))
                if rg.get('template_binding',{}).get('rezoned'):
                    presets.append(('panel_aligned',extra,dict(cut=1.1,power=1.9,iterations=24,projection=8)))
            presets.extend((k,active,q) for k,q in variants(args,problems,locked))
    best=doc.get('best_diagnostic',doc['attempts'][-1])
    raise ValueError('未通过；较少失败项的方案 '+best['strategy']+'：'+str(best.get('failures',[])))
