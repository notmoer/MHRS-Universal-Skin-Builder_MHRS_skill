#!/bin/sh
set -eu
base=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
case "${1-}" in
  1|2|3) choice=$1; shift;;
  *)
    printf '%s\n' '1 自动制作物理骨骼（含双腿碰撞相关修复） | 2 Blender 手绘工程 | 3 无局部物理成品' >&2
    IFS= read -r choice || exit 4
    case "$choice" in 1|2|3) :;; *) printf '%s\n' '未选有效编号，未执行。' >&2; exit 4;; esac;;
esac
exec python3 -B "$base/scripts/run_pipeline.py" --choice "$choice" "$@"
