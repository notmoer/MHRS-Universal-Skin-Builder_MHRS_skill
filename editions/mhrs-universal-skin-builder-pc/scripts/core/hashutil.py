import hashlib
from pathlib import Path
def sha_file(p, chunk=1024*1024):
    h=hashlib.sha256()
    with open(p,'rb') as f:
        for b in iter(lambda:f.read(chunk),b''): h.update(b)
    return h.hexdigest()
def sha_bytes(b): return hashlib.sha256(b).hexdigest()
def hash_tree(root):
    root=Path(root); out={}
    for p in sorted(root.rglob('*')):
        if p.is_file() and '__pycache__' not in p.parts and p.suffix!='.pyc':
            out[p.relative_to(root).as_posix()]=sha_file(p)
    return out
