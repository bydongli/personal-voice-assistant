import json
import sys
import time
from pathlib import Path

import numpy as np
import soundfile as sf
from download_model import model, verify
from mlx_audio.tts import load_model

verify(model)
started = time.monotonic()
engine = load_model(str(model.parent.resolve()))
print(f"Model loaded in {time.monotonic() - started:.1f}s", flush=True)
for filename, text, lang in json.load(sys.stdin):
    start = time.monotonic()
    parts = []
    for result in engine.generate(text=text, inference_timesteps=7, cfg_value=2.0):
        parts.append(np.asarray(result.audio).flatten())
        rate = result.sample_rate
    samples = np.concatenate(parts)
    if not np.isfinite(samples).all() or np.max(np.abs(samples)) < 0.001:
        raise ValueError("Invalid synthesis")
    temp = Path(filename).with_suffix(".tmp")
    sf.write(temp, samples, rate, format="WAV")
    temp.replace(filename)
    print(
        f"{lang} {len(samples) / rate:.2f}s audio in {time.monotonic() - start:.2f}s",
        flush=True,
    )
