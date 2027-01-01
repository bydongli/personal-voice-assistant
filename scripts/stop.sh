#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
[[ -f data/service.pid ]] || exit 0
pid=$(cat data/service.pid)
[[ "$pid" =~ ^[1-9][0-9]*$ ]] || exit 1
if ps -p "$pid" -o command= | grep -q ' -m backend.run$' && lsof -a -p "$pid" -d cwd -Fn | grep -Fxq "n$PWD"; then
  kill -TERM "$pid"
  for i in {1..30}; do kill -0 "$pid" 2>/dev/null || break; sleep .2; done
  kill -0 "$pid" 2>/dev/null && { echo "Still shutting down"; exit 1; }
elif kill -0 "$pid" 2>/dev/null; then
  echo 'PID belongs to another process'; exit 1
fi
: > data/service.pid
