"""Read-only legacy negative audit parsers. No code execution/import from old tree."""
import struct, zipfile, hashlib
from pathlib import Path
from .hashutil import sha_file

def parse_pak_v4(path):
    b=Path(path).read_bytes()
    if len(b)<16 or b[:4]!=b'KPKA': raise ValueError('bad KPKA magic')
    ver,count=struct.unpack_from('<II',b,4)
    entries=[]; prev=16+48*count
    for i in range(min(count,(len(b)-16)//48)):
        h,off,comp,size,flags,res=struct.unpack_from('<6Q',b,16+48*i)
        if off+comp>len(b): raise ValueError('pak entry out of range')
        entries.append({'hash':h,'offset':off,'comp':comp,'size':size,'flags':flags,'reserved':res})
    issues=[]
    seen=set()
    for i,e in enumerate(entries):
        if e['offset']%16: issues.append('entry offset not aligned')
        if e['offset']<prev: issues.append('overlap/nonmonotonic entry %d'%i)
        if e['hash'] in seen: issues.append('duplicate hash')
        seen.add(e['hash']); prev=e['offset']+e['comp']
    if prev!=len(b): issues.append('pak length mismatch')
    return {'version':ver,'count':count,'entries':entries,'issues':issues}

def pmx_path_hash_hint(path):
    # reuse pure reference function only after source validation; imported lazily
    return None

def audit_legacy_pak_zip(pak,zipf):
    rep={'pak':parse_pak_v4(pak)}
    hs={e['hash'] for e in rep['pak']['entries']}
    # hash function: load local migrated pak_io once it exists, else mark unavailable
    import importlib
    try:
        pio=importlib.import_module('pak_io')
        z=zipfile.ZipFile(zipf); names=[n for n in z.namelist() if not n.endswith('/')]
        rep['full_hits']=sum(pio.path_hash(n) in hs for n in names)
        rep['short_hits']=sum(pio.path_hash(n[12:] if n.startswith('natives/NSW/') else n) in hs for n in names)
        rep['zip_files']=len(names)
        rep['issues']=['full natives/NSW path hashes do not match zip'] if rep['full_hits']<len(names) else []
    except Exception as e:
        rep['issues']=['hash checker unavailable: %s'%e]
    return rep
