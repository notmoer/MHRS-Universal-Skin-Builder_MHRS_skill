import sys, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import run_motion as m

class Motion(unittest.TestCase):
    def setUp(self):
        self.profile=m.read(m.M/'claude.json')
        self.poses=m.read(m.M/'claude_expected.json')['poses']
    def test_expected(self):
        m.validate(self.profile,self.profile['source_sha256']);m.guard(self.poses)
        self.assertEqual([sum(r[i] for r in self.poses.values()) for i in (0,1)],[1951,1707])
    def test_other_model(self):
        with self.assertRaises(ValueError):m.validate(self.profile,'0'*64)
    def test_changed_preset(self):
        self.profile['scalp_y']=1
        with self.assertRaises(ValueError):m.validate(self.profile,self.profile['source_sha256'])
    def test_bad_falloff(self):
        self.profile.update(name='Custom',fade=0)
        with self.assertRaises(ValueError):m.validate(self.profile,self.profile['source_sha256'])
    def test_missing_pose(self):
        del self.poses['run']
        with self.assertRaises(ValueError):m.guard(self.poses)
    def test_improved_total_but_regression(self):
        self.poses['roll'][1]+=1
        with self.assertRaises(ValueError):m.guard(self.poses)
    def test_no_improvement(self):
        with self.assertRaises(ValueError):m.guard({n:[a,a] for n,(a,b) in self.poses.items()})
    def test_negative_count(self):
        self.poses['idle'][1]=-1
        with self.assertRaises(ValueError):m.guard(self.poses)

if __name__=='__main__':unittest.main()
