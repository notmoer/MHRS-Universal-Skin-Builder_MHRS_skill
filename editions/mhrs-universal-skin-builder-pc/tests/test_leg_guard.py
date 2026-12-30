import sys,unittest
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import leg_guard as guard
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import tool as check_legs,diagnose


class LegGuard(unittest.TestCase):
    def setUp(self):
        self.src={'Waist_00':np.zeros(3),'L_Leg_00':np.array([.3,0,0]),'L_Leg_01':np.array([.3,-1,0])}
        ring=lambda h:[[.3+.1*np.cos(t),h,.1*np.sin(t)] for t in np.arange(8)*np.pi/4]
        self.x=np.array(ring(-.45)+ring(-.6)+ring(-.45)+ring(-.25)+ring(-.32))
        a=[];b=[]
        for i in range(8):
            j=(i+1)%8
            a.extend([[i,j,i+8],[j,j+8,i+8]])
            b.extend([[j+16,i+16,i+24],[j+16,i+24,j+24]])
        self.f=np.array(a+b)
        self.data={'materials':[dict(name='丝袜',face_vertex_count=48),dict(name='裙装与鞋',face_vertex_count=48)]}
        self.w=np.zeros((40,3));self.w[:16,1]=1;self.w[16:,0]=1

    def run_guard(self):
        report={};guard.align(self.data,self.x,self.f,self.w,list(self.src),self.src,report)
        return report.get('leg_seams',[])

    def test_split_ring(self):
        group,=self.run_guard();self.assertTrue(group['recovered']);self.assertEqual(len(group['pairs']),8)
        self.assertTrue((self.w[16:32,1]==1).all());self.assertTrue((self.w[32:,0]==1).all())
        self.assertTrue((self.w.sum(1)==1).all())

    def test_open_or_nearby_not_joined(self):
        self.x[16,0]+=.00001
        self.assertFalse(self.run_guard())

    def test_normal_binding_unchanged(self):
        self.w[16:24]=[.1,.9,0];before=self.w.copy();self.assertFalse(self.run_guard())
        np.testing.assert_array_equal(before,self.w)

    def test_no_cross_knee_fix(self):
        self.w[16]=[0,0,1];self.assertFalse(self.run_guard())

    def test_wrong_side_not_fixed(self):
        self.x[:,0]*=-1;self.assertFalse(self.run_guard())

    def test_hip_pairs_and_override(self):
        bones=[dict(name='root',parent=-1,pos=[0,0,0])]
        names={'Waist_00':1,'L_Leg_00':2,'L_Leg_01':3,'R_Leg_00':4,'R_Leg_01':5}
        for n,x,y in [('waist',0,0),('hip',1,0),('knee',1,-1),('hip',-1,0),('knee',-1,-1),('MF_bottom_bon_l',1,0),('MF_bottom_bon_r',-1,0)]:
            bones.append(dict(name=n,parent=0,pos=[x,y,0]))
        for expected,override in [(['Waist_00']*2,None),(['L_Leg_00',None],'L_Leg_00')]:
            targets=[None]*8;targets[6]=override;guard.helpers(bones,names,targets,[None]*8)
            self.assertEqual(targets[6:],expected)
        bones[-1]['pos'][0]=1;targets=[None]*8;guard.helpers(bones,names,targets,[None]*8)
        self.assertFalse(any(targets))

    def test_missing_side_and_bad_gap(self):
        group,=self.run_guard();poses={k:{'ok':True} for k in diagnose.POSES}
        row=dict(ok=True,pairs=8,min_support=255,max_mm=dict.fromkeys([*poses,'stance'],0))
        p=dict(ok=True,stage='PUBLISH',publishable=True,platform='STM',rig=dict(leg_seams=[group]))
        v=dict(ok=True,gate=dict(publishable=True),platform='STM',diagnostics=dict(poses=poses,leg_seams={'L0':row}))
        self.assertTrue(check_legs.check(p,v));self.assertRaises(ValueError,check_legs.check,p,v,True)
        row['max_mm']['stance']=.2;self.assertRaises(ValueError,check_legs.check,p,v)
        review=dict(status='SKIPPED',sides=['L'],missing_sides=['R'],decision='skip')
        p['leg_review']=v['diagnostics']['leg_review']=review
        self.assertRaises(ValueError,check_legs.check,p,v,allow_skipped=True)
        p['rig'].clear();v['diagnostics']['leg_seams'].clear()
        review.update(sides=[],missing_sides=['L','R'])
        self.assertEqual(check_legs.check(p,v,allow_skipped=True),{})
        self.assertRaises(ValueError,check_legs.check,p,v,True)
