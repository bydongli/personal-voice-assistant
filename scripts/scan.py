"""Reject common secret literals without printing matches."""

import re
import subprocess
from pathlib import Path

patterns = [
    rb"sk-[a-zA-Z0-9_-]{30,}",
    rb"(?:ghp_|github_pat_)[a-zA-Z0-9_]{30,}",
    rb"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    rb"(?m)^(?:OPENAI_API_KEY|PAIR_TOKEN)=\S{12,}",
]
for file in subprocess.check_output(["git", "ls-files", "-z"]).split(b"\0"):
    if not file:
        continue
    path = Path(file.decode())
    if not path.exists():
        continue
    content = path.read_bytes()
    if any(re.search(p, content) for p in patterns):
        raise SystemExit(f"Potential secret in {path}")
