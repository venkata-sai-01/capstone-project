"""Durable delivery state. Isolate sandbox and external destinations."""

import json
import sqlite3
import time
from contextlib import closing
from pathlib import Path


class Outbox:
    def __init__(self, path=None):
        self.path = (
            path or Path(__file__).resolve().parents[2] / "data/private/delivery.sqlite"
        )

    def connect(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(self.path, timeout=5)
        db.execute("""CREATE TABLE IF NOT EXISTS delivery (
            target TEXT, number TEXT, body TEXT, state TEXT, attempts INTEGER, due REAL, receipt TEXT,
            PRIMARY KEY(target,number))""")
        return db

    def put(self, target, payload):
        with closing(self.connect()) as db, db:
            return (
                db.execute(
                    "INSERT OR IGNORE INTO delivery VALUES (?,?,?,'QUEUED',0,0,NULL)",
                    (target, payload["challan_no"], json.dumps(payload)),
                ).rowcount
                == 1
            )

    def claim(self, target):
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            now = time.time()
            row = db.execute(
                """SELECT number,body,attempts FROM delivery
                WHERE target=? AND state IN ('QUEUED','SENDING') AND due<=? ORDER BY due LIMIT 1""",
                (target, now),
            ).fetchone()
            if row:
                db.execute(
                    "UPDATE delivery SET state='SENDING', due=?, attempts=attempts+1 WHERE target=? AND number=?",
                    (now + 60, target, row[0]),
                )
                return json.loads(row[1]), row[2] + 1

    def finish(self, target, number, attempt, state, receipt=None):
        with closing(self.connect()) as db, db:
            db.execute(
                """UPDATE delivery SET state=?,receipt=?,due=? WHERE target=? AND number=?
                          AND state='SENDING' AND attempts=?""",
                (
                    state,
                    receipt,
                    time.time() + 2 ** min(attempt, 8),
                    target,
                    number,
                    attempt,
                ),
            )

    def counts(self, target):
        with closing(self.connect()) as db:
            return dict(
                db.execute(
                    "SELECT state,count(*) FROM delivery WHERE target=? GROUP BY state",
                    (target,),
                )
            )
