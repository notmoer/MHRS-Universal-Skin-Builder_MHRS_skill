"""Regression checks on the fixed NSW pl279 template; no game or Blender dependency."""
import hashlib
import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import skirt_chain as sc

TEMPLATE = ROOT / 'template'


@unittest.skipUnless((TEMPLATE / sc.CHAIN).exists(), 'requires the fixed pl279 template')
class TestSkirtChain(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw, cls.mesh, cls.skirt = sc._load(TEMPLATE)
        cls.plans, _ = sc._plan(cls.mesh, cls.skirt, None)
        cls.data = sc._encode(cls.raw, cls.skirt, cls.plans)

    def test_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            result = sc.run(TEMPLATE, out)
            self.assertEqual(json.loads((out / sc.REPORT).read_text('utf-8')), result)
            self.assertEqual(set(out.iterdir()), {out / sc.EXPERIMENT, out / sc.REPORT})
            self.assertEqual((out / sc.EXPERIMENT).read_bytes(), self.data)
            self.assertEqual(hashlib.sha256(self.data).hexdigest(), result['experiment_sha256'])
            self.assertFalse(result['publishable'] or result['runtime_verified'])
            self.assertTrue(result['readback_ok'])
            self.assertEqual(result['groups_reused'], 11)
            self.assertEqual(result['capsules_created'], 17)
            self.assertEqual(result['terminal_spheres_kept'], 11)
            self.assertGreater(result['links_created'], 0)
            self.assertGreaterEqual(result['collisions_created'], 2 * result['links_created'])
            with self.assertRaises(ValueError):
                sc.run(TEMPLATE, out)
            self.assertEqual((TEMPLATE / sc.CHAIN).read_bytes(), self.raw)

    def test_preservation(self):
        changed = {i for i, (x, y) in enumerate(zip(self.raw, self.data)) if x != y}
        allowed = {76}
        for g in self.skirt.values():
            for n in g['nodes'][:-1]:
                allowed.add(n['offset'] + 61)
                self.assertEqual(self.data[n['offset'] + 61], 2)
            self.assertEqual(self.data[g['nodes'][-1]['offset'] + 61], 1)
        self.assertEqual(changed, allowed)

    def test_block_mutations(self):
        first_node, = struct.unpack_from('<Q', self.data, sc.LINKS)
        for offset in (0, 48, 76, 800, 12400, sc.BASE, sc.LINKS, sc.LINKS + 8,
                       sc.LINKS + 20, sc.LINKS + 28, first_node, first_node + 4):
            with self.subTest(offset=offset), self.assertRaises(ValueError):
                altered = bytearray(self.data)
                altered[offset] ^= 1
                sc._verify(altered, self.raw, self.skirt, self.plans)
        for broken in (self.data[:-1], self.data + b'\0'):
            with self.assertRaises(ValueError):
                sc._verify(broken, self.raw, self.skirt, self.plans)

    def test_source_whitelist(self):
        pair = tuple(self.plans[0]['pair'])
        chosen, _ = sc._plan(self.mesh, self.skirt, {pair})
        self.assertEqual(chosen, self.plans[:1])
        no_links, _ = sc._plan(self.mesh, self.skirt, set())
        blob = sc._encode(self.raw, self.skirt, no_links)
        self.assertEqual((len(blob), blob[76]), (13000, 0))
        self.assertTrue(sc.verify(TEMPLATE, blob, set()))
        with self.assertRaises(ValueError):
            sc.verify(TEMPLATE, self.data, set())
        for invalid in ({(19, 19)}, {(20, 19)}, {(19, 30)}, {(0, 28)}, [pair]):
            with self.assertRaises(ValueError):
                sc._plan(self.mesh, self.skirt, invalid)

    def test_reject_unknown_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            (path / sc.CHAIN).write_bytes(self.data)
            with self.assertRaisesRegex(ValueError, 'SHA256 mismatch'):
                sc._load(path)


if __name__ == '__main__':
    unittest.main()
