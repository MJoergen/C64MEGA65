#!/bin/bash
# Worker for a shared job file: takes the first line (<build_dir>:<run_dir>),
# runs it, repeats. Waits while the file is empty; a line STOP ends the worker.
# Usage: dynqueue.sh <job_file>
HERE=$(cd "$(dirname "$0")" && pwd)
JF=$1
LOCK=$JF.lock
while true; do
  job=""
  if mkdir "$LOCK" 2>/dev/null; then
    job=$(head -1 "$JF")
    if [ -n "$job" ] && [ "$job" != "STOP" ]; then
      tail -n +2 "$JF" > "$JF.tmp" && mv "$JF.tmp" "$JF"
    fi
    rmdir "$LOCK"
  fi
  if [ "$job" = "STOP" ]; then
    exit 0
  fi
  if [ -z "$job" ]; then
    sleep 5
    continue
  fi
  b=${job%%:*}
  r=${job#*:}
  start=$(date +%s)
  "$HERE/run.sh" "$b" "$r" > "$r/run.log" 2>&1
  echo "EXIT $? SECONDS $(( $(date +%s) - start ))" >> "$r/run.log"
done
