import sys,json,tempfile,unittest,subprocess
from pathlib import Path
from unittest.mock import patch,Mock
from types import SimpleNamespace
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'scripts'),str(ROOT/'tools')]
import build_choice as menu, next_version, check_reports


class Decisions(unittest.TestCase):
    def test_no_default(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'wait'
            result=subprocess.run([sys.executable,'-B',str(ROOT/'scripts/run_pipeline.py'),'--input',str(ROOT/'input'),'--out',str(p)],stdin=subprocess.DEVNULL,capture_output=True)
            self.assertEqual(result.returncode,4,result.stderr)
            self.assertEqual(json.loads(result.stdout)['stage'],'AWAIT_CHOICE')
            self.assertFalse((p/'bone_map.json').exists())
            self.assertFalse((p/'candidate').exists())
            self.assertEqual(check_reports.summary(p)[1],4)

    def test_blank_and_cancel(self):
        with patch('sys.stdin.isatty',return_value=True),patch('builtins.input',side_effect=['',EOFError(),KeyboardInterrupt(),'1','2','3']):
            for _ in range(3):self.assertIsNone(menu.ask(menu.QUESTION,menu.MODES))
            self.assertEqual(menu.ask(menu.SEAM_QUESTION,menu.SEAMS),'repair')
            self.assertEqual(menu.ask(menu.SEAM_QUESTION,menu.SEAMS),'export')
            self.assertEqual(menu.ask(menu.SEAM_QUESTION,menu.SEAMS),'skip')

    def test_skip_only_missing_evidence(self):
        data={'materials':[dict(name='裤子',face_vertex_count=3)]}
        for sides in ([],['L'],['R'],['L','R']):
            info={};rg=dict(leg_seams=[dict(side=s,pairs=[[1,2]]) for s in sides])
            if menu.evaluate(data,rg,info,None):
                self.assertRaises(ValueError,menu.skip_missing,info)
                self.assertEqual(info['status'],'PAIRED_PENDING_VERIFY')
            else:
                reason=info['reason'];menu.skip_missing(info)
                self.assertEqual((info['status'],info['decision'],info['reason']),('SKIPPED','skip',reason))
                self.assertEqual(info['sides'],sides)
                self.assertEqual(info['missing_sides'],sorted({'L','R'}-set(sides)))
        self.assertRaises(ValueError,menu.skip_missing,dict(status='FAILED',sides=[]))

    def test_skip_not_a_build_mode(self):
        with tempfile.TemporaryDirectory() as tmp:
            for choice in (None,'2','3'):
                p=Path(tmp)/str(choice)
                cmd=[sys.executable,'-B',str(ROOT/'scripts/run_pipeline.py'),'--input',str(ROOT/'input'),'--out',str(p),'--seam-action','skip']
                if choice:cmd+=['--choice',choice]
                r=subprocess.run(cmd,stdin=subprocess.DEVNULL,capture_output=True)
                self.assertEqual(r.returncode,3 if choice else 4,r.stderr)
                self.assertFalse((p/'candidate').exists())

    def test_no_reuse(self):
        a=SimpleNamespace(resume_blend=None,choice=None,physics='template',local_physics=None)
        with patch.object(menu,'ask',side_effect=['1',None,'2','3']):
            self.assertEqual([menu.route(a) for _ in range(4)],['1',None,'2','3'])

    def test_weak_seams(self):
        data={'materials':[dict(name='袜',face_vertex_count=3)]};info={}
        group=lambda s:dict(side=s,pairs=[[1,2]])
        self.assertFalse(menu.evaluate(data,{},info,None))
        self.assertFalse(menu.evaluate(data,dict(leg_seams=[group('L')]),info,None))
        self.assertTrue(menu.evaluate(data,dict(leg_seams=[group('L'),group('R')]),info,None))

    def test_retry_keeps_override(self):
        report={'leg_review':{'reason':'manual'}};adapt=Mock()
        menu.continue_repair({},None,None,None,{'a':'b'},report,adapt);adapt.assert_not_called()

    def test_retry_alias(self):
        report={'leg_review':{'reason':'label'}};adapt=Mock()
        data={'materials':[dict(name='Body'),dict(name='ニーハイ')]}
        menu.continue_repair(data,None,None,None,None,report,adapt)
        self.assertEqual(data['_leg_aliases'],[1]);adapt.assert_called_once()
        self.assertEqual(data['materials'][1]['name'],'ニーハイ')

    def test_leg_collision_entry_requires_choice(self):
        with tempfile.TemporaryDirectory() as tmp:
            for script in ['run_skirt.py','run_motion.py']:
                p=Path(tmp)/'not_created'
                r=subprocess.run([sys.executable,'-B',str(ROOT/'scripts'/script),'--input','model.pmx','--out',str(p)],stdin=subprocess.DEVNULL,capture_output=True)
                self.assertEqual(r.returncode,4,r.stderr);self.assertFalse(p.exists())

    def test_rollover(self):
        self.assertEqual(next_version.next_version('5.3.0-rc.5'),'5.3.0-rc.6')
        self.assertEqual(next_version.next_version('v5.3.0-rc.9'),'6.0.0')
        self.assertEqual(next_version.next_version('6.0.0'),'6.0.1-rc.1')
        self.assertRaises(ValueError,next_version.next_version,'5.3.0-rc.10')
