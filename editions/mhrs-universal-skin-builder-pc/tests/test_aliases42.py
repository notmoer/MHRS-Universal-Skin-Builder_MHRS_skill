"""Synthetic PMX name fixtures, independent of game files and model archives."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import aliases42
import rig


def palette():
    keys = {'Waist_00', 'Head_00', 'Neck_00', 'Spine_00', 'Spine_01'}
    for s in 'LR':
        keys.update(f'{s}_{part}_{j:02d}' for part in ('Arm', 'Leg') for j in range(4))
        ids = [i for i in range(16) if i != 9] if s == 'L' else range(15)
        keys.update(f'{s}_Finger_{i:02d}' for i in ids)
    return keys


def mapped(names, pal=None):
    # Keep required anchors out of each case's name dialect. Parent=-1 makes
    # a missed alias observable instead of silently inheriting a match.
    base = ['下半身', '頭', '上半身'] + [s+p for s in '左右'
                                   for p in ('腕', 'ひじ', '手首', '足', 'ひざ', '足首')]
    bones = [dict(name=n, parent=-1) for n in base+names]
    targets, _, _ = rig._map(bones, palette() if pal is None else pal)
    return targets[len(base):]


class Aliases42Tests(unittest.TestCase):
    def test_mmd(self):
        self.assertEqual(mapped(['左足Ｄ', '右ひざD', '左足首D', '右足先ＥＸ', '左肩P', '右肩C',
                                 '右腕捩1', '左手捻２', '左親指０', '左親指１', '右親指２',
                                 '左薬指１', '右薬指１', '右人差し指３']),
                         ['L_Leg_00', 'R_Leg_01', 'L_Leg_02', 'R_Leg_03', 'L_Arm_00', 'R_Arm_00',
                          'R_Arm_01', 'L_Arm_02', 'L_Finger_00', 'L_Finger_01', 'R_Finger_02',
                          'L_Finger_10', 'R_Finger_09', 'R_Finger_05'])

    def test_mixamo_and_legacy_leg(self):
        self.assertEqual(mapped(['mixamorig:LeftLeg', 'mixamorig:LeftUpLeg', 'mixamorig1:RightLeg',
                                 'mixamorig:RightHandThumb1', 'mixamorig:LeftHandRing3',
                                 'RightLeg', 'RightUpLeg', 'LeftLeg']),
                         ['L_Leg_01', 'L_Leg_00', 'R_Leg_01', 'R_Finger_00', 'L_Finger_12',
                          'R_Leg_01', 'R_Leg_00', 'L_Leg_00'])

    def test_vroid_complete_rig(self):
        words = ['C_Hips', 'C_Spine', 'C_Chest', 'C_Neck', 'C_Head']
        for side in 'LR':
            words.extend(side+'_'+part for part in ('Shoulder', 'UpperArm', 'LowerArm', 'Hand',
                                                     'UpperLeg', 'LowerLeg', 'Foot', 'ToeBase'))
            words.extend(side+'_'+finger+str(i) for finger in ('Thumb', 'Index', 'Middle', 'Ring', 'Little')
                         for i in (1, 2, 3))
        bones = [dict(name='J_Bip_'+word, parent=-1) for word in words]
        keys, anchors, _ = rig._map(bones, palette())
        self.assertEqual(set(anchors), palette())
        self.assertEqual(keys[13:28], sorted(k for k in palette() if k.startswith('L_Finger_')))

    def test_ue_and_template_spine(self):
        self.assertEqual(mapped(['spine_01', 'spine_02', 'spine_03', 'neck_01', 'ball_r',
                                 'upperarm_twist_01_l', 'lowerarm_r', 'thumb_01_l', 'ring_02_r']),
                         ['Spine_00', 'Spine_01', 'Spine_01', 'Neck_00', 'R_Leg_03',
                          'L_Arm_01', 'R_Arm_02', 'L_Finger_00', 'R_Finger_10'])
        self.assertEqual(mapped(['Spine_00', 'Spine_01', 'L_Arm_01', 'R_Finger_09']),
                         ['Spine_00', 'Spine_01', 'L_Arm_01', 'R_Finger_09'])

    def test_rigify(self):
        spine = ['DEF-spine'] + [f'DEF-spine.{i:03d}' for i in range(1, 7)]
        self.assertEqual(mapped(spine+['DEF-upper_arm.L', 'DEF-forearm.R.001', 'DEF-f_index.02.L',
                                       'DEF-thumb.03.R', 'DEF-shin.R']),
                         ['Waist_00', 'Spine_00', 'Spine_01', 'Spine_01', 'Neck_00', 'Neck_00', 'Head_00',
                          'L_Arm_01', 'R_Arm_02', 'L_Finger_04', 'R_Finger_02', 'R_Leg_01'])

    def test_biped(self):
        self.assertEqual(mapped(['Bip001 Pelvis', 'Bip001 Spine', 'Bip001 Spine1', 'Bip001 L Forearm',
                                 'Bip001 R Calf', 'Bip001_L_Toe0', 'Bip001 L Finger0',
                                 'Bip001 L Finger01', 'Bip001 R Finger42']),
                         ['Waist_00', 'Spine_00', 'Spine_01', 'L_Arm_02', 'R_Leg_01', 'L_Leg_03',
                          'L_Finger_00', 'L_Finger_01', 'R_Finger_14'])

    def test_sides_and_digit_labels(self):
        self.assertEqual(mapped(['左侧上臂', '前臂.右', '左鎖骨', '右腳踝', '左膝盖', '右大拇指０',
                                 'LeftIndexProximal', 'MiddleIntermediate.R', '左無名指3',
                                 'RightLittleDistal', 'LeftThumb1', 'LeftThumb2', 'LeftThumb3']),
                         ['L_Arm_01', 'R_Arm_02', 'L_Arm_00', 'R_Leg_02', 'L_Leg_01', 'R_Finger_00',
                          'L_Finger_03', 'R_Finger_07', 'L_Finger_12', 'R_Finger_14',
                          'L_Finger_00', 'L_Finger_01', 'L_Finger_02'])

    def test_reject_unsafe_guesses(self):
        self.assertEqual(mapped(['hand', 'upperarm', 'L_arm_R', 'LeftFootIK', 'MCH-hand.R', 'Head_end',
                                 'J_Sec_L_Hand', 'R_Hand_CTRL', 'Hand.L.001', 'LeftHandThumb4']), [None]*10)
        pal = palette() - {'L_Finger_02'}
        self.assertEqual(mapped(['J_Bip_L_Ring1', '左薬指１', '右薬指１'], pal), [None, None, 'R_Finger_09'])

    def test_conflicts_controls_and_priority(self):
        aliases = {'左腕': 'L_Arm_01', 'leftarm': 'L_Arm_01', 'rightarm': 'R_Arm_01', '首': 'Neck_00'}
        bones = [dict(name='左腕', en_name='RightArm'), dict(name='CTRL.L', en_name='LeftArm'),
                 dict(name='左腕', flags=0x20), dict(name='不明', en_name='LeftArm'),
                 dict(name='左腕捩', en_name='LeftArm'), dict(name='左腕'), dict(name='首')]
        rows = aliases42.resolve(bones, palette()-{'Neck_00'}, aliases, rig._clean)
        self.assertEqual([k for k, _, _ in rows], [None]*3+['L_Arm_01']*3+[None])
        self.assertEqual([r for _, _, r in rows[:3]], ['conflict', 'control', 'control'])
        self.assertLess(rows[5][1], rows[3][1])
        self.assertLess(rows[3][1], rows[4][1])
        self.assertEqual(rows[6][2], 'not_in_palette')


if __name__ == '__main__':
    unittest.main()
