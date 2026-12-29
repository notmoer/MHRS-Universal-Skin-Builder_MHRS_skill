"""Read one PMX into a fixed private path. Never unpack model-provided scripts."""
from pathlib import Path
import struct, math, subprocess, shutil, zipfile, hashlib
from core.archive import inspect_zip
from core.hashutil import sha_file
from verify_output import must

LIMIT=128*1024**2

def choose(names,selection):
    hits=[x for x in names if x.lower().endswith('.pmx') and (not selection or x==selection)]
    must(len(hits)==1,'必须选择唯一 PMX；用 --select 指定压缩包内路径：'+repr(hits[:12]))
    name=hits[0]
    must(not name.startswith(('/','-','@')) and not any(x in name for x in '\\:\r\n\0*?') and
         not any(x in ('','.','..') for x in name.split('/')),'PMX 路径异常')
    return name

def load(path,tmp,selection=None):
    must(path.is_file() and 0<path.stat().st_size<=2**31,'请选择 2 GiB 以内的文件')
    ext=path.suffix.lower();target=tmp/'source.pmx'
    if ext=='.pmx':
        must(path.stat().st_size<=LIMIT and selection in (None,path.name),'检查文件大小或 --select')
        return path,path.name
    if ext=='.zip':
        index=inspect_zip(path,max_single=512*1024**2)
        must(index['ok'],'ZIP 目录不安全')
        with zipfile.ZipFile(path) as z:
            name=choose(z.namelist(),selection)
            must(0<z.getinfo(name).file_size<=LIMIT,'PMX 大小异常')
            with z.open(name) as f, target.open('xb') as dst:shutil.copyfileobj(f,dst)
    elif ext=='.7z':
        exe=shutil.which('7zz') or shutil.which('7z');must(exe,'读取 7z 需要本地 7z 或 7zz')
        def call(args,limit):
            with subprocess.Popen([exe,*args],stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL) as proc:
                try:
                    data=proc.stdout.read(limit+1)
                    must(len(data)<=limit and proc.wait(timeout=30)==0,'7z 解包失败或超限')
                    return data
                finally:
                    if proc.poll() is None:proc.kill()
        listing=call(['l','-t7z','-slt','-ba','-sccUTF-8','--',str(path)],8*1024**2).decode('utf8')
        names=[];sizes={}
        for block in listing.strip().split('\n\n'):
            row=dict(line.split(' = ',1) for line in block.splitlines() if ' = ' in line)
            key=row.get('Path','');names.append(key);sizes[key]=int(row.get('Size','0'))
            must(row.get('Encrypted')!='+' and len(names)<=5000,'加密或条目过多')
        name=choose(names,selection);must(0<sizes[name]<=LIMIT,'PMX 大小异常')
        raw=call(['x','-t7z','-so','-spd','-ssc','--',str(path),name],sizes[name]);must(len(raw)==sizes[name],'7z 实际长度不符')
        with target.open('xb') as f:f.write(raw)
    else:raise ValueError('仅支持 .pmx / .zip / .7z')
    return target,name

def patch_positions(path,delta,dst):
    raw=bytearray(path.read_bytes())
    must(delta['space']=='pmx_source' and hashlib.sha256(raw).hexdigest()==delta['source_sha256'],'差分与源 PMX 不匹配')
    must(raw[:4]==b'PMX ' and raw[8]==8,'PMX 头错误')
    uv,bi=raw[10],raw[14];offset=17
    for _ in range(4):
        size=struct.unpack_from('<i',raw,offset)[0];must(0<=size<=len(raw)-offset-4,'PMX 文本越界');offset+=4+size
    count=struct.unpack_from('<i',raw,offset)[0];offset+=4
    must(count==delta['vertex_count'] and 0<count<=260000,'点数不匹配')
    changes={}
    for i,x,y,z in delta['deltas']:
        must(type(i) is int and 0<=i<count and i not in changes and all(math.isfinite(q) for q in (x,y,z)),'无效差分')
        changes[i]=(x,y,z)
    must(changes,'空差分');sizes=[bi,bi*2+4,bi*4+16,bi*2+40,bi*4+16]
    for i in range(count):
        if i in changes:
            xyz=struct.unpack_from('<3f',raw,offset)
            struct.pack_into('<3f',raw,offset,*(a+b for a,b in zip(xyz,changes[i])))
        offset+=32+16*uv;kind=raw[offset];offset+=5+sizes[kind]
    with dst.open('xb') as f:f.write(raw)
    must(hashlib.sha256(raw).hexdigest()==sha_file(dst),'PMX 回读失败')
    return dict(sha256=sha_file(dst),vertices_changed=len(changes),file=dst.name)
