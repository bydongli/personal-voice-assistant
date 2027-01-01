import hashlib, ipaddress, re, socket, ssl, time, unicodedata
from datetime import datetime, timezone
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode
from http.client import HTTPSConnection
from bs4 import BeautifulSoup
from defusedxml.ElementTree import fromstring
import feedparser
from .db import now, TOKYO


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
    u = urlsplit(canonical(url))
    addresses = [
        ipaddress.ip_address(a[4][0])
        for a in socket.getaddrinfo(u.hostname, 443, type=socket.SOCK_STREAM)
    ]
    if not addresses or any(
        not ip.is_global or ip.is_multicast or ip.version != 4
        for ip in addresses
        if ip.version == 4
    ):
        raise ValueError()
    ip = next(a for a in addresses if a.version == 4)
    for attempt in range(3):
        conn = HTTPSConnection(
            u.hostname, timeout=8, context=ssl.create_default_context()
        )
        try:
            conn.sock = conn._context.wrap_socket(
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
                data = response.read(1000001)
                if len(data) > 1000000:
                    raise ValueError()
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
    feed = feedparser.parse(fetch(f["url"]), resolve_relative_uris=False)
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
                lang=f["lang"],
                headline=clean(e.title, 200),
                excerpt=clean(e.get("summary", ""), 600),
                published=p,
                updated=stamp(e.get("updated_parsed")),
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
