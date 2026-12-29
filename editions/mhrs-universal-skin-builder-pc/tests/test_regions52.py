from pathlib import Path
import sys,unittest,tempfile
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import repair,regions52,tex_build,rig

class Regions(unittest.TestCase):
    def test_mix(self):
        labels=['衣装·下装鞋袜与肌','袜子','肌','Body Shoes','肌·脸与鞋','Skin Hair Coat']
        self.assertEqual(regions52.mixed_materials([{'name':n} for n in labels]).tolist(),[True,False,False,True,False,False])
    def test_hot_only(self):
        data=dict(materials=[dict(name='制服',face_vertex_count=30),dict(name='衣装·肌',face_vertex_count=3)],faces=[0,1,2]*11)
        p=np.array([[0.,0,0],[.002,0,0],[0,.001,0]]);mat=np.array([0]*10+[1])
        self.assertTrue(regions52.detect(data,p,mat,[0,1])['eligible'])
        self.assertFalse(regions52.detect(data,p,mat,[1])['eligible'])
        self.assertFalse(regions52.detect(data,100*p,mat,[0,1])['eligible'])
    def test_best_diagnostic(self):
        doc={}
        for n in [19,1,7]:repair.record_best(doc,dict(strategy=str(n),articulation_ok=True,failures=['bend']*n))
        self.assertEqual(doc['best_diagnostic']['failed_count'],1)
    def test_missing_anchor(self):
        with self.assertRaisesRegex(ValueError,'L_Leg_00'):rig._fit({}, {}, {})
    def test_nfc(self):
        with tempfile.TemporaryDirectory() as root:
            p=Path(root).resolve();f=p/'cafe\u0301.png';f.touch()
            self.assertEqual(tex_build.safe_path(p,'CAFÉ.PNG'),f)
            (p/'café.png').touch()
            with self.assertRaisesRegex(ValueError,'ambiguous'):tex_build.safe_path(p,'CAFÉ.PNG')
    def test_hint(self):
        for msg,hint in [('idle:e.mean','绑定矩阵'),('unmapped positive','父链'),('template physics','部位'),('材质重排','slot_plan'),('MemoryError','balanced'),('手绘顶点','基础骨')]:
            self.assertIn(hint,repair.advice('SEARCH',msg))
