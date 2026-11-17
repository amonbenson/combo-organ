#!/usr/bin/env bash
# Run LTspice batch simulations in parallel. Usage: run_sims.sh file1.cir file2.cir ...
LTSPICE="${LTSPICE:-/c/Program Files/ADI/LTspice/LTspice.exe}"
for f in "$@"; do
  ( d=$(dirname "$f"); b=$(basename "$f")
    cd "$d" && s=$(date +%s) && "$LTSPICE" -b "$b" && echo "$b done in $(( $(date +%s) - s )) s" ) &
done
wait
