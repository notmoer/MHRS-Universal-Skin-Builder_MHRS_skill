"""One explicit decision per build. No persisted answers or automatic export."""
import json
import sys

MODES = {'1':'自动制作物理骨骼（含双腿碰撞相关修复）','2':'Blender 手绘物理骨骼','3':'静态外观（无局部物理）'}
SEAMS = {'repair':'继续修复','export':'导出当前版本','skip':'跳过缺失专项，继续其余制作'}
QUESTION = '请选择本次制作方式：'+'；'.join(k+' '+v for k,v in MODES.items())
SEAM_QUESTION = '未找到可靠的双侧接缝，请选择：1 继续修复；2 导出当前版本（腿缝未完整验证）；3 跳过缺失专项，继续其余制作（跳过不代表通过）。'


def ask(question, options):
    if not sys.stdin.isatty():return None
    try:value=input(question+' ').strip()
    except (EOFError,KeyboardInterrupt):return None
    for i,(key,label) in enumerate(options.items(),1):
        if value in (key,label,label.split('（')[0],str(i)):return key
    return None


def wait(report,stage='AWAIT_CHOICE'):
    seam=stage=='AWAIT_SEAM_CHOICE'
    report.update(stage=stage,build_status='WAIT_USER',ok=False,publishable=False,
                  question=SEAM_QUESTION if seam else QUESTION,choices=SEAMS if seam else MODES)
    print(json.dumps({k:report[k] for k in ('stage','question','choices','publishable','leg_review') if k in report},ensure_ascii=False))
    return 4


def route(a):
    if a.resume_blend:return 'resume'
    if a.choice:return a.choice
    if a.local_physics in ('yes','no','static'):
        return {'yes':'1','no':'2','static':'3'}[a.local_physics]
    if a.physics=='stable' and not a.local_physics:return '3'
    return ask(QUESTION,MODES)


def evaluate(data,rg,report,overrides):
    import garment
    legs={g['side'] for g in rg.get('leg_seams',[]) if g.get('pairs')}
    report['sides']=sorted(legs)
    if legs=={'L','R'}:
        report.update(status='PAIRED_PENDING_VERIFY',reason='双侧已配对，待回读')
        return True
    if overrides:reason='显式骨映射优先，不自动改写用户绑定'
    elif not garment.hosiery_mask(data).any():reason='未识别袜类材质，可能没有独立袜口或使用了不同命名'
    elif legs:reason='仅识别单侧，检查另一侧跨材质闭环与同侧大腿支撑'
    else:reason='没有满足闭环、同侧支撑和腰腿权重要求的配对'
    report.update(status='UNRESOLVED',reason=reason)
    return False


def skip_missing(info):
    """Only absent evidence is skippable; any detected pairs still require verification."""
    if info.get('status')!='UNRESOLVED' or set(info['sides'])=={'L','R'}:
        raise ValueError('只可跳过缺少证据的双腿专项')
    info.update(status='SKIPPED',decision='skip',missing_sides=sorted({'L','R'}-set(info['sides'])))


def continue_repair(data,ref,cfg,out,overrides,report,adapt):
    """A single controlled rescan. Do not infer geometry from proximity."""
    import re,unicodedata
    info=report['leg_review'];info['first_reason']=info['reason']
    if overrides:
        info['retry']='显式映射已锁定，请核对 --bone-map 后重新提交';return None
    # Use alternate, unambiguous textile names only for the cuff detector.
    ids=[]
    for i,item in enumerate(data['materials']):
        label=unicodedata.normalize('NFKC',item['name']+' '+item.get('en_name','')).casefold()
        if re.search(r'绝对领域|絶対領域|ニーソ|ニーハイ|thigh[ _-]?highs?\b|pantyhose|leg[ _-]?warmers?\b',label):
            ids.append(i)
    info['alias_materials']=ids
    data['_leg_aliases']=ids
    info['retry']='仅扩展袜类识别，并重新测量闭环与同侧支撑；不改变几何阈值'
    return adapt(data,ref,cfg,out,overrides,report)


def diagnosis(doc,report):
    attempts=doc.get('attempts',[])
    return dict(stage=report.get('stage'),error=report.get('error'),collision=report.get('leg_collision'),
                advice=report.get('suggestion'),leg_review=report.get('leg_review'),
                evidence=doc.get('best_diagnostic'),
                trials=[dict(strategy=t.get('strategy'),failures=t.get('failures',[]),
                             error=t.get('error'),ok=t.get('ok',False)) for t in attempts],
                verified=bool(report.get('ok') and report.get('gate',{}).get('publishable')))
