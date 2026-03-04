#!/usr/bin/env bash
# Filter mentat logs by domain. Pass one or more domain indices to combine.
#
# Usage:
#   bash scripts/log-cycle.sh          # all logs (no filter)
#   bash scripts/log-cycle.sh 0        # pipeline.run only
#   bash scripts/log-cycle.sh 0 1      # pipeline.run + training
#   bash scripts/log-cycle.sh 7        # all (passthrough)
#
# Domains:
#   0  mentat.pipeline.run
#   1  mentat.training
#   2  mentat.backtest
#   3  mentat.export
#   4  mentat.features
#   5  mentat.labeling
#   6  mentat.loaders
#   7  .  (all)

LOGFILE="${MENTAT_LOG_FILE:-logs/mentat.log}"

domains=(
  "mentat.pipeline.run"
  "mentat.training"
  "mentat.backtest"
  "mentat.export"
  "mentat.features"
  "mentat.labeling"
  "mentat.loaders"
  "."
)

# Wait for log file to appear (up to 60s)
if [ ! -f "$LOGFILE" ]; then
  echo "Waiting for $LOGFILE ..."
  for _ in $(seq 1 60); do
    [ -f "$LOGFILE" ] && break
    sleep 1
  done
  if [ ! -f "$LOGFILE" ]; then
    echo "Error: $LOGFILE not created after 60s. Is MENTAT_LOG_FILE set on the server?"
    exit 1
  fi
fi

if [ $# -eq 0 ]; then
  echo "Showing: all"
  exec tail -f "$LOGFILE"
fi

# Build grep -E pattern from selected indices
parts=()
for idx in "$@"; do
  idx=$((idx % ${#domains[@]}))
  d="${domains[$idx]}"
  if [ "$d" = "." ]; then
    echo "Showing: all"
    exec tail -f "$LOGFILE"
  fi
  parts+=("$d")
done

# Join with | for extended grep
pattern=$(IFS='|'; echo "${parts[*]}")
echo "Showing: $pattern"
tail -f "$LOGFILE" | grep --line-buffered -E "$pattern"
