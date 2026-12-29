import sys,unittest,tempfile,json
from pathlib import Path
from unittest.mock import patch
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import bone_export as be

class Bones(unittest.TestCase):
    def test_rotated_parent(self):
        parent=np.array([[0.,-1,0,5],[1,0,0,4],[0,0,1,3],[0,0,0,1]])
        child=np.eye(4);child[:3,3]=[2,1,0]
        mats=be.local_positions(np.array([-1,0]),np.stack([parent,parent@child]))
        np.testing.assert_allclose(mats[1],child)
    def test_sample(self):
        base=be.sample();example=json.loads((be.BASE.parent/'f_wst279.example.json').read_bytes())
        self.assertEqual(len(example),79);self.assertEqual(set(example),set(base)|set(be.AUX))
        self.assertTrue(all(set(q)==set('xyz') for q in example.values()))
    def test_bad_base(self):
        with tempfile.TemporaryDirectory() as td:
            f=Path(td)/'x';f.write_bytes(b'{}')
            with self.assertRaises(ValueError):be.sample(f)
    def test_offset_sign(self):
        local={k:np.zeros(3) for k in be.AUX};local['X']=np.array([.15,.2,.25])
        result=be.offsets({'X':dict(x=.1,y=.2,z=.3)},local)
        np.testing.assert_allclose(list(result['X'].values()),[.05,0,-.05])
        with self.assertRaises(ValueError):be.offsets({'Y':{}},local)
    def test_pairing(self):
        with tempfile.TemporaryDirectory() as td,patch.object(be,'calculate',return_value=({'A':1},{'bones':{}})):
            d=Path(td);digest='a'*64;spec=be.export(d,None,'测试·样本',digest);m=dict(bones=spec,source_sha256=digest)
            self.assertTrue(be.verify(d,None,m)['ok'])
            with self.assertRaises(ValueError):be.verify(d,None,dict(m,source_sha256='b'*64))
            p=d/'bones'/spec['folder']/be.PARTS[0];p.write_bytes(b'{}')
            with self.assertRaises(ValueError):be.verify(d,None,m)
    def test_extra(self):
        with tempfile.TemporaryDirectory() as td,patch.object(be,'calculate',return_value=({'A':1},{'bones':{}})):
            d=Path(td);digest='c'*64;spec=be.export(d,None,'../M',digest)
            (d/'bones'/spec['folder']/'extra.json').write_bytes(b'{}')
            with self.assertRaises(ValueError):be.verify(d,None,dict(bones=spec,source_sha256=digest))
