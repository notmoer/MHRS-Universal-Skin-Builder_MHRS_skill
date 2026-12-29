import sys,unittest
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import tex_build as tex

class SlotTests(unittest.TestCase):
    def model(self):
        counts=[60000,300,300,300,300,300,300,6000]
        return dict(textures=[],faces=np.arange(sum(counts)),uvs=np.zeros(sum(counts)*2),materials=[dict(name=str(i),face_vertex_count=n,tex_index=-1,diffuse=[i/10,0,0,1]) for i,n in enumerate(counts)])

    def test_overflow(self):
        d=self.model();uv,s,buckets,report=tex.layout(d,'test.pmx',[{}]*7,2048)
        p=d['_slot_audit'];self.assertEqual((p['before_draws'],p['after_draws']),(8,7))
        self.assertLessEqual(max(p['after']),65535);self.assertEqual(len(report),8)
        self.assertEqual(len(s)*3,len(d['faces']));self.assertEqual(sum(map(len,buckets)),8)
        self.assertNotEqual(report[-1]['slot'],report[0]['slot'])

    def test_exact_limit(self):
        f=np.arange(65535).reshape(-1,3);uv=np.zeros((*f.shape,2))
        self.assertEqual(tex._measure(f,uv,np.zeros(len(f)),1,True),([65535],1))

    def test_uv_split(self):
        f=np.array([[0,1,2],[0,1,2]]);uv=np.zeros((2,3,2));uv[1,0,0]=.5
        self.assertEqual(tex._measure(f,uv,np.zeros(2),1,False),([4],1))
