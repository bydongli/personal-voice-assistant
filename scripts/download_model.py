"""Download and verify public VoxCPM2 MLX weights. Interrupted chunks are reusable."""

import hashlib
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

BASE = "https://huggingface.co/mlx-community/VoxCPM2-4bit/resolve/dc9e5c187858da5f4a13dc4c247e297339216381/"
SIZE = 2297215329
DIGEST = "25bddc99a7cc6d28214f12dd676ed0afa9b0a805d6477f85c275bb113cb8acee"
dest = Path("data/model")
dest.mkdir(parents=True, exist_ok=True)
model = dest / "model.safetensors"


def download(name, out, *args):
    subprocess.run(
        [
            "curl",
            "-fsSL",
            "--retry-all-errors",
            "--retry",
            "3",
            "--max-time",
            "600",
            *args,
            BASE + name,
            "-o",
            str(out),
        ],
        check=True,
    )


def part(start):
    end = min(start + 16000000, SIZE)
    out = dest / f"{start}.part"
    if not out.exists() or out.stat().st_size != end - start:
        download(model.name, out, "--range", f"{start}-{end - 1}")
    if out.stat().st_size != end - start:
        raise ValueError("Incomplete model range")
    return out


def verify(file):
    with file.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != DIGEST:
            raise ValueError("Checksum failed")


if __name__ == "__main__":
    for name in [
        "config.json",
        "tokenizer.json",
        "special_tokens_map.json",
        "tokenizer_config.json",
    ]:
        download(name, dest / name)
    if model.exists() and model.stat().st_size == SIZE:
        verify(model)
    else:
        with ThreadPoolExecutor(16) as workers:
            chunks = list(
                reversed(list(workers.map(part, reversed(range(0, SIZE, 16000000)))))
            )
        temp = dest / "model.tmp"
        with temp.open("wb") as out:
            for chunk in chunks:
                with chunk.open("rb") as inp:
                    shutil.copyfileobj(inp, out)
        verify(temp)
        temp.replace(model)
        for chunk in chunks:
            chunk.unlink()
    print("Verified VoxCPM2 model")
