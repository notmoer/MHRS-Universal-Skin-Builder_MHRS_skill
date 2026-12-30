#!/usr/bin/env python3
"""Offline stable pl279 builder. No uploads or installation."""
import math
import os
os.environ['OPENBLAS_NUM_THREADS']='1'
import argparse, json, sys, tempfile, subprocess, zipfile, gc
from pathlib import Path
from datetime import datetime
from core.archive import extract_zip_safe
from core.config import load_config, DEFAULTS
from core.hashutil import sha_bytes,sha_file
from core.paths import safe_name
import verify_output as verify
from verify_output import must, safe_out, template_path, PREFIX, MOD, AUX, MESH
import pmx_parse,pak_io
HERE=Path(__file__).resolve().parent


def dump(path,content):
    path.write_text(json.dumps(content,ensure_ascii=False,allow_nan=False,indent=2),encoding='utf8')


def strip_hidden(data):
    """Drop hidden PMX triangles before decimation, preserving material IDs."""
    faces, materials = data['faces'], data['materials']
    offset = 0
    removed = []
    for mat in materials:
        count = mat['face_vertex_count']
        must(count >= 0 and count % 3 == 0 and mat['face_start'] == offset,
             '无效的 PMX 材质面区间')
        offset += count
        must(math.isfinite(mat['alpha']), '无效的 PMX 材质透明度')
        if count and mat['alpha'] <= 0:
            removed.append(dict(name=mat['name'], faces=count // 3))
    must(offset == len(faces), 'PMX 材质面区间未覆盖全部索引')
    if not removed:
        return []

    kept = []
    for mat in materials:
        start, count = mat['face_start'], mat['face_vertex_count']
        mat['face_start'] = len(kept)
        if mat['alpha'] <= 0:
            mat['face_vertex_count'] = 0
        else:
            kept.extend(faces[start:start + count])
    data['faces'] = kept
    meta = data['meta']
    used = {m['tex_index'] for m in materials if m['face_vertex_count']
            and 0 <= m['tex_index'] < len(data['textures'])}
    meta.update(face_index_count=len(kept), triangle_count=len(kept) // 3,
                used_texture_indices=sorted(used))
    total = sum(m['face_vertex_count'] for m in materials)
    meta['checks'].update(face_index_count=len(kept), material_face_vertices_sum=total,
                          material_sum_matches=total == len(kept))
    must(total == len(kept), '隐藏材质过滤后面数异常')
    return removed


def select(inp,work,selection,palette,overrides,dense=False):
    if inp.is_file() and inp.suffix.lower()=='.pmx':
        must(not selection or selection==inp.name,'--select 应匹配指定 PMX')
        paths=[inp]; root=inp.parent
    else:
        if inp.is_file() and inp.suffix.lower()=='.zip':
            root=work/'input'; extract_zip_safe(inp,root,dict(max_total=2*1024**3,max_single=512*1024**2))
        elif inp.is_dir(): root=inp
        else: raise ValueError('请提供带贴图的 PMX、模型目录或 ZIP')
        paths=[p for p in sorted(root.rglob('*')) if p.suffix.lower()=='.pmx' and '__MACOSX' not in p.parts and not p.name.startswith('._')]
        if selection: paths=[p for p in paths if p.relative_to(root).as_posix()==selection]
    must(0<len(paths)<=24,'没有可选 PMX 或超过 24 个，请用 --select 指定模型相对路径')
    for p in paths:
        must(not p.is_symlink() and p.resolve().is_relative_to(root) and p.is_file() and p.stat().st_size<=128*1024**2,'无效或过大的 PMX: '+p.name)
    if len(paths)>1:
        import rig
        candidates=[]
        for p in paths:
            d,_=pmx_parse.parse(p,allow_dense=dense)
            try: rig._map(d['bones'],palette,overrides)
            except ValueError: pass
            else: candidates.append(p)
            del d
        must(len(candidates)==1,'主体不明确，请用 --select 指定：'+', '.join(p.relative_to(root).as_posix() for p in paths)); paths=candidates
    pmx=paths[0]; data,_=pmx_parse.parse(pmx,allow_dense=dense)
    ch=data['meta']['checks']; must(ch['parent_indices_valid'] and ch['material_sum_matches'],'骨骼父索引或材质面数异常')
    must(all(data['weights']),'PMX 含无权重顶点，请先修复')
    data['_hidden_removed'] = strip_hidden(data)
    return pmx,data


def adapt(data,ref,cfg,out,overrides,report):
    import rig
    audit={}
    try:pos,norm,j,w,rg=rig.convert(data,ref,cfg['fit'],overrides,audit)
    finally:dump(out/'bone_map.json',audit)
    must('template_binding' in rg,'缺少 pl279 模板权重；禁止回退源人体蒙皮')
    report['rig']=rg
    return pos,norm,j,w,rg


import build_choice as menu
QUESTION=menu.QUESTION

def parse_choice(text):
    return {'1':'yes','自动':'yes','是':'yes','y':'yes','yes':'yes',
            '2':'no','手动':'no','手绘':'no','否':'no','n':'no','no':'no',
            '3':'static','静态':'static','无物理':'static','无局部物理':'static',
            '不带物理骨骼':'static','无物理成品':'static','static':'static','stable':'static'}.get(text.strip().lower(),'ask')

def main():
    ap=argparse.ArgumentParser(allow_abbrev=False,description='精简源骨、对齐并重绑女性 pl279 模板 · 6.0.0-rc.5—switch 高密度 PMX → MHRS NSW 女性 pl279：自动减面 / 静态 / 模板物理')
    ap.add_argument('--decimate',choices=('if_needed','never','always'),help='默认超过预算才减面')
    ap.add_argument('--vertex-budget',type=int,default=None)
    ap.add_argument('--seam-action',choices=list(menu.SEAMS),help='接缝不足时按本次用户决定继续修复、导出当前版本或跳过缺失专项')
    ap.add_argument('--choice',choices=['1','2','3'],help='选择一次直接执行：1 自动，2 手绘工程，3 静态')
    ap.add_argument('--triangle-budget',type=int,default=490000)
    ap.add_argument('--physics-parts',help='template 专用：auto 至少一个；或 hair,skirt,breast 子集，列出的每项都必须成功')
    ap.add_argument('--local-physics',choices=['ask','yes','no','static'],help='制作前询问、自动物理、手绘工程、无物理成品')
    ap.add_argument('--resume-blend',type=Path,help='回传本技能导出的 .blend，与原 --input 搭配')
    ap.add_argument('--chain-backend',choices=('auto','plugin','builtin'),default='auto',help='自动链：默认本地插件优先；plugin 强制使用；builtin 仅内置')
    ap.add_argument('model',nargs='?'); ap.add_argument('--input'); ap.add_argument('--select'); ap.add_argument('--template'); ap.add_argument('--out'); ap.add_argument('--config'); ap.add_argument('--name',default='Pl279Skin')
    ap.add_argument('--physics',choices=['stable','hybrid','native','template']); ap.add_argument('--require-physics',action='store_true'); ap.add_argument('--quality',choices=['low','balanced','high','ultra']); ap.add_argument('--fit')
    ap.add_argument('--bone-map',type=Path);ap.add_argument('--garment',choices=['auto','off','on'])
    ap.add_argument('--repair',choices=['auto','off'],default='auto');ap.add_argument('--max-trials',type=int,choices=range(1,7),default=6)
    ap.add_argument('--specular-roughness',action='store_true',help='只在缺少粗糙度图时按 PMX 镜面指数近似')
    for opt,kind in [('cut',float),('power',float),('iterations',int),('projection',int)]:ap.add_argument('--'+opt,type=kind)
    a=ap.parse_args(); report=dict(platform=verify.PLATFORM,edition=verify.EDITION,texture_layout=verify.LAYOUT,ok=False,build_status='BLOCKED',publishable=False,runtime='UNVERIFIED',stage='CONFIG',installable_artifacts=[])
    try:
        must(sum(arg.split('=',1)[0]=='--choice' for arg in sys.argv[1:])<=1,'一次只能选一个编号')
        must(sum(i.split('=',1)[0]=='--local-physics' for i in sys.argv[1:])<=1,'制作方式不可重复')
        if a.choice:
            must(not a.local_physics and not a.resume_blend and a.physics in (None,'template'),'--choice 与其他选择互斥')
            a.local_physics=parse_choice(a.choice);a.physics='template'
        must(sum(i.split('=',1)[0]=='--seam-action' for i in sys.argv[1:])<=1,'接缝选项不可重复')
        adaptive=a.vertex_budget is None
        if adaptive:a.vertex_budget=260000
        must(not(a.input and a.model),'只指定一个输入')
        raw=a.input or a.model
        if not raw:
            inbox=HERE.parent/'input'; zips=[p for p in inbox.glob('*') if p.suffix.lower()=='.zip']
            must(len(zips)<=1 and not (zips and any(p.suffix.lower()=='.pmx' for p in inbox.rglob('*'))),'input 中请只放一个模型包')
            raw=zips[0] if zips else inbox
        inp=Path(raw).expanduser().resolve(strict=True); name=safe_name(a.name)
        must(len(name)<=60 and all(c.isalnum() or c in ' _-' for c in name),'名称仅允许中英文、数字、空格、下划线和短横线')
        name+=verify.EDITION
        out=safe_out(a.out or (Path.cwd()/'output'/datetime.now().strftime('pl279_NSW_%Y%m%d_%H%M%S_%f')))
        must(not inp.is_dir() or not out.is_relative_to(inp),'输出不能放入输入模型目录，请用 --out 指定新目录')
        out.mkdir(parents=True,exist_ok=False)
    except Exception as e:
        print(json.dumps({**report,'error':str(e)},ensure_ascii=False)); return 2
    import repair
    doc=dict(platform=verify.PLATFORM,mode=a.repair,budget=a.max_trials,attempts=[],status='DETECT',locked=[])
    try:
        selected=menu.route(a)
        if selected is None and a.physics not in ('native','hybrid'):
            menu.wait(report);doc.update(status='AWAIT_CHOICE');repair.write(out,doc)
            dump(out/'pipeline_report.json',report);return 4
        if selected in menu.MODES:
            must(a.physics in (None,'template') or (selected=='3' and a.physics=='stable'),'制作方式和物理配置冲突')
            a.local_physics=parse_choice(selected)
            if selected!='3' or a.physics!='stable':a.physics='template'
        if selected=='resume' and not a.physics:a.physics='template'
        must(not a.seam_action or (selected=='1' and a.repair=='auto'),'接缝选项只能用于自动制作物理骨骼')
        report['choice']=doc['choice']=int(selected) if selected in menu.MODES else selected
        report['leg_review']=dict(enabled=selected=='1' and a.repair=='auto',status='DISABLED')
        cfg=load_config(a.config,a.require_physics,a.physics,a.quality,a.fit,{k:getattr(a,k) for k in DEFAULTS['relax']}); report['config']=cfg
        manual=json.loads(Path(a.config).read_text('utf8')).get('relax',{}) if a.config else {}
        doc['locked']=[k for k in ('cut','power','iterations','projection') if k in manual or getattr(a,k) is not None]
        overrides=json.loads(a.bone_map.read_text('utf-8-sig')) if a.bone_map else None
        if a.bone_map:must(isinstance(overrides,dict),'--bone-map 必须是 JSON 对象')
        mode=cfg['physics']['mode']; physical=mode=='template'; ctx=None
        must(not (a.resume_blend and a.local_physics),'回传不可同时指定自动/手动选择')
        must(physical or (not a.resume_blend and a.local_physics in (None,'static')),'请选择一键物理制作入口')
        must(physical or cfg['physics']==DEFAULTS['physics'],'仅支持 stable、template，不支持 native/hybrid 或静态强制物理')
        must(physical or a.physics_parts is None,'--physics-parts 需 --physics template')
        must(physical or a.chain_backend=='auto','--chain-backend 需 --physics template')
        must(not cfg['physics']['preserve_source_chains'] and not cfg['physics']['allow_silent_fallback'],'不支持源链求解或静默降级')
        for key in DEFAULTS:
            if key not in ('quality','fit','relax','physics'): must(cfg[key]==DEFAULTS[key],'此构建不支持非默认配置：'+key)
        size={'low':512,'balanced':1024,'high':2048,'ultra':4096}[cfg['quality']['preset']]
        must(not cfg['quality']['auto_lod'],'不支持生成额外 LOD')
        must(10000<=a.vertex_budget<=450000 and 10000<=a.triangle_budget<=1500000,'减面预算须在 1万~45万顶点 / 1万~150万面')
        reduction=cfg['quality']['auto_decimate']=a.decimate or cfg['quality']['auto_decimate']
        report['stage']='TEMPLATE'; template=template_path(a.template)
        import numpy as np, geometry, rig, surface, relax
        from mesh_v4 import V4Mesh
        ref=V4Mesh((template/Path(MESH).name).read_bytes()); geometry.validate(ref)
        with tempfile.TemporaryDirectory(prefix='.work_',dir=out) as work:
            work=Path(work); stage=work/'check'; stage.mkdir()
            report['stage']='INPUT'; pmx,data=select(inp,work,a.select,ref.skin_bone_names,overrides,reduction!='never'); digest=sha_file(pmx)
            report['input']=dict(file=pmx.name,sha256=digest,triangles=len(data['faces'])//3,vertices=len(data['weights']),bones=len(data['bones']),rigids=len(data['rigid_bodies']),joints=len(data['joints']),deform_counts=data['meta']['deform_counts'],
                                 hidden_materials_removed=data['_hidden_removed'])
            must(data['faces'], '过滤隐藏材质后没有可见面，请检查 PMX 材质的 diffuse alpha')
            report['limitations']=['stable：头发、裙摆等按父骨跟随，无动态物理','无表情、软体、额外UV、toon或球面效果；SDEF/QDEF 线性化','离线诊断不代表实机兼容']
            doc.update(input_sha256=digest,inventory=repair.inventory(data));repair.write(out,doc)
            import density51
            report['stage']='DECIMATE'
            if reduction!='never' and (reduction=='always' or len(data['weights'])>a.vertex_budget or len(data['faces'])//3>a.triangle_budget):
                audit={}
                try:targets=rig._map(data['bones'],ref.skin_bone_names,overrides,audit)[0]
                except ValueError:
                    dump(out/'bone_map.json',audit);raise
                missing=sorted({k for row in data['weights'] for k,w in row if w>0 and (not 0<=k<len(targets) or not targets[k])})
                if missing:
                    audit['unmapped_weighted']=missing;dump(out/'bone_map.json',audit)
                    raise ValueError('减面前存在未映射正权重，源骨编号：'+str(missing[:32]))
            density=doc['density']=report['density']=density51.reduce(data,reduction,a.vertex_budget,a.triangle_budget,adaptive=adaptive and reduction=='if_needed')
            if density['applied']:
                density['hair_corrected']=density51.hair_support(data,targets)
                report['limitations'].append('高密度模型已减面；成品点面映射对应简化网格，不是原始 PMX 索引')
            dump(out/'density_report.json',density);repair.write(out,doc)
            data['infer_roughness']=a.specular_roughness
            data['_leg_auto']=report['leg_review']['enabled']
            report['stage']='RIG'; pos,norm,j,w,rg=adapt(data,ref,cfg,out,overrides,report)
            choice='resume' if a.resume_blend else a.local_physics
            report['local_physics']=doc['local_physics']=choice
            info=report['leg_review'];doc['leg_review']=info
            if info['enabled'] and not menu.evaluate(data,rg,info,overrides):
                decision=a.seam_action or menu.ask(menu.SEAM_QUESTION,menu.SEAMS)
                info['decision']=decision
                if decision=='repair':
                    result=menu.continue_repair(data,ref,cfg,out,overrides,report,adapt)
                    if result is not None:
                        pos,norm,j,w,rg=result
                        menu.evaluate(data,rg,info,overrides)
                    if info['status']=='UNRESOLVED':
                        decision=menu.ask(menu.SEAM_QUESTION,menu.SEAMS)
                if info['status']=='UNRESOLVED':
                    if decision=='skip':
                        menu.skip_missing(info)
                        report['limitations'].append('已跳过缺失的双腿接缝、相关膝带分区及碰撞专项；不代表验证通过，已识别的接缝仍需回读')
                    elif decision=='export':
                        info.update(status='EXPORT_UNVERIFIED',decision='export')
                        report['limitations'].append('按用户选择导出当前版本；双侧接缝未完整验证')
                        name=name.removesuffix(verify.EDITION)+'_LegUnverified'+verify.EDITION
                    else:
                        menu.wait(report,'AWAIT_SEAM_CHOICE');doc.update(status=report['stage'])
                        repair.write(out,doc);dump(out/'pipeline_report.json',report)
                        dump(out/'diagnosis.json',menu.diagnosis(doc,report));return 4
            if choice=='static':
                must(not a.require_physics and cfg['physics']['require_physics'] not in (True,'true') and a.physics_parts is None and a.chain_backend=='auto','无物理成品不能同时强制物理、指定物理部位或链后端')
                physical=False;mode='stable';cfg['physics']=dict(DEFAULTS['physics']);rg['mode']='stable'
            else:
                report['stage']='PHYSICS';rg['mode']='template';cfg['physics']['require_physics']='true'
                report['limitations'][0]='按可验证的源蒙皮拆分模板物理；未转换 PMX 刚体/关节，未验证实机碰撞和摆动'
                import physics50 as phy
                required=phy.request('auto' if a.physics_parts is None else a.physics_parts)
                report['chain_backend']=doc['chain_backend']={}
                assets,chains=phy.load(ref,template,a.chain_backend,report['chain_backend'])
                if report['chain_backend'].get('fallback'):
                    print('本地 RE Chain Editor 不可用，改用内置 CHAIN48 解析；仍为模板物理。',file=sys.stderr)
            if physical and choice in ('no','resume'):
                import manual50
                report['stage']='BLENDER'
                project=manual50.prepare(work,out,ref,data,pos,j,w,rg['flip'],digest,chains,required,a.resume_blend)
                if choice=='no':
                    doc.update(status='WAIT_BLEND');repair.write(out,doc)
                    report.update(stage='WAIT_BLEND',build_status='WAIT_BLEND',handoff=project,limitations=['仅完成骨骼拟合，等待手绘回传；不是外观成品'])
                    dump(out/'pipeline_report.json',report)
                    print(json.dumps(dict(stage='WAIT_BLEND',publishable=False,result_dir=str(out),handoff=project,message='请按说明绘制局部权重，另存 .blend 后发回后即可继续转换。'),ensure_ascii=False));return 0
                ctx=project;doc['returned_blend_sha256']=sha_file(a.resume_blend)
                doc['physics']=dict(required=required,manual=ctx['plan'][0]['recognized'])
                report['limitations'][0]='使用回传工程的手绘物理权重，未转换 Blender 模拟参数；未实机验证'
            elif physical:
                rows=json.loads((out/'bone_map.json').read_bytes())['bones']
                trace=phy.candidates(data,rows);trace['xyz']=pos.astype('<f4')
                plan=phy.build_plan(rows,trace['xyz'],ref,chains,required,trace,np.asarray(data['faces']).reshape(-1,3))
                ctx=dict(trace=trace,plan=plan,chains=chains)
                if info['enabled'] and info['status'] in ('PAIRED_PENDING_VERIFY','EXPORT_UNVERIFIED') and (not required or 'skirt' in required):
                    report['leg_collision']=dict(seam_status=info['status'],method='mesh_islands_v1',runtime='UNVERIFIED')
                    ctx.update(rows=rows,required=required,collision=report['leg_collision'])
                elif info['status']=='SKIPPED':
                    report['leg_collision']=dict(status='SKIPPED',applied=False,reason=info['reason'])
                else:
                    report['leg_collision']=dict(status='SKIPPED_CURRENT' if info['status']=='EXPORT_UNVERIFIED' else 'DISABLED',applied=False)
                doc['physics']=dict(required=required,recognized=plan[0]['recognized'])
                must(set(required)<=set(plan[0]['recognized']),'缺少指定的带权部位骨：'+str(sorted(set(required)-set(plan[0]['recognized']))))
            data['_slot_flip']=bool(rg['flip']);data['_slot_audit']=doc['slot_plan']=report['slot_plan']={}
            report['stage']='MATERIAL'; files,uv,slots,sr=surface.build(data,pmx,template,digest[:12],size); report['surface']=sr
            doc['material_decisions']=sr['materials'];report['stage']='SEARCH'
            blob,src,fi=repair.search(data,ref,pos,norm,j,w,rg,cfg,uv,slots,out,doc,ctx);files[MESH]=blob
            if physical:files.update({MOD+k:v for k,v in assets.items()})
            for n in AUX: files[MOD+n]=(template/n).read_bytes()
            report['stage']='STAGE'; np.savez_compressed(stage/'source_map.npz',vertices=src,faces=fi,**(ctx.get('bake_map',{}) if physical else {}))
            resources={PREFIX+k:v for k,v in files.items()}
            import bone_export
            report['stage']='BONES'
            import source_rig,shutil
            built=V4Mesh(blob);bones=bone_export.export(stage,built,pmx.stem,digest)
            mapping=work/'bone_map.json';shutil.copyfile(out/'bone_map.json',mapping)
            source=source_rig.export(stage,data,mapping,built,digest)
            extra=dict(platform=verify.PLATFORM,texture_layout=verify.LAYOUT,edition=verify.EDITION)
            extra['template_binding']=rg['template_binding']
            extra['material_plan']=sr['material_plan']
            extra['leg_review']=info.copy()
            if physical and ctx.get('bake_map'):extra['skirt_bake']=report['leg_collision']
            if rg.get('leg_seams'):extra['leg_seams']=rg['leg_seams']
            if physical:
                report['stage']='PHYSICS';extra['template_physics']=phy.export(stage,built,ctx,digest)
            dump(stage/'manifest.json',dict(files={k:sha_bytes(v) for k,v in resources.items()},slot='pl279',physics=mode,triangles=len(fi),vertices=len(src),source_vertices=len(pos),source_sha256=digest,source_map=sha_file(stage/'source_map.npz'),bones=bones,source_rig=source,**extra))
            del built
            pak_io.write_pak(stage/(name+'.pak'),resources.items())
            with zipfile.ZipFile(stage/(name+'.zip'),'x',compression=zipfile.ZIP_DEFLATED,compresslevel=5) as z:
                for key in sorted(resources): z.writestr(key,resources[key])
            del resources,files,data,blob,uv,slots,src,fi; gc.collect()
            report['stage']='VERIFY'; dest=out/'verification.json'
            call=[sys.executable,'-B',str(HERE/'verify_output.py'),'--root',str(stage),'--template',str(template),'--json',str(dest),'--preview',str(out/'preview.png')]
            if physical:call.extend(['--require-physics','--chain-backend',a.chain_backend])
            proc=subprocess.run(call,timeout=600,capture_output=True,text=True)
            must(dest.exists(),'独立验证未返回报告：'+proc.stderr[-800:]); result=json.loads(dest.read_text('utf8'))
            report['gate']=result.get('gate',{}); must(proc.returncode==0 and result['ok'] and report['gate'].get('publishable'),result.get('error') or str(result.get('diagnostics',{}).get('failed',[])))
            if info['status']=='PAIRED_PENDING_VERIFY':
                must({k[0] for k,r in result['diagnostics']['leg_seams'].items() if r['ok']}=={'L','R'},'双侧接缝验证不完整')
                info.update(status='OFFLINE_PASS',reason='双侧接缝独立回读通过')
            report['stage']='BUNDLE'; report['bones']=result['bones'];must(result['bones']['ok'],'骨骼验证失败')
            report['integrity']=result['integrity'];report['materials']=result['materials']
            must(result['integrity']['status']=='PASS' and result['materials']['status']=='PASS','资源检查未通过')
            if physical:
                report['physics']=result['physics'];must(result['physics']['ok'] and set(required)<=set(result['physics']['active']),'指定物理部位未通过')
            doc.update(status='VERIFIED',pak_sha256=result['pak_sha256']);repair.write(out,doc)
            shutil.copyfile(out/'repair_report.json',stage/'repair_report.json')
            report['repair']=dict(attempts=len(doc['attempts']),selected=doc['selected'])
            if doc['attempts'][-1].get('regions'):
                report['limitations'].append(doc['attempts'][-1]['regions']['warning'])
            must(sha_file(out/'bone_map.json')==source['map_sha256'],'映射在验证后发生变化')
            report['bundle']=bone_export.bundle(stage,name,out/'preview.png',dest,out/'bone_map.json')
            report['stage']='PUBLISH'; candidate=out/'candidate'
            must(sha_file(stage/'manifest.json')==result['integrity']['manifest_sha256'],'复验后清单变化')
            for suffix in ['pak','zip']: must(sha_file(stage/(name+'.'+suffix))==result[suffix+'_sha256'],'复验后文件变化')
            must(stage.parent==work and candidate.parent==out and not candidate.exists(),'目标目录冲突'); stage.rename(candidate)
            report.update(ok=True,build_status='OFFLINE_CANDIDATE',publishable=True,installable_artifacts=['candidate/'+name+'.pak','candidate/'+name+'.zip'])
    except Exception as e:
        if 'gate' in report:report['gate'].update(ok=False,publishable=False)
        report['error']=type(e).__name__+': '+str(e)
        report['suggestion']=repair.advice(report['stage'],e)
        doc.update(status='BLOCKED',stage=report['stage'],error=report['error'],suggestion=report['suggestion']);repair.write(out,doc)
    dump(out/'pipeline_report.json',report)
    diagnosis=menu.diagnosis(doc,report)
    if not report['ok']:
        import check_reports
        try:diagnosis['analysis']=check_reports.summary(out)[0]
        except (ValueError,TypeError,KeyError,OSError) as exc:diagnosis['analysis_error']=str(exc)
    dump(out/'diagnosis.json',diagnosis)
    print(json.dumps(dict(leg_review=report.get('leg_review'),platform=verify.PLATFORM,ok=report['ok'],publishable=report['publishable'],stage=report['stage'],runtime=report['runtime'],result_dir=str(out),bundle=report.get('bundle') if report['ok'] else None,error=report.get('error')),ensure_ascii=False))
    return 0 if report['ok'] else 3
if __name__=='__main__': raise SystemExit(main())
