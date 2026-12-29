import sys,struct,unittest,zipfile,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import pak_io,verify_output as v
from core.hashutil import sha_bytes
from core.gate import evaluate
from core.archive import inspect_zip

class Readback(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup); self.root=Path(d.name)
        self.p=self.root/'t.pak'; self.z=self.root/'t.zip'; self.files={v.PREFIX+'a':b'one',v.PREFIX+'b':b'two'}
        self.m={'files':{k:sha_bytes(b) for k,b in self.files.items()}}
        pak_io.write_pak(self.p,self.files.items())
        with zipfile.ZipFile(self.z,'w') as z:
            for k,b in self.files.items(): z.writestr(k,b)
    def check(self): return v.containers(self.p,self.z,self.m)
    def test_roundtrip(self): self.assertEqual(self.check(),{'a':b'one','b':b'two'})
    def test_bad_offsets_sizes_and_hash(self):
        before=self.p.read_bytes()
        for start,value in [(16,pak_io.path_hash('a')),(64,struct.unpack_from('<Q',before,16)[0]),(72,112),(32,5),(40,12),(48,1)]:
            b=bytearray(before); struct.pack_into('<Q',b,start,value); self.p.write_bytes(b)
            with self.subTest(start=start), self.assertRaises(ValueError): self.check()
    def test_corruption(self):
        data=self.p.read_bytes()
        for b in [data[:-1],data+b'x',data[:-1]+b'?',b'KPKA'+bytes(12)]:
            self.p.write_bytes(b)
            with self.assertRaises(ValueError): self.check()
    def test_zip_mismatch(self):
        with zipfile.ZipFile(self.z,'w') as z:
            for k in self.files:z.writestr(k,b'bad')
        with self.assertRaises(ValueError): self.check()
    def test_symlinks_duplicates(self):
        for names in [('X.PMX','x.pmx'),('a/b','a\\b'),('..\\x',),('/test',)]:
            with zipfile.ZipFile(self.z,'w') as z:
                for n in names:z.writestr(n,b'data')
            self.assertFalse(inspect_zip(self.z)['ok'])
        with zipfile.ZipFile(self.z,'w') as z:
            ent=zipfile.ZipInfo('file');ent.external_attr=0o120777<<16; z.writestr(ent,'/tmp')
        self.assertFalse(inspect_zip(self.z)['ok'])
    def test_no_skip(self):
        st={k+'_status':'NOT_APPLICABLE' for k in ('physics','skin','structure','motion','preview','material')}
        st.update(runtime='UNVERIFIED',physics_mode='stable'); self.assertFalse(evaluate(st)['publishable'])
    def test_protected(self):
        for name in ('game','mods','romfs','saves','REFramework','.dsh'):
            with self.assertRaises(ValueError): v.safe_out(self.root/name/'out')
