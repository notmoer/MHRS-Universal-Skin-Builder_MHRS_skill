"""Safe archive inspection/extraction with hard limits."""
import zipfile, shutil, tempfile, os
from pathlib import Path, PurePosixPath

MAX_MEMBERS=5000
MAX_TOTAL=4*1024**3
MAX_SINGLE=2*1024**3
MAX_RATIO=200

def inspect_zip(zip_path, max_members=MAX_MEMBERS, max_total=MAX_TOTAL, max_single=MAX_SINGLE):
    issues=[]; seen=set(); entries=[]; total=0
    with zipfile.ZipFile(zip_path) as z:
        names=z.infolist()
        if len(names)>max_members: issues.append('too many members')
        for zi in names:
            nm=zi.filename.replace('\\','/')
            if not nm or not PurePosixPath(nm).parts or nm.startswith('/') or '..' in PurePosixPath(nm).parts or ':' in nm:
                issues.append('unsafe path: '+zi.filename); continue
            norm=PurePosixPath(nm).as_posix()
            if norm.lower() in seen: issues.append('duplicate path: '+nm)
            seen.add(norm.lower())
            mode=(zi.external_attr>>16)&0o170000
            if mode==0o120000: issues.append('symlink rejected: '+nm)
            if zi.flag_bits & 0x1: issues.append('encrypted member: '+nm)
            if zi.file_size>max_single: issues.append('member too large: '+nm)
            total+=zi.file_size
            if zi.file_size and zi.compress_size and zi.file_size/max(1,zi.compress_size)>MAX_RATIO: issues.append('compression ratio too high: '+nm)
            entries.append({'name':zi.filename,'size':zi.file_size,'compressed':zi.compress_size})
    if total>max_total: issues.append('total uncompressed size exceeds limit')
    return {'ok':not issues,'issues':issues,'entries':entries,'total_size':total}

def extract_zip_safe(zip_path, dest, limits=None):
    rep=inspect_zip(zip_path, **(limits or {}))
    if not rep['ok']: raise ValueError('unsafe archive: '+'; '.join(rep['issues']))
    dest=Path(dest); dest.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(zip_path) as z:
        for zi in z.infolist():
            if zi.is_dir(): continue
            target=(dest/zi.filename.replace('\\','/')).resolve()
            if dest.resolve() not in target.parents and target!=dest.resolve(): raise ValueError('extraction escape')
            target.parent.mkdir(parents=True,exist_ok=True)
            with z.open(zi) as src, open(target,'xb') as out:
                shutil.copyfileobj(src,out,1024*1024)
    return rep
