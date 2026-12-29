"""Map the previous release to the next repository version."""
import re
import sys


def next_version(value):
    match=re.fullmatch(r'v?(\d+)\.(\d+)\.(\d+)(?:-rc\.([1-9]))?',value)
    if not match:raise ValueError('expected X.Y.Z or X.Y.Z-rc.1..9')
    major,minor,patch,rc=map(int,match.groups(default='0'))
    if rc==9:return f'{major+1}.0.0'
    return f'{major}.{minor}.{patch}-rc.{rc+1}' if rc else f'{major}.{minor}.{patch+1}-rc.1'


if __name__=='__main__':print(next_version(sys.argv[1]))
