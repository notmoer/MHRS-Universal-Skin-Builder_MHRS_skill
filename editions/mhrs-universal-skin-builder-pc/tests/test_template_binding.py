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



class AlignedRestTests(unittest.TestCase):
    def test_shoulder_tracks_fitted_axis(self):
        # Rotate/translate both pivots and the sleeve; no world-X cutoff.
        piv={'L_Arm_01':np.array([2.,3.,4.]),'L_Arm_02':np.array([2.,4.,4.])}
        p=np.array([[2.,3.5,4.],[2.,2.8,4.],[2.,3.6,4.9],[2.,3.5,4.]])
        raw=np.array(['torso','L_arm','torso','head'])
        self.assertEqual(binding.aligned_zones(p,raw,piv).tolist(),['L_arm','torso','torso','head'])
        self.assertEqual(raw[0],'torso')

    def test_degenerate_shoulder_rejected(self):
        piv=dict(L_Arm_01=np.zeros(3),L_Arm_02=np.zeros(3))
        with self.assertRaises(ValueError):binding.aligned_zones(np.zeros((1,3)),np.array(['torso']),piv)

    def test_streamer_attachment_not_tip(self):
        piv=dict(R_Arm_02=np.zeros(3),R_Arm_03=np.array([-1.,0.,0.]))
        names=['R_Arm_02','R_Finger_01'];tri=np.array([[0,1,2]])
        data=dict(materials=[dict(name='衣带',face_vertex_count=3)],faces=tri.ravel())
        p=np.array([[-.5,.03,0.],[-1.7,0.,.2],[-1.2,0.,0.]])
        fit=np.tile([1.,0.],(3,1));out=np.tile([0.,1.],(3,1))
        self.assertEqual(binding.ribbon_support(p,tri,data,names,fit,piv,names,out),3)
        np.testing.assert_array_equal(out,fit)
        self.assertEqual(binding.ribbon_support(p+[0.,1.,0.],tri,data,names,fit,piv,names,out),0)
        data['materials'][0]['name']='手套'
        self.assertEqual(binding.ribbon_support(p,tri,data,names,fit,piv,names,out),0)

    def test_two_sided_cloth_not_point_contacts(self):
        p=np.tile(np.eye(3),(2,1));tri=np.array([[0,1,2],[5,4,3]])
        j=np.zeros((6,8),np.uint8);w=j.copy();j[3:,0]=1;w[:,0]=255
        def apply(mat):return binding.shared_panels(p,tri,np.ones(2,bool),j,w,np.array(mat))
        self.assertEqual(apply([0,0]),0)
        p[4,0]+=.01;self.assertEqual(apply([0,1]),0)
        p[4,0]=0.;self.assertEqual(apply([0,1]),3)
        np.testing.assert_array_equal(j[:3],j[3:]);np.testing.assert_array_equal(w[:3],w[3:])
        self.assertTrue((w.sum(1)==255).all())

    def test_fitted_parent_length_not_global_scale(self):
        from unittest.mock import patch
        import source_rig as src
        keys=['L_Leg_02','R_Leg_02','Head_00','L_Arm_01','L_Arm_02']
        pts=np.array([[1,0,0],[-1,0,0],[0,2,0],[1,1,0],[3,1,0]],float)
        world=np.tile(np.eye(4),(5,1,1));world[:,:3,3]=pts;world[4,0,3]=2.
        m=SimpleNamespace(b=b'x',bone_names=keys,skin_to_full=range(5))
        rows=[dict(index=i,target=k,parent=i-1,pmx=pts[i].tolist(),anchor=True,weighted_vertices=1) for i,k in enumerate(keys)]
        def fit(s,d,r,mode,width):
            r.update(axis=[1,1,1],scale=1,offset=[0,0,0])
            return {k:(np.eye(3),d[k]-s[k]) for k in keys}
        sample=SimpleNamespace(read_bytes=lambda:b'{"arm":["L_Arm_01","L_Arm_02"]}')
        with patch.object(src.rig,'skeleton',return_value=(None,world,None)),patch.object(src.rig,'_fit',fit),patch.object(src,'SAMPLE',sample):
            record=src.measure(rows,m,'x',dict(mode='balanced',width=1.,space='aligned_rest_m'))
        self.assertEqual(record['segments']['arm']['source_m'],2.)
        self.assertEqual(record['segments']['arm']['difference_m'],0.)
        self.assertEqual(record['bones'][4]['parent_distance_m'],1.)


