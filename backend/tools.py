import os
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from . import db, providers

Language = Literal["en", "zh", "ja", "original", "mixed"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Preferences(Strict):
    language: Language = "original"
    speed: float = Field(default=1, ge=0.5, le=2)
    volume: float = Field(default=1, ge=0, le=1)
    topic: str = Field(default="", max_length=60)


class Command(Strict):
    edition: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    action: Literal[
        "play",
        "pause",
        "resume",
        "next",
        "previous",
        "repeat",
        "stop",
        "select",
        "language",
        "volume",
        "checkpoint",
        "detail",
        "briefing",
        "ask",
        "search",
        "preference",
    ]
    index: int | None = Field(default=None, ge=0, le=99)
    sentence: int = Field(default=0, ge=0, le=500)
    language: Language | None = None
    volume: float | None = Field(default=None, ge=0, le=1)
    text: str = Field(default="", max_length=1000)


def prefs():
    return Preferences(
        **db.get("prefs", {"language": os.getenv("LANGUAGE", "original")})
    ).model_dump()


def checkpoint(b):
    p = db.get("position", {})
    if p.get("day") != b["day"] or p.get("id") not in [s["id"] for s in b["stories"]]:
        return dict(index=0, sentence=0, state="stopped")
    p["index"] = next(i for i, s in enumerate(b["stories"]) if s["id"] == p["id"])
    return p


def parse(text):
    for action, pattern in {
        "pause": "pause|暂停|一時停止",
        "resume": "resume|continue|继续|再開|続けて",
        "stop": "stop|停止|结束|止めて",
        "next": "next|下一|次の",
        "previous": "previous|上一|前の",
        "repeat": "repeat|重播|もう一度",
        "play": "play|start|today.s news|今日のニュース|今天的新闻",
    }.items():
        if re.search(pattern, text, re.I) and not re.match(
            r"(?i)^(why|what|how|when|who|did|will|为什么|なぜ)", text.strip()
        ):
            return action
    return "ask"


def dispatch(cmd):
    b = db.briefing(cmd.edition)
    a = cmd.action
    if a == "search" and not cmd.text.strip():
        raise ValueError()
    if a in ("ask", "detail") and cmd.language in ("mixed", "original"):
        raise ValueError()
    if a == "select" and cmd.index is None:
        raise ValueError()
    if a == "volume" and cmd.volume is None:
        raise ValueError()
    if a == "language" and not cmd.language:
        raise ValueError()
    if b and cmd.index is not None and cmd.index >= len(b["stories"]):
        raise ValueError()
    if a == "search":
        return providers.search(cmd.text)
    if a == "briefing" and b:
        return dict(
            day=b["day"],
            mode=b["mode"],
            headlines=[s["locales"]["en"]["headline"] for s in b["stories"]],
        )
    if not b or not b["stories"]:
        if b and a == "ask" and providers.enabled():
            return dict(answer=providers.answer(cmd.text, []))
        raise ValueError()
    p = checkpoint(b)
    settings = prefs()
    if a == "ask":
        if not cmd.text.strip():
            raise ValueError()
        a = parse(cmd.text)
        for k, regex in [
            ("en", "english|英语|英文|英語"),
            ("zh", "chinese|中文|汉语|中国語"),
            ("ja", "japanese|日语|日文|日本語"),
        ]:
            if re.search(regex, cmd.text, re.I):
                cmd.language = k
                if (
                    a == "ask"
                    and len(cmd.text) < 32
                    and re.search("switch|change|speak|切换|変更", cmd.text, re.I)
                ):
                    a = "language"
        if re.search(
            r"(?:volume.*(?:up|down)|(?:raise|lower|increase|decrease).*volume|音量.*[上下大小])",
            cmd.text,
            re.I,
        ):
            a = "volume"
            cmd.volume = max(
                0,
                min(
                    1,
                    settings["volume"]
                    + (-0.1 if re.search("down|lower|小|下", cmd.text, re.I) else 0.1),
                ),
            )
    if cmd.language:
        settings["language"] = cmd.language
    if cmd.volume is not None:
        settings["volume"] = cmd.volume
    if a == "preference" and cmd.text:
        settings["topic"] = cmd.text
    if cmd.language or cmd.volume is not None or a == "preference":
        db.save("prefs", Preferences(**settings).model_dump())
    stories = b["stories"]
    i = p["index"] if cmd.index is None else cmd.index
    if i >= len(stories):
        raise ValueError()
    if a in ("detail", "ask"):
        match = re.search(r"(?:story|第|ニュース)\s*(\d+)", cmd.text, re.I)
        if match and 1 <= int(match[1]) <= len(stories):
            i = int(match[1]) - 1
        else:
            i = next(
                (
                    j
                    for j, s in enumerate(stories)
                    if s["company"] and s["company"].casefold() in cmd.text.casefold()
                ),
                i,
            )
        s = stories[i]
        if a == "detail":
            return s
        lang = cmd.language or (
            "ja"
            if re.search("[ぁ-ヿ]", cmd.text)
            else "zh"
            if re.search("[一-鿿]", cmd.text)
            else "en"
        )
        v = s["locales"][lang]
        rest = bool(re.search(r"\brest\b|剩下|其余|残り", cmd.text, re.I))
        cited = stories[i:] if rest else [s]
        sources = [source for story in cited for source in story["sources"]]
        if b["mode"] == "live" and providers.enabled():
            try:
                answer = providers.answer(cmd.text, cited)
            except Exception:
                message = {
                    "en": "Live answer unavailable. Saved summary: ",
                    "zh": "暂时无法实时回答。已保存的摘要：",
                    "ja": "現在は回答できません。保存済みの要約：",
                }[lang]
                answer = message + " ".join(
                    item["locales"][lang]["summary"] for item in cited
                )
        elif rest:
            answer = " ".join(x["locales"][lang]["summary"] for x in stories[i:])
        elif re.search(
            "why|为什么|なぜ|重要|detail|详细|詳しく|summary|summar|概要|总结",
            cmd.text,
            re.I,
        ):
            answer = v["summary"] + " " + v["analysis"]
        else:
            answer = {
                "en": "Insufficient evidence. Saved excerpt: ",
                "zh": "证据不足。已保存的摘要：",
                "ja": "根拠が不足しています。保存済みの要約：",
            }[lang] + v["summary"]
        return dict(answer=answer, sources=sources, language=lang, prefs=settings)
    if a in ("next", "previous"):
        i = max(0, min(len(stories) - 1, i + (1 if a == "next" else -1)))
    state = p["state"]
    if a in ("play", "resume", "next", "previous", "repeat", "select"):
        state = "playing"
    if a == "pause":
        state = "paused"
    if a == "stop":
        state = "stopped"
    if a == "checkpoint" and cmd.sentence >= max(
        len(copy["script"]) for copy in stories[i]["locales"].values()
    ):
        raise ValueError()
    sentence = (
        cmd.sentence
        if a == "checkpoint"
        else 0
        if a in ("stop", "repeat", "next", "previous", "select", "language")
        else p["sentence"]
    )
    return dict(
        position=db.save(
            "position",
            dict(
                day=b["day"],
                id=stories[i]["id"],
                index=i,
                state=state,
                sentence=sentence,
            ),
        ),
        prefs=settings,
    )
