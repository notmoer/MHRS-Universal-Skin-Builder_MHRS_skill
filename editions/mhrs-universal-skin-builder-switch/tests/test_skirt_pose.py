import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import skirt_pose as sp


class PoseTests(unittest.TestCase):
    def setUp(self):
        self.a = np.array([[[-1.,-1.,0.],[1.,-1.,0.],[0.,1.,0.]]])
        self.b = np.array([[[0.,-.4,-1.],[0.,-.4,1.],[0.,.4,0.]]])

    def test_strict_and_symmetry(self):
        for a,b in [(self.a,self.b),(self.b,self.a),(self.a[:,::-1],self.b)]:
            self.assertEqual(sp.crossings(a,b).tolist(),[True])
            self.assertEqual(sp.pairs(a,b).tolist(),[[0,0]])

    def test_touches_degenerate_and_coplanar(self):
        for b in [self.a,self.b+[0,0,1],self.b+[0,2,0],self.b*0]:
            self.assertFalse(sp.crossings(self.a,b)[0])
            self.assertEqual(sp.pairs(self.a,b).shape,(0,2))

    def test_disjoint_line_intervals(self):
        # Both triangles straddle the other's plane, but not the same line segment.
        b = self.b+[0.,2.,0.]
        self.assertFalse(sp.crossings(self.a,b)[0])

    def test_grid_matches_cartesian_pairs(self):
        rng = np.random.default_rng(9)
        a,b = rng.random((15,3,3)),rng.random((12,3,3))
        i,j = np.indices((len(a),len(b))).reshape(2,-1)
        direct = np.column_stack([i,j])[sp.crossings(a[i],b[j])]
        np.testing.assert_array_equal(sp.pairs(a,b),direct)

    def test_select(self):
        data = dict(faces=list(range(12)),bones=[dict(name='qun_12_9'),dict(name='左足D')],
                    materials=[dict(name=n,face_vertex_count=3,face_start=3*i)
                               for i,n in enumerate(['下装','裙装饰','Body','下装'])],
                    weights=[[(int(i>=6),1.)] for i in range(12)])
        ref = SimpleNamespace(skin_bone_names=['L_Leg_00'])
        si,li,_ = sp._select(data,ref,np.zeros((12,1),int),np.full((12,1),255))
        self.assertEqual(si.tolist(),[0])
        self.assertEqual(li.tolist(),[2])

    def test_shape_guard(self):
        face = np.array([[0,1,2]])
        self.assertFalse(sp._safe_change(self.a[0],self.a[0,::-1],face))
        self.assertFalse(sp._safe_change(self.a[0],self.a[0]*2,face))
        self.assertTrue(sp._safe_change(self.a[0],self.a[0]*1.01,face))

    def test_no_pose_regression(self):
        def result(x,y):
            return dict(total_pairs=x+y, poses={'idle':dict(pairs=x),'roll':dict(pairs=y)})
        old = result(0,8)
        self.assertFalse(sp.improves(old,old))
        self.assertFalse(sp.improves(old,result(1,2)))
        self.assertTrue(sp.improves(old,result(0,7)))


if __name__=='__main__':
    unittest.main()
