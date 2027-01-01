from datetime import datetime

import pytest

from backend import db, feeds, news, providers


@pytest.fixture(autouse=True)
def setup(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("LIVE", "0")
    db.init()


def test_boundary():
    assert db.target(datetime.fromisoformat("2026-12-31T15:00:00Z")) == "2026-12-31"
    assert db.target(datetime.fromisoformat("2026-12-31T14:59:59Z")) == "2026-12-30"
    assert db.due(datetime.fromisoformat("2026-12-31T19:59:59Z")) == "2026-12-30"
    assert db.due(datetime.fromisoformat("2026-12-31T20:00:00Z")) == "2026-12-31"


def test_recovery():
    news.generate(db.target(db.now() - news.timedelta(days=3)))
    news.catchup()
    b = db.briefing()
    assert b == news.generate(b["day"])
    assert b["day"] == db.due(db.now())
    assert set(b["stories"][0]["locales"]) == {"en", "ja", "zh"}
    news.generate(b["day"], True)
    with db.db() as c:
        assert (
            c.execute("select count(*) from evidence").fetchone()[0]
            == c.execute("select count(*) from stories").fetchone()[0]
        )


def test_dedup():
    assert feeds.canonical("https://A.COM/foo/?utm_source=X#x") == "https://a.com/foo"
    assert (
        len(
            list(
                feeds.unique(
                    [
                        dict(headline=h, url=u)
                        for h, u in [("AI!", "a"), ("ＡＩ", "b"), ("News", "a")]
                    ]
                )
            )
        )
        == 1
    )


def test_private():
    with pytest.raises(ValueError):
        feeds.fetch("https://127.0.0.1")


def test_cluster(monkeypatch):
    def collect(f, day):
        if f["name"] == "bad":
            raise ValueError()
        return [
            dict(headline=h, name=h, lang=language, quality=0.9, url=h, excerpt="AI")
            for h, language in [("AI lab opens", "en"), ("AI 研究所が開設", "ja")]
        ]

    monkeypatch.setattr(news, "collect", collect)
    cfg = news.json.loads(news.Path("config/news.json").read_text())
    cfg["feeds"] = [{"name": "bad"}, {"name": "ok"}]
    copy = providers.Copy(headline="AI", summary="Lab", analysis="Test", caveat="")
    event = providers.Event(
        indices=[0, 1], company="A", impact=1, novelty=2, en=copy, zh=copy, ja=copy
    )
    monkeypatch.setattr(providers, "analyze", lambda *_: [event])
    health = {}
    items = news.live("2026-01-01", cfg, health)
    assert health == {"bad": "failed", "ok": 2}
    assert len(items) == 1 and len(items[0]["sources"]) == 2
    event.indices = [5]
    with pytest.raises(ValueError):
        news.live("2026-01-01", cfg, health)
    monkeypatch.setattr(news, "collect", lambda *_: [])
    assert news.live("2026-01-01", cfg, {}) == []
