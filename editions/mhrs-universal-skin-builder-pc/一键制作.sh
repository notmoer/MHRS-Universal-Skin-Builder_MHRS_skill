#!/bin/sh
set -eu
base=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
for arg in "$@"; do
  case "$arg" in --physics|--physics=*) exec python3 -B "$base/scripts/run_pipeline.py" "$@";; esac
done
exec sh "$base/一键物理制作.sh" "$@"
