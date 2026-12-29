import unittest,sys
from pathlib import Path
from unittest.mock import patch
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import seams,rig,garment,diagnose as d
from test_diagnose import _mesh

class GuardTests(unittest.TestCase):
    def setUp(self):
        self.xyz=np.array([[0,0,0],[1,0,0],[0,1,0],[1,0,0],[0,0,0],[1,-1,0]],float)
        self.f=np.arange(6).reshape(-1,3);self.w=np.tile([1.,0.],(6,1));self.n=np.tile([0.,0.,1.],(6,1))
    def count(self,mat=(0,0)):
        return len(seams.groups(self.xyz,self.f,self.w,mat,self.n)[0])
    def test_real_seam(self):self.assertEqual(self.count(),4)
    def test_material_boundary(self):self.assertEqual(self.count((0,1)),6)
    def test_normals(self):
        self.n[3:]*=-1;self.assertEqual(self.count(),6)
    def test_weights(self):
        self.w[3:]=[0.,1.];self.assertEqual(self.count(),6)
    def test_point_contact(self):
        self.xyz[3,0]=2;self.assertEqual(self.count(),6)
    def test_unmapped_part(self):
        with self.assertRaisesRegex(ValueError,'unmapped positive weight'):
            rig._weights([[(0,.01),(1,.99)]],['Head_00',None],['Head_00'],{},np.zeros((1,3)),{})
    def test_protected_tag(self):
        def check(tag,en=''):
            return bool(garment.cloth_mask({'materials':[dict(name=tag,en_name=en,face_vertex_count=3)]})[0])
        for tag in ['指甲','Skin_Armor','Toenail','甲','Material.01','address']:self.assertFalse(check(tag))
        for tag in ['Cloth1','マント','披风','裤子','Gloves','Scarf','Stockings','Cape','Trousers']:self.assertTrue(check(tag))
        self.assertFalse(check('指甲','Armor'))
    def test_rigid_failure(self):
        with patch.object(rig,'skeleton',side_effect=lambda m:m.skeleton):
            m=_mesh();sk=d._Rig(m); scene=d._Scene([m],sk); scene.b[:]=sk.idx['Head_00']
            r={'poses':{},'failed':[]}; d._poses(r,d._Scene([m],sk),scene,sk)
            self.assertFalse(r['poses_ok']);self.assertIn('insufficient_support:L_Arm_02',r['failed'])
