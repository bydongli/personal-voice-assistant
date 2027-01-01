import json
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from backend import db, feeds, news, providers, tools
from backend.app import app
from backend.narrate import clip


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("LIVE", "0")
    db.init()


@pytest.fixture
def client():
    news.generate(db.target())
    return TestClient(app, base_url="http://localhost/api/v1/")


def test_rss_and_atom(monkeypatch):
    rss = b"""<rss version="2.0"><channel><item><title>Bank</title><link>https://example.com/a</link><pubDate>Tue, 01 Dec 2026 15:00:00 GMT</pubDate><description>&lt;script&gt;hidden&lt;/script&gt;Visible</description></item></channel></rss>"""
    atom = b"""<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>Payment</title><link href="https://example.com/b"/><published>2026-12-01T15:00:00Z</published><updated>2026-12-03T16:00:00Z</updated></entry></feed>"""
    for document in (rss, atom):
        monkeypatch.setattr(feeds, "fetch", lambda _, v=document: v)
        config = dict(url="https://example.com", lang="en", name="test", quality=0.8)
        assert not list(feeds.collect(config, "2026-12-01"))
        (article,) = feeds.collect(config, "2026-12-02")
        assert article["published"] == "2026-12-02T00:00:00+09:00"
        if document == atom:
            assert article["updated"].startswith("2026-12-04")
        else:
            assert article["excerpt"] == "Visible"


def test_lock_and_cache(monkeypatch):
    b = news.generate(db.target())
    with (db.root() / "generation.lock").open("a") as lock:
        news.fcntl.flock(lock, news.fcntl.LOCK_EX)
        with pytest.raises(BlockingIOError):
            news.generate(db.target(), True)
    monkeypatch.setenv("LIVE", "1")
    monkeypatch.setattr(news, "live", lambda *_: (_ for _ in ()).throw(RuntimeError()))
    with pytest.raises(RuntimeError):
        news.generate(db.target(), True)
    assert db.briefing() == b


@pytest.mark.parametrize(
    "url",
    [
        "file:///etc/passwd",
        "https://host@evil.example",
        "http://example.com",
        "https://example.com:8000",
        "https://169.254.169.254/",
        "https://[::1]/",
    ],
)
def test_disallowed_feeds(url):
    with pytest.raises((ValueError, OSError, StopIteration)):
        feeds.fetch(url)


def test_audio_access(client):
    s = db.briefing()["stories"][0]
    path = clip(s, "en", 0)
    path.parent.mkdir()
    path.write_bytes(b"RIFF")
    assert client.get(f"audio/{s['id']}/en/0").content == b"RIFF"
    assert client.get(f"audio/{s['id']}/en/-1").status_code == 404


def test_mocked_session_contract(client, monkeypatch):
    monkeypatch.setenv("LIVE", "1")
    monkeypatch.setenv("DAILY_USD", "5")
    monkeypatch.setenv("MONTHLY_USD", "5")
    monkeypatch.setenv("VOICE_USD", "1")

    def create(session, expires_after):
        assert session["type"] == "realtime" and expires_after["seconds"] == 30
        assert "checkpoint" not in json.dumps(session["tools"])
        assert session["audio"]["input"]["turn_detection"]["interrupt_response"]
        return SimpleNamespace(value="ephemeral")

    monkeypatch.setattr(
        providers,
        "client",
        lambda: SimpleNamespace(
            realtime=SimpleNamespace(client_secrets=SimpleNamespace(create=create))
        ),
    )
    r = client.post("session", json={})
    assert r.json() == {"value": "ephemeral", "seconds": 300}
    assert r.headers["cache-control"] == "no-store"
    (db.root() / "STOP").touch()
    assert client.post("session", json={}).status_code == 403


def test_invalid_controls(client):
    for payload in [
        dict(action="select"),
        dict(action="volume", volume=2),
        dict(action="search", text=""),
        dict(action="next", index=40),
        dict(action="play", extra="x"),
    ]:
        assert client.post("tool", json=payload).status_code == 422
    assert (
        client.post("tool", json={"action": "play", "text": "x" * 33000}).status_code
        == 413
    )
    assert (
        client.post(
            "tool",
            json={"action": "play"},
            headers={"origin": "https://untrusted.example"},
        ).status_code
        == 403
    )
    assert (
        client.get("health", headers={"host": "untrusted.example"}).status_code == 403
    )


def test_commands(client):
    for text, expected in [
        ("What happens next?", "ask"),
        ("次のニュースは日本語で", "next"),
        ("暂停", "pause"),
        ("stop", "stop"),
        ("continue", "resume"),
    ]:
        assert tools.parse(text) == expected
    r = client.post(
        "tool", json={"action": "ask", "text": "Summarize the rest in Chinese."}
    )
    assert "云帆" in r.json()["answer"]


def test_drop_unsupported_figures():
    copy = providers.Copy(headline="Test", summary="99", analysis="Test", caveat="")
    e = providers.Event(
        indices=[0], company="demo", impact=1, novelty=1, en=copy, zh=copy, ja=copy
    )
    assert not list(providers.checked([e], [{"headline": "Test", "excerpt": "2"}]))
