import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

TOKYO = ZoneInfo("Asia/Tokyo")


def now():
    return datetime.now(TOKYO)


def target(at=None):
    return ((at or now()).astimezone(TOKYO).date() - timedelta(days=1)).isoformat()


def due(at):
    local = at.astimezone(TOKYO)
    return (
        target(local)
        if local.time() >= time.fromisoformat(os.getenv("RUN_AT", "05:00"))
        else target(local - timedelta(days=1))
    )


def root():
    p = Path(os.getenv("DATA_DIR", "data"))
    p.mkdir(exist_ok=True, parents=True, mode=0o700)
    return p


@contextmanager
def db():
    con = sqlite3.connect(root() / "news.db", timeout=10)
    con.row_factory = sqlite3.Row
    try:
        con.execute("PRAGMA foreign_keys=ON")
        with con:
            yield con
    finally:
        con.close()


def init():
    with db() as c:
        if c.execute("pragma user_version").fetchone()[0] == 0:
            c.executescript(Path(__file__).with_name("schema.sql").read_text())


def get(key, default=None):
    with db() as c:
        row = c.execute("select value from settings where key=?", (key,)).fetchone()
        return json.loads(row[0]) if row else default


def save(key, value):
    with db() as c:
        c.execute("replace into settings values(?,?)", (key, json.dumps(value)))
    return value


def briefing(day=None):
    with db() as c:
        row = c.execute(
            "select body from briefings where day=?"
            if day
            else "select body from briefings order by day desc limit 1",
            (day,) if day else (),
        ).fetchone()
        return json.loads(row[0]) if row else None
