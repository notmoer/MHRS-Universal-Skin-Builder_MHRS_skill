import hashlib
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import pl279_bind as binding


def fixture():
    names=['Waist_00','Spine_00','MhBone_204']
    stream=np.zeros((3,16),np.uint8)
    stream[:,0]=2;stream[:,1]=1;stream[:,8]=200;stream[:,9]=55
    xyz=np.asarray([[0,0,0],[.01,0,0],[0,.01,0]],'<f4')
    return SimpleNamespace(b=b'fixture',streams={4:stream,0:xyz},skin_to_full=[0,1,2],
                           skin_bone_names=names,bone_names=names,nverts=3)


class BindingTests(unittest.TestCase):
    def test_static_fold(self):
        m=fixture();names,w=binding.surface(m,[-1,0,0]);self.assertEqual(names,['Waist_00','Spine_00'])
        np.testing.assert_allclose(w*255,[[200,55]]*3)

    def test_reject_orphan(self):
        with self.assertRaises(ValueError):binding.surface(fixture(),[-1,0,-1])

    def test_invalid_sum(self):
        m=fixture();m.streams[4][1,8]=0
        with self.assertRaises(ValueError):binding.surface(m,[-1,0,0])

    def test_donor_control(self):
        # Same fitted surface and region, deliberately opposite source blends.
        m=fixture();positions=m.streams[0];names=m.bone_names[:2]
        anchors={'Waist_00':np.zeros(3),'Spine_00':np.ones(3),'Head_00':np.ones(3),'L_Leg_02':np.zeros(3)}
        def run(left):
            audit={};data={'faces':[0,1,2],'materials':[dict(name='shirt',face_vertex_count=3)]}
            j,w=binding.bind(m,[-1,0,0],positions,np.ones_like(positions),np.array([[0,1,2]]),data,
                             names,np.tile([left,1-left],(3,1)),anchors,audit)
            self.assertFalse((j[w>0]==2).any());self.assertTrue((w.sum(1)==255).all())
            return w
        np.testing.assert_array_equal(run(.1),run(.9));np.testing.assert_array_equal(run(.9)[:,:2],[[200,55]]*3)
        m.streams[4][:,8:10]=[140,115]
        np.testing.assert_array_equal(run(.9)[:,:2],[[140,115]]*3)

    def test_missing_donor(self):
        with self.assertRaises(ValueError):binding.interpolate(np.zeros((1,3)),np.zeros((0,3)),np.zeros((0,2)))

    def test_template_mismatch(self):
        m=fixture();h=lambda s:hashlib.sha256(s).hexdigest()
        record=dict(reference_sha256=h(m.b),reference_skin_sha256=h(m.streams[4].tobytes()),
                    method='pl279_surface_v1',body_bones=2,reference_vertices=3,vertices=3,
                    zones={'torso':{'donors':3,'vertices':3}},source_body_weight_copy=False)
        manifest=dict(template_binding=record,source_vertices=3)
        self.assertEqual(binding.verify_binding(m,manifest,manifest),record)
        m.streams[4][1,8:10]=[150,105]
        with self.assertRaises(ValueError):binding.verify_binding(m,manifest,manifest)


class ReductionTests(unittest.TestCase):
    def test_followers_collapsed_without_changing_source(self):
        import rig
        rows=[[(0,.5),(1,.25),(2,.25)]]
        out,info=rig.reduce_skeleton(rows,['A','A','B',None],['B','A'])
        self.assertEqual(out,[[(1,.75),(0,.25)]])
        self.assertEqual(len(rows[0]),3)
        self.assertEqual((info['unused_controls'],info['folded_bones'],info['fit_targets']),(1,1,2))

    def test_never_discard_bad_weight(self):
        import rig
        for b,w in [(1,.1),(2,1),(-1,1),(0,-1),(0,float('nan'))]:
            with self.assertRaises(ValueError):rig.reduce_skeleton([[(0,.9),(b,w)]],['A',None],['A'])

    def test_new_wear_names_are_not_skin(self):
        import garment
        data=dict(materials=[dict(name=k,face_vertex_count=3) for k in ('外套','腰带','皮肤')])
        self.assertEqual(garment.cloth_mask(data,True).tolist(),[True,True,False])
