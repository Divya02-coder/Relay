import asyncio
import json
import multiprocessing
import os
import sqlite3
import uuid
from concurrent.futures import ProcessPoolExecutor
from contextlib import asynccontextmanager, closing
from pathlib import Path
from typing import Literal

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, ValidationError

import workers

ROOT = Path(__file__).parent
DB = os.environ.get("RELAY_DB", str(ROOT / "relay.sqlite"))
POOLS, KEYS = {}, {}


@asynccontextmanager
async def lifespan(app):
    app.state.lock = asyncio.Lock()
    with closing(sqlite3.connect(DB)) as db:
        db.execute("""CREATE TABLE IF NOT EXISTS ledger
            (seq INTEGER PRIMARY KEY, run TEXT, name TEXT, old INTEGER,
             score INTEGER, reason TEXT, stamp TEXT DEFAULT CURRENT_TIMESTAMP)""")
    try:
        for name in workers.ROLES:
            pool = ProcessPoolExecutor(1, mp_context=multiprocessing.get_context("spawn"),
                                       initializer=workers.start, initargs=(name,))
            POOLS[name] = pool
            KEYS[name] = pool.submit(workers.public)
        for name, future in KEYS.items():
            KEYS[name] = Ed25519PublicKey.from_public_bytes(future.result(timeout=30))
        yield
    finally:
        for pool in POOLS.values():
            pool.shutdown()
        POOLS.clear()
        KEYS.clear()


app = FastAPI(lifespan=lifespan)


@app.get("/")
def home():
    return FileResponse(ROOT / "lab.html")


@app.get("/lab.js")
def script():
    return FileResponse(ROOT / "lab.js", media_type="text/javascript")


@app.get("/history")
def history():
    with closing(sqlite3.connect(DB)) as db:
        db.row_factory = sqlite3.Row
        scores = dict.fromkeys(list(workers.ROLES)[:3], 50)
        for row in db.execute("SELECT name,score FROM ledger WHERE seq IN (SELECT MAX(seq) FROM ledger GROUP BY name)"):
            scores[row["name"]] = row["score"]
        rows = db.execute("SELECT * FROM ledger ORDER BY seq DESC LIMIT 30")
        return dict(scores=scores, entries=[dict(r) for r in rows])


class Ticket(BaseModel):
    mode: Literal["run", "imp", "bad", "fake"]
    ticket: str = Field(min_length=1, max_length=250)
    days: int = Field(ge=0, le=365, strict=True)


async def signed(sender, claim, data):
    nonce = uuid.uuid4().hex
    packet, signature = await asyncio.wrap_future(
        POOLS[sender].submit(workers.respond, nonce, claim, data))
    KEYS[claim].verify(signature, packet)
    token, who, role, output = json.loads(packet)
    if (token, who, role) != (nonce, sender, workers.ROLES[sender]) or sender != claim:
        raise InvalidSignature
    return output


async def workflow(t):
    run = uuid.uuid4().hex
    normal = t.mode == "run"
    scores = history()["scores"] if normal else dict.fromkeys(list(workers.ROLES)[:7 if t.mode == "fake" else 4], 50)

    def choose(role):
        candidates = [n for n in scores if workers.ROLES[n] == role and scores[n] >= 40]
        return min(candidates, key=lambda n: (-scores[n], n))

    def event(name, reason, delta=0, result=None):
        old = scores[name]
        score = scores[name] = min(100, max(0, old + delta))
        if normal and delta:
            with closing(sqlite3.connect(DB)) as db, db:
                db.execute("INSERT INTO ledger(run,name,old,score,reason) VALUES(?,?,?,?,?)",
                           (run, name, old, score, workers.ROLES[name] + " verified"))
        return dict(run=run, name=name, reason=reason, old=old, score=score,
                    scores=scores.copy(), result=result, rejected=delta < 0)

    if t.mode == "imp":
        try:
            await signed("Ash", "Vale", {"days": t.days, "limit": 30})
        except InvalidSignature:
            yield event("Ash", "Signature failed under Vale’s key. Vale stays at 50.", -15,
                        "Impersonation blocked")
            return
        raise RuntimeError("Unexpected identity approval")
    if t.mode == "fake":
        for i in range(1, 4):
            name = f"Echo{i}"
            review = await signed(name, name, {})
            yield event(name, f"Signed {review['stars']}-star review for Ash ignored. No verified work.", -15,
                        "Fake reviews ignored · Ash stays at 50" if i == 3 else None)
        return
    iris = choose("classify")
    triage = await signed(iris, iris, t.model_dump())
    category = triage["category"]
    if not category and not normal:
        yield event(iris, "No single category. Switching to broken headphones for the bad-work test.")
        triage = await signed(iris, iris, {"ticket": "Broken headphones"})
        category = triage["category"]
    if category not in workers.LIMITS:
        yield event(iris, "Conflicting clues or no supported phrase. Scores unchanged.", 0, "Human review required")
        return
    yield event(iris, f"Matched “{triage['evidence'][category]}” to {category}.", 5)
    pine = choose("lookup")
    limit = await signed(pine, pine, {"category": category})
    if limit != workers.LIMITS[category]:
        yield event(pine, "Incorrect policy.", -15, "Human review required")
        return
    yield event(pine, f"{category.capitalize()} allows {limit} days, including day {limit}.", 5)
    for attempt in range(2):
        name = choose("draft")
        eligible = await signed(name, name, dict(days=t.days, limit=limit))
        if eligible != (t.days <= workers.LIMITS[category]):
            yield event(name, "Won the tie by ID. Signed decision contradicted policy. Below 40, excluded from retry.", -15)
            continue
        verdict = "Within" if eligible else "Outside"
        yield event(name, f"Day {t.days} of {limit}. Decision checked independently.", 5,
                    ("Recovered · " if attempt else "") + verdict + " return window")
        return


@app.websocket("/live")
async def live(ws: WebSocket):
    if ws.headers.get("origin") not in {"http://" + ws.headers["host"], "https://" + ws.headers["host"]}:
        await ws.close()
        return
    await ws.accept()
    try:
        ticket = Ticket.model_validate(await asyncio.wait_for(ws.receive_json(), 15))
        if app.state.lock.locked():
            await ws.send_json({"error": "Desk busy. Retry in a moment."})
            await ws.close()
            return
        async with app.state.lock:
            async for step in workflow(ticket):
                await ws.send_json(step)
                if step["result"] or await asyncio.wait_for(ws.receive_text(), 15) != "next":
                    break
    except WebSocketDisconnect:
        return
    except (ValidationError, ValueError, asyncio.TimeoutError):
        await ws.send_json({"error": "Invalid request or session expired."})
    await ws.close()
