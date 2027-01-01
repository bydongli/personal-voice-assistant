#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p data android/app/src/main/assets
model=vosk-model-small-en-us-0.15
if [[ ! -f data/vosk.zip ]]; then
  curl -fsSL --retry 3 "https://alphacephei.com/vosk/models/$model.zip" -o data/vosk.zip.part
  mv data/vosk.zip.part data/vosk.zip
fi
# Match the upstream model-list.json entry before extracting.
python3 - <<'PY'
import hashlib
from pathlib import Path
data=Path("data/vosk.zip").read_bytes()
if len(data)!=41205931 or hashlib.md5(data,usedforsecurity=False).hexdigest()!="09ab50ccd62b674cbaa231b825f9c1cb":
    raise SystemExit("Vosk download mismatch")
print("Vosk SHA-256",hashlib.sha256(data).hexdigest())
PY
unzip -tq data/vosk.zip
unzip -qo data/vosk.zip -d data
mkdir -p android/app/src/main/assets/model-en-us
cp -R "data/$model/." android/app/src/main/assets/model-en-us/
echo "$model" > android/app/src/main/assets/model-en-us/uuid
cd android
gradle --no-daemon :app:testDebugUnitTest :app:assembleDebug
