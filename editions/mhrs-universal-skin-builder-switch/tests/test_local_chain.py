from pathlib import Path
import sys,unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import local_chain as lc


class Backend(unittest.TestCase):
    def setUp(self):
        self.audit={}
        self.plugin=dict(version=48,settings=4,groups=[['B',2,1,13,2]],hashes=['fixture'])
        self.expected=[(0,'B',2,1)]

    def select(self,mode='auto'):
        with patch.object(lc,'locations',return_value=[('installed',Path.cwd())]):
            return lc.select(b'fixture',mode,lambda _: self.expected,lambda _:13,self.audit)

    def test_first_local(self):
        with patch.object(lc,'run',return_value=self.plugin) as fn:
            self.assertEqual(self.select(),self.expected)
            fn.assert_called_once()
            self.assertTrue(self.audit['crosschecked'])

    def test_missing(self):
        with patch.object(lc,'run',side_effect=OSError('not installed')):
            self.assertEqual(self.select(),self.expected)
            self.assertTrue(self.audit['fallback'])
            with self.assertRaises(ValueError):self.select('plugin')

    def test_builtin(self):
        with patch.object(lc,'run') as fn:
            self.assertEqual(self.select('builtin'),self.expected)
            fn.assert_not_called()

    def test_conflict_no_fallback(self):
        with patch.object(lc,'run',return_value=self.plugin):
            for row in [['C',2,1,13,2],['B',2,1,12,2],['B',2,1,13,1],['B',2,0,13,2]]:
                self.plugin['groups']=[row]
                with self.assertRaisesRegex(ValueError,'不一致'):self.select()
