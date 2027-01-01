import hashlib
import ipaddress
import re
import socket
import ssl
import time
import unicodedata
from datetime import datetime, timezone
from http.client import HTTPSConnection
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import feedparser
from bs4 import BeautifulSoup
from defusedxml.ElementTree import fromstring

from .db import TOKYO, now


def uid(s):
    return hashlib.sha256(s.encode()).hexdigest()[:24]


def canonical(url):
    u = urlsplit(url)
    if (
        u.scheme != "https"
        or not u.hostname
        or u.username is not None
        or u.port not in (None, 443)
        or "\\" in url
        or len(url) > 2048
    ):
        raise ValueError()
    q = sorted(
        (k, v)
        for k, v in parse_qsl(u.query)
        if not k.lower().startswith(("utm_", "fbclid", "gclid"))
    )
    return urlunsplit(("https", u.hostname, u.path.rstrip("/"), urlencode(q), ""))


def fetch(url):
    canonical(url)
    u = urlsplit(url)
    addresses = [
        ipaddress.ip_address(a[4][0])
        for a in socket.getaddrinfo(
            u.hostname, 443, family=socket.AF_INET, type=socket.SOCK_STREAM
        )
    ]
    if not addresses or any(not ip.is_global or ip.is_multicast for ip in addresses):
        raise ValueError()
    ip = addresses[0]
    for attempt in range(3):
        context = ssl.create_default_context()
        conn = HTTPSConnection(u.hostname, timeout=8, context=context)
        try:
            conn.sock = context.wrap_socket(
                socket.create_connection((str(ip), 443), timeout=8),
                server_hostname=u.hostname,
            )
            conn.request(
                "GET",
                urlunsplit(("", "", u.path or "/", u.query, "")),
                headers={"User-Agent": "PersonalBriefing/1.0"},
            )
            response = conn.getresponse()
            if response.status == 200:
                if response.length and response.length > 3_000_000:
                    raise ValueError()
                deadline = time.monotonic() + 45
                raw = bytearray()
                while chunk := response.read1(65536):
                    raw.extend(chunk)
                    if len(raw) > 3_000_000 or time.monotonic() > deadline:
                        raise ValueError()
                data = bytes(raw)
                fromstring(data, forbid_dtd=True)
                return data
            if response.status != 429 and response.status < 500:
                raise ValueError()
        except OSError:
            if attempt == 2:
                raise
        finally:
            conn.close()
        time.sleep(2**attempt)
    raise ValueError()


def clean(s, n):
    return " ".join(BeautifulSoup(s[:5000], "html.parser").get_text(" ").split())[:n]


def stamp(t):
    return (
        datetime(*t[:6], tzinfo=timezone.utc).astimezone(TOKYO).isoformat()
        if t
        else None
    )


def collect(f, day):
    from io import BytesIO

    if f["lang"] not in ("zh", "en", "ja"):
        raise ValueError()
    feed = feedparser.parse(BytesIO(fetch(f["url"])), resolve_relative_uris=False)
    if not feed.version:
        raise ValueError()
    for e in feed.entries[:100]:
        try:
            p = stamp(e.get("published_parsed"))
            if not p or p[:10] != day:
                continue
            yield dict(
                url=canonical(e.link),
                name=f["name"],
                publisher=f.get("publisher", f["name"]),
                license=f.get("license"),
                author=clean(e.get("author", ""), 120),
                lang=f["lang"],
                headline=clean(e.title, 200),
                excerpt=clean(e.get("summary", ""), 600),
                published=p,
                updated=stamp(dict.get(e, "updated_parsed")),
                retrieved=now().isoformat(),
                quality=max(0, min(1, float(f["quality"]))),
            )
        except (AttributeError, ValueError):
            continue


def normalize(s):
    return re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", s).casefold())


def unique(articles):
    seen = set()
    for a in articles:
        title = normalize(a["headline"])
        if not title or a["url"] in seen or title in seen:
            continue
        seen.update((title, a["url"]))
        yield a
