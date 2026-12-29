"""NSW pl279: one LOD, grouped local u16 draw calls, no loss of source faces."""
import struct
import numpy as np
from mesh_v4 import V4Mesh
from tangent_v4 import compute_tangents
from rig import skeleton


def need(condition, message):
    if not condition:
        raise ValueError(message)


def validate(m):
    b=m.b
    need(len(b)==struct.unpack_from('<I',b,8)[0] and m.ib+m.iblen<=len(b)<m.ib+m.iblen+16,'mesh length')
    need(m.lod_count==1 and len(m.lods[0])==1 and m.mat_count==7,'需要与七材质单 LOD 腰件兼容的模板')
    need(0<m.skin_count<=256 and m.nverts and m.ib%16==0,'mesh palette/alignment')
    need(m.layout==[(0,12,0),(1,8,m.nverts*12),(2,4,m.nverts*20),(4,16,m.nverts*24)],'unexpected mesh layout')
    need(struct.unpack_from('<I',b,m.count_off+12)[0]==m.iblen,'unexpected secondary index length')
    skeleton(m)
    problems=m.validate(); need(not problems,str(problems))
    g=m.lods[0][0]; ib=vb=0; n=0
    need(0<len(g['models'])<=7,'draw count')
    for draw in g['models']:
        c=draw['ic']; need(draw['mat']<7 and draw['ibs']==ib and draw['vbs']==vb and c>0 and c%3==0,'draw range')
        indices=m.indices[ib:ib+c]
        need(len(indices)==c and indices.min()==0 and indices.max()<65535,'u16 window')
        vb+=int(indices.max())+1; ib+=c+(c%2); n+=c//3
    need(ib==g['gic']==len(m.indices) and vb==g['vc']==m.nverts,'inconsistent vertex/index count')
    for u,dt in [(0,'<f4'),(2,'<f2')]: need(np.isfinite(m.streams[u].view(dt)).all(),'invalid geometry/UV')
    return n


def vertex_keys(tri,tex):
    # Half precision is part of this template's vertex format. Split mirrored UVs too.
    tex=np.asarray(tex,dtype='<f2'); need(np.isfinite(tex).all(),'UV exceeds half precision')
    delta=tex[:,1:].astype(float)-tex[:,:1].astype(float)
    handed=delta[:,0,0]*delta[:,1,1]-delta[:,0,1]*delta[:,1,0]<0
    return np.column_stack([tri.ravel(),tex.reshape(-1,2).view('<u2'),np.repeat(handed,3)])


