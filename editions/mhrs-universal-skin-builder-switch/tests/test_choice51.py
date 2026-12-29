import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from run_pipeline import parse_choice

class Choice(unittest.TestCase):
    def test_numbers(self):
        self.assertEqual([parse_choice(x) for x in '123'],['yes','no','static'])
    def test_legacy(self):
        self.assertEqual([parse_choice(x) for x in ['是','否','y','n']],['yes','no']*2)
    def test_static(self):
        for x in ('3','无物理','无局部物理',' 静态 ','static','不带物理骨骼'):
            self.assertEqual(parse_choice(x),'static')
    def test_skip(self):
        for x in ('','4','0','待定'):self.assertEqual(parse_choice(x),'ask')
