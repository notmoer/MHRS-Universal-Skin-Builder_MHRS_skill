"""Conservative, whole-name PMX bone resolution. No hierarchy or weight edits."""
import re
import unicodedata


_SIDES = {'L': ('left', '左侧', '左側', '左', 'l'),
          'R': ('right', '右侧', '右側', '右', 'r')}
_BODY = {
    'Waist_00': 'hip 骨盆 髋部 髖部 腰部 骨盤',
    'Spine_00': '脊椎 脊柱 脊骨 脊柱1 脊椎1 背骨',
    'Spine_01': '胸部 脊椎2 脊柱2 脊柱3 脊椎3 spine3 spine02 spine03 spine04 spine05',
    'Neck_00': '颈部 頸 頸部 脖 neck1 neck01 neck02',
    'Head_00': '头部 頭部 head1 head01',
}
_LIMB = {
    'Arm_00': '锁骨 鎖骨 肩膀 肩部 collar collarbone',
    'Arm_01': '上臂 上腕骨 手臂 肱骨 humerus',
    'Arm_02': '下臂 前臂 手肘 肘部 肘关节 肘關節',
    'Arm_03': '手掌 腕关节 腕關節',
    'Leg_00': '腿 上腿 股骨 太もも 腿部',
    'Leg_01': '下腿 膝盖 膝蓋 膝关节 膝關節 脛 すね tibia',
    'Leg_02': '踝 踝关节 踝關節 腳 腳踝 足踝',
    'Leg_03': '脚趾 腳趾 足指 爪先 つまさき toe0 ball',
}
_FINGERS = ('thumb 拇指 大拇指 親指', 'index fore 食指 人指 人差指 人差し指',
            'middle 中指', 'ring 无名指 無名指 薬指', 'pinky little 小指')
_CONTROL = re.compile(r'ik|fk|ctrl|control|pole|target|helper|dummy|socket|控制|操作|補助|辅助|コントロール|^(?:org|mch)')
_PREFIX = re.compile(r'^(mixamorig\d*|jbip|bip\d+|def)')


def _parts(raw, clean):
    # rig._clean removes mixamorig, so identify the dialect *before* calling it.
    raw = unicodedata.normalize('NFKC', raw or '').strip().lower()
    raw = re.sub(r'^armature[|:]', '', raw)
    compact = re.sub(r'[\s_.:+\-]', '', raw)
    m = _PREFIX.match(compact)
    prefix, word = (m[1], compact[m.end():]) if m else ('', compact)
    if prefix == 'jbip' and word.startswith('c') and word[1:] in (
            'hips', 'spine', 'chest', 'upperchest', 'neck', 'head'):
        word = word[1:]
    return prefix, clean(word)


def _sided(word):
    # Try both ends against a complete vocabulary, not the first L/R character:
    # lowerarm.R and ring_01.L also start with apparent side markers.
    for side, labels in _SIDES.items():
        for label in labels:
            if word.startswith(label):
                yield side, word[len(label):]
            if word.endswith(label):
                yield side, word[:-len(label)]


def _vocabulary(aliases, palette):
    body = {w: key for key, words in _BODY.items() for w in words.split()}
    limbs = {w: key for key, words in _LIMB.items() for w in words.split()}
    # Share rig's original word list for dialect-prefixed and expanded side labels.
    for word, key in aliases.items():
        if key.startswith(('L_Arm_', 'L_Leg_')) and word.startswith('左'):
            limbs[word[1:]] = key[2:]
    digits = {}
    for side in _SIDES:
        # Never infer a contiguous numeric offset: the left palette can skip 09.
        keys = sorted(k for k in palette if re.fullmatch(side + r'_Finger_\d+', k))
        if len(keys) == 15:
            digits[side] = keys
    return body, limbs, digits


def _finger(part, prefix, side, digits, seen):
    if side not in digits:
        return None
    if prefix.startswith('bip'):
        m = re.fullmatch(r'finger([0-4])([12]?)', part)
        if m:
            return digits[side][3*int(m[1]) + int(m[2] or 0)]
    m = re.fullmatch(r'(hand|f)?([a-z一-鿿し]+?)(?:finger)?(0?[0-3]|proximal|intermediate|distal|metacarpal)', part)
    if not m:
        return None
    tag, root, joint = m.groups()
    for finger, words in enumerate(_FINGERS):
        if root not in words.split():
            continue
        if joint.isdigit():
            # MMD thumbs use 0,1,2. UE/Rigify use 01,02,03; Mixamo and
            # J_Bip use 1,2,3. Don't shift an isolated legacy thumb1/2.
            start = 1
            if finger == 0 and not tag and not prefix and len(joint) == 1:
                start = int((side, root+'3') in seen and (side, root+'0') not in seen)
            j = int(joint) - start
        else:
            chain = ('proximal', 'intermediate', 'distal')
            if finger == 0 and (side, (tag or '')+root+'metacarpal') in seen:
                chain = ('metacarpal', 'proximal', 'distal')
            if joint not in chain:
                return None
            j = chain.index(joint)
        if 0 <= j < 3:
            return digits[side][3*finger+j]
    return None


