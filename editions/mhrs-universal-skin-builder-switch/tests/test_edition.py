import unittest,sys,struct
from pathlib import Path
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import tex_io,verify_output as v
from core.config import DEFAULTS,_merge

class Edition(unittest.TestCase):
    def test_target(self):
        self.assertEqual(v.PLATFORM,DEFAULTS['target']['platform'])
        self.assertEqual(v.PREFIX,'natives/'+v.PLATFORM+'/')
        with self.assertRaises(ValueError):
            _merge(DEFAULTS,{'target':{'platform':'STM' if v.PLATFORM=='NSW' else 'NSW'}})
    def test_tail_and_foreign_header(self):
        for fmt in (98,99):
            blob=bytearray(tex_io.encode(Image.new('RGBA',(65,31)),fmt))
            self.assertEqual(tex_io.decode(blob,fmt,False),(65,31))
            other=1 if v.PLATFORM=='STM' else 0xffffffff
            struct.pack_into('<I',blob,20,other)
            with self.assertRaises(ValueError):tex_io.decode(blob,fmt)
    def test_mip_metadata(self):
        blob=bytearray(tex_io.encode(Image.new('RGBA',(128,64))))
        blob[40+16*6+8]^=2
        with self.assertRaises(ValueError):tex_io.decode(blob,99)
