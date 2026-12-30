"""Asset-free controls for the fitted skirt edit and readback gate."""
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import cloth_layers as cl
import diagnose
import leg_collision as lc
import skirt_pose as sp


class Rig:
    palette = np.arange(2)

    def fk(self,pose):
        mat = np.stack([np.eye(4)[:3]]*2)
        if pose == diagnose.POSES['roll']:
            mat[1,0,0] = mat[1,2,2] = -1
        return None,mat


class LayerTests(unittest.TestCase):
    def setUp(self):
        a = np.array([[.1,0,0],[.1,.03,0],[.1,0,.03]])
        self.x = np.vstack([a,a+[.001,0,0],a-[.05,0,0]]).astype('f').astype(float)
        self.f = np.arange(9).reshape(-1,3)
        self.si,self.li = np.array([0,1]),np.array([2])
        self.j = np.zeros((9,1),int)
        self.w = np.full((9,1),255)

    def guard(self):
        return cl.Guard(self.x,self.f,self.si,self.li)

    def test_pair_moves_together_and_survives_split_selection(self):
        g = self.guard()
        self.assertEqual(g.info['matched_pairs'],1)
        hot = {'poses':{'run':{'skirt_face_ids':[0]}}}
        y = lc._propose(self.x,self.f,self.si,hot,.001,g)
        b = {'run':np.array([1,0])}; t = {'run':np.array([0,0])}
        y,n = lc._islands(self.x,y,self.f[self.si],b,t,g)
        self.assertEqual(n,1)
        self.assertGreater(y[3,0],self.x[3,0])
        np.testing.assert_allclose((y-self.x)[:3],(y-self.x)[3:6],atol=1e-7)
        check = g.check(Rig(),self.x,y,self.j,self.w)
        self.assertTrue(check['ok'])
        self.assertEqual(set(check['poses']),set(diagnose.POSES)|{'bind'})
        # A global winding flip during export must not affect the report.
        flip = cl.Guard(self.x,self.f[:,::-1],self.si,self.li)
        self.assertEqual(check,flip.check(Rig(),self.x,y,self.j,self.w))

    def test_layer_passed_through_without_intersections(self):
        g = self.guard()
        y = self.x.copy(); y[:3,0] += .0015
        self.assertEqual(len(sp.pairs(y[self.f[:1]],y[self.f[1:2]])),0)
        self.assertTrue(g._gaps(self.x,y,g.left,g.right).all())
        self.assertFalse(g.check(Rig(),self.x,y,self.j,self.w)['ok'])

    def test_reverse_seam_and_fixed_partner(self):
        self.x[3:6] = self.x[:3]
        self.f[1] = [5,4,3]
        g = self.guard()
        self.assertEqual(g.info['reverse_pairs'],1)
        y = self.x.copy(); y[:6,0] += .001
        self.assertTrue(g.check(Rig(),self.x,y,self.j,self.w)['ok'])
        self.x[3:6,0] += .001
        self.si = np.array([0])
        self.assertTrue(self.guard().locked[:3].all())

    def test_exposed_trim_touch_is_not_lining(self):
        self.x[3:6] = self.x[:3]+[0,.03,0]
        g = self.guard()
        self.assertEqual(len(g.pair),0)
        y = self.x.copy(); y[:6,0] += .001
        self.assertTrue(g.check(Rig(),self.x,y,self.j,self.w)['ok'])

    def test_unmatched_panel_new_strict_hit(self):
        self.x[3:6] = [[.1004,.01,-.01],[.1016,.01,.01],[.1004,.01,.025]]
        y = self.x.copy(); y[:3,0] += .001
        result = self.guard().check(Rig(),self.x,y,self.j,self.w)
        self.assertFalse(result['ok'])
        self.assertEqual(result['crossing_faces'],[[0,1]])

    def test_skin_divergence_detected_only_in_roll(self):
        # Rotate around the first panel's origin on the second bone.
        self.x[:,0] -= self.x[0,0].item()
        self.j[3:6] = 1
        y = self.x.copy(); y[:6,0] -= .001
        result = self.guard().check(Rig(),self.x,y,self.j,self.w)
        self.assertEqual(result['failed_pose'],'roll')
        self.assertEqual(result['gap_faces'],[[0,1]])


if __name__=='__main__':
    unittest.main()
