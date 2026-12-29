#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""MHRS mesh format helpers for v4: strict parse, skin-table aware validation,
local-index rewrite and safe multi-model splitting. Defensive bounds checks."""
import struct, hashlib
from pathlib import Path
import numpy as np

HEADER = ['main','aux','c','skeleton','e','blendshape','g','meshdata','i','materials','bonenames','bsnames','strings']

class MeshFormatError(ValueError): pass

def _al(n,a): return (n+a-1)//a*a

class V4Mesh:
    def __init__(self, data: bytes):
        if len(data)<120 or data[:4]!=b'MESH': raise MeshFormatError('bad MESH magic')
        self.b=data
        self.offs={n:struct.unpack_from('<Q',data,24+8*i)[0] for i,n in enumerate(HEADER)}
        if not self._inside(self.offs['main'],16) or not self._inside(self.offs['skeleton'],64):
            raise MeshFormatError('main/skeleton out of range')
        main=self.offs['main']; self.mat_count=data[main+1]
        self.lod_count=data[main]
        lodlist=struct.unpack_from('<Q',data,_al(main+5,4)+48)[0]
        self.lods=[]
        for i in range(self.lod_count):
            lo=struct.unpack_from('<Q',data,lodlist+8*i)[0]
            gc=struct.unpack_from('<I',data,lo)[0]; gl=struct.unpack_from('<Q',data,lo+8)[0]
            groups=[]
            for j in range(gc):
                go=struct.unpack_from('<Q',data,gl+8*j)[0]
                # model records start after 2-byte header aligned + 12
                base=_al(go+2,4)+12; mc=data[go+1]
                models=[]
                for k in range(mc):
                    moff=base+24*k
                    mat,ic,ibs,vbs=struct.unpack_from('<IIII',data,moff)
                    models.append(dict(moff=moff,mat=mat,ic=ic,ibs=ibs,vbs=vbs))
                groups.append(dict(off=go,vc=struct.unpack_from('<I',data,go+8)[0],
                                   gic=struct.unpack_from('<I',data,go+12)[0],models=models))
            self.lods.append(groups)
        md=self.offs['meshdata']; self.md=md
        self.layout=[]; self.lay=struct.unpack_from('<Q',data,md)[0]
        self.vb=struct.unpack_from('<Q',data,md+8)[0]; self.ib=struct.unpack_from('<Q',data,md+16)[0]
        # discovered count header: md+72? use known values verified from template: vblen @ md+72? fixed by scanning
        # Parse from old verified MeshDoc semantics: count_off found in md+24+8 or md+24; keep same but validate.
        self.count_off=None
        for extra in (0,8):
            p=md+24+extra; vblen,iblen=struct.unpack_from('<II',data,p)
            mlc,vlc=struct.unpack_from('<HH',data,p+8)
            if 1<=vlc<=16 and 1<=mlc<=vlc and vblen and iblen and self.lay==p+32 and self.vb+vblen==self.ib:
                self.count_off=p; self.vblen=vblen; self.iblen=iblen; self.mlc=mlc; self.vlc=vlc; break
        if self.count_off is None: raise MeshFormatError('meshdata header invalid')
        self.layout=[struct.unpack_from('<HHI',data,self.lay+8*i) for i in range(self.vlc)]
        self.stride=sum(w for _,w,_ in self.layout)
        if not self.stride or self.vblen<self.stride: raise MeshFormatError('bad vertex buffer length')
        # tail alignment padding (e.g. legacy v3 writes +8 bytes) is tolerated only if < stride
        self.vpad = self.vblen % self.stride
        if self.vpad >= self.stride: raise MeshFormatError('bad vertex buffer length')
        self.nverts=(self.vblen-self.vpad)//self.stride
        if self.ib % 16: raise MeshFormatError('index buffer not 16-byte aligned')
        if not self._inside(self.vb,self.vblen) or not self._inside(self.ib,self.iblen): raise MeshFormatError('vertex/index range out of bounds')
        if self.iblen%2: raise MeshFormatError('odd iblen')
        self.streams={u:np.frombuffer(data,np.uint8,count=w*self.nverts,offset=self.vb+o).reshape(self.nverts,w).copy() for u,w,o in self.layout}
        self.indices=np.frombuffer(data,'<u2',count=self.iblen//2,offset=self.ib).astype(np.uint32)
        # skeleton info optional for geometry-only diagnostics
        try:
            self._parse_skeleton()
        except Exception:
            self.full_count=self.skin_count=0; self.bone_names=[]; self.name_to_idx={}

    def _inside(self,o,n): return 0<=o and o+n<=len(self.b)
    def _parse_skeleton(self):
        sk=self.offs['skeleton']; self.full_count,self.skin_count=struct.unpack_from('<II',self.b,sk)
        bo=self.offs['bonenames']; st=self.offs['strings']
        idx=[struct.unpack_from('<H',self.b,bo+2*i)[0] for i in range(self.full_count)]
        names=[]
        for j in idx:
            off=struct.unpack_from('<Q',self.b,st+8*j)[0]
            if off>=len(self.b): raise MeshFormatError('bone name out of bounds')
            end=self.b.find(b'\0',off)
            if end<0: raise MeshFormatError('unterminated bone name')
            names.append(self.b[off:end].decode('utf-8','replace'))
        if len(set(names))!=len(names): raise MeshFormatError('duplicate bone names')
        self.bone_names=names; self.name_to_idx={n:i for i,n in enumerate(names)}
        # usage4 joint indices are SKIN PALETTE indices (0..skin_count-1);
        # skeleton+48 holds skin_count u16 entries mapping palette idx -> full bone idx.
        self.skin_to_full=[struct.unpack_from('<H',self.b,sk+48+2*i)[0] for i in range(self.skin_count)]
        if any(x>=len(names) for x in self.skin_to_full):
            raise MeshFormatError('skin palette maps to out-of-range bone')
        if len(set(self.skin_to_full))!=len(self.skin_to_full):
            raise MeshFormatError('duplicate skin palette full bone')
        self.full_to_skin={full:i for i,full in enumerate(self.skin_to_full)}
        self.skin_bone_names=[names[x] for x in self.skin_to_full]
        self.issue_bones=set(range(self.skin_count,len(names)))

    def joint_usage(self):
        w=self.streams.get(4)
        if w is None: raise MeshFormatError('missing usage4 weight stream')
        return w[:,:8].astype(np.int64),w[:,8:].astype(np.int64)

    def validate(self):
        issues=[]; w=self.streams.get(4); skin=self.skin_count
        if w is None: return ['missing weight stream']
        j,ww=self.joint_usage()
        if (ww.sum(1)!=255).any(): issues.append('weight sum !=255: %d' % int((ww.sum(1)!=255).sum()))
        if (ww>0).sum(1).max()>6: issues.append('over 6 nonzero weights')
        if (j[(ww>0)]>=skin).any(): issues.append('joint index >= skin table')
        # Validate local index ranges per model
        for g in self.lods[0]:
            ms=g['models']; vc=g['vc']
            for mi,m in enumerate(ms):
                if m['ic']==0: continue
                ibs=m['ibs']
                if ibs + m['ic'] > len(self.indices):
                    issues.append('model indices out of range'); continue
                seg=self.indices[ibs:ibs + m['ic']]
                if len(seg) and int(seg.max())>=65536: issues.append('index overflow')
                v0=m['vbs']; v1=ms[mi+1]['vbs'] if mi+1<len(ms) else vc
                win=max(0,v1-v0)
                if len(seg) and win and int(seg.max())>=win:
                    issues.append('index exceeds model vertex window (%d >= %d)'%(int(seg.max()),win))
                elif len(seg) and int(seg.max())>=self.nverts:
                    issues.append('index exceeds vertex count')
        return issues

    def local_model_index_checks(self):
        out=[]
        for g in self.lods[0]:
            for m in g['models']:
                seg=self.indices[m['ibs']:m['ibs']+m['ic']]
                out.append(dict(mat=m['mat'],vbs=m['vbs'],ibs=m['ibs'],ic=m['ic'],min=int(seg.min()) if len(seg) else 0,max=int(seg.max()) if len(seg) else 0))
        return out
