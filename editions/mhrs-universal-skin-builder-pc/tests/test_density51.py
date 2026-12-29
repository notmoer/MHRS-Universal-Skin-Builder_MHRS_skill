import unittest,sys
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import density51,garment

def grid():
    p=[];f=[];m=[]
    for name in ('眼睛','织锦 / 夜海'):
        start=len(p);p.extend((i,j,0) for i in range(14) for j in range(14))
        for i in range(13):
            for j in range(13):
                k=start+i*14+j;f.extend([k,k+14,k+1,k+1,k+14,k+15])
        m.append(dict(name=name,face_vertex_count=13*13*6,face_start=len(f)-13*13*6))
    return dict(meta={},materials=m,weights=[[(0,1.)] for _ in p],bones=[dict(name='Head')],faces=f,positions=np.ravel(p),normals=[0,0,1]*len(p),uvs=(np.array(p)[:,:2]/13).ravel())

class Density(unittest.TestCase):
    def test_bypass(self):
        d=grid();f=d['faces'];self.assertFalse(density51.reduce(d)['applied']);self.assertIs(f,d['faces'])
        self.assertFalse(density51.reduce(d,'never',300,500)['applied'])
    def test_budget_and_boundaries(self):
        d=grid();r=density51.reduce(d,'if_needed',360,650)
        self.assertTrue(r['target_met']);self.assertEqual(r['materials_before'][0],r['materials_after'][0]);self.assertGreater(r['materials_after'][1],0)
        self.assertEqual(sum(m['face_vertex_count'] for m in d['materials']),len(d['faces']))
        self.assertEqual(len(d['weights']),len(d['positions'])//3)
        f=d['faces'].reshape(-1,3);self.assertEqual(len(np.unique(np.sort(f,axis=1),axis=0)),len(f))
        p=d['positions'].reshape(-1,3)[f];self.assertTrue((np.cross(p[:,1]-p[:,0],p[:,2]-p[:,0])[:,2]>0).all())
        d2=grid();density51.reduce(d2,'if_needed',360,650);np.testing.assert_equal(d['faces'],d2['faces'])
    def test_protected_block(self):
        d=grid();d['materials'][1]['name']='脸';self.assertRaises(ValueError,density51.reduce,d,'always')
    def test_hair_and_fabric(self):
        d=grid();self.assertEqual(int(garment.cloth_mask(d).sum()),338)
        d['materials'][1]['name']='发丝 / back';d['weights'][200]=[(1,.55),(0,.45)];d['weights'][0]=[(1,1.)]
        self.assertEqual(density51.hair_support(d,['Head_00','Spine_01']),1)
        self.assertEqual(d['weights'][200],[(0,1.)]);self.assertEqual(d['weights'][0],[(1,1.)])
    def test_invalid_bone(self):
        d=grid();d['weights'][320]=[(999,1.)];self.assertRaises(ValueError,density51.reduce,d,'always')
