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
from pydantic import BaseModel, Field, ValidationError, field_validator

import workers

ROOT = Path(__file__).parent
DB = os.environ.get("RELAY_DB", str(ROOT / "relay.sqlite"))
POOLS, KEYS = {}, {}
# Stand-in for the shop’s order catalogue. Clients cannot mint new orders.
ORDERS = ("ORD-1001", "ORD-1002", "ORD-1003", "ORD-1004")


@asynccontextmanager
async def lifespan(app):
    app.state.lock = asyncio.Lock()
    with closing(sqlite3.connect(DB)) as db:
        db.execute("""CREATE TABLE IF NOT EXISTS ledger
            (seq INTEGER PRIMARY KEY, run TEXT, name TEXT, old INTEGER,
             score INTEGER, reason TEXT, stamp TEXT DEFAULT CURRENT_TIMESTAMP)""")
        db.execute("""CREATE TABLE IF NOT EXISTS order_credits
            (order_id TEXT NOT NULL, role TEXT NOT NULL, PRIMARY KEY(order_id, role))""")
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


@app.get("/lab.css")
def styles():
    return FileResponse(ROOT / "lab.css")


@app.get("/history")
def history():
    with closing(sqlite3.connect(DB)) as db:
        db.row_factory = sqlite3.Row
        scores = dict.fromkeys(workers.OWNERS, 50)
        for row in db.execute("SELECT name,score FROM ledger WHERE seq IN (SELECT MAX(seq) FROM ledger GROUP BY name)"):
            scores[row["name"]] = row["score"]
        rows = db.execute("SELECT * FROM ledger ORDER BY seq DESC LIMIT 30")
        return dict(orders=ORDERS, profiles=workers.PROFILES, limits=workers.LIMITS, scores=scores, entries=[dict(r) for r in rows])


class Ticket(BaseModel):
    order_id: str
    mode: Literal["run", "imp", "bad", "fake", "policy"]
    ticket: str = Field(min_length=1, max_length=250)
    offline: Literal["none", "Vale", "Sage"] = "none"
    days: int = Field(ge=0, le=365, strict=True)


    @field_validator("order_id")
    @classmethod
    def known_order(cls, value):
        if value not in ORDERS:
            raise ValueError("Unknown order")
        return value


async def signed(sender, claim, data):
    nonce = uuid.uuid4().hex
    packet, signature = await asyncio.wait_for(asyncio.wrap_future(
        POOLS[sender].submit(workers.respond, nonce, claim, data)), 5)
    KEYS[claim].verify(signature, packet)
    token, who, role, output = json.loads(packet)
    if (token, who, role) != (nonce, sender, workers.ROLES[sender]) or sender != claim:
        raise InvalidSignature
    return output


def apply_credit(order_id, run, name, old, delta):
    """A retry or a second writer cannot collect the same order/role credit twice."""
    role = workers.ROLES[name]
    with closing(sqlite3.connect(DB)) as db, db:
        if delta > 0:
            added = db.execute("INSERT OR IGNORE INTO order_credits VALUES(?,?)", (order_id, role))
            if not added.rowcount:
                return old, True
        score = min(100, max(0, old + delta))
        db.execute("INSERT INTO ledger(run,name,old,score,reason) VALUES(?,?,?,?,?)",
                   (run, name, old, score, f"{order_id} · {role}" + (" verified" if delta > 0 else " rejected")))
        return score, False


def validate_route(route, role, directory, category):
    if route != workers.discover(role, directory, category):
        raise ValueError("Inconsistent partner selection")
    return route["winner"]


