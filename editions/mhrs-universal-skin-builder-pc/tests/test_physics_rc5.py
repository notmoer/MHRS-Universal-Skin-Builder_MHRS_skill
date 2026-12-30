"""Tiny strips only: no model files, Blender or native physics required."""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import chain50
import physics50 as phy
import rig
import skirt_source


class PhysicsRC5(unittest.TestCase):
    def setUp(self):
        self.rows = [dict(index=i, name='hair_' + str(i), parent=i-1,
                          weighted_vertices=n, target='Head_00') for i,n in enumerate((2,1,1))]
        self.xyz = np.array([[.10,y,0.] for y in (.54,.46,.45,.40)])
        self.tri = np.array([[0,1,2],[1,2,3]])
        self.trace = dict(vertex=np.arange(4), bone=np.array([0,0,1,2]), weight=np.ones(4))
        self.names = ['Head_00','Waist_00','Spine_01','A','B','C','D','E']
        self.ref = SimpleNamespace(skin_bone_names=self.names)
        self.bind = np.tile(np.eye(4),(8,1,1))
        # A-B-C: 20 mm then 80 mm. D-E: nearer but points backwards.
        self.bind[3:,:3,3] = [[.18,.50,0],[.18,.48,0],[.18,.40,0],[.1,.50,0],[.1,.60,0]]
        self.chains = [dict(id=i,part='hair',bones=list(s),skin=list(s))
                       for i,s in enumerate(('ABC','DE'))]

    def plan(self, chains):
        sk = SimpleNamespace(names=self.names, bind=self.bind)
        with patch.object(phy.diagnose,'_Rig',return_value=sk):
            return phy.build_plan(self.rows,self.xyz,self.ref,chains,['hair'],self.trace,self.tri)

    def test_near_reversed_chain_does_not_win(self):
        plan,_ = self.plan(self.chains[::-1])
        self.assertEqual([a['chain'] for a in plan['assignments']], [0,0,0])
        with self.assertRaises(ValueError):
            self.plan(self.chains[1:])

    def test_baked_shape_does_not_relocate_root(self):
        expected=self.plan(self.chains)
        sk=SimpleNamespace(names=self.names,bind=self.bind)
        changed=self.xyz.copy()
        with patch.object(phy.diagnose,'_Rig',return_value=sk):
            def replay():
                return phy.build_plan(self.rows,changed,self.ref,self.chains,['hair'],self.trace,self.tri,rest=self.xyz)
            changed[1,1]+=.001
            self.assertEqual(expected,replay())
            changed[1,1]+=.002
            with self.assertRaises(ValueError):replay()

    def test_arc_and_helper(self):
        plan,_ = self.plan(self.chains[:1])
        targets = plan['assignments'][1]['targets']
        self.assertAlmostEqual(targets['B'], .625)
        self.assertAlmostEqual(targets['C'], .375)
        self.chains[0]['skin'] = ['A','C']
        plan,_ = self.plan(self.chains[:1])
        self.assertAlmostEqual(plan['assignments'][1]['targets']['C'], .5)
        self.assertNotIn('B',plan['assignments'][1]['targets'])

    def test_root_band_and_residual_anchor(self):
        plan = self.plan(self.chains[:1])
        j = np.zeros((4,8),np.uint8); w = np.zeros_like(j)
        j[:,1] = 1; w[:,0] = 200; w[:,1] = 55
        jj,ww,stats = phy.split(self.ref,plan,j,w)
        self.assertEqual(stats['hair'],3)
        self.assertEqual(plan[0]['root_tapered'],1)
        np.testing.assert_array_equal(ww[0],w[0])
        self.assertTrue(np.all(ww.sum(1)==255))
        self.assertTrue(np.all(((jj==0)*ww).sum(1)>0))
        self.assertTrue(np.all(((jj==1)*ww).sum(1)==55))

    def test_bad_trace_and_cycle(self):
        self.trace['vertex'][1] = 0
        with self.assertRaises(ValueError):
            self.plan(self.chains)
        self.trace['vertex'][1] = 1
        self.rows[0]['parent'] = 2
        # Baseline does not guard cycles: never enter its unbounded walk.
        if hasattr(phy,'_profile'):
            with self.assertRaisesRegex(ValueError,'cyclic'):
                self.plan(self.chains)

    def test_template_path_and_bind(self):
        names = ['MhBone_150','MhBone_151','MhBone_152']
        path = self.bind[3:6,:3,3].copy()
        chain50._check_path(0,names,path)
        with self.assertRaisesRegex(ValueError,'path'):
            chain50._check_path(0,[names[1],names[0],names[2]],path)
        path[1] = path[0]
        with self.assertRaisesRegex(ValueError,'segment'):
            chain50._check_path(0,names,path)

    def test_ambiguous_seam_cannot_prove_link(self):
        for tie in ([(0,.5),(1,.5)],[(1,.5),(0,.5)]):
            weights = [tie,[(1,1.)],[(1,1.)]]
            edges,_ = skirt_source.adjacent({0:0,1:1},[0,1,2],weights,[],[])
            self.assertFalse(edges)
        edges,_ = skirt_source.adjacent({0:0,1:1},[0,1,2],[[(0,1.)]]+weights[1:],[],[])
        self.assertEqual(len(edges[0,1]),2)

    def test_one_strip_at_a_time(self):
        # Two independent triangles, opposite sides of Head_00. Swapping the
        # palette slots preserves 255, the aggregate probe and the silhouette.
        xyz = np.array([[.10,.5,0],[.11,.46,0],[.10,.46,0]],'<f4')
        xyz = np.vstack([xyz,xyz*[ -1,1,1]]).astype('<f4')
        self.bind[6:,0,3] = -.1
        skin = np.zeros((6,16),np.uint8)
        skin[:,8:10] = [160,95]; skin[:3,1] = 3; skin[3:,1] = 6
        mesh = SimpleNamespace(nverts=6,bone_names=self.names,skin_count=8,skin_to_full=list(range(8)),
                               streams={0:xyz,4:skin},mat_count=1,indices=np.arange(6),
                               lods=[[dict(models=[dict(ibs=0,ic=6,vbs=0,mat=0)])]])
        parents = np.array([-1,0,0,0,3,4,0,6])
        with patch.object(rig,'skeleton',return_value=(parents,self.bind,np.linalg.inv(self.bind))):
            result = phy.probes(mesh,self.chains,['hair'])['hair']
            self.assertEqual(len(result['strip_probes']),2)
            self.assertTrue(all(min(q['peak_mm_neg_pos'])>0 for q in result['strip_probes']))
            skin[:,1] = skin[::-1,1].copy()
            with self.assertRaisesRegex(ValueError,'左右串绑'):
                phy.probes(mesh,self.chains,['hair'])
            skin[:,1] = skin[::-1,1].copy()
            parents[6] = 3
            with self.assertRaisesRegex(ValueError,'串扰'):
                phy.probes(mesh,self.chains,['hair'])


if __name__=='__main__':
    unittest.main()
