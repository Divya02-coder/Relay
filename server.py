import asyncio
import json
import multiprocessing
import os
import sqlite3
import uuid
from concurrent.futures import ProcessPoolExecutor
from contextlib import asynccontextmanager, closing, contextmanager
from pathlib import Path
from typing import Literal

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Request, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, ValidationError, field_validator

import sessions
import workers
import support

ROOT = Path(__file__).parent
DB = os.environ.get("RELAY_DB", str(ROOT / "relay.sqlite"))
POOLS, KEYS = {}, {}
# Stand-in for the shop’s order catalogue. Clients cannot mint new orders.
ORDERS = tuple(support.ORDERS)


@contextmanager
def database():
    current = sessions.CURRENT.get()
    if current is not None:
        yield current
    else:
        with closing(sqlite3.connect(DB)) as db:
            yield db


def initialize(db):
    db.execute("""CREATE TABLE IF NOT EXISTS ledger
        (seq INTEGER PRIMARY KEY, run TEXT, name TEXT, old INTEGER,
         score INTEGER, reason TEXT, stamp TEXT DEFAULT CURRENT_TIMESTAMP)""")
    db.execute("""CREATE TABLE IF NOT EXISTS order_credits
        (order_id TEXT NOT NULL, role TEXT NOT NULL, PRIMARY KEY(order_id, role))""")
    db.execute("""CREATE TABLE IF NOT EXISTS receipts
        (order_id TEXT PRIMARY KEY, run TEXT UNIQUE, writer TEXT, stars INTEGER)""")


@asynccontextmanager
async def lifespan(app):
    app.state.active = set()
    app.state.store = None
    if os.getenv("RELAY_HOSTED") == "1":
        app.state.store = sessions.Store(DB, os.getenv("DATABASE_URL"))
    else:
        with database() as db:
            initialize(db)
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
def get_history(request: Request, response: Response):
    response.headers["Cache-Control"] = "no-store"
    store = app.state.store
    if store is None:
        return history()
    sid = request.cookies.get(sessions.COOKIE)
    if not sessions.valid(sid):
        sid = sessions.new_id()
    response.set_cookie(sessions.COOKIE, sid, max_age=sessions.TTL, httponly=True,
                        secure=request.url.scheme == "https" or bool(os.getenv("RENDER")), samesite="strict")
    with closing(store.load(sid, initialize)) as db:
        token = sessions.CURRENT.set(db)
        try:
            return history()
        finally:
            sessions.CURRENT.reset(token)


@app.get("/healthz")
def health():
    return {"ready": len(KEYS) == len(workers.ROLES)}


def history():
    with database() as db:
        db.row_factory = sqlite3.Row
        scores = dict.fromkeys(workers.OWNERS, 50)
        for row in db.execute("SELECT name,score FROM ledger WHERE seq IN (SELECT MAX(seq) FROM ledger GROUP BY name)"):
            scores[row["name"]] = row["score"]
        # Two neutral prior ratings keep the first review from dominating.
        quality = {r["writer"]: (r["sum_stars"] + 6) / (r["n"] + 2)
                   for r in db.execute("""SELECT writer,SUM(stars) AS sum_stars,COUNT(*) AS n
                                        FROM receipts WHERE stars IS NOT NULL GROUP BY writer""")}
        rows = db.execute("SELECT * FROM ledger ORDER BY seq DESC LIMIT 30")
        return dict(quality=quality, orders=ORDERS, records=support.ORDERS, profiles=workers.PROFILES, limits=workers.LIMITS, scores=scores, entries=[dict(r) for r in rows])


class Ticket(BaseModel):
    order_id: str
    mode: Literal["run", "imp", "bad", "fake", "policy", "probe", "rate"]
    fault: Literal["action", "reference", "text"] = "action"
    replacement: str = Field(default="I already refunded you.", max_length=250)
    stars: int = Field(default=5, ge=1, le=5, strict=True)
    sender: Literal["Ash", "Vale", "Sage"] = "Ash"
    target: Literal["Ash", "Vale", "Sage"] = "Vale"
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
    if role in ("review", "customer_review"):
        # Bind attribution to the verified envelope, never to a payload field.
        output["signer"] = who
    return output


def apply_credit(order_id, run, name, old, delta):
    """A retry or a second writer cannot collect the same order/role credit twice."""
    role = workers.ROLES[name]
    with database() as db, db:
        if delta > 0:
            added = db.execute("INSERT OR IGNORE INTO order_credits VALUES(?,?)", (order_id, role))
            if not added.rowcount:
                return old, True
            if role == "draft":
                db.execute("INSERT INTO receipts VALUES(?,?,?,NULL)", (order_id, run, name))
        score = min(100, max(0, old + delta))
        db.execute("INSERT INTO ledger(run,name,old,score,reason) VALUES(?,?,?,?,?)",
                   (run, name, old, score, f"{order_id} · {role}" + (" verified" if delta > 0 else " rejected")))
        return score, False


