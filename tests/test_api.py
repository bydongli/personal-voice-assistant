import pytest
from fastapi.testclient import TestClient

from backend import db, news, providers
from backend.app import app


@pytest.fixture()
def api(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("LIVE", "0")
    db.init()
    news.generate(db.target())
    return TestClient(app, base_url="http://127.0.0.1/api/v1/")


def test_session(api, monkeypatch):
    assert api.post("session", json={}).status_code == 403
    monkeypatch.setenv("LIVE", "1")
    monkeypatch.setenv("VOICE_USD", "1")
    monkeypatch.setenv("DAILY_USD", "1")
    monkeypatch.setenv("MONTHLY_USD", "1")
    monkeypatch.setattr(providers, "client", lambda: None)
    assert api.post("session", json={}).status_code == 503
    with pytest.raises(RuntimeError):
        providers.reserve("voice")


def test_pair(api, monkeypatch):
    monkeypatch.setenv("PAIR_TOKEN", "a" * 32)
    assert api.get("health").status_code == 401
    assert (
        api.get("health", headers={"authorization": "Bearer " + "a" * 32}).status_code
        == 200
    )
    assert (
        api.post("refresh", headers={"origin": "https://example.com"}).status_code
        == 403
    )


def test_flow(api):
    def post(**kw):
        return api.post("tool", json=kw).json()

    assert post(action="ask", text="次のニュースは日本語で")["position"]["index"] == 1
    post(action="checkpoint", sentence=2)
    post(action="pause")
    assert post(action="ask", text="用英语详细讲一下")["sources"]
    db.init()
    assert post(action="resume")["position"]["sentence"] == 2
    assert api.get("briefing/latest").json()["prefs"]["language"] == "en"
    assert api.post("tool", json={"action": "email"}).status_code == 422
    assert api.delete("history").status_code == 200
    assert api.get("briefing/latest").json()["position"]["index"] == 0
