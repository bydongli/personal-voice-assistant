#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
[[ "$(uname -sm)" == "Darwin arm64" ]] || { echo 'Requires Apple Silicon'; exit 1; }
python3 -m venv data/vox
data/vox/bin/python -m pip install --upgrade pip
data/vox/bin/python -m pip install -r requirements-vox.txt
.venv/bin/python scripts/download_model.py
.venv/bin/python -m backend.run narrate --preview