def receipt_for(order_id):
    with database() as db:
        return db.execute("SELECT run,writer FROM receipts WHERE order_id=? AND stars IS NULL",
                          (order_id,)).fetchone()


def review_credit(order_id, review, old):
    """One signed rating per completed order. Match the actual writer and receipt."""
    if review.get("signer") != "Customer":
        return None
    stars, target, receipt = review["stars"], review["target"], review["receipt"]
    if type(stars) is not int or not 1 <= stars <= 5:
        return None
    with database() as db, db:
        changed = db.execute("""UPDATE receipts SET stars=? WHERE order_id=? AND run=?
                            AND writer=? AND stars IS NULL""", (stars, order_id, receipt, target))
        if not changed.rowcount:
            return None
        score = min(100, max(0, old + stars - 3))
        db.execute("INSERT INTO ledger(run,name,old,score,reason) VALUES(?,?,?,?,?)",
                   (receipt, target, old, score, f"{order_id} · Customer verified review {stars}/5"))
        return score


def validate_route(route, role, directory, category):
    if route != workers.discover(role, directory, category):
        raise ValueError("Inconsistent partner selection")
    return route["winner"]


async def workflow(t):
    run = uuid.uuid4().hex
    normal = t.mode in ("run", "rate")
    extra = {"imp": ["Ash"], "fake": ["Ash", "Echo1", "Echo2", "Echo3"],
             "bad": ["Ash"], "policy": ["Moss"], "probe": []}
    saved = history() if normal else {}
    scores = saved["scores"] if normal else dict.fromkeys([*workers.OWNERS, *extra[t.mode]], 50)

    def directory():
        return {n: dict(score=s, quality=saved.get("quality", {}).get(n, 3),
                        online=t.mode not in ("run","probe") or n != t.offline)
                for n, s in scores.items()}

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

    if t.mode == "rate":
        receipt = receipt_for(t.order_id)
        if not receipt:
            yield event("Iris", "An unrated verified draft is required.", result="Review blocked")
            return
        proof, target = receipt
        review = await signed("Customer", "Customer", dict(stars=t.stars, target=target, receipt=proof))
        if review != dict(signer="Customer", stars=t.stars, target=target, receipt=proof):
            yield event(target, "Rating differs from the operator request.", result="Review blocked")
            return
        old = scores[target]
        score = review_credit(t.order_id, review, old)
        if score is None:
            yield event(target, "Missing or consumed receipt.", result="Review blocked")
            return
        scores[target] = score
        step = event(target, f"Customer signed {t.stars}/5 for the original verified draft on {t.order_id}.",
                     result="Review recorded")
        step["signer"] = review["signer"]
        step["old"] = old
        yield step
        return

    if workers.has_negation(t.ticket):
        yield event("Iris", "Negation detected. No automatic decision or credit.",
                    result="Human review required")
        return

    if t.mode == "imp":
        if t.sender == t.target:
            yield event(t.sender, "Choose two different identities.", result="Same identity")
            return
        data = dict(facts=support.facts(t.order_id, "damage", t.days, workers.LIMITS), message=t.ticket)
        try:
            await signed(t.sender, t.target, data)
        except InvalidSignature:
            yield event(t.sender, f"Signature failed under {t.target}’s key. Claimed account unchanged.", -15,
                        "Impersonation blocked")
            return
        raise RuntimeError("Unexpected identity approval")
    if t.mode == "fake":
        for i in range(1, 4):
            name = f"Echo{i}"
            review = await signed(name, name, dict(stars=t.stars, target=t.sender, receipt="unverified"))
            if review_credit(t.order_id, review, scores[t.sender]) is not None:
                raise RuntimeError("Unbacked review accepted")
            yield event(name, f"Signed {review['stars']}-star review for {t.sender} rejected. Only Customer can rate a verified draft.", -15,
                        f"Fake reviews ignored · {t.sender} stays at 50" if i == 3 else None)
        return
    iris = workers.discover("classify", directory(), None)["winner"]
    if not iris:
        yield event("Iris", "No eligible classifier.", result="Human review required")
        return
    text = t.ticket
    triage = await signed(iris, iris, dict(ticket=text, directory=directory()))
    if not triage["category"] and t.mode in ("bad", "policy"):
        yield event(iris, "Switching to the broken headphones test fixture.")
        text = "Broken headphones"
        triage = await signed(iris, iris, dict(ticket=text, directory=directory()))
    category = triage["category"]
    if category not in (workers.LIMITS | support.TRAIN) or category != workers.match(text)["category"]:
        hint = triage.get("hint")
        reason = "Conflicting or missing evidence. No decision sent."
        if hint:
            reason = (f"Possible {hint['category']}. Nearest example “{hint['example']}” "
                      f"has cosine similarity {hint['similarity']:.2f}. No credit or decision.")
        yield event(iris, reason, result="Human review required")
        return
    if category in workers.LIMITS and support.ORDERS[t.order_id][0] != "Delivered":
        yield event(iris, "Delivery is unconfirmed. Check shipment status before a return.",
                    result="Human review required")
        return
    route = triage["route"]
    pine = validate_route(route, "lookup", directory(), category)
    reason = (f"Naive Bayes selected {category}. Log-score margin {triage['margin']}."
              if "margin" in triage else f"Matched “{triage['evidence'][category]}” to {category}.")
    yield event(iris, reason, 5, route=route)
    if not pine:
        yield event(iris, "No eligible reader.", result="Human review required")
        return
    lookup = dict(category=category, order=t.order_id, days=t.days)
    policy = await signed(pine, pine, dict(**lookup, directory=directory(), corrupt=t.mode=="policy"))
    facts = policy["facts"]
    if facts != support.facts(t.order_id, category, t.days, workers.LIMITS):
        yield event(pine, f"Source mismatch for {t.order_id}. Draft blocked.", -15, "Human review required")
        return
    route = policy["route"]
    writer = validate_route(route, "draft", directory(), category)
    source = (f"{category.capitalize()} allows {facts['limit']} days, inclusive."
              if "limit" in facts else f"{t.order_id} · {category} record checked.")
    yield event(pine, source, 5, route=route)
    for attempt in range(2):
        if not writer:
            break
        fault = t.fault if not attempt and t.mode in ("bad","probe") else None
        reply = await signed(writer, writer, dict(facts=facts, message=text, fault=fault, replacement=t.replacement))
        problem = support.inspect(reply, facts)
        if problem:
            yield event(writer, problem + ". Draft quarantined.", -15)
            if attempt:
                break
            retry = await signed(pine, pine, dict(**lookup, directory=directory()))
            if retry["facts"] != facts:
                break
            route = retry["route"]
            writer = validate_route(route, "draft", directory(), category)
            yield event(pine, "Rechecked the directory. No extra credit for a retry.", route=route)
            continue
        label = {"tracking":"Shipment status", "invoice":"Invoice guidance", "cancel":"Cancellation options"}.get(category)
        if not label:
            label = "Outside return window" if reply["action"] == "expired" else "Within return window"
        yield event(writer, f"Signed draft · {reply['action']} · order and wording checked.", 5,
                    ("Recovered · " if attempt else "") + label, draft=reply["draft"])
        return
    yield event(pine, "No reliable writer available. No draft released.", result="Human review required")


