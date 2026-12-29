from pathlib import Path
import unittest,sys,json,tempfile
from types import SimpleNamespace
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from core.config import load_config
import garment,rig
from test_rig import fixture

class AdaptiveTests(unittest.TestCase):
    def test_options(self):
        for k,v in [('iterations',0),('cut',float('nan')),('power',False),('projection',25),('garment','force')]:
            with self.assertRaises(ValueError):load_config(relax={k:v})
        with tempfile.TemporaryDirectory() as root:
            p=Path(root)/'config.json';p.write_text(json.dumps({'fit':{'mode':'custom','width':1.1},'relax':{'iterations':20,'power':1.3}}))
            cfg=load_config(p,relax={'iterations':24});self.assertEqual(cfg['relax']['iterations'],24);self.assertEqual(cfg['relax']['power'],1.3)
    def test_fit(self):
        mesh,data=fixture(); data['bones'][4]['pos'][0]=1.5
        xyz,n,j,w,r=rig.convert(data,mesh,{'mode':'compatible'})
        self.assertEqual(r['trunk_width'],.85)
        self.assertEqual(rig.convert(data,mesh,{'mode':'original'})[4]['fit_mode'],'original')
    def test_manual(self):
        mesh,data=fixture(); data['bones'][3]['name']='custom'; audit={}
        with self.assertRaises(ValueError):rig.convert(data,mesh,audit=audit)
        self.assertIn('Head_00',audit['missing']);rig.convert(data,mesh,overrides={'custom':'Head_00'},audit=audit)
        self.assertEqual(audit['bones'][3]['match'],'override');self.assertFalse(audit['missing'])
        for bad in ({'custom':'Root'},{'x':'Head_00'},{'custom':'Head_00','腰':'Head_00'}):
            with self.assertRaises(ValueError):rig.convert(data,mesh,overrides=bad)
    def test_piece_and_skin(self):
        xyz=np.array([[0,0,0],[.1,0,0],[.1,.1,0],[1,0,0],[1.1,0,0],[1,.1,0]])
        f=np.arange(6).reshape(2,3); a=f.ravel();b=f[:,[1,2,0]].ravel();m=np.tile([.8,.2],(6,1));sk=SimpleNamespace(idx={'L_Leg_00':0,'L_Leg_01':1},bind=np.tile(np.eye(4),(2,1,1)));sk.bind[1,1,3]=1
        mask=garment.cloth_mask({'materials':[{'face_vertex_count':3,'name':x} for x in ('Cloth1','肌')]})
        garment.attach(m,xyz,f,a,b,['Waist_00','Spine_00'],sk,mask,{})
        np.testing.assert_array_equal(m[:3],np.tile([1,0],(3,1)));np.testing.assert_allclose(m[3:],np.tile([.8,.2],(3,1)))
    def test_project_limit(self):
        W=np.array([[.6,.4,0],[.8,.2,0],[.2,.8,0]]); old=W.copy();xyz=np.eye(3);mats=np.tile(np.eye(4)[:3],(1,3,1,1));mats[0,0,0,3]=2
        garment.project(W,xyz,np.array([0,1]),np.array([1,2]),mats,np.array([False,True,True]),4,{})
        np.testing.assert_allclose(W.sum(1),1);np.testing.assert_array_equal(W[0],old[0]);self.assertTrue((W[:,2]==0).all());self.assertTrue(0<abs(W-old).max()<=.25000001)
