"""Synthetic rigs, no PMX or game assets required."""
import json
from pathlib import Path
import struct
import sys
from types import SimpleNamespace
import unittest
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import rig


def fixture():
    # Deliberately shuffled palette and Japanese/English source names.
    names = ['Root', 'Waist_00', 'Spine_00', 'Head_00']
    dest = [[0,0,0], [0,0,0], [0,1,0], [0,3,0]]
    bones = [dict(name=k, pos=p, parent=i-1) for i,(k,p) in enumerate(zip(['root','腰','spine','頭'],dest))]
    for s,side,sign in [('L','Left',1),('R','Right',-1)]:
        for j,name in enumerate(['UpperArm','ForeArm','Hand']):
            bones.append(dict(name=side+name,parent=len(bones)-1 if j else 2,pos=[sign*(j+1),2-j*.5,0]))
            dest.append([sign*(j+1),2,0])
            names.append(s+'_Arm_%02d'%(j+1))
        for j,name in enumerate(['Thigh','Knee','Foot']):
            bones.append(dict(name=name+'.'+s,parent=len(bones)-1 if j else 1,pos=[sign*.5,-j,0]))
            dest.append([sign*.5,-j,0])
            names.append(s+'_Leg_%02d'%j)
    bones += [dict(name='ornament',pos=[0,3,0],parent=len(bones)+1),dict(name='pin',pos=[0,3,0],parent=3)]
    n = len(names)
    world = np.tile(np.eye(4,dtype='<f4'),(n,1,1))
    world[:,3,:3] = dest
    inv = np.linalg.inv(world).astype('<f4')
    h = np.zeros((n,8),dtype='<i2')
    h[:,1] = [b['parent'] for b in bones[:n]]
    header = struct.pack('<16x4Q',48,0,48+n*16,48+n*80)
    mesh = SimpleNamespace(b=header+h.tobytes()+world.tobytes()+inv.tobytes(),
                           full_count=n,offs={'skeleton':0},bone_names=names,
                           skin_to_full=list(reversed(range(1,n))),
                           lods=[[{'models':[dict(ibs=0,vbs=0,ic=3)]}]],indices=np.arange(3),
                           streams={0:np.array([[0,0,0],[1,0,0],[0,1,0]],'<f4').view('u1'),
                                    1:np.tile(np.array([0,0,127,0],dtype='i1'),(3,1))})
    pos = [[0,3,0],[1,3,0],[0,4,0],[3,1,0],[-3,1,0],[0,3,0]]
    data = dict(positions=pos, normals=[[0,0,1]]*6, faces=[0,1,2],bones=bones,
                weights=[[(i,1.)] for i in [n,3,3,6,12,3]])
    return mesh, data


class RigTests(unittest.TestCase):
    def test_column_bind(self):
        mesh,_ = fixture()
        parent,world,inv = rig.skeleton(mesh)
        self.assertEqual(parent[0],-1)
        np.testing.assert_allclose(world[3,:3,3],[0,3,0])
        np.testing.assert_allclose(world[3]@inv[3],np.eye(4))
        mesh.b = mesh.b[:-4]+bytes(4)
        with self.assertRaises(ValueError):
            rig.skeleton(mesh)

    def test_retarget_and_palette(self):
        mesh,data = fixture()
        pos,norm,j,w,rep = rig.convert(data,mesh)
        json.dumps(rep,allow_nan=False)
        self.assertIs(rep['flip'],True)
        self.assertEqual(j.dtype,np.uint8)
        self.assertEqual(w.dtype,np.uint8)
        self.assertEqual(w.shape,(6,8))
        self.assertTrue((w.sum(1)==255).all())
        self.assertEqual(mesh.skin_to_full[j[0,0]],3)
        np.testing.assert_allclose(pos[3:5],[[3,2,0],[-3,2,0]],atol=1e-6)
        np.testing.assert_allclose(norm[:,2],-1)
        np.testing.assert_array_equal(pos[0],pos[5])
        self.assertEqual(rep['bone_mapping']['parent'],2)

    def test_finger_gaps_and_twist(self):
        mesh,data = fixture()
        pal = set(mesh.bone_names)
        pal.update('L_Finger_%02d'%j for j in range(16) if j!=9)
        pal.update('R_Finger_%02d'%j for j in range(15))
        data['bones'].extend(dict(name=s,parent=2) for s in ['左薬指１','右薬指１','右手捩２','左足Ｄ'])
        keys,_,_ = rig._map(data['bones'],pal)
        self.assertEqual(keys[-4:],['L_Finger_10','R_Finger_09','R_Arm_02','L_Leg_00'])

    def test_invalid_sources(self):
        mesh,data = fixture()
        data['bones'][0]['parent'] = 2
        with self.assertRaisesRegex(ValueError,'cyclic'):
            rig.convert(data,mesh)
        data['bones'][0]['parent'] = -1
        data['bones'][3]['name'] = 'unknown'
        with self.assertRaisesRegex(ValueError,'Head_00'):
            rig.convert(data,mesh)

    def test_quantisation(self):
        _,j,w = rig._pack(np.array([[.1]*10,[.3,.3,.4]+[0.]*7]),list(range(10)))
        self.assertTrue((w.sum(1)==255).all())
        self.assertTrue(((w>0).sum(1)<=6).all())
        self.assertTrue((j[w==0]==0).all())


if __name__ == '__main__':
    unittest.main()