@app.websocket("/live")
async def live(ws: WebSocket):
    if ws.headers.get("origin") not in {"http://" + ws.headers["host"], "https://" + ws.headers["host"]}:
        await ws.close()
        return
    store = app.state.store
    sid = ws.cookies.get(sessions.COOKIE) if store else "local"
    if store and not sessions.valid(sid):
        await ws.close()
        return
    await ws.accept()
    try:
        ticket = Ticket.model_validate(await asyncio.wait_for(ws.receive_json(), 15))
        if sid in app.state.active or len(app.state.active) >= 32:
            await ws.send_json({"error": "Desk busy. Retry in a moment."})
            await ws.close()
            return
        app.state.active.add(sid)
        db = token = None
        try:
            if store:
                db = store.load(sid, initialize)
                token = sessions.CURRENT.set(db)
            async for step in workflow(ticket):
                if store and ticket.mode in ("run", "rate") and step["old"] != step["score"]:
                    store.save(sid, db)
                elif store and step["result"] == "Review recorded":
                    store.save(sid, db)
                await ws.send_json(step)
                if step["result"] or await asyncio.wait_for(ws.receive_text(), 120) != "next":
                    break
        finally:
            app.state.active.discard(sid)
            if token is not None:
                sessions.CURRENT.reset(token)
                db.close()
    except WebSocketDisconnect:
        return
    except InvalidSignature:
        await ws.send_json({"error": "Signature rejected. No draft released."})
    except (ValidationError, ValueError, asyncio.TimeoutError):
        await ws.send_json({"error": "Invalid request or session expired."})
    await ws.close()