async def workflow(t):
    run = uuid.uuid4().hex
    normal = t.mode == "run"
    extra = {"imp": ["Ash"], "fake": ["Ash", "Echo1", "Echo2", "Echo3"],
             "bad": ["Ash"], "policy": ["Moss"]}
    scores = history()["scores"] if normal else dict.fromkeys([*workers.OWNERS, *extra[t.mode]], 50)
    def directory():
        return {n: dict(score=s, online=not normal or n != t.offline) for n, s in scores.items()}

    def event(name, reason, delta=0, result=None, route=None, draft=None):
        old = scores[name]
        duplicate = False
        if normal and delta:
            score, duplicate = apply_credit(t.order_id, run, name, old, delta)
        else:
            score = min(100, max(0, old + delta))
        scores[name] = score
        if duplicate:
            reason += f" Already credited for {t.order_id}."
        return dict(run=run, order_id=t.order_id, name=name, reason=reason, old=old, score=score,
                    scores=scores.copy(), result=result, rejected=delta < 0,
                    route=route, duplicate=duplicate, draft=draft)

    if workers.has_negation(t.ticket):
        yield event("Iris", "Negation detected. No automatic decision or credit.",
                    result="Human review required")
        return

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
    iris = workers.discover("classify", directory(), None)["winner"]
    if not iris:
        yield event("Iris", "No eligible classifier.", result="Human review required")
        return
    text = t.ticket
    triage = await signed(iris, iris, dict(ticket=text, directory=directory()))
    if not triage["category"] and not normal:
        yield event(iris, "Switching to the broken headphones test fixture.")
        text = "Broken headphones"
        triage = await signed(iris, iris, dict(ticket=text, directory=directory()))
    category = triage["category"]
    if category not in workers.LIMITS or category != workers.match(text)["category"]:
        hint = triage.get("hint")
        reason = "Conflicting or missing evidence. No decision sent."
        if hint:
            reason = (f"Possible {hint['category']}. Nearest example “{hint['example']}” "
                      f"has cosine similarity {hint['similarity']:.2f}. No credit or decision.")
        yield event(iris, reason, result="Human review required")
        return
    route = triage["route"]
    pine = validate_route(route, "lookup", directory(), category)
    yield event(iris, f"Matched “{triage['evidence'][category]}” to {category}.", 5, route=route)
    if not pine:
        yield event(iris, "No eligible policy reader.", result="Human review required")
        return
    policy = await signed(pine, pine, dict(category=category, directory=directory()))
    limit = policy["limit"]
    if limit != workers.LIMITS[category]:
        yield event(pine, f"Claimed {limit} days. Published rule is {workers.LIMITS[category]}. Draft blocked.",
                    -15, "Human review required")
        return
    route = policy["route"]
    writer = validate_route(route, "draft", directory(), category)
    yield event(pine, f"{category.capitalize()} allows {limit} days, inclusive.", 5, route=route)
    for attempt in range(2):
        if not writer:
            break
        eligible = await signed(writer, writer, dict(days=t.days, limit=limit))
        if eligible != (t.days <= workers.LIMITS[category]):
            yield event(writer, "Signed decision contradicts policy. Draft quarantined.", -15)
            if attempt:
                break
            retry = await signed(pine, pine, dict(category=category, directory=directory()))
            if retry["limit"] != limit:
                break
            route = retry["route"]
            writer = validate_route(route, "draft", directory(), category)
            yield event(pine, "Rechecked the directory. No extra credit for a retry.", route=route)
            continue
        verdict = "Within" if eligible else "Outside"
        line = "is within" if eligible else "falls outside"
        draft = f"Your request on day {t.days} {line} our {limit}-day return window for {category}."
        yield event(writer, f"Day {t.days} of {limit}. Decision checked independently.", 5,
                    ("Recovered · " if attempt else "") + verdict + " return window", draft=draft)
        return
    yield event(pine, "No reliable writer available. No draft released.", result="Human review required")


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
                if step["result"] or await asyncio.wait_for(ws.receive_text(), 120) != "next":
                    break
    except WebSocketDisconnect:
        return
    except InvalidSignature:
        await ws.send_json({"error": "Signature rejected. No draft released."})
    except (ValidationError, ValueError, asyncio.TimeoutError):
        await ws.send_json({"error": "Invalid request or session expired."})
    await ws.close()