def part(tri, tex, material, source_faces, p, normals, j, w):
    tex=np.asarray(tex,dtype='<f2')
    keys=vertex_keys(tri,tex)
    _,first,local=np.unique(keys,axis=0,return_index=True,return_inverse=True)
    if len(first)>65535:
        need(len(tri)>1,'unsplittable face')
        for s in (slice(None,len(tri)//2),slice(len(tri)//2,None)):
            yield from part(tri[s],tex[s],material,source_faces[s],p,normals,j,w)
        return
    local=local.reshape(-1,3); src=tri.ravel()[first]; uv=tex.reshape(-1,2)[first]
    a=p[src]; b=normals[src]; tan,sign=compute_tangents(a,b,uv,local)
    nt=np.column_stack([b,np.zeros(len(b)),tan,sign]); nt=np.rint(np.clip(nt,-1,1)*127).astype('i1')
    yield material,src,source_faces,local, (a.astype('<f4'),nt,uv,np.column_stack([j[src],w[src]]).astype('u1'))


def make(template,data,pos,norm,j,w,uv,slots,flip):
    validate(template)
    tri=np.asarray(data['faces'],np.int64).reshape(-1,3); uv=np.asarray(uv); slots=np.asarray(slots)
    pos=np.asarray(pos,float); norm=np.asarray(norm,float); j=np.asarray(j); w=np.asarray(w)
    need(tri.size and tri.min()>=0 and tri.max()<len(pos),'source triangle out of range')
    need(uv.shape==(*tri.shape,2) and slots.shape==(len(tri),) and slots.dtype.kind in 'iu' and slots.min()>=0 and slots.max()<7,'invalid face material mapping')
    need(pos.shape==norm.shape==(len(data['weights']),3) and np.isfinite(pos).all() and np.isfinite(norm).all(),'invalid positions/normals')
    need(j.shape==w.shape==(len(pos),8) and j.dtype==w.dtype==np.uint8 and j.max()<template.skin_count and (w.sum(1)==255).all() and ((w>0).sum(1)<=6).all(),'invalid joint weights')
    length=np.linalg.norm(norm,axis=1); need(length.min()>1e-9,'zero normal'); norm=norm/length[:,None]
    if flip: tri=tri[:,[0,2,1]]; uv=uv[:,[0,2,1]]
    chunks=[]
    for k in np.unique(slots):
        sel=np.flatnonzero(slots==k)
        chunks.extend(part(tri[sel],uv[sel],int(k),sel,pos,norm,j,w))
    group=template.lods[0][0]; records=group['models']
    need(len(chunks)<=len(records),'单材质顶点过多，拆分后超出模板子网格数；请先按材质拆分或减面')
    out=bytearray(template.b[:template.vb]); ib=bytearray(); vertex=0
    for i,(mat,src,_,idx,_) in enumerate(chunks):
        struct.pack_into('<IIII',out,records[i]['moff'],mat,idx.size,len(ib)//2,vertex)
        ib+=idx.astype('<u2').tobytes(); ib+=bytes((-len(ib))%4); vertex+=len(src)
    for unused in records[len(chunks):]: struct.pack_into('<6I',out,unused['moff'],*([0]*6))
    out[group['off']+1]=len(chunks); main=template.offs['main']
    struct.pack_into('<H',out,main+4,len(chunks)); struct.pack_into('<II',out,group['off']+8,vertex,len(ib)//2)
    for i,(u,width,_) in enumerate(template.layout):
        struct.pack_into('<I',out,template.lay+8*i+4,len(out)-template.vb)
        for chunk in chunks: out+=chunk[-1][i].tobytes()
    out+=bytes((-len(out))%16); size=len(out)-template.vb
    struct.pack_into('<Q',out,template.md+16,len(out)); struct.pack_into('<II',out,template.count_off,size,len(ib)); struct.pack_into('<I',out,template.count_off+12,len(ib))
    out+=ib; out+=bytes((-len(out))%16); struct.pack_into('<I',out,8,len(out))
    src=np.concatenate([c[1] for c in chunks]); faceids=np.concatenate([c[2] for c in chunks]); xyz=pos[src]
    lo,hi=xyz.min(0),xyz.max(0); center=(lo+hi)*.5
    struct.pack_into('<12f',out,main+8,*center,np.linalg.norm(hi-center),*lo,0,*hi,0)
    # Refresh the per-bone boxes in inverse bind space, not the original character's bounds.
    box=template.offs['g']; count,offset=struct.unpack_from('<QQ',out,box)
    need(count==template.skin_count and offset+count*32<=template.md,'bone bounds layout')
    inverse=skeleton(template)[2]; joints=j[src]; weights=w[src]
    for skin,full in enumerate(template.skin_to_full):
        points=xyz[((joints==skin)&(weights>0)).any(axis=1)]
        if len(points):
            inv=inverse[full]; pts=points@inv[:3,:3].T+inv[:3,3]
            struct.pack_into('<8f',out,offset+32*skin,*pts.min(0),0,*pts.max(0),0)
    result=V4Mesh(bytes(out)); need(validate(result)==len(tri),'lost faces')
    need(np.array_equal(np.sort(faceids),np.arange(len(tri))),'source face permutation')
    rebuilt=np.concatenate([(result.indices[d['ibs']:d['ibs']+d['ic']].astype('i8')+d['vbs']).reshape(-1,3) for d in result.lods[0][0]['models']])
    need(np.array_equal(src[rebuilt],tri[faceids]),'roundtrip face mismatch')
    need(np.array_equal(result.streams[2].view('<f2')[rebuilt],uv[faceids].astype('<f2')),'roundtrip UV mismatch')
    need(np.array_equal(result.streams[0].view('<f4'),xyz.astype('<f4')),'roundtrip coordinate mismatch')
    return result.b,src,faceids
