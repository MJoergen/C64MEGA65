#!/bin/bash
# Run several prepared run folders one after the other.
# Usage: queue.sh <build_dir>:<run_dir> [<build_dir>:<run_dir> ...]
HERE=$(cd "$(dirname "$0")" && pwd)
for job in "$@"; do
  b=${job%%:*}
  r=${job#*:}
  start=$(date +%s)
  "$HERE/run.sh" "$b" "$r" > "$r/run.log" 2>&1
  rc=$?
  echo "EXIT $rc SECONDS $(( $(date +%s) - start ))" >> "$r/run.log"
done
