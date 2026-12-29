#!/bin/sh
set -eu
base=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
python3 -B "$base/scripts/motion_doctor.py" "$@"
exec python3 -B "$base/scripts/run_motion.py" "$@"
