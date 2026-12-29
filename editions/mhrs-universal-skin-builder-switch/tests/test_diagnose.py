"""Generated geometry only: no private template, model, or texture fixtures."""
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import diagnose as d
import rig


def _mesh():
    names = ['Root', 'Head_00'] + sorted({n for p in d.POSES.values() for n in p})
    n = len(names)
    parents = np.zeros(n, np.int32)
    parents[0] = -1
    parents[1] = names.index('Spine_00')
    bind = np.repeat(np.eye(4)[None], n, axis=0)
    bind[1, 1, 3] = .5
    bind[parents[1], :3, :3] = d._rotation(0, .4, -.2)
    palette = list(reversed(range(n)))
    # Disconnected tetrahedra, one per tested bone. All valid edges are rigid.
    tri = [0, 1, 2, 0, 2, 3, 3, 1, 2, 0, 1, 3]
    p = np.tile([[-.09, .48, .09], [.09, .48, .09], [0., .67, .09], [0., .50, -.09]], (n, 1)).astype('<f4')
    w = np.zeros((4*n, 16), np.uint8)
    w[:, 0] = np.repeat(palette, 4)
    w[:, 8] = 255
    models = [dict(ibs=i*len(tri), ic=len(tri), vbs=i*4, mat=0) for i in range(n)]
    return SimpleNamespace(b=b'synthetic', nverts=len(p), bone_names=names, skin_count=n, skin_to_full=palette,
                           lods=[[dict(models=models)]], indices=np.tile(tri, n), mat_count=1,
                           streams={0:p.view(np.uint8), 2:np.zeros((4*n, 4), np.uint8), 4:w},
                           source_vertices=np.arange(len(p))+900,
                           skeleton=(parents, bind, np.linalg.inv(bind)))


class TestDiagnose(unittest.TestCase):
    def setUp(self):
        mocked = patch.object(rig, 'skeleton', side_effect=lambda m: m.skeleton)
        mocked.start()
        self.addCleanup(mocked.stop)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.image = Path(tmp.name)/'preview.png'
        self.atlas = np.array([[[255, 128, 11, 255]]], np.uint8)
        self.template = _mesh()
        self.mesh = _mesh()

    def test_valid_all_poses_and_png(self):
        with patch.object(d, '_SIZE', 72):
            report = d.check([self.mesh], self.template, [self.atlas], self.image)
        json.dumps(report, allow_nan=False)
        self.assertTrue(report['ok'], report['failed'])
        self.assertEqual(11, len(report['poses']))
        for pose in report['poses'].values():
            self.assertEqual(pose['edges'], len(self.mesh.indices))
            self.assertLess(pose['e']['max'], 1e-10)
            self.assertEqual(pose['e'], pose['baseline']['e'])
        with Image.open(self.image) as im:
            self.assertEqual(im.size, (4*72, 2*(72+26)))
            self.assertIn((255, 128, 11), set(im.getdata()))

    def test_last_model_wrong_weight_is_not_sampled_away(self):
        self.mesh.streams[4][-1, 0] = self.mesh.skin_to_full.index(self.mesh.bone_names.index('Spine_00'))
        with patch.object(d, '_SIZE', 72):
            report = d.check([self.mesh], self.template, [self.atlas], self.image)
        self.assertTrue(report['preview_ok'], report['failed'])
        self.assertFalse(report['ok'])
        bend = report['poses']['bend']
        self.assertIn('e.max>baseline', bend['failed'])
        self.assertEqual(bend['worst']['model'], self.mesh.skin_count-1)
        self.assertIn(self.mesh.nverts-1+900, bend['worst']['source_vertices'])

    def test_no_intermediate_png_fallback(self):
        Image.new('RGB', (2, 2)).save(self.image)
        report = d.check([self.mesh], self.template, [], self.image)
        self.assertTrue(report['poses_ok'], report['failed'])
        self.assertFalse(report['preview_ok'])
        self.assertFalse(report['ok'])
        self.assertIn('missing atlas', str(report['failed']))

    def test_parent_fk_nonidentity_bind_and_reversed_palette(self):
        sk = d._Rig(self.mesh)
        scene = d._Scene([self.mesh], sk)
        world, skin = sk.fk({'Spine_00': (np.pi/2, 0, 0)})
        np.testing.assert_allclose(world[1, :3, 3], [0, 0, .5], atol=1e-10)
        x, y, z = scene.p[4]
        np.testing.assert_allclose(scene.lbs(skin)[4], [x, -z, y], atol=1e-10)

    def test_invalid_joint_and_cycle(self):
        self.mesh.streams[4][-1, 0] = self.mesh.skin_count
        rep = d.check([self.mesh], self.template, [self.atlas], self.image)
        self.assertFalse(rep['ok'])
        self.assertIn('joint out of range', str(rep['failed']))
        self.template.skeleton[0][0] = 0
        rep = d.check([self.mesh], self.template, [self.atlas], self.image)
        self.assertIn('parent cycle', str(rep['failed']))

    def test_shared_depth_nonconstant_uv_and_holes(self):
        # Coprojected triangles with crossing depths; neither face has a global sort order.
        q = np.array([[0, 0, 1], [20, 0, -1], [0, 20, 1], [0, 0, 0], [20, 0, 0], [0, 20, 0]], float)
        uv = np.tile([[0., 0.], [1., 0.], [0., 1.]], (2, 1))
        scene = SimpleNamespace(t=np.arange(6).reshape(2, 3), mat=np.array([0, 1]), heat=np.ones(6))
        front = np.array([[[255, 0, 0, 255]], [[0, 255, 0, 255]]], np.uint8)
        back = np.array([[[0, 0, 255, 255]]], np.uint8)
        image = d._raster(q, scene, uv, [front, back])[0]
        self.assertEqual(image.getpixel((1, 1)), (255, 0, 0))
        self.assertEqual(image.getpixel((1, 16)), (0, 255, 0))
        self.assertEqual(image.getpixel((16, 1)), (0, 0, 255))
        front[0, 0, 3] = 0
        self.assertEqual(d._raster(q, scene, uv, [front, back])[0].getpixel((1, 1)), (0, 0, 255))


if __name__ == '__main__':
    unittest.main()
