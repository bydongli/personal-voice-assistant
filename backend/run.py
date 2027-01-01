"""Local entry point. Parse data-only configuration without evaluating shell syntax."""

import ipaddress
import os
import runpy
import sys
from pathlib import Path

import uvicorn


def config():
    if Path(".env").exists():
        allowed = {
            line.split("=", 1)[0]
            for line in Path(".env.example").read_text().splitlines()
            if "=" in line
        }
        for line in Path(".env").read_text().splitlines():
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            key, sep, value = line.partition("=")
            if not sep or key not in allowed:
                raise SystemExit("Unrecognized .env entry")
            os.environ.setdefault(key, value.strip())


def main():
    config()
    if len(sys.argv) > 1:
        action = sys.argv.pop(1)
        if action not in ("news", "narrate"):
            raise SystemExit("Use news or narrate")
        runpy.run_module("backend." + action, run_name="__main__")
        return
    lan = os.getenv("LAN_HOST")
    options = {}
    if lan:
        host = ipaddress.IPv4Address(lan)
        if (
            not any(
                host in ipaddress.ip_network(n)
                for n in ["10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"]
            )
            or len(os.getenv("PAIR_TOKEN", "")) < 32
        ):
            raise SystemExit("Private IPv4 address and a strong pairing token required")
        options = dict(ssl_keyfile="data/server.key", ssl_certfile="data/server.pem")
    uvicorn.run(
        "backend.app:app",
        host=lan or "127.0.0.1",
        port=8443 if lan else 8000,
        access_log=False,
        proxy_headers=False,
        limit_concurrency=32,
        **options,
    )


if __name__ == "__main__":
    main()
