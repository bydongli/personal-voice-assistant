"""Pre-render the current edition with an isolated, offline Apple Silicon worker."""

import argparse
import fcntl
import json
import os
import subprocess

from .db import briefing, init, root
from .feeds import uid


def clip(story, lang, index):
    text = story["locales"][lang]["script"][index]
    return root() / "audio" / (uid(story["id"] + lang + text) + ".wav")


def render(languages, preview):
    with (root() / "audio.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        _render(languages, preview)


def _render(languages, preview):
    b = briefing()
    if not b:
        raise RuntimeError("Generate a briefing first")
    (root() / "audio").mkdir(exist_ok=True)
    jobs = []
    for s in b["stories"][: 1 if preview else None]:
        for lang in languages:
            for i, text in enumerate(s["locales"][lang]["script"]):
                path = clip(s, lang, i)
                if not path.exists():
                    jobs.append([str(path), text, lang])
                if preview:
                    break
    if jobs:
        env = {
            k: v
            for k, v in os.environ.items()
            if k in ("PATH", "HOME", "TMPDIR", "LANG")
        }
        env.update(
            HF_HUB_OFFLINE="1",
            HF_HOME=str(root() / "hf"),
            TOKENIZERS_PARALLELISM="false",
        )
        subprocess.run(
            ["data/vox/bin/python", "scripts/vox_worker.py"],
            input=json.dumps(jobs),
            text=True,
            env=env,
            timeout=3600,
            check=True,
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--preview", action="store_true")
    parser.add_argument(
        "--languages", nargs="+", choices=["en", "zh", "ja"], default=["en", "zh", "ja"]
    )
    args = parser.parse_args()
    init()
    render(args.languages, args.preview)
