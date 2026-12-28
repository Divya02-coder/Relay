"""A separate, short-lived evaluator ledger per browser, with optional Render Postgres."""
from contextlib import closing
from contextvars import ContextVar
import json
import os
import re
import secrets
import sqlite3
import time

CURRENT = ContextVar("current_ledger", default=None)
COOKIE = "relay_demo"
TTL = 86400
TABLES = {"ledger": 7, "order_credits": 2, "receipts": 4}


def new_id():
    return secrets.token_hex(24)


def valid(value):
    return bool(value and re.fullmatch("[0-9a-f]{48}", value))


class Store:
    def __init__(self, path, url=None):
        self.path = path
        self.url = url
        with closing(self.connect()) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS demo_sessions
                (sid TEXT PRIMARY KEY, expires BIGINT NOT NULL, snapshot TEXT NOT NULL)""")

    def connect(self):
        if self.url:
            import psycopg
            return psycopg.connect(self.url, connect_timeout=5)
        return sqlite3.connect(self.path)

    def execute(self, db, query, params):
        return db.execute(query.replace("?", "%s") if self.url else query, params)

    def load(self, sid, initialize):
        with closing(self.connect()) as db:
            row = self.execute(db, "SELECT snapshot FROM demo_sessions WHERE sid=? AND expires>?",
                               (sid, int(time.time()))).fetchone()
        memory = sqlite3.connect(":memory:")
        initialize(memory)
        if row:
            snapshot = json.loads(row[0])
            with memory:
                for table, width in TABLES.items():
                    slots = ",".join(["?"] * width)
                    memory.executemany(f"INSERT INTO {table} VALUES({slots})", snapshot[table])
        return memory

    def save(self, sid, memory):
        now = int(time.time())
        snapshot = {name: [list(row) for row in memory.execute(f"SELECT * FROM {name}")]
                    for name in TABLES}
        with closing(self.connect()) as db, db:
            self.execute(db, "DELETE FROM demo_sessions WHERE expires<=?", (now,))
            self.execute(db, """INSERT INTO demo_sessions(sid,expires,snapshot) VALUES(?,?,?)
                ON CONFLICT(sid) DO UPDATE SET snapshot=excluded.snapshot,expires=excluded.expires""",
                         (sid, now + TTL, json.dumps(snapshot)))
