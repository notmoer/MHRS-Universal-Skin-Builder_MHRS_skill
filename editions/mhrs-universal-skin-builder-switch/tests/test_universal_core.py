import tempfile, unittest, zipfile, json, struct
from pathlib import Path
import sys
S=Path(__file__).resolve().parents[1]; sys.path.insert(0,str(S/'scripts'))
from core.config import load_config
from core.gate import evaluate
from core.archive import inspect_zip
from core.ir import validate_ir
from core.paths import safe_name
class TestCore(unittest.TestCase):
    def test_default_config(self):
        c=load_config(); self.assertEqual(c['target']['slot'],'pl279'); self.assertEqual(c['rig']['weight_slots'],8)
    def test_unknown_config_rejected(self):
        import tempfile, json
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'bad.json'; p.write_text(json.dumps({'bogus':{'x':1}}),encoding='utf-8')
            with self.assertRaises(Exception): load_config(str(p))
        with self.assertRaises(Exception): load_config(None,True,'stable')
    def test_gate_rejects_deformation_failure(self):
        st={'structure_status':'PASS','skin_status':'PASS','material_status':'PASS','physics_status':'PASS','motion_status':'FAIL','preview_status':'PASS','runtime':'UNVERIFIED','deformation_pass':False}
        g=evaluate(st); self.assertFalse(g['publishable']); self.assertFalse(g['ok'])
    def test_gate_complete_unverified(self):
        st={k:'PASS' for k in ('structure_status','skin_status','material_status','physics_status','motion_status','preview_status')}; st['runtime']='UNVERIFIED'
        self.assertTrue(evaluate(st)['publishable'])
    def test_zip_unsafe_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            z=Path(td)/'bad.zip'
            with zipfile.ZipFile(z,'w') as zz: zz.writestr('../evil','x')
            self.assertFalse(inspect_zip(z)['ok'])
    def test_safe_name(self):
        with self.assertRaises(Exception): safe_name('../x')
        self.assertEqual(safe_name('Afu279'),'Afu279')
    def test_validate_ir(self):
        ir={'vertices':[[0,0,0],[1,0,0],[0,1,0]],'faces':[[0,1,2]],'bones':{'positions':[[0,0,0]]},'materials':[],'weights':[[[0,1.0]],[[0,1.0]],[[0,1.0]]]}
        self.assertEqual(validate_ir(ir),[])
        ir['faces']=[[0,1,9]]; self.assertTrue(validate_ir(ir))
    def test_pak_parse_rejects_bad_magic(self):
        from core.legacy_parse import parse_pak_v4
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'bad.pak'; p.write_bytes(b'NOPE'+b'\0'*20)
            with self.assertRaises(Exception): parse_pak_v4(p)
if __name__=='__main__': unittest.main()
