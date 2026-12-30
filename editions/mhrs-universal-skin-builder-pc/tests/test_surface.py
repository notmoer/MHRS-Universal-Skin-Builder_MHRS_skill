"""Generated fixtures only. Does not require user/game assets or an installation."""
import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch
from types import SimpleNamespace

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import physics50 as phy
import surface
import tex_build
import tex_io


def mock_mdf():
    refs = {k: ('textures/test.tex', 0) for k in surface.CHANNELS}
    refs.update({k: (v, 0) for k,v in surface.EXTERNAL.items()})
    mats = [dict(name=f'S{i}', shader=3, flags=0, mmtr='test/Surface.mmtr', refs=refs,
                 props=[('Tone',0,4,0)], block=bytes([i])*16) for i in range(7)]
    return surface._repack(struct.pack('<4sHHQ', b'MDF\0',1,7,0), mats, 'a'*12)


class PhysicsFilesTest(unittest.TestCase):
    def test_no_cross_pose_tradeoff(self):
        import leg_collision as lc
        x=np.arange(27,dtype=float).reshape(9,3); x[3]=x[0]
        f=np.arange(9).reshape(3,3)
        a={'run':np.array([5,0,3]),'roll':np.array([0,0,1])}
        b={'run':np.array([0,0,2]),'roll':np.array([0,1,1])}
        y,n=lc._islands(x,x+.001,f,a,b)
        self.assertEqual(n,1)
        np.testing.assert_array_equal(y[:6],x[:6])
        np.testing.assert_array_equal(y[6:],x[6:]+.001)

    def test_shared_seam_immobile(self):
        import leg_collision as lc
        x=np.array([[.1,0,0],[.13,0,0],[.12,.03,0],[.1,0,0],[.08,0,0],[.08,.03,0]],dtype='f').astype(float)
        f=np.arange(6).reshape(2,3)
        y=lc._propose(x,f,np.array([0]),{'poses':{'run':{'skirt_face_ids':[0]}}},.001999)
        np.testing.assert_array_equal(y[[0,3,4,5]],x[[0,3,4,5]])
        self.assertGreater(y[1,0],x[1,0]);self.assertLessEqual(np.linalg.norm(y-x,axis=1).max(),.002)

    def test_active_skirt_export_is_model_only(self):
        mesh = SimpleNamespace(b=b'mesh')
        ctx = dict(trace={}, chains=[], plan=({'required': ['skirt']}, {}), stats={})
        active = {'skirt': {'bones': ['panel']}}
        with tempfile.TemporaryDirectory() as tmp, patch.object(phy, 'probes', return_value=active), \
                patch.object(phy, 'heatmap', side_effect=lambda m, c, path: path.touch()):
            root = Path(tmp) / 'candidate'
            root.mkdir()
            (root.parent / 'Claude279Motion.lua').touch()
            spec = phy.export(root, mesh, ctx, '1'*64)
            expected = {'physics_report.json', 'physics_trace.npz', 'physics_weights.png'}
            self.assertEqual({p.name for p in root.iterdir()}, expected)
            self.assertEqual(set(spec['files']), expected)
            report = json.loads((root / 'physics_report.json').read_bytes())
            self.assertEqual(report['active'], active)
            self.assertNotIn('drape', report)

    def test_reject_unlisted_lua(self):
        for name in ('Pl279Motion.lua', 'nested/other.LuA'):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / name
                path.parent.mkdir(exist_ok=True)
                path.touch()
                with self.assertRaisesRegex(ValueError, 'Lua'):
                    phy.verify(Path(tmp), None, None, [], {})
                self.assertTrue(path.exists())

    def test_reject_legacy_manifest_without_script(self):
        files = dict.fromkeys((*phy.FILES, 'Pl279Motion.lua'), '0'*64)
        man = dict(template_physics=dict(required=['skirt'], files=files))
        with tempfile.TemporaryDirectory() as tmp, self.assertRaisesRegex(ValueError, 'manifest'):
            phy.verify(Path(tmp), None, None, [], man)


