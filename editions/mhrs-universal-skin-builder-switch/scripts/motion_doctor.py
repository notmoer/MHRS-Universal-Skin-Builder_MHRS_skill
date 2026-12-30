"""Read-only Motion preflight. Does not build, install or run supplied model code."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys

import doctor
import verify_output as v


def inspect(src, profile=None, out=None):
    check = doctor.inspect()
    errors = list(check['blocked'])
    result = dict(version='5.3.0-rc.8', platform=v.PLATFORM, texture_layout=v.LAYOUT,
                  blocked=errors, runtime_verified=False, tools={}, ready=False)
    if not __debug__:
        errors.append('禁止关闭 Python 断言')
    if not check['physics']:
        errors.append('需要本版完整 pl279 模板，检查 template/ 和平台登记')
    if out is not None:
        try:
            dest = v.safe_out(out)
            if dest.exists() or any(dest.is_relative_to(src.resolve().parent/n) for n in ('textures','PBR')):
                errors.append('请在贴图目录外指定新的输出目录')
        except ValueError as exc:
            errors.append(str(exc))
    for exe in ('lua5.4', 'luac5.4'):
        try:
            found = shutil.which(exe)
            if not found:
                raise FileNotFoundError
            info = subprocess.run([found, '-v'], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                  check=True, timeout=8)
            result['tools'][exe] = b'Lua 5.4' in info.stdout
        except (OSError, subprocess.SubprocessError):
            result['tools'][exe] = False
        if not result['tools'][exe]:
            errors.append('缺少兼容工具：' + exe)
    try:
        import scipy
        import run_motion as m
        import physics50
        result['scipy'] = scipy.__version__
    except ImportError as exc:
        errors.append('请安装 requirements.txt：' + str(exc.name))
        return result
    if check['physics']:
        try:
            folder = v.template_path()
            ref = m.mesh_v4.V4Mesh((folder/Path(v.MESH).name).read_bytes())
            audit = {}
            _, rows = physics50.load(ref, folder, 'plugin', audit)
            result.update(plugin=audit['selected'], groups=len(rows))
        except Exception:
            errors.append('RE Chain Editor 复核失败；检查 MHRS_CHAIN_PLUGIN 和模板')
    try:
        v.must(src.is_file() and src.suffix.lower()=='.pmx' and 0<src.stat().st_size<=m.skirt_io.LIMIT,
               '请指定完整解压的原始 PMX')
        data = m.read(profile or m.M/'claude.json')
        result['source_sha256'] = m.b.sha_file(src)
        m.validate(data, result['source_sha256'])
        result['profile'] = data['name']
        with src.open('rb') as f:
            header = f.read(17)
        v.must(header[:4]==b'PMX ' and len(header)==17 and header[8]==8 and header[14]==2,
               '动态重绑需要两字节骨号的标准 PMX')
        folder = src.resolve().parent/'textures'
        v.must(folder.is_dir() and not folder.is_symlink() and any(
            f.is_file() and not f.is_symlink() and f.suffix.lower()=='.png' for f in folder.rglob('*')),
            '模型同级需要 textures/ 及 PNG 贴图')
        import pmx_parse
        model = pmx_parse.parse(src)[0]
        names = [bone['name'] for bone in model['bones']]
        v.must(names.count(data['head'])==1, '头骨必须唯一，检查 profile.head')
        for side in ('左','右'):
            for label in ('足D','ひざD'):
                name = side + label
                v.must(names.count(name)==1, '缺少或重复骨骼：'+name)
                idx = names.index(name)
                v.must(any(b['bone']==idx and b['shape']==2 and b['mode']==0 and b['size'][0]>0
                           for b in model['rigid_bodies']), '缺少跟骨胶囊：'+name)
    except (OSError, KeyError, TypeError, IndexError, json.JSONDecodeError):
        errors.append('模型或预设不可读，检查 PMX 与 JSON')
    except ValueError as exc:
        errors.append(str(exc))
    except Exception as exc:
        errors.append('无法解析 PMX：'+type(exc).__name__)
    result['ready'] = not errors
    return result


def main():
    import build_choice as menu
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, required=True)
    parser.add_argument('--profile', type=Path)
    parser.add_argument('--out', type=Path, help='仅检查路径，不创建目录')
    parser.add_argument('--choice',choices=['1','2','3'])
    parser.add_argument('--seam-action',choices=list(menu.SEAMS))
    args = parser.parse_args()
    report = inspect(args.input, args.profile, args.out)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report['ready'] else 2


if __name__ == '__main__':
    sys.exit(main())
