"""Tiny fixtures only; each distribution runs its own native TEX layout."""
import json
from pathlib import Path
import struct
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import material_audit, surface, tex_build, tex_io


class TextureDependencies(unittest.TestCase):
    def test_nfc_and_packed_channels(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            src = root/'Cafe\u0301_Base_Color.png'
            src.touch()
            packed = root/'café_NRMR.png'
            Image.new('RGBA',(4,4),(36,132,240,0)).save(packed)
            (root/'café_NRRT.png').touch()
            (root/'café2_N.png').touch()
            maps, ambiguous = tex_build._maps(root, src)
            self.assertEqual((maps,ambiguous), ({'NRMR':packed},[]))
            info = dict(src=src,rgba=(255,)*4,maps=maps,wh=(8,8))
            self.assertEqual(tex_build._tile(info,'NRMR').getpixel((2,2)),(36,132,240,0))
            for suffix in ('N','Normal_Map'):
                (root/('café_'+suffix+'.png')).touch()
            maps, ambiguous = tex_build._maps(root,src)
            self.assertEqual(ambiguous,['N'])
            self.assertNotIn('N',maps)
            Image.new('RGB',(4,4)).save(packed)
            with self.assertRaisesRegex(ValueError,'roughness alpha'):
                tex_build._tile(info,'NRMR')

    def test_exact_match_does_not_mask_normalization_collision(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            (root/'café.png').touch()
            (root/'cafe\u0301.png').touch()
            if len(list(root.iterdir()))<2:
                self.skipTest('filesystem coalesces Unicode-normalized names')
            with self.assertRaisesRegex(ValueError,'ambiguous'):
                tex_build.safe_path(root,'café.png')


class MaterialAudit(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        refs = {k:('test.tex',0) for k in surface.CHANNELS}
        refs.update({k:(v,0) for k,v in surface.EXTERNAL.items()})
        mats = [dict(name=f'S{i}',shader=3,flags=0,mmtr='test/Surface.mmtr',refs=refs,
                     props=[('UseNRRT',0,1,0)],block=bytes(16)) for i in range(7)]
        raw = surface._repack(struct.pack('<4sHHQ',b'MDF\0',1,7,0),mats,'a'*12)
        (self.root/Path(surface.MDF).name).write_bytes(raw)
        b = struct.pack('<8H7Q',1,0,2,3,4,5,6,0,*(72+3*i for i in range(7)))
        b += b''.join(f'S{i}\0'.encode() for i in range(7))
        (self.root/'f_wst279.mesh.2109148288').write_bytes(b)
        self.mesh = SimpleNamespace(mat_count=7,offs={'materials':0,'strings':16},b=b,
                                    lods=[[dict(models=[dict(mat=0,ic=3)])]])
        data = dict(faces=[0,1,2],uvs=[0,0,1,0,0,1],textures=[],
                    materials=[dict(name='body',face_vertex_count=3,tex_index=-1,diffuse=[1,1,1,.5])])
        with patch('mesh_v4.V4Mesh',return_value=self.mesh):
            self.files,_,_,report = surface.build(data,self.root/'model.pmx',self.root,'b'*12,16)
        self.man = dict(source_sha256='b'*64,material_plan=report['material_plan'])

    def verify(self):
        return material_audit.verify(self.files,self.root,self.mesh,self.man)

    def test_template_and_external_boundary(self):
        atlases, report = self.verify()
        json.dumps(report,allow_nan=False)
        self.assertEqual((len(atlases),report['texture_count'],report['slots'][0]['name']),(7,35,'S1'))
        self.assertEqual(report['external_status'],'INCOMPLETE')
        self.assertEqual(report['runtime'],'UNVERIFIED')
        self.assertEqual(report['mip_count'],142)

    def test_unplanned_shader_and_selector(self):
        blob = bytearray(self.files[surface.MDF])
        self.files[surface.MDF] = blob
        row = surface.MAT.unpack_from(blob,16)
        struct.pack_into('<I',blob,16+32,999)
        with self.assertRaisesRegex(ValueError,'unexpected MDF'):
            self.verify()
        struct.pack_into('<I',blob,16+32,row[7])
        struct.pack_into('<f',blob,row[12],1.0)
        with self.assertRaisesRegex(ValueError,'UseNRRT'):
            self.verify()

    def test_source_draw_and_unreferenced(self):
        self.man['source_sha256']='c'*64
        with self.assertRaisesRegex(ValueError,'unexpected MDF'):
            self.verify()
        self.man['source_sha256']='b'*64
        self.mesh.lods[0][0]['models'][0]['mat']=1
        with self.assertRaisesRegex(ValueError,'face count'):
            self.verify()
        self.mesh.lods[0][0]['models'][0]['mat']=0
        self.files['textures/stale.tex.28']=b'stale'
        with self.assertRaisesRegex(ValueError,'unreferenced'):
            self.verify()

    def test_channel_format_and_valid_but_wrong_replacement(self):
        path = surface._path('b'*12,0,'ALP')+'.28'
        for fmt,color,error in [(99,(0,)*4,'header/format'),(98,(0,1,2,255),'channel mismatch'),
                                (98,(255,)*4,'atlas plan mismatch')]:
            self.files[path]=tex_io.encode(Image.new('RGBA',(16,16),color),fmt)
            with self.subTest(error=error),self.assertRaisesRegex(ValueError,error):
                self.verify()


if __name__=='__main__':
    unittest.main()
