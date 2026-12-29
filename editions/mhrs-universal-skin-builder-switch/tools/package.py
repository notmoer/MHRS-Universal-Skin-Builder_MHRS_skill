#!/usr/bin/env python3
"""Public text-only archives. Never traverse the input, build or template directories."""
import argparse
import hashlib
from pathlib import Path, PurePosixPath
import re
import zipfile

ROOT=Path(__file__).resolve().parents[1]


def collect(root):
    manifest=root/'tools/public-files.txt'
    entries=manifest.read_text(encoding='utf8').splitlines()
    if not {'scripts/run_motion.py','scripts/motion_doctor.py','motion/test.lua','motion/test_runtime.lua','motion/motion.in.lua','motion/prepare.py','motion/bake.py','motion/claude_expected.json','motion/claude.json','LICENSE','SKILL.md','README.md','tools/public-files.txt','VERSION'}<=set(entries):
        raise ValueError('incomplete public file list')
    files={}
    for name in entries:
        rel=PurePosixPath(name);file=root/name
        if (not name or name in files or rel.is_absolute() or '..' in rel.parts or '\\' in name or
                rel.as_posix()!=name or file.resolve()!=file or not file.is_file() or
                file.stat().st_size>2_000_000):raise ValueError('invalid public entry: '+name)
        if rel.parts[0]=='template' and name!='template/模板说明.txt':raise ValueError('template excluded')
        if rel.parts[0]=='input' and name!='input/把含贴图的模型ZIP放这里.txt':raise ValueError('model excluded')
        if rel.parts[0]=='assets' and rel.parts[:2]!=('assets','bone_samples'):raise ValueError('asset excluded')
        if rel.parts[0] in {'output','candidate','dist','.git','references'}:raise ValueError('local data excluded')
        if name not in {'LICENSE','VERSION','.gitignore','.gitattributes'} and rel.suffix not in {'.lua','.md','.sh','.cmd','.toml','.py','.json','.yml','.txt'}:
            raise ValueError('not public text: '+name)
        data=file.read_bytes();text=data.decode('utf-8')
        if '\x00' in text or re.search(r'/(?:root|sdcard|storage/emulated/\d+|home/[^/\s]+)/|[A-Za-z]:[\\/]+Users[\\/]',text):
            raise ValueError('non-portable content: '+name)
        files[name]=data
    return files


def archive(path,files):
    with zipfile.ZipFile(path,'x') as z:
        for name,data in sorted(files.items()):
            info=zipfile.ZipInfo('mhrs-universal-skin-builder-switch/'+name)
            info.create_system=3;info.external_attr=(0o100755 if name.endswith('.sh') else 0o100644)<<16
            z.writestr(info,data,compress_type=zipfile.ZIP_DEFLATED,compresslevel=9)
    with zipfile.ZipFile(path) as z:
        if z.testzip() is not None or len(files)!=len(z.namelist()) or any(z.read('mhrs-universal-skin-builder-switch/'+k)!=v for k,v in files.items()):
            raise ValueError('zip verification failed')


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--out',type=Path,required=True);a=ap.parse_args()
    files=collect(ROOT);v=files['VERSION'].decode().strip()
    if not re.fullmatch(r'\d+\.\d+\.\d+(?:-[a-z]+\.\d+)?—switch',v):raise ValueError('version')
    a.out.mkdir(exist_ok=True,parents=True);lines=[]
    for kind in ('Source','Skill'):
        selected={k:v for k,v in files.items() if kind=='Source' or not k.startswith(('.github/','tests/','tools/'))}
        path=a.out/('MHRS-pl279-'+kind+'-'+v.replace('—','.')+'.zip');archive(path,selected)
        lines.append(hashlib.sha256(path.read_bytes()).hexdigest()+'  '+path.name)
    with (a.out/'SHA256SUMS.txt').open('x',encoding='utf8') as f:f.write('\n'.join(lines)+'\n')
    print('\n'.join(lines))


if __name__=='__main__':main()
