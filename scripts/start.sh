#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
mkdir -p data
if [[ -s data/service.pid ]] && kill -0 "$(cat data/service.pid)" 2>/dev/null; then echo "Already running"; exit 1; fi
[[ -f frontend/dist/index.html ]] || { echo 'Run scripts/install.sh first'; exit 1; }
if [[ "${1:-}" == "--foreground" ]]; then
  echo "$$" > data/service.pid
  exec .venv/bin/python -m backend.run
fi
nohup .venv/bin/python -m backend.run >> data/service.log 2>&1 </dev/null &
pid=$!
echo "$pid" > data/service.pid
sleep 2
kill -0 "$pid" 2>/dev/null || { tail -10 data/service.log; exit 1; }
echo "Started. See data/service.log for the local address."