def resolve(bones, palette, aliases, clean):
    """Return (palette key or None, anchor rank, reason) per source bone.

    Primary/English legacy names rank 0/1, dialects 2/3, secondary segments
    4/5 and twists or MMD helpers 6/7. Unknowns are left to rig's parent pass.
    """
    body, limbs, digits = _vocabulary(aliases, palette)
    names = [tuple(_parts(b.get(field), clean) for field in ('name', 'en_name'))
             for b in bones]
    # Keep evidence local to a name column and dialect, not the whole scene.
    evidence = {}
    for b, pair in zip(bones, names):
        if b.get('flags', 0) & 0x20 or _CONTROL.search(pair[0][1]):
            continue
        for field, (prefix, word) in enumerate(pair):
            seen = evidence.setdefault((field, prefix), set())
            seen.add(word)
            seen.update(_sided(word))

    def match(field, prefix, word):
        seen = evidence.get((field, prefix), set())
        if not word or _CONTROL.search(word):
            return None
        if prefix == 'def':
            # Rigify's standard DEF-spine.006 is the head. Only infer these
            # numbered roles for the seven-segment layout, not custom chains.
            if {'spine',*(f'spine{i:03}' for i in range(1,7))} <= seen and 'spine007' not in seen:
                chain = {'spine': 'Waist_00', 'spine001': 'Spine_00',
                         'spine002': 'Spine_01', 'spine003': 'Spine_01',
                         'spine004': 'Neck_00', 'spine005': 'Neck_00', 'spine006': 'Head_00'}
                if word in chain:
                    return chain[word], 2, 'rigify'
            if re.fullmatch(r'(?:upperarm|forearm|thigh|shin)[lr]00[1-9]', word):
                return aliases.get(word[:-3]), 4, 'rigify_segment'
        # UE spine_01 is the lower spine, but the template's Spine_01 is
        # upper. Require positive UE evidence and no template Spine_00.
        if word == 'spine01' and 'spine00' not in seen and 'spine02' in seen:
            return 'Spine_00', 2, 'ue'
        legacy = aliases.get(word)
        if legacy and not prefix and not word.endswith(('leg', 'thumb1', 'thumb2')) and not re.match(r'(?:leg|thumb[12])(?:left|right|[lr])$', word):
            return legacy, 0, 'alias'
        if word in body:
            return body[word], 2, 'body'
        for side, part in _sided(word):
            if part == 'leg' and (prefix.startswith('mixamorig') or (side, 'upleg') in seen):
                return side+'_Leg_01', 2, 'mixamo'
            finger = _finger(part, prefix, side, digits, seen)
            if finger:
                return finger, 2, 'finger'
            if part in limbs:
                return side+'_'+limbs[part], 2, prefix or 'limb'
            plain = re.sub(r'(?<=[足膝ざ首])d$|(?<=足先)ex$|(?<=肩)[pc]$', '', part)
            plain = re.sub(r'(腕|手)[捩捻]\d*$', lambda m: '腕' if m[1]=='腕' else 'ひじ', plain)
            plain = re.sub(r'^(upperarm|lowerarm|forearm|thigh|calf)twist\d*$', r'\1', plain)
            if plain != part and plain in limbs:
                return side+'_'+limbs[plain], 6, 'helper'
        if legacy:
            return legacy, 2 if prefix else 0, prefix or 'alias'
        return None

    results = []
    for b, pair in zip(bones, names):
        if b.get('flags', 0) & 0x20 or _CONTROL.search(pair[0][1]):
            results.append((None, 99, 'control'))
            continue
        hits = []
        for field, (prefix, word) in enumerate(pair):
            hit = match(field, prefix, word)
            if hit and hit[0]:
                key, rank, why = hit
                hits.append((key, rank+field, why))
        if not hits:
            results.append((None, 99, 'unmatched'))
        elif len(hits) == 2 and hits[0][0] != hits[1][0]:
            results.append((None, 99, 'conflict'))
        elif hits[0][0] not in palette:
            results.append((None, 99, 'not_in_palette'))
        else:
            # Do not promote a localized helper to a main joint via en_name.
            results.append(hits[0])
    return results
