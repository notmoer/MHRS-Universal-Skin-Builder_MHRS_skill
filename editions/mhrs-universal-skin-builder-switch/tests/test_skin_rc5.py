"""Small, deterministic rc.5 controls; no model archives or Blender needed."""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import sys
import unittest
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import pl279_bind as binding
import rig,source_rig
from test_rig import fixture


class SkinRC5(unittest.TestCase):
    def setUp(self):
        self.xyz=np.array([[0.,0.,0.],[.04,0.,0.],[0.,.04,0.]])
        self.faces=np.array([[0,1,2]])
        self.n=np.tile([0.,0.,1.],(3,1))
        self.p=np.array([[.01,.01,.001]])

    def test_affine_field_before_after_and_bent_pose(self):
        expected=np.array([[.5,.25,.25]])
        old,_=binding.interpolate(self.p,self.xyz,np.eye(3))
        new,d,hits,_=binding.project(self.p,self.n[:1],self.xyz,np.eye(3),self.faces,np.ones(3,bool),self.n)
        self.assertEqual(hits,1);np.testing.assert_allclose(d,.001)
        self.assertGreater(abs(old-expected).max(),.1)
        np.testing.assert_allclose(new,expected,atol=1e-7)
        for sign in (-1,1):
            # Driver 0 rotates the point +/-90 degrees about Z, others stay still.
            rotated=self.p[:,[1,0,2]]*[-sign,sign,1]
            displacement=lambda row:(rotated-self.p)*row[:,0,None]
            self.assertGreater(np.linalg.norm(displacement(old)-displacement(expected)),.001)
            np.testing.assert_allclose(displacement(new),displacement(expected))

    def test_parallel_sheet_and_equally_plausible_drivers(self):
        xyz=np.tile(self.xyz,(2,1));n=np.vstack((self.n,-self.n))
        f=np.arange(6).reshape(2,3);weights=np.repeat(np.eye(2),3,axis=0)
        def run():return binding.project(self.p,self.n[:1],xyz,weights,f,np.ones(6,bool),n)
        np.testing.assert_allclose(run()[0],[[1.,0.]])
        n[3:]=self.n
        with self.assertRaisesRegex(ValueError,'ambiguous'):run()

    def test_boundary_far_and_degenerate(self):
        pts=np.array([[.03,.03,0],[0,0,.15]])
        faces=np.vstack((self.faces,[[1,1,1]]))
        result,_,hits,count=binding.project(pts,self.n[:2],self.xyz,np.eye(3),faces,np.ones(3,bool),self.n)
        self.assertEqual((hits,count),(1,1));np.testing.assert_allclose(result[0],[0,.5,.5],atol=1e-7)
        np.testing.assert_allclose(result[1:],binding.interpolate(pts[1:],self.xyz,np.eye(3))[0])

    def test_bind_skirt_and_audit(self):
        names=['Waist_00','Spine_00'];skin=np.zeros((3,16),np.uint8);skin[:,8]=255;skin[1:,0]=1
        mesh=SimpleNamespace(b=b'sample',nverts=3,bone_names=names,skin_bone_names=names[:],skin_to_full=[0,1],
            streams={0:self.xyz.astype('<f4'),1:self.n.astype('i1'),4:skin},
            lods=[[dict(models=[dict(ibs=0,ic=3,vbs=0)])]],indices=self.faces.ravel())
        pivots=dict(Waist_00=np.zeros(3),Spine_00=np.ones(3),Head_00=np.ones(3),L_Leg_02=np.zeros(3))
        def run(label):
            data=dict(faces=[0,1,2],materials=[dict(name=label,face_vertex_count=3)])
            report={}
            j,w=binding.bind(mesh,[-1,0],self.xyz,self.n,self.faces,data,names,np.tile([1.,0.],(3,1)),pivots,report)
            self.assertTrue((w.sum(1)==255).all())
            return dict(source_vertices=3,**report)
        with patch.object(binding,'PROJECTION_ZONES',frozenset(('torso',))):
            manifest=run('skin');record=binding.verify_binding(mesh,manifest,manifest)
            self.assertEqual(record['projected_vertices'],3)
            self.assertEqual(run('裙摆')['template_binding']['kernel_vertices'],3)
        record['projected_vertices']=2
        with self.assertRaises(ValueError):binding.verify_binding(mesh,manifest,manifest)
        record['projected_vertices']=3;mesh.skin_bone_names.reverse();mesh.skin_to_full.reverse()
        with self.assertRaises(ValueError):binding.verify_binding(mesh,manifest,manifest)

    def test_unresolved_conflict_cannot_inherit(self):
        mesh,data=fixture();bones=data['bones'];audit={}
        bones.append(dict(name='左腕',en_name='RightArm',parent=3,pos=[1,2,0]))
        targets,_,_=rig._map(bones,mesh.bone_names,audit=audit)
        self.assertIsNone(targets[-1]);self.assertEqual(audit['blocked_bones'],[len(bones)-1])
        with self.assertRaisesRegex(ValueError,'unmapped positive'):
            rig.reduce_skeleton([[(len(bones)-1,1.)]],targets,mesh.bone_names)

    def test_duplicate_pivot_requires_override(self):
        mesh,data=fixture();bones=data['bones'];audit={}
        bones.append(dict(name='左腕',parent=2,pos=[2.,2.,0.]))
        with self.assertRaisesRegex(ValueError,'ambiguous PMX'):rig._map(bones,mesh.bone_names,audit=audit)
        self.assertIn('L_Arm_01',audit['ambiguous_anchors'])
        _,anchors,_=rig._map(bones,mesh.bone_names,{'LeftUpperArm':'L_Arm_01'})
        self.assertEqual(anchors['L_Arm_01'],4)

    def test_replay_rejects_side_swap(self):
        mesh,data=fixture();audit={};mesh.skin_bone_names=[mesh.bone_names[i] for i in mesh.skin_to_full]
        rig._map(data['bones'],mesh.skin_bone_names,audit=audit)
        rows=[dict(r,pmx=b['pos']) for r,b in zip(audit['bones'],data['bones'])]
        source_rig._replay_mapping(rows,mesh)
        rows[4]['target']='R_Arm_01'
        with self.assertRaises(ValueError):source_rig._replay_mapping(rows,mesh)

    def test_pruning_and_rejections(self):
        stats={};_,j,w=rig._pack(np.ones((1,8)),range(7,-1,-1),stats)
        self.assertEqual(stats['pruned_vertices'],1);self.assertAlmostEqual(stats['discarded_mass'],.25)
        self.assertEqual(w.sum(),255);self.assertEqual(j[0,:6].tolist(),[7,6,5,4,3,2])
        for row,ids in [([0,0],[1,2]),([1,-.1],[1,2]),([1,np.nan],[1,2]),([1,1],[0,256]),([1,1],[1,1])]:
            with self.assertRaises(ValueError):rig._pack(np.array([row],float),ids)


if __name__=='__main__':unittest.main()
