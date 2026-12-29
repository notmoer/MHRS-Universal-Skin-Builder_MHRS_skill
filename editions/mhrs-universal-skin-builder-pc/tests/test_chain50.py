"""Template-backed tests. Set MHRS_PL279_TEMPLATE for an external fixture."""
from collections import Counter
from copy import copy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import chain50
from mesh_v4 import V4Mesh
import rig
from verify_output import template_path


class Chain50(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            root = template_path()
        except ValueError as exc:
            if '未找到' not in str(exc):
                raise
            raise unittest.SkipTest('local pl279 template not found') from exc
        try:
            cls.chain = (root / 'f_wst279.chain.48').read_bytes()
            cls.jcns = (root / 'f_wst279_drv.jcns.21').read_bytes()
            cls.ref = V4Mesh((root / 'f_wst279.mesh.2109148288').read_bytes())
        except FileNotFoundError as exc:
            raise unittest.SkipTest('pl279 fixture missing: ' + str(exc)) from exc

    def test_groups(self):
        rows = chain50.decode(self.ref, self.chain, self.jcns)
        self.assertEqual(json.loads(json.dumps(rows)), rows)
        self.assertEqual([r['id'] for r in rows], list(range(33)))
        self.assertEqual(Counter(r['part'] for r in rows),
                         dict(hair=19, skirt=11, breast=2, tail=1))
        self.assertEqual([r['setting'] for r in rows], [2]*9 + [1] + [0]*21 + [3, 3])
        self.assertEqual(rows[0]['bones'], ['MhBone_150', 'MhBone_151', 'MhBone_152'])
        self.assertEqual(rows[0]['skin'], rows[0]['bones'][:-1])
        self.assertEqual(rows[19]['parent'], 'MhBone_203')
        self.assertEqual(rows[30]['part'], 'tail')
        self.assertEqual(rows[30]['parent'], 'Waist_00')
        self.assertEqual(rows[30]['skin'], [f'MhBone_{i}' for i in range(235, 243)])
        parents, _, _ = rig.skeleton(self.ref)
        seen = set()
        for row in rows:
            parent = row['parent']
            for bone in row['bones']:
                self.assertNotIn(bone, seen)
                seen.add(bone)
                self.assertEqual(parents[self.ref.name_to_idx[bone]], self.ref.name_to_idx[parent])
                parent = bone
            self.assertEqual(row['skin'], [b for b in row['bones'] if b in self.ref.skin_bone_names])
        self.assertEqual(len(seen), 89)
        self.assertEqual(seen.difference(self.ref.skin_bone_names),
                         {'MhBone_152', 'MhBone_209', 'MhBone_223'})

    def test_sha256_rejects_all_three_modifications(self):
        ref = copy(self.ref)
        ref.b = ref.b[:-1]
        with self.assertRaisesRegex(ValueError, 'MESH SHA256'):
            chain50.decode(ref, self.chain, self.jcns)
        with self.assertRaisesRegex(ValueError, 'CHAIN48 SHA256'):
            chain50.decode(self.ref, self.chain + b'\0', self.jcns)
        with self.assertRaisesRegex(ValueError, 'JCNS21 SHA256'):
            chain50.decode(self.ref, self.chain, self.jcns[:-1])

    def test_group_structure_independently_of_digest(self):
        # Header, pointers, setting, count, terminal hash, UTF-16LE name.
        for offset in (0, 4, 40, 72, 73, 944, 952, 960, 964, 968, 4640):
            with self.subTest(offset=offset):
                data = bytearray(self.chain)
                data[offset] ^= 1
                with self.assertRaises(ValueError):
                    list(chain50._groups(data))
        with self.assertRaises(ValueError):
            list(chain50._groups(self.chain[:1024]))

    def test_wrong_palette(self):
        ref = copy(self.ref)
        ref.skin_to_full = ref.skin_to_full[::-1]
        with self.assertRaisesRegex(ValueError, 'palette'):
            chain50.decode(ref, self.chain, self.jcns)

    def test_wrong_parent(self):
        parents, world, inverse = rig.skeleton(self.ref)
        parents[self.ref.name_to_idx['MhBone_150']] = self.ref.name_to_idx['Waist_00']
        with patch.object(rig, 'skeleton', return_value=(parents, world, inverse)):
            with self.assertRaisesRegex(ValueError, 'parent'):
                chain50.decode(self.ref, self.chain, self.jcns)
