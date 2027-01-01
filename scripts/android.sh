#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p data android/app/src/main/assets
model=vosk-model-small-en-us-0.15
if [[ ! -f data/vosk.zip ]]; then
  curl -fsSL --retry 3 "https://alphacephei.com/vosk/models/$model.zip" -o data/vosk.zip
fi
unzip -tq data/vosk.zip
unzip -qo data/vosk.zip -d data
mkdir -p android/app/src/main/assets/model-en-us
cp -R "data/$model/." android/app/src/main/assets/model-en-us/
echo "$model" > android/app/src/main/assets/model-en-us/uuid
cd android
gradle --no-daemon :app:testDebugUnitTest :app:assembleDebug
