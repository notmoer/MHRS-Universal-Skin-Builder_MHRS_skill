import json, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'scripts'), str(ROOT / 'tools')]
import motion_doctor as md, package, verify_output as v

class MotionEdition(unittest.TestCase):
    def test_required_runtime_files(self):
        public = package.collect(ROOT)
        for name in ('motion/test.lua','motion/test_runtime.lua','motion/prepare.py','scripts/motion_doctor.py','GUIDE.md','tool.py'):
            self.assertIn(name, public)
        self.assertEqual((ROOT/'VERSION').read_text().strip(), '6.0.0-rc.4'+v.EDITION)
    def test_bad_input_does_not_create_output(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(md.doctor,'inspect',return_value={'physics':False,'blocked':[]}):
            base=Path(tmp); target=base/'result'
            info=md.inspect(base/'missing.pmx',out=target)
            self.assertFalse(info['ready']);self.assertFalse(target.exists())
            self.assertEqual(info['platform'],v.PLATFORM)
    def test_foreign_inventory(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/'pl279.inventory.json').write_text(json.dumps(dict(platform='NSW' if v.PLATFORM=='STM' else 'STM')))
            with self.assertRaisesRegex(ValueError,'平台'):
                v.template_path(root)
