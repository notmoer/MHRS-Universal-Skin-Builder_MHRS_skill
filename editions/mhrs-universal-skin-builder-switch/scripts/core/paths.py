"""Path containment and safe naming helpers."""
from pathlib import Path
import re, os

def safe_name(name):
    if not isinstance(name, str) or not name or name in ('.','..'):
        raise ValueError('invalid name')
    if any(c in name for c in '/\\\0') or name.startswith('.'):
        raise ValueError('unsafe name')
    return name

def inside(root, target, must_exist=False):
    root=Path(root).resolve(strict=False); target=Path(target).resolve(strict=False)
    if must_exist and not target.exists(): raise FileNotFoundError(target)
    try: target.relative_to(root)
    except ValueError: raise ValueError('path escapes root: %s' % target)
    return target

def ensure_dir(root, p):
    p=inside(root,p); p.mkdir(parents=True,exist_ok=True); return p

def rel_posix(p, root):
    return Path(p).resolve().relative_to(Path(root).resolve()).as_posix()
