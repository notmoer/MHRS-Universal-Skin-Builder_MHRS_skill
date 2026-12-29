import hashlib, struct, sys, tempfile, unittest, zipfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import run_skirt, skirt_io, skirt_source

class Entry(unittest.TestCase):
    def test_selection(self):
        for names in [['a.pmx','b.pmx'],['../b.pmx'],['/abs.pmx'],['-a.pmx'],['a.pmx','a.pmx']]:
            with self.assertRaises(ValueError):skirt_io.choose(names,None)
        self.assertEqual(skirt_io.choose(['a.pmx','b.pmx'],'a.pmx'),'a.pmx')
    def test_zip(self):
        with tempfile.TemporaryDirectory() as td:
            d=Path(td);z=d/'a.zip'
            with zipfile.ZipFile(z,'w') as w:w.writestr('A/a.pmx',b'x');w.writestr('a.py',b'no')
            pmx,name=skirt_io.load(z,d);self.assertEqual((pmx.read_bytes(),name),(b'x','A/a.pmx'))
            self.assertFalse((d/'a.py').exists())
    def test_no_weld(self):
        w=[[(i,1.)] for i in range(6)];roots={i:i//3 for i in range(6)}
        edges,ties=skirt_source.adjacent(roots,[0,1,2,3,4,5],w,[],[])
        self.assertFalse(edges or ties)
    def test_delta(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'x';q=Path(td)/'y'
            data=b'PMX '+struct.pack('<f',2.)+bytes([8,0,0,1,1,1,1,1,1])+bytes(16)+struct.pack('<i',5)
            for i,n in enumerate([1,6,20,42,20]):data+=bytes(32)+bytes([i])+bytes(n+4)
            p.write_bytes(data);change=dict(space='pmx_source',source_sha256=hashlib.sha256(data).hexdigest(),vertex_count=5,deltas=[[4,1.,2.,3.]])
            skirt_io.patch_positions(p,change,q);self.assertEqual(p.read_bytes(),data)
            self.assertEqual(struct.unpack_from('<3f',q.read_bytes(),len(data)-57),(1.,2.,3.))
            change['deltas']*=2
            with self.assertRaises(ValueError):skirt_io.patch_positions(p,change,q)
    def test_missing_pose(self):
        with self.assertRaises(ValueError):run_skirt.assess({'poses':{}},{'poses':{}})
    def test_bad_exclusion(self):
        self.assertEqual(run_skirt.excluded('20:19'),(19,20))
        with self.assertRaises(run_skirt.argparse.ArgumentTypeError):run_skirt.excluded('19:30')

if __name__=='__main__':unittest.main()
