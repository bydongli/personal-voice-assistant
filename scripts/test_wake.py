"""Mac smoke test. Use 16 kHz mono signed 16-bit WAVs with the actual APK assets."""

import json
import wave
from pathlib import Path

from vosk import KaldiRecognizer, Model, SetLogLevel

SetLogLevel(-1)
root = Path("data/wake-test")
model = Model(str(root / "assets/model-en-us"))
for label in ("positive", "negative"):
    rec = KaldiRecognizer(
        model, 16000, json.dumps(["hey jarvis", "hey jarvis today news", "[unk]"])
    )
    heard = []
    with wave.open(str(root / (label + ".wav"))) as f:
        assert f.getnframes() > 0 and f.getframerate() == 16000
        while block := f.readframes(3200):
            if rec.AcceptWaveform(block):
                heard.append(json.loads(rec.Result())["text"])
            else:
                heard.append(json.loads(rec.PartialResult())["partial"])
    heard.append(json.loads(rec.FinalResult())["text"])
    match = any(" hey jarvis " in " " + s + " " for s in heard)
    print(label, "activated" if match else "ignored", heard[-1])
    assert match == (label == "positive")
