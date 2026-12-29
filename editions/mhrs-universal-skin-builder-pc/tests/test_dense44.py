import unittest, sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import garment,rig,diagnose as dg
from test_rig import fixture
from test_diagnose import _mesh

class DenseTests(unittest.TestCase):
    def test_precision(self):
        m=_mesh();m.skeleton[2][1,0,3]+=6e-8
        with patch.object(rig,'skeleton',return_value=m.skeleton):
            sk=dg._Rig(m);self.assertGreater(sk.inverse_residual,1e-8)
            self.assertLess(np.max(abs(sk.fk({})[1]-np.eye(4)[:3])),1e-12)
            self.assertGreater(np.max(abs(sk.fk(dg.POSES['roll'])[1]-np.eye(4)[:3])),.1)
    def test_bad_inverse(self):
        m=_mesh();m.skeleton[2][1,0,3]+=4e-5
        with patch.object(rig,'skeleton',return_value=m.skeleton),self.assertRaises(ValueError):dg._Rig(m)
    def test_rest_drift(self):
        m=_mesh()
        with patch.object(rig,'skeleton',return_value=m.skeleton):
            sk=dg._Rig(m);ref=dg._Scene([m],sk);s=dg._Scene([m],sk);orig=s.lbs
            s.lbs=lambda mat:orig(mat)+.001
            r={'poses':{},'failed':[]};dg._poses(r,ref,s,sk);self.assertIn('idle:rest_drift',r['failed'])
    def test_twist(self):
        mesh,data=fixture();bones=data['bones'];wrist=bones[6]['pos']
        bones.extend([dict(name='左手捩',pos=wrist,parent=5),dict(name='左手捩2',pos=bones[5]['pos'],parent=5)])
        targets,anchors,_=rig._map(bones,mesh.bone_names)
        self.assertEqual(targets[-2:],['L_Arm_03','L_Arm_02']);self.assertEqual(anchors['L_Arm_03'],6)
        self.assertEqual(rig._map(bones,mesh.bone_names,{'左手捩':'L_Arm_02'})[0][-2],'L_Arm_02')
    def test_materials(self):
        names=['长袖','泡泡袖','袖口','白手套','翻领','内衬暗面','Cuffs','长袜','皮肤袖口','指甲']
        data={'materials':[dict(name=x,face_vertex_count=3) for x in names]}
        self.assertEqual(garment.cloth_mask(data).tolist(),[True]*8+[False]*2)
        self.assertEqual(np.flatnonzero(garment.hosiery_mask(data)).tolist(),[7])
    def test_local_support(self):
        sk=SimpleNamespace(bind=np.tile(np.eye(4),(2,1,1)),idx={'L_Leg_00':0,'L_Leg_01':1});sk.bind[1,1,3]=-1
        p=np.array([[.01,-.6,0],[.011,-.6,0],[.02,-.6,0],[0,-.1,0],[.02,-.9,0]])
        W=np.array([[.3,.7],[.2,.8],[.1,.9],[.1,.9],[.1,.9]]);old=W.copy();r={}
        garment.stabilize_band(W,p,np.array([[0,1,2],[2,3,4]]),['Waist_00','L_Leg_00'],sk,np.array([True,False]),np.ones(5,bool),r)
        self.assertEqual(r['hosiery_adjusted'],2);np.testing.assert_allclose(W.sum(1),1);np.testing.assert_array_equal(old[2:],W[2:])
