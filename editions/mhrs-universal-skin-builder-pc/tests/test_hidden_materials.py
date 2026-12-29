"""PMX material visibility tests with synthetic geometry and no game assets."""
import contextlib
import io
import json
from pathlib import Path
from struct import pack
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import run_pipeline as pipeline
import tex_build


def pmx_bytes(rows):
    # PMX 2.0, UTF-8, one-byte indices, one bone and two overlapping triangles.
    raw = bytearray(b'PMX ' + pack('<f9B', 2, 8, 1, 0, 1, 1, 1, 1, 1, 1))
    raw += bytes(16) + pack('<i', 6)
    for z in (0, 1):
        for x, y in ((0, 0), (0, 1), (1, 0)):
            raw += pack('<8fBBf', x, y, z, 0, 0, 1, x, y, 0, 0, 1)
    raw += pack('<i', 3 * sum(n for _, _, n in rows))
    for _, alpha, n in rows:
        raw += (bytes((3, 4, 5)) if alpha <= 0 else bytes((0, 1, 2))) * n
    raw += pack('<ii', 1, 11) + b'missing.png' + pack('<i', len(rows))
    for name, alpha, n in rows:
        label = name.encode('utf8')
        raw += pack('<i', len(label)) + label + bytes(4)
        raw += pack('<4f', 1, 1, 1, alpha) + bytes(7 * 4 + 1 + 5 * 4)
        raw += pack('<bbBBBii', 0 if alpha <= 0 else -1, -1, 0, 1, 0, 0, 3 * n)
    raw += pack('<ii', 1, 4) + b'Root' + bytes(4 + 12) + pack('<biH', -1, 0, 0)
    return raw + bytes(12 + 4 * 4)


class HiddenMaterials(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.path = self.root / 'sample.pmx'

    def load(self, rows):
        raw = pmx_bytes(rows)
        self.path.write_bytes(raw)
        _, data = pipeline.select(self.path, self.root, None, [], None)
        self.assertEqual(self.path.read_bytes(), raw)
        return data

    def test_hidden_decals_do_not_reach_mesh_or_atlas(self):
        rows = [('crystal', 0, 156), ('eye', 1, 488), ('表情', 0, 64),
                ('cheek', 0, 40), ('body', 1, 16199), ('forehead', 0, 26)]
        data = self.load(rows)
        self.assertEqual(data['_hidden_removed'], [dict(name=k, faces=n) for k,a,n in rows if a == 0])
        self.assertEqual(data['faces'], [0, 1, 2] * 16687)
        self.assertEqual([m['name'] for m in data['materials']], [r[0] for r in rows])
        self.assertEqual([m['face_start'] for m in data['materials']], [0,0,1464,1464,1464,50061])
        self.assertEqual([m['face_vertex_count'] for m in data['materials']], [0,1464,0,0,48597,0])
        self.assertEqual([(i,n) for i,n,*_ in tex_build._inputs(data,self.root)], [(1,488),(4,16199)])
        meta = data['meta']
        self.assertEqual(meta['used_texture_indices'], [])
        self.assertEqual((meta['triangle_count'],meta['face_index_count']), (16687,50061))
        self.assertTrue(meta['checks']['material_sum_matches'])
        for key in ('material_face_vertices_sum','face_index_count'):
            self.assertEqual(meta['checks'][key], 50061)
        self.assertEqual(pipeline.strip_hidden(data), [])

    def test_exact_cutoff_and_empty_ranges(self):
        data = self.load([('eye', 1e-7, 1), ('off', -0.1, 2), ('empty', 0, 0), ('veil', 0.5, 1)])
        self.assertEqual(data['_hidden_removed'], [dict(name='off', faces=2)])
        self.assertEqual(data['faces'], [0,1,2] * 2)

    def test_visible_only(self):
        data = self.load([('visible', 1, 2)])
        self.assertEqual(data['_hidden_removed'], [])
        self.assertEqual(data['faces'], [0,1,2] * 2)

    def test_reject_invalid_ranges_before_mutating(self):
        for left, right in ((-3,9), (2,4), (3,6)):
            data = self.load([('one', 1, 1), ('two', 1, 1)])
            first, second = data['materials']
            first.update(alpha=0, face_vertex_count=left)
            second.update(face_start=left, face_vertex_count=right)
            with self.subTest(left=left), self.assertRaises(ValueError):
                pipeline.strip_hidden(data)
            self.assertEqual(first['face_vertex_count'], left)

    def test_all_hidden_is_reported_and_blocked_before_rigging(self):
        self.path.write_bytes(pmx_bytes([('hidden', 0, 1)]))
        out = self.root / 'result'
        (self.root / Path(pipeline.MESH).name).touch()
        args = ['run_pipeline.py','--input',str(self.path),'--choice','3','--out',str(out)]
        with patch.object(sys,'argv',args), patch.object(pipeline,'template_path',return_value=self.root), \
             patch('mesh_v4.V4Mesh'), patch('geometry.validate'), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(pipeline.main(), 3)
        report = json.loads((out/'pipeline_report.json').read_text('utf8'))
        self.assertEqual(report['stage'], 'INPUT')
        self.assertFalse(report['publishable'])
        self.assertEqual(report['input']['triangles'], 0)
        self.assertEqual(report['input']['hidden_materials_removed'], [dict(name='hidden',faces=1)])
        self.assertFalse((out/'candidate').exists())
