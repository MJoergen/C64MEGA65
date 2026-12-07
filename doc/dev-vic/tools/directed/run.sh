#!/bin/bash
# Run the lockstep bench in a run folder prepared by gen.py.
# Usage: run.sh <build_dir> <run_dir>
set -e
BUILD=$(cd "$1" && pwd)
cd "$2"
exec nvc --std=2008 -L "$BUILD" --work=work:"$BUILD/work" -r --ieee-warnings=off tb_lockstep
