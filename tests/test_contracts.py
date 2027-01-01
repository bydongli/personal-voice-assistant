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


def test_overnight_rollover(client):
    older = db.briefing()
    tomorrow = (
        news.date.fromisoformat(older["day"]) + news.timedelta(days=1)
    ).isoformat()
    news.generate(tomorrow)
    out = client.post("tool", json={"edition": older["day"], "action": "next"}).json()
    assert out["position"]["id"] == older["stories"][1]["id"]
    assert client.get("briefing/latest").json()["position"]["index"] == 0
    assert client.get("briefing/" + older["day"]).json()["position"]["index"] == 1


def test_followup_cites_full_selection(client):
    out = client.post(
        "tool", json={"action": "ask", "text": "Summarize the rest in Chinese"}
    ).json()
    assert len(out["sources"]) == 4
    out = client.post(
        "tool", json={"action": "ask", "text": "What was their payment volume?"}
    ).json()
    assert "Insufficient" in out["answer"]
    assert (
        client.post("tool", json={"action": "checkpoint", "sentence": 100}).status_code
        == 422
    )


def test_openai_sdk_offline_transport(client, monkeypatch):
    """Exercise installed SDK serialization and parsing without a network socket."""
    import json

    import httpx2
    from openai import OpenAI

    for key in [
        "LIVE",
        "VOICE_USD",
        "NEWS_USD",
        "TEXT_USD",
        "SEARCH",
        "SEARCH_LIMIT",
        "SEARCH_USD",
    ]:
        monkeypatch.setenv(key, "1")
    for key in ["DAILY_USD", "MONTHLY_USD"]:
        monkeypatch.setenv(key, "10")
    paths = []

    def reply(request):
        paths.append(request.url.path)
        body = json.loads(request.content)
        if request.url.path == "/v1/realtime/client_secrets":
            assert body["session"]["tools"][0]["name"] == "assistant"
            return httpx2.Response(
                200,
                json={
                    "expires_at": 9999999999,
                    "session": {"type": "realtime"},
                    "value": "demo-only",
                },
            )
        assert request.url.path == "/v1/responses"
        assert not body["store"]
        annotations = []
        text = "Stored evidence"
        if body.get("text"):
            assert body["text"]["format"]["type"] == "json_schema"
            text = '{"stories":[]}'
        if body.get("tools"):
            assert body["tools"] == [{"type": "web_search"}]
            annotations = [
                dict(
                    type="url_citation",
                    url="https://example.org/news",
                    title="Example",
                    start_index=0,
                    end_index=5,
                )
            ]
        part = dict(type="output_text", text=text, annotations=annotations)
        return httpx2.Response(
            200,
            json=dict(
                id="resp_test",
                object="response",
                status="completed",
                output=[
                    dict(
                        type="message",
                        role="assistant",
                        status="completed",
                        id="msg_test",
                        content=[part],
                    )
                ],
            ),
        )

    with httpx2.Client(transport=httpx2.MockTransport(reply)) as transport:
        sdk = OpenAI(
            api_key="offline",
            base_url="https://example.invalid/v1",
            http_client=transport,
            max_retries=0,
        )
        monkeypatch.setattr(providers, "client", lambda: sdk)
        assert client.post("session", json={}).json()["value"] == "demo-only"
        assert not providers.analyze([{"headline": "Test", "excerpt": "Sample"}], 80)
        assert providers.answer("Why?", {}) == "Stored evidence"
        assert providers.search("news")["sources"][0]["name"] == "Example"
        with pytest.raises(RuntimeError):
            providers.search("news")
    assert len(paths) == 4
