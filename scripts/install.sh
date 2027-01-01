#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
mkdir -p data
test -f .env || cp .env.example .env
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
(cd frontend && npm ci --no-audit && npm run build)
LIVE=0 DATA_DIR=data/check-install .venv/bin/python -m backend.news
