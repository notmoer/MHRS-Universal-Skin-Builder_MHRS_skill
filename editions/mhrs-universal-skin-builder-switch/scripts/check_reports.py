#!/usr/bin/env python3
"""Read-only full build directory triage. Not a PAK verifier."""
import argparse
import json
from pathlib import Path


def load(root, name):
    p = root / name
    if not p.exists():
        return {}
    if p.is_symlink() or not p.is_file() or p.stat().st_size > 64 * 1024**2:
        raise ValueError('报告不是常规文件或超过 64 MiB：' + name)
    item = json.loads(p.read_text(encoding='utf-8-sig'))
    if not isinstance(item, dict):
        raise ValueError('不是 JSON 对象：' + name)
    return item


from core.hashutil import sha_file as digest


def summary(root):
    root = root.resolve(strict=True)
    p = load(root, 'pipeline_report.json')
    r = load(root, 'repair_report.json')
    stage = p.get('stage', 'NO_FINAL_REPORT')
    result = dict(stage=stage, verdict='INCOMPLETE', issues=[], attempts=[],
                  note='报告分诊，不代替解包回读或实机验证。')
    if 'leg_review' in p:result['leg_review']=p['leg_review']
    issues = result['issues']
    def add(code, action, **evidence):
        issues.append(dict(code=code, action=action, evidence=evidence))
    if not p:
        add('REPORT_MISSING', '确认传入的是构建输出根目录，而非交付 ZIP；检查构建是否中断。')
        return result, 2
    if stage in ('AWAIT_CHOICE','AWAIT_SEAM_CHOICE','WAIT_BLEND'):
        if p.get('publishable') or (root/'candidate').exists():
            add('WAIT_CONFLICT','等待阶段却有成品标记或旧目录，隔离旧输出。')
            return result, 2
        if stage=='WAIT_BLEND':
            file=root/'pl279.blend'
            if not file.is_file() or file.is_symlink() or digest(file)!=p.get('handoff',{}).get('sha256'):
                add('HANDOFF_MISMATCH','原始交付工程缺失或已改变；检查是否覆盖了原件。')
                return result,2
        result.update(verdict='WAIT',next=p.get('question') or ('选 1/2/3' if stage=='AWAIT_CHOICE' else '等待另存的手绘工程'))
        return result,4
    trials=r.get('attempts',[])
    for t in trials:
        result['attempts'].append([t.get('strategy'),len(t['failures']) if 'failures' in t else None])
    if stage=='PUBLISH' and p.get('ok') and p.get('publishable'):
        v=load(root,'verification.json'); diag=v.get('diagnostics',{});gate=v.get('gate',{})
        manifest=root/'candidate'/'manifest.json'
        if 'integrity' in p or 'integrity' in v or (manifest.is_file() and not manifest.is_symlink() and 'material_plan' in load(root/'candidate','manifest.json')):
            integrity=v.get('integrity') or {}; materials=v.get('materials') or {}
            if (integrity!=p.get('integrity') or integrity.get('status')!='PASS' or
                    not manifest.is_file() or manifest.is_symlink() or digest(manifest)!=integrity.get('manifest_sha256') or
                    materials!=p.get('materials') or materials.get('status')!='PASS' or not materials.get('ok')):
                add('ASSET_CONFLICT','材质或清单证据不一致，停止交付并复验。')
        poses=diag.get('poses',{}); probes=diag.get('articulation',{})
        if not (v.get('ok') and gate.get('publishable') and gate.get('ok') and
                diag.get('poses_ok') and len(poses)==11 and all(x.get('ok') for x in poses.values()) and
                probes.get('ok') and len(probes.get('probes',{}))==4 and v.get('bones',{}).get('ok')):
            add('CHECKS_INCOMPLETE','验证报告或动作/探针不全，先独立复验。')
        if not (r.get('status')=='VERIFIED' and trials and trials[-1].get('ok') and
                r.get('selected')==trials[-1].get('strategy') and r.get('pak_sha256')==v.get('pak_sha256')):
            add('REPORT_CONFLICT','修复轮次、验收状态或 PAK 记录冲突。')
        mode=gate.get('statuses',{}).get('physics_mode')
        if p.get('local_physics')=='static':
            if mode!='stable' or v.get('physics') is not None:add('MODE_CONFLICT','要求静态，实测记录不符。')
        elif mode!='template' or not (v.get('physics') or {}).get('ok'):
            add('MODE_CONFLICT','物理分支无有效物理验收记录。')
        bundle=p.get('bundle') or {}; paths=p.get('installable_artifacts',[])
        if len(paths)!=2 or {Path(x).suffix for x in paths}!={'.pak','.zip'}:
            add('FILES_MISSING','缺少成对的 PAK 和散件 ZIP 记录。')
        for key in list(paths)+[bundle.get('path','')]:
            f=root/key
            if not key or not key.startswith('candidate/') or not f.resolve().is_relative_to(root) or f.is_symlink() or not f.is_file():
                add('FILES_MISSING','产物不完整或路径异常。',file=key);continue
            expected=bundle.get('sha256') if key==bundle.get('path') else v.get(f.suffix[1:]+'_sha256')
            if digest(f)!=expected:add('DIGEST_MISMATCH','哈希不一致，不要使用，重新打包复验。',file=key)
        result.update(verdict='INCONSISTENT' if issues else 'REPORT_OK',selected=r.get('selected'),runtime=v.get('runtime'))
        if trials and trials[-1].get('regions'):result['check_in_game']=trials[-1]['regions'].get('warning')
        return result,2 if issues else 0
    result.update(verdict='BLOCKED',error=p.get('error'),suggestion=p.get('suggestion') or r.get('suggestion'))
    if p.get('publishable') or (root/'candidate').exists():add('STALE_OUTPUT','不能使用上次残留的成品。')
    if stage!='SEARCH':
        add('STAGE_'+stage,'先处理该阶段原始错误；不要拿动作修复代替输入或打包修复。')
        return result,3
    measured=[t for t in trials if t.get('failures')]
    if not measured:
        add('NO_MEASUREMENT','检查最后的 error 和模型格式，尚未取得有效姿态数据。')
        return result,3
    last=trials[-1];failures=last.get('failures',[])
    if last.get('error'):
        add('TRIAL_ERROR','先修复本轮异常，不要按上一轮数值自动重试。',error=last['error']);return result,3
    if not last.get('articulation_ok') or any(s.startswith('idle:') or ':e.' not in s for s in failures):
        add('RIG_OR_REST','先查左右关节、骨架支撑和静止矩阵，禁止全图平滑。',failures=failures);return result,3
    best=min(measured,key=lambda t:len(t['failures']))
    result['diagnostic_trial']=best.get('strategy')
    if any(t.get('panel_fix',{}).get('dense_vertices')==0 for t in trials):
        add('PANEL_NO_EFFECT','无独立衣片命中，不继续增加相同策略强度。')
    for pose,row in best.get('failed_poses',{}).items():
        mm=row.get('edge_mm');top=row.get('contributors') or []
        if isinstance(mm,(int,float)) and 0<mm<5:
            add('SHORT_EDGE','在对应拟合网格检查两端主骨、权重差和是否误焊；短边本身不等于坏边。',pose=pose,mm=mm,vertices=row.get('worst'),material=row.get('worst_material'))
        if top and top[0].get('share',0)>=.70:
            add('MATERIAL_HOTSPOT','检查该材质的局部权重；不能仅据贡献占比改整件。',pose=pose,top=top[0])
    if r.get('locked'):add('LOCKED','核实手调锁定是否必要，不自行覆盖用户指定值。',locked=r['locked'])
    if len(trials)>=r.get('budget',10**6):add('TRIAL_LIMIT','检查是否因轮次不足没试到目标策略；重复无效策略不增加预算。')
    scan=r.get('region_scan') or {}
    if scan.get('skipped'):add('REGION_SKIPPED','区域证据不足，检查原模型衣片或双侧膝带。',reason=scan['skipped'])
    if not issues:add('STRAIN','看失败姿态、最差边及分位数，再选局部策略。',failures=best['failures'])
    return result,3


def main():
    ap=argparse.ArgumentParser(description='构建输出只读分诊')
    ap.add_argument('root',type=Path,help='含 pipeline_report.json 的原始输出目录')
    args=ap.parse_args()
    try:result,code=summary(args.root)
    except (OSError,ValueError,TypeError,AttributeError,KeyError,IndexError,RuntimeError,OverflowError) as exc:
        result,code=dict(verdict='INVALID_REPORT',error=str(exc)[:300]),2
    print(json.dumps(result,ensure_ascii=False,indent=2));return code

if __name__=='__main__':raise SystemExit(main())
