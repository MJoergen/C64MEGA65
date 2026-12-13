#!/usr/bin/env bash
# run the jobs of a job file sequentially (one simulation at a time): lines "tag generic=value ..."
W=${CARTPORT_KERNAL_WORK:?set CARTPORT_KERNAL_WORK to the work folder}
JOBS="$1"
cd "$W/build" || exit 2
while read -r tag rest; do
  [ -z "$tag" ] && continue
  case "$tag" in \#*) continue;; esac
  args=""
  for kv in $rest; do args="$args -g$kv"; done
  s=$(date +%s)
  # shellcheck disable=SC2086
  ./tb_kr --max-stack-alloc=0 --ieee-asserts=disable -gTAG=$tag $args > "$W/runs/$tag.log" 2>&1
  echo "$(date +%H:%M:%S) done $tag ($(( $(date +%s) - s )) s) rc=$?" >> "$W/runs/progress.txt"
done < "$JOBS"
echo "ALLDONE $JOBS" >> "$W/runs/progress.txt"
