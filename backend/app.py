import logging
import os
import secrets
import sys
import threading
import time
from collections import deque
from contextlib import asynccontextmanager
from datetime import date

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.staticfiles import StaticFiles

from . import db, news, providers, tools


def scheduler(stop):
    last_audio = None
    while not stop.is_set():
        try:
            news.catchup()
        except Exception:
            logging.warning(
                "Generation unavailable. Check job status and configuration."
            )
            stop.wait(900)
        else:
            languages = os.getenv("VOX_LANGUAGES", "").split()
            if languages and not stop.is_set():
                from .narrate import render

                edition = db.briefing()
                if edition and edition["generated"] != last_audio:
                    last_audio = edition["generated"]
                    try:
                        render(languages, False)
                    except Exception:
                        logging.warning(
                            "Local audio unavailable. Falling back to device speech."
                        )
            stop.wait(30)


@asynccontextmanager
async def lifespan(app):
    db.init()
    stop = threading.Event()
    worker = threading.Thread(target=scheduler, args=(stop,), daemon=True)
    worker.start()
    yield
    stop.set()


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
recent = deque()
lock = threading.Lock()
speech_slots = threading.BoundedSemaphore(2)


def mac_speech():
    return sys.platform == "darwin" and os.getenv("MAC_SPEECH", "1") == "1"


@app.middleware("http")
async def protect(request: Request, call_next):
    host = request.url.hostname
    lan = os.getenv("LAN_HOST", "")
    if host not in ("localhost", "127.0.0.1", lan) or not host:
        return Response(status_code=403)
    if lan and (request.url.scheme != "https" or len(os.getenv("PAIR_TOKEN", "")) < 32):
        return Response(status_code=403)
    if request.headers.get("origin", str(request.base_url).rstrip("/")) != str(
        request.base_url
    ).rstrip("/"):
        return Response(status_code=403)
    if request.url.path.startswith("/api/"):
        token = os.getenv("PAIR_TOKEN", "")
        if token and not secrets.compare_digest(
            request.headers.get("authorization", "").encode(),
            ("Bearer " + token).encode(),
        ):
            return Response(status_code=401)
        while recent and time.monotonic() - recent[0] > 60:
            recent.popleft()
        if len(recent) >= 240:
            return Response(status_code=429)
        recent.append(time.monotonic())
        if request.method == "POST" and not request.headers.get(
            "content-type", ""
        ).startswith("application/json"):
            return Response(status_code=415)
        if request.method == "POST" and (
            not request.headers.get("content-length", "").isdigit()
            or int(request.headers["content-length"]) > 32000
            or "transfer-encoding" in request.headers
        ):
            return Response(status_code=413)
    response = await call_next(request)
    response.headers.update(
        {
            "Cache-Control": "no-store",
            "X-Request-ID": secrets.token_hex(8),
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'self'; connect-src 'self' https://api.openai.com; style-src 'self' 'unsafe-inline'; media-src 'self' blob:; frame-ancestors 'none'; base-uri 'none'",
        }
    )
    return response


@app.get("/api/v1/health")
def health():
    with db.db() as c:
        latest = c.execute(
            "select generated from briefings order by day desc limit 1"
        ).fetchone()
        jobs = [
            dict(r) for r in c.execute("select * from jobs order by id desc limit 5")
        ]
        usage = [
            dict(r)
            for r in c.execute(
                "select model,kind,count(*) calls,sum(estimate) usd from usage where day like ? group by model,kind",
                (db.now().strftime("%Y-%m") + "%",),
            )
        ]
    return dict(
        ready=bool(latest),
        latest=latest[0] if latest else None,
        audio=mac_speech() or (db.root() / "audio").is_dir(),
        live=providers.enabled(),
        jobs=jobs,
        usage=usage,
        search=providers.enabled() and os.getenv("SEARCH") == "1",
    )


@app.get("/api/v1/briefing/{day}")
def briefing(day: str):
    try:
        b = db.briefing(
            None if day == "latest" else date.fromisoformat(day).isoformat()
        )
    except ValueError:
        raise HTTPException(422, "Invalid date")
    if not b:
        raise HTTPException(404, "No saved briefing")
    return dict(**b, position=tools.checkpoint(b), prefs=tools.prefs(), **health())


@app.get("/api/v1/story/{story_id}")
def story(story_id: str):
    for s in (db.briefing() or {}).get("stories", []):
        if s["id"] == story_id:
            return s
    raise HTTPException(404, "Story unavailable")


@app.post("/api/v1/refresh")
def refresh():
    try:
        return news.generate(db.target(), True)
    except BlockingIOError:
        raise HTTPException(409, "Already generating")
    except Exception:
        raise HTTPException(503, "Refresh failed. Check feeds and usage limits.")


@app.post("/api/v1/preferences")
def preferences(p: tools.Preferences):
    return db.save("prefs", p.model_dump())


@app.post("/api/v1/tool")
def tool(cmd: tools.Command):
    try:
        if cmd.action in ("search", "ask"):
            return tools.dispatch(cmd)
        with lock:
            return tools.dispatch(cmd)
    except ValueError:
        raise HTTPException(422, "Invalid command or empty briefing")
    except Exception:
        raise HTTPException(503, "Provider unavailable or budget reached")


@app.delete("/api/v1/history")
def clear():
    with db.db() as c:
        c.execute("delete from settings")
    return {"cleared": True}


@app.post("/api/v1/session")
def session():
    if not providers.enabled():
        raise HTTPException(403, "Live voice disabled")
    try:
        model = providers.reserve("voice")
        schema = tools.Command.model_json_schema()
        schema["properties"].pop("edition")
        schema["properties"]["action"]["enum"].remove("checkpoint")
        result = providers.client().realtime.client_secrets.create(
            expires_after={"anchor": "created_at", "seconds": 30},
            session={
                "type": "realtime",
                "model": model,
                "instructions": providers.RULES
                + " Speak the user's language (English, Mandarin or Japanese). Use assistant for playback commands, story details (zero based), briefing and explicitly requested preferences or searches. Always retrieve evidence for news. Announce fictional samples. Do not speak over playback. For a control call end your turn after the call.",
                "audio": {
                    "input": {
                        "turn_detection": {
                            "type": "server_vad",
                            "interrupt_response": True,
                            "create_response": True,
                        }
                    }
                },
                "tools": [
                    dict(
                        type="function",
                        name="assistant",
                        description="Control playback or retrieve news",
                        parameters=schema,
                    )
                ],
            },
        )
        if not isinstance(result.value, str) or not result.value:
            raise ValueError()
        return dict(
            value=result.value,
            seconds=min(900, max(10, int(os.getenv("SESSION_SECONDS", "300")))),
        )
    except Exception:
        raise HTTPException(503, "Voice unavailable or budget reached")


@app.get("/api/v1/audio/{story_id}/{language}/{index}")
def audio(story_id: str, language: str, index: int):
    from fastapi.responses import FileResponse

    from .narrate import clip, system_clip

    item = story(story_id)
    if language in item["locales"] and 0 <= index < len(
        item["locales"][language]["script"]
    ):
        path = clip(item, language, index)
        if not path.exists() and mac_speech() and speech_slots.acquire(blocking=False):
            try:
                path = system_clip(item, language, index)
            except Exception:
                raise HTTPException(503, "Local speech unavailable")
            finally:
                speech_slots.release()
        if path.exists():
            return FileResponse(path, media_type="audio/wav")
    raise HTTPException(404, "No recording")


app.mount("/", StaticFiles(directory="frontend/dist", html=True, check_dir=False))
