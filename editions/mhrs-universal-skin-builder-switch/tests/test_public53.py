import json,sys,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'scripts'),str(ROOT/'tools')]
sys.path.insert(0,str(ROOT))
import tool as export_bug_report,package,doctor


class PublicTests(unittest.TestCase):
    def test_no_names_in_summary(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            (root/'pipeline_report.json').write_text(json.dumps(dict(stage='private',error='private',choice='private')))
            (root/'repair_report.json').write_text(json.dumps(dict(attempts=[dict(failures=['private'])])))
            report=export_bug_report.summarize(root)
            self.assertNotIn('private',json.dumps(report));self.assertEqual(report['failed_counts'],[1])

    def test_public_inventory(self):
        items=package.collect(ROOT)
        self.assertFalse(any('.mesh.' in k or '.chain.' in k or k.endswith('.pmx') for k in items))
        self.assertIn(b'GNU GENERAL PUBLIC LICENSE',items['LICENSE'])

    def test_missing_template(self):
        with tempfile.TemporaryDirectory() as td:
            info=doctor.inspect(td)
            self.assertEqual(info['core_imports'],'ok');self.assertFalse(info['static']);self.assertFalse(info['physics'])
