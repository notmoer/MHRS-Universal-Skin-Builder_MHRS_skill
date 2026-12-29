"""Offline CHAIN48 backend. Never import the Blender UI or model code."""
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import types

MODES = ('auto', 'plugin', 'builtin')
# Ordered pair: file_re_chain.py, gen_functions.py. Only audited pairs run.
PAIRS = {
    ('3b2d9cfd5191fec824639a0e974c8c0f1d96fb67f3764cc324e141d254f5ea8b',
     '08cd4f60bef73963acd445c57aaeaf59ecffa9afc91e23ca67f6578ac86ff92e'),
    ('c5afce814d95f8bbe4776ca0c5656d5d1216947866c1c2b0bd48504698ddb7a0',
     '38037ba9b1ed015997752180da88d325b07420665317a4cbcdd500d71a63218c'),
}


def locations():
    override = os.getenv('MHRS_CHAIN_PLUGIN')
    if override:
        root = Path(override).expanduser()
        if not root.is_absolute():
            raise ValueError('MHRS_CHAIN_PLUGIN 必须是插件绝对目录')
        yield 'explicit', root if root.name == 'modules' else root/'modules'
        return
    home = Path.home()
    base = home/'.config/blender'
    for root in sorted(base.glob('*/scripts/addons/re_chain_editor/modules'), reverse=True):
        yield 'Blender '+root.parents[3].name, root


def worker(root, blob):
    # Isolated interpreter, no Blender startup, no addon updater, no imports
    # from the asset directory. Load exactly the bytes checked below.
    files = [root/(key+'.py') for key in ('file_re_chain','gen_functions')]
    if any(f.is_symlink() or not f.is_file() or f.stat().st_size>512*1024 for f in files):
        raise FileNotFoundError('reader modules unavailable')
    src = [f.read_bytes() for f in files]
    hashes = tuple(hashlib.sha256(x).hexdigest() for x in src)
    if hashes not in PAIRS:
        raise ImportError('unverified reader revision')
    pkg = types.ModuleType('_pl279_local'); pkg.__path__=[]
    sys.modules[pkg.__name__] = pkg
    with contextlib.redirect_stdout(io.StringIO()):
        for path,raw in reversed(list(zip(files,src))):
            module = types.ModuleType(pkg.__name__+'.'+path.stem)
            module.__package__ = pkg.__name__
            sys.modules[module.__name__] = module
            # The Windows-only console color call isn't needed by the reader.
            raw = raw.replace(b'os.system("color")', b'None')
            exec(compile(raw, path.name, 'exec'), vars(module))
        obj = module.ChainFile()
        obj.read(io.BytesIO(blob))
    return dict(version=obj.Header.version,settings=len(obj.ChainSettingsList),
                hashes=hashes,groups=[[g.terminateNodeName,g.nodeCount,g.settingID,
                g.terminateNodeNameHash,len(g.nodeList)] for g in obj.ChainGroupList])


def run(root, chain):
    proc = subprocess.run([sys.executable,'-I','-B','-S',str(Path(__file__).resolve()),str(root)],
                          input=chain,capture_output=True,timeout=12)
    if proc.returncode:
        raise RuntimeError(proc.stderr.decode('utf8','replace').strip().split('\n')[-1][:110])
    return json.loads(proc.stdout)


def select(chain, mode, builtin, murmur, audit):
    if mode not in MODES: raise ValueError('unknown chain backend')
    audit.update(requested=mode,attempts=[],selected=None)
    if mode!='builtin':
        for label,path in locations():
            try:
                if not path.is_dir(): raise FileNotFoundError('not installed')
                plugin = run(path,chain)
            except (OSError,subprocess.TimeoutExpired,RuntimeError) as e:
                audit['attempts'].append(dict(source=label,reason=str(e)[:140]))
                continue
            # A completed decode disagreeing with the canonical template must
            # never be treated as a missing dependency, even in auto mode.
            rows = [(i,n,c,s) for i,(n,c,s,h,num) in enumerate(plugin['groups'])]
            if (plugin['version']!=48 or plugin['settings']!=4 or
                    any(murmur(n)!=h or c!=num for n,c,s,h,num in plugin['groups']) or
                    rows!=list(builtin(chain))):
                raise ValueError('RE Chain Editor 与模板解析不一致，停止制作：'+label)
            audit.update(selected='RE Chain Editor',source=label,reader_sha256=plugin['hashes'][0],
                         groups=len(rows),nodes=sum(r[2] for r in rows),crosschecked=True)
            return rows
        if mode=='plugin': raise ValueError('没有可用的已验证本地 RE Chain Editor：'+str(audit['attempts']))
    rows=list(builtin(chain))
    audit.update(selected='builtin',fallback=mode=='auto',groups=len(rows),
                 nodes=sum(r[2] for r in rows),crosschecked=False)
    return rows


if __name__=='__main__':
    print(json.dumps(worker(Path(sys.argv[1]),sys.stdin.buffer.read())))