class WaistSeamTests(unittest.TestCase):
    def setUp(self):
        self.xyz=np.array([[-.06,0.,0.],[0.,0.,0.],[.06,0.,0.],[0.,.06,0.],
                           [-.06,0.,0.],[0.,0.,0.],[.06,0.,0.],[0.,-.06,0.]])
        self.f=np.array([[0,1,3],[1,2,3],[5,4,7],[6,5,7]])
        self.pos=self.xyz.copy();self.pos[4:7,2]=.001
        self.norm=np.tile([0.,0.,1.],(8,1));self.allowed=np.ones(8,bool)

    def detect(self):
        import seams
        return seams.waist_pairs(self.xyz,self.pos,self.norm,self.f,self.allowed,np.zeros(3),.44,1.)

    def test_split_curve_not_point(self):
        self.assertEqual(self.detect(),[[0,4],[1,5],[2,6]])
        self.xyz[4,0]-=.004;self.xyz[6,0]+=.004
        self.assertEqual(self.detect(),[])

    def test_continuous_uv_vs_material_break(self):
        import seams
        data=dict(faces=self.f,materials=[dict(face_vertex_count=12)],weights=[[(0,1.)] for _ in self.xyz])
        piv=dict(Waist_00=np.zeros(3),L_Leg_00=np.zeros(3),L_Leg_01=np.array([0.,-.44,0.]))
        report=dict(scale=1.);before=self.pos.copy()
        args=(data,self.xyz,self.pos,self.norm,self.f,['Waist_00'],np.ones((8,1)),piv,report)
        seams.align_waist(*args)
        self.assertEqual(report['waist_seams']['reason'],'continuous_uv_only')
        np.testing.assert_array_equal(before,self.pos)
        data['materials']=[dict(face_vertex_count=6),dict(face_vertex_count=6)]
        seams.align_waist(*args)
        self.assertEqual(report['waist_seams']['status'],'PAIRED')
        np.testing.assert_array_equal(self.pos[:3],self.pos[4:7])

    def test_no_same_side_or_reversed_normals(self):
        self.pos[7,1]=.06;self.assertEqual(self.detect(),[])
        self.pos[7,1]=-.06;self.norm[4:]*=-1;self.assertEqual(self.detect(),[])

    def test_protected_support_or_distant_chart(self):
        self.allowed[5]=False;self.assertEqual(self.detect(),[])
        self.allowed[5]=True;self.pos[4:7,2]=.009;self.assertEqual(self.detect(),[])

    def test_lock_preserves_uv_and_byte_sum(self):
        import seams
        data={'_waist':(self.detect(),[False,True,False])}
        j=np.zeros((8,8),np.uint8);w=j.copy();j[4:,0]=1;w[:,0]=255
        seams.lock_waist(data,j,w,SimpleNamespace(skin_bone_names=['Waist_00','L_Leg_00']))
        np.testing.assert_array_equal(j[:3],j[4:7]);np.testing.assert_array_equal(w[:3],w[4:7])
        self.assertTrue((w.sum(1)==255).all());self.assertEqual(w[1,0],255)
        self.assertEqual(j[7,0],1)

    def test_readback_rejects_single_split_copy(self):
        import seams
        mesh=SimpleNamespace(streams={0:np.zeros((3,3)),4:np.zeros((3,16),np.uint8)})
        plan=dict(status='PAIRED',groups=[[0,1]])
        mesh.streams[4][2,8]=1
        with self.assertRaisesRegex(ValueError,'detached'):seams.check_waist(mesh,[0,1,1],plan)
        with self.assertRaisesRegex(ValueError,'ambiguous'):seams.check_waist(mesh,[0,0,0],plan)
        self.assertEqual(seams.check_waist(mesh,[],dict(status='NOT_APPLICABLE',groups=[]))['status'],'NOT_APPLICABLE')

    def test_dj_grammar_stays_mount_gated(self):
        import parts50
        rows=[dict(name=n,weighted_vertices=1,target=t) for n,t in [('DJ_bob_1','Head_00'),
              ('DJ_mune_2','Spine_01'),('DJ_side_3','Waist_00'),('DJ_mantle','Head_00')]]
        self.assertEqual(parts50.classify(rows),{0:'hair',1:'breast'})
