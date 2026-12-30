import json, subprocess, sys, unittest, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
import package

class CompactTests(unittest.TestCase):
    def test_commands(self):
        for cmd in 'doctor reports inspect template bug legs skirt build verify'.split():
            with self.subTest(command=cmd):
                p=subprocess.run([sys.executable,'-B',str(ROOT/'tool.py'),cmd,'--help'],capture_output=True)
                self.assertEqual(p.returncode,0,p.stderr)

    def test_template_selection(self):
        files=package.collect(ROOT)
        lock=json.loads(files['tools/template-lock.json'])
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)
            with self.assertRaises(ValueError): package.skill_files(files,folder)
            (folder/'pl279.inventory.json').write_text(json.dumps(lock))
            with self.assertRaises(ValueError): package.skill_files(files,folder)
            lock['platform']='other'
            (folder/'pl279.inventory.json').write_text(json.dumps(lock))
            with self.assertRaises(ValueError): package.skill_files(files,folder)

    def test_bundled_shape(self):
        files=package.collect(ROOT)
        self.assertTrue({'tool.py','README.md','GUIDE.md','SKILL.md'} <= set(files))
        self.assertFalse(any(n in files for n in ('scripts/export_bug_report.py','scripts/inspect_input.py','scripts/check_legs.py','scripts/import_template.py')))
