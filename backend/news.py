import fcntl
import json
import os
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path

from . import providers
from .db import briefing, db, due, get, now, root
from .feeds import collect, uid, unique


def sample(day):
    for i, (category, company, lang, *copies) in enumerate(
        json.loads(Path("config/sample.json").read_text())
    ):
        locales = {
            k: dict(headline=h, summary=s, analysis=a, caveat="")
            for k, (h, s, a) in zip(("en", "zh", "ja"), copies)
        }
        src = dict(
            url=None,
            name="Fictional desk",
            lang=lang,
            headline=locales[lang]["headline"],
            excerpt=locales[lang]["summary"],
            published=f"{day}T{9 + i:02}:00:00+09:00",
            updated=None,
            retrieved=now().isoformat(),
            quality=0,
        )
        yield dict(
            category=category,
            company=company,
            lang=lang,
            locales=locales,
            sources=[src],
        )


def live(day, cfg, health):
    articles = []
    with ThreadPoolExecutor(4) as pool:
        futures = [
            (f["name"], pool.submit(lambda source: list(collect(source, day)), f))
            for f in cfg["feeds"][:20]
        ]
        for name, future in futures:
            try:
                found = future.result()
                articles.extend(found)
                health[name] = len(found)
            except Exception:
                health[name] = "failed"
    if not futures or all(v == "failed" for v in health.values()):
        raise RuntimeError("No available feeds")
    selected = []
    favorite = get("prefs", {}).get("topic")
    for a in unique(articles):
        hits = [
            (w + (3 if topic == favorite else 0), topic)
            for topic, (w, pattern) in cfg["topics"].items()
            if re.search(pattern, a["headline"] + " " + a["excerpt"], re.I)
        ]
        if hits:
            a["relevance"], a["category"] = max(hits)
            selected.append(a)
    selected.sort(key=lambda a: a["relevance"] + a["quality"], reverse=True)
    selected = selected[:40]
    if not selected:
        return []
    events = providers.analyze(
        selected, min(180, int(135 * cfg["minutes"] / min(len(selected), cfg["limit"])))
    )
    w = cfg["weights"]
    stories = []
    for e, group, locales in providers.checked(events, selected):
        first = group[0]
        score = (
            first["relevance"]
            + e.impact * w["impact"]
            + e.novelty * w["novelty"]
            + first["quality"] * w["quality"]
            + min(3, len(set(a.get("publisher", a["name"]) for a in group)) - 1)
            * w["support"]
        )
        stories.append(
            dict(
                category=first["category"],
                company=e.company,
                lang=first["lang"],
                locales=locales,
                sources=group,
                score=score,
            )
        )
    if not stories:
        raise ValueError()
    return sorted(stories, key=lambda s: -s["score"])[: cfg["limit"]]


def generate(day, refresh=False):
    date.fromisoformat(day)
    with (root() / "generation.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        cached = briefing(day)
        mode = "live" if os.getenv("LIVE") == "1" else "sample"
        if cached and not refresh and (cached["mode"] == mode or mode == "sample"):
            return cached
        with db() as c:
            c.execute("update jobs set status='interrupted' where status='running'")
            job = c.execute(
                "insert into jobs(day,started,status) values(?,?,'running')",
                (day, now().isoformat()),
            ).lastrowid
        health = {}
        status = "failed"
        try:
            cfg = json.loads(
                Path(os.getenv("NEWS_CONFIG", "config/news.json")).read_text()
            )
            if mode == "sample":
                stories = list(sample(day))
                health["Offline fixtures"] = len(stories)
            elif providers.enabled():
                stories = live(day, cfg, health)
            else:
                raise RuntimeError()
            for position, story in enumerate(stories):
                story["singleSource"] = (
                    len({a.get("publisher", a["name"]) for a in story["sources"]}) == 1
                )
                story["id"] = uid(
                    day + (story["sources"][0]["url"] or story["company"])
                )
                for lang, v in story["locales"].items():
                    label = {
                        "en": "Why it matters. ",
                        "zh": "为什么重要。",
                        "ja": "重要な理由。",
                    }[lang]
                    opening = ""
                    if not position:
                        opening = (
                            {
                                "en": "Welcome to the fictional sample briefing. ",
                                "ja": "架空のニュースのデモです。",
                                "zh": "以下是虚构的新闻演示。",
                            }
                            if mode == "sample"
                            else {
                                "en": "Here is your daily briefing. ",
                                "zh": "欢迎收听每日简报。",
                                "ja": "今日のニュースをお届けします。",
                            }
                        )[lang]
                    transition = {
                        "en": f"Story {position + 1} of {len(stories)}. ",
                        "zh": f"第{position + 1}条。",
                        "ja": f"ニュース{position + 1}。",
                    }[lang]
                    v["script"] = [
                        opening + transition + v["headline"],
                        *filter(
                            None, re.split(r"(?<=[。！？])|(?<=[.!?]) +", v["summary"])
                        ),
                        label + v["analysis"],
                    ]
                    if mode == "live" and story["singleSource"]:
                        v["script"].append(
                            {
                                "en": "This item relies on a single publisher.",
                                "zh": "本条新闻只有一个来源。",
                                "ja": "情報源は一つだけです。",
                            }[lang]
                        )
                    if v["caveat"]:
                        v["script"].append(v["caveat"])
            result = dict(
                day=day,
                mode=mode,
                stories=stories,
                generated=now().isoformat(),
                health=health,
            )
            with db() as c:
                c.execute(
                    "replace into briefings values(?,?,?,?)",
                    (day, result["generated"], mode, json.dumps(result)),
                )
                for i, s in enumerate(stories):
                    c.execute(
                        "insert into stories values(?,?,?,?)",
                        (s["id"], day, i, json.dumps(s["locales"])),
                    )
                    for a in s["sources"]:
                        data = json.dumps(a)
                        c.execute(
                            "insert or ignore into articles values(?,?)",
                            (uid(data), data),
                        )
                        c.execute(
                            "insert into evidence values(?,?)", (s["id"], uid(data))
                        )
                c.execute(
                    "delete from articles where id not in(select article from evidence)"
                )
            status = "partial" if "failed" in health.values() else "ok"
            return result
        finally:
            with db() as c:
                c.execute(
                    "update jobs set status=?,health=? where id=?",
                    (status, json.dumps(health), job),
                )


def catchup():
    end = date.fromisoformat(due(now()))
    latest = briefing()
    start = (
        max(
            end - timedelta(days=6),
            date.fromisoformat(latest["day"]) + timedelta(days=1),
        )
        if latest
        else end
    )
    start = min(end, start)
    for n in range((end - start).days + 1):
        try:
            generate((start + timedelta(days=n)).isoformat())
        except BlockingIOError:
            return
        except Exception:
            if start + timedelta(days=n) == end:
                raise


if __name__ == "__main__":
    import argparse

    from .db import init, target

    p = argparse.ArgumentParser()
    p.add_argument("start", nargs="?", default=target(), type=date.fromisoformat)
    p.add_argument("--through", type=date.fromisoformat)
    p.add_argument("--refresh", action="store_true")
    args = p.parse_args()
    init()
    for n in range(((args.through or args.start) - args.start).days + 1):
        b = generate((args.start + timedelta(days=n)).isoformat(), args.refresh)
        print(b["day"], b["mode"], len(b["stories"]))
