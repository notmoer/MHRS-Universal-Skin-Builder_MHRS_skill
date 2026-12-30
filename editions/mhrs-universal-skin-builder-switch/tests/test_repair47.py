import sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import repair,tex_build,garment
from core.config import DEFAULTS

class Repair(unittest.TestCase):
    def test_order_and_lock(self):
        args={k:v for k,v in DEFAULTS['relax'].items() if k!='garment'}
        for issues,label in [(['bend:e.p95>baseline'],'joint_focus'),(['roll:e.max>=cap'],'short_edges')]:
            choices=list(repair.variants(args,issues,{'power','iterations'}))
            self.assertEqual(choices[0][0],label)
            for _,c in choices:self.assertEqual((c['power'],c['iterations']),(1.2,18))
    def test_tags(self):
        data={'materials':[dict(name=n,face_vertex_count=3) for n in ['下装','鞋子','皮肤鞋子','skin footwear','face','サンダル']]}
        self.assertEqual(garment.cloth_mask(data,True).tolist(),[True,True,False,False,False,True])
    def test_gloss(self):
        with tempfile.TemporaryDirectory() as d:
            g=Path(d)/'coat_gloss.png';r=Path(d)/'coat_粗糙度.png';src=Path(d)/'coat.png'
            for p,x in [(g,25),(r,12),(src,100)]:Image.new('L',(4,4),x).save(p)
            info=dict(src=src,rgba=(255,)*4,wh=(4,4),maps={'GLOSS':g})
            self.assertEqual(tex_build._tile(info,'NRMR').getpixel((0,0))[3],230)
            info['maps']=tex_build._maps(Path(d),src)[0]
            self.assertEqual(tex_build._tile(info,'NRMR').getpixel((0,0))[3],12)
    def test_approx(self):
        data=dict(faces=[0,1,2],uvs=[0,0,1,0,0,1],textures=[],materials=[dict(name='a',tex_index=-1,diffuse=[1]*4,face_vertex_count=3,spec_strength=6,specular=[1]*3)])
        for flag,expected in [(False,192),(True,128)]:
            data['infer_roughness']=flag
            _,_,bs,_=tex_build.layout(data,Path('x.pmx'),[{'NRMR'}],64)
            self.assertEqual(tex_build.atlas(bs[0],64,'NRMR').getpixel((0,0))[3],expected)
    def test_retry_and_stop(self):
        for limit,passed,stop in [(1,False,False),(6,True,False),(6,False,True)]:
            doc=dict(mode='auto',attempts=[],budget=limit,locked=[])
            fail=dict(ok=False,articulation_ok=not stop,failures=['squat:e.mean>baseline'],hot_materials=[0]);success=dict(ok=True)
            data=dict(materials=[dict(name='上衣',face_vertex_count=3)],faces=[0,1,2]);raw=np.ones((3,8));
            with tempfile.TemporaryDirectory() as root,patch.object(repair.diagnose,'_Rig'),patch.object(repair.diagnose,'_Scene'),patch.object(repair.relax,'improve',return_value=(raw,raw)) as fix,patch.object(repair.geometry,'make',return_value=(b'',[],[])),patch.object(repair,'evaluate',side_effect=[fail,fail,success]):
                def run():return repair.search(data,None,None,None,raw,raw,dict(flip=False),DEFAULTS,None,None,Path(root),doc)
                if passed:
                    run();self.assertEqual(doc['selected'],'joint_focus');self.assertEqual(fix.call_count,3)
                    self.assertTrue(all(c.args[2] is raw for c in fix.call_args_list))
                else:
                    with self.assertRaises(ValueError):run()
                    self.assertEqual(fix.call_count,1)

    def test_skip_preserves_hard_strain_gate(self):
        doc=dict(mode='auto',attempts=[],budget=3,locked=[],leg_review=dict(status='SKIPPED'))
        fail=dict(ok=False,articulation_ok=True,failures=['squat:e.mean>baseline'],hot_materials=[0])
        data=dict(materials=[dict(name='上衣',face_vertex_count=3)],faces=[0,1,2]);raw=np.ones((3,8))
        with (tempfile.TemporaryDirectory() as root,patch.object(repair.diagnose,'_Rig'),
              patch.object(repair.diagnose,'_Scene'),patch.object(repair.relax,'improve',return_value=(raw,raw)) as fix,
              patch.object(repair.geometry,'make',return_value=(b'',[],[])),patch.object(repair,'evaluate',return_value=fail),
              patch('regions52.detect') as detect,patch('leg_guard.lock') as lock):
            with self.assertRaisesRegex(ValueError,'squat:e.mean'):
                repair.search(data,None,np.zeros((3,3)),None,raw,raw,dict(flip=False,leg_seams=[{}]),DEFAULTS,None,None,Path(root),doc)
            self.assertEqual(doc['region_scan']['status'],'SKIPPED');detect.assert_not_called()
            self.assertEqual([t['strategy'] for t in doc['attempts']],['ordinary','garment','joint_focus'])
            self.assertEqual(lock.call_count,3)
            self.assertTrue(all(c.kwargs['hosiery'] is None for c in fix.call_args_list))