class TextureTest(unittest.TestCase):
    def test_eye_mask_survives_bc7(self):
        src=Path('eyes.png')
        self.assertIsNone(tex_build._eye_policy('眼罩',src))
        for name,expected in [('眼睫毛',0),('虹膜',5),('眼睛高光',5)]:
            tile=Image.new('RGBA',(8,8),(0,0,0,0))
            tile.putpixel((0,0),(0,0,0,255));tile.putpixel((7,7),(255,255,255,5))
            info=dict(eye_policy=tex_build._eye_policy(name,src),ranges=[])
            tex_build._clean_eye(tile,info)
            self.assertEqual(tile.getpixel((7,7))[3],expected)
            mask=tex_build.atlas([info],8,'ALP',tile)
            out=tex_io.decode(tex_io.encode(mask,98),98)
            self.assertEqual(out[0,0,0],255)
            self.assertEqual(out[0,1,0],0)
            self.assertEqual(out[4,0,0],0)

    def test_linear_offsets(self):
        image=Image.new('RGBA',(64,32),(0,0,0,0))
        raw=tex_io.encode(image,98)
        self.assertEqual(raw[20:40],b'\xff'*4+bytes(16))
        cursor=40+7*16
        for i in range(7):
            pitch=max(1,16>>i)*16
            length=max(1,8>>i)*pitch
            self.assertEqual(struct.unpack_from('<QII',raw,40+16*i),(cursor,pitch,length))
            cursor+=length
        self.assertEqual(cursor,len(raw))
        self.assertEqual(raw[152:152+2048],tex_io._mode6(image).tobytes())

    def test_bc7_and_bad_mips(self):
        data = np.full((59,83,4), (250,10,20,255), dtype=np.uint8)
        data[:,32:] = (12,75,253,0)
        blob = tex_io.encode(Image.fromarray(data))
        result = tex_io.decode(blob, 99)
        self.assertLessEqual(np.abs(data.astype(int)-result).max(), 1)
        for bad in (blob[:-1], blob+b'x', blob[:40]+bytes(16)+blob[56:]):
            with self.assertRaises(ValueError):
                tex_io.decode(bad, 99)
        with self.assertRaises(ValueError):
            tex_io.decode(blob, 98)
        p = struct.unpack_from('<Q',blob,40)[0]
        with self.assertRaises(ValueError):
            tex_io.decode(blob[:p]+b'\0'+blob[p+1:],99)


class SurfaceTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / Path(surface.MDF).name).write_bytes(mock_mdf())
        (self.root / 'textures').mkdir()
        Image.new('RGBA', (8,8), (200,40,10,128)).save(self.root / 'textures' / 'x_D.png')
        Image.new('RGB', (8,8), (128,128,255)).save(self.root / 'textures' / 'x_N.png')
        Image.new('RGB', (8,8), (100,77,44)).save(self.root / 'textures' / 'x_ORM.png')
        self.data = dict(uvs=[0,0, 1,0, 0,1], faces=[0,1,2]*2, textures=['textures\\x_D.PNG'],
                         materials=[dict(name='a', face_vertex_count=3, diffuse=[1,1,1,1], tex_index=0),
                                    dict(name='b', face_vertex_count=3, diffuse=[0,0,1,1], tex_index=-1)])

    def build(self):
        blob=struct.pack('<8H7Q',1,0,2,3,4,5,6,0,*(72+3*i for i in range(7)))+b''.join(f'S{i}\0'.encode() for i in range(7))
        (self.root/'f_wst279.mesh.2109148288').write_bytes(blob)
        mesh=SimpleNamespace(mat_count=7,offs={'materials':0,'strings':16},b=blob)
        with patch('mesh_v4.V4Mesh',return_value=mesh):
            result=surface.build(self.data, self.root/'m.pmx', self.root, '123456789abc', 32)
        self.assertEqual(result[3]['slot_names'][:2],['S1','S0'])
        return result

    def test_roundtrip(self):
        files, uv, slots, report = self.build()
        json.dumps(report, allow_nan=False)
        self.assertEqual(uv.shape, (2,3,2))
        self.assertEqual(uv.dtype, np.float32)
        self.assertNotEqual(slots[0], slots[1])
        self.assertGreater(uv[0,1,0], uv[0,0,0])
        self.assertEqual(len(files), 36)
        self.assertNotIn(('a'*12).encode('utf-16le'), files[surface.MDF])
        decoded = surface.decode(files)
        self.assertEqual(len(decoded), 7)
        np.testing.assert_allclose(decoded[slots[0]][10,10], [200,40,10,128], atol=2)
        np.testing.assert_allclose(decoded[slots[1]][10,10], [0,0,255,255], atol=2)
        nr = files[surface._path(report['model_id'],slots[0],'NRMR')+'.28']
        self.assertEqual(tex_io.decode(nr,98)[10,10,3], 77)
        new = surface._parse(files[surface.MDF])
        self.assertEqual(new[-1]['block'], bytes([6])*16)
        del files[surface._path(report['model_id'],slots[0],'ALP')+'.28']
        with self.assertRaises(ValueError):
            surface.decode(files)

    def test_material_boundary_and_repetition(self):
        self.data['materials'] = [dict(name=str(i), face_vertex_count=3,
                                       diffuse=[i/10,1,1,1], tex_index=-1) for i in range(9)]
        self.data['faces'] = [0,1,2]*9
        self.data['uvs'] = [-.25,0,.25,0,.25,1]
        _, uv, slots, report = self.build()
        self.assertEqual(slots[0], slots[7])
        self.assertNotEqual(uv[0,0,0], uv[7,0,0])
        self.assertEqual(report['materials'][0]['repeat'], (2,1))
        self.assertTrue((uv > 0).all() and (uv < 1).all())

    def test_paths_and_ranges(self):
        for path in ('../x','/etc/file','C:\\image.png','\\\\server\\x','tex/../x','missing.png'):
            with self.assertRaises(ValueError):
                tex_build.safe_path(self.root, path)
        (self.root/'alias').symlink_to(self.root/'textures')
        with self.assertRaises(ValueError):
            tex_build.safe_path(self.root, 'alias/x_D.png')
        self.data['materials'][0]['face_vertex_count'] = 2
        with self.assertRaises(ValueError):
            self.build()


if __name__ == '__main__':
    unittest.main()
