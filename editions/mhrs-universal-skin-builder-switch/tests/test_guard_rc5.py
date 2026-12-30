import copy
import io
import json
from pathlib import Path
import stat
import sys
import unittest
import zipfile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import release_guard as guard


class Guard(unittest.TestCase):
    def test_destination_alias(self):
        guard.destinations(['natives/a','natives/b'])
        for pair in [('A/T','a/t'), ('x','x/f'), ('a/é','a/e\u0301'), ('x/CON.txt',), ('a/b.',), ('a/../c',)]:
            with self.subTest(pair=pair), self.assertRaises(ValueError):
                guard.destinations(pair)

    def test_duplicate_key(self):
        with self.assertRaises(ValueError):
            json.loads('{"files":{"a":1,"a":2}}',object_pairs_hook=guard.unique)

    def test_link(self):
        buf=io.BytesIO()
        with zipfile.ZipFile(buf,'w') as z:
            info=zipfile.ZipInfo('natives/link');info.external_attr=(stat.S_IFLNK|0o777)<<16
            z.writestr(info,b'target')
        with zipfile.ZipFile(buf) as z,self.assertRaises(ValueError):
            guard.entries(z)

    def setUp(self):
        rows={str(i):[2,1] for i in range(11)}
        self.a=dict(source='pmx',platform='pc',layout='linear',mode='template',choice='yes',config={},
                    poses=sorted(rows),probes=[],active=['hair'],files={'a.chain':'a'},seams='OFFLINE_PASS',
                    counts=[12,4],region=[5,2],waist='VERIFIED',pak='old',
                    collision=dict(before=22,after=11,poses=rows))
        self.b=copy.deepcopy(self.a)

    def test_control_and_redistribution(self):
        self.assertEqual(guard.compare(self.a,self.b)['status'],'NO_REGRESSION_MEASURED')
        self.b['collision']['poses']['0'][1]=2
        self.b['collision']['poses']['1'][1]=0
        self.assertIn('more_contacts:0',guard.compare(self.a,self.b)['failures'])

    def test_missing_and_mismatch(self):
        self.b.update(collision={},active=[],waist='NOT_APPLICABLE',seams='SKIPPED',files={'a.chain':'b'})
        self.assertEqual(set(guard.compare(self.a,self.b)['failures']),
                         {'lost_contacts','lost_physics','lost_waist','lost_seams','template_assets_changed'})
        self.b['source']='other'
        with self.assertRaises(ValueError):guard.compare(self.a,self.b)

    def test_scope(self):
        self.b['region']=[1,2]
        self.assertEqual(guard.compare(self.a,self.b)['status'],'INCOMPLETE')
        self.b['collision']['after']=7
        with self.assertRaises(ValueError):guard.compare(self.a,self.b)
