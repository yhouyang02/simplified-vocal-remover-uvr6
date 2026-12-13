import hashlib
import sqlite3
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

from .config import JobError

RUNNING = ("decoding", "separating", "exporting")
TERMINAL = ("done", "failed", "expired")
LEASE = 120


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


class Jobs:
    def __init__(self, data: Path):
        data.mkdir(parents=True, exist_ok=True)
        self.path = data / "jobs.sqlite"
        with self.connect() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript("""
                CREATE TABLE IF NOT EXISTS jobs (
                    id TEXT PRIMARY KEY, owner TEXT NOT NULL, filename TEXT NOT NULL, size INTEGER NOT NULL,
                    state TEXT NOT NULL, created REAL NOT NULL, expires REAL NOT NULL,
                    queued REAL, version TEXT, attempt INTEGER NOT NULL DEFAULT 0,
                    lease REAL, progress INTEGER NOT NULL DEFAULT 0, error TEXT
                );
                CREATE INDEX IF NOT EXISTS queue ON jobs(state, queued);
                CREATE TABLE IF NOT EXISTS visits (ip TEXT, created REAL);
                CREATE INDEX IF NOT EXISTS visits_time ON visits(created);
            """)

    @contextmanager
    def connect(self, write=False):
        db = sqlite3.connect(self.path, timeout=15)
        db.row_factory = sqlite3.Row
        try:
            if write:
                db.execute("BEGIN IMMEDIATE")
            yield db
            db.commit()
        finally:
            db.close()

    def create(self, owner, ip, name, size):
        now = time.time()
        with self.connect(True) as db:
            db.execute("DELETE FROM visits WHERE created < ?", (now - 3600,))
            if (
                db.execute(
                    "SELECT count(*) FROM visits WHERE ip=?", (digest(ip),)
                ).fetchone()[0]
                >= 20
            ):
                raise JobError("RATE_LIMIT", 429)
            rows = db.execute(
                "SELECT owner FROM jobs WHERE state NOT IN ('done','failed','expired') AND expires>?",
                (now,),
            ).fetchall()
            if len(rows) >= 24 or any(row["owner"] == digest(owner) for row in rows):
                raise JobError("QUEUE_FULL", 429)
            jid = uuid.uuid4().hex
            db.execute(
                "INSERT INTO jobs(id,owner,filename,size,state,created,expires) VALUES(?,?,?,?,?,?,?)",
                (jid, digest(owner), name, size, "uploading", now, now + 900),
            )
            db.execute("INSERT INTO visits VALUES(?,?)", (digest(ip), now))
            return jid

    def owned(self, jid, owner):
        with self.connect() as db:
            row = db.execute(
                "SELECT * FROM jobs WHERE id=? AND owner=?", (jid, digest(owner))
            ).fetchone()
        if row is None:
            raise JobError("NOT_FOUND", 404)
        if row["expires"] <= time.time() or row["state"] == "expired":
            raise JobError("EXPIRED", 410)
        return dict(row)

    def submit(self, jid, version):
        now = time.time()
        with self.connect(True) as db:
            db.execute(
                "UPDATE jobs SET state='queued', queued=?, expires=?, version=? WHERE id=? AND state='uploading' AND expires>?",
                (now, now + 86400, version, jid, now),
            )

    def ahead(self, job):
        with self.connect() as db:
            return db.execute(
                "SELECT count(*) FROM jobs WHERE expires>? AND (state IN ('decoding','separating','exporting') OR (state='queued' AND (queued,id)<(?,?)))",
                (time.time(), job["queued"], job["id"]),
            ).fetchone()[0]

    def claim(self):
        now = time.time()
        with self.connect(True) as db:
            db.execute(
                "UPDATE jobs SET state=CASE WHEN attempt<2 THEN 'queued' ELSE 'failed' END, error=CASE WHEN attempt>=2 THEN 'PROCESS_FAILED' END, progress=0 WHERE state IN ('decoding','separating','exporting') AND lease<?",
                (now,),
            )
            row = db.execute(
                "SELECT * FROM jobs WHERE state='queued' AND expires>? ORDER BY queued,id LIMIT 1",
                (now,),
            ).fetchone()
            if row is None:
                return None
            db.execute(
                "UPDATE jobs SET state='decoding', attempt=attempt+1, lease=? WHERE id=?",
                (now + LEASE, row["id"]),
            )
            return dict(
                db.execute("SELECT * FROM jobs WHERE id=?", (row["id"],)).fetchone()
            )

    def update(self, job, state=None, progress=0, error=None):
        now = time.time()
        with self.connect(True) as db:
            cur = db.execute(
                """UPDATE jobs SET state=coalesce(?,state),
                progress=CASE WHEN ?='queued' THEN 0 ELSE max(progress,?) END, error=?, lease=?,
                expires=CASE WHEN ? IN ('done','failed') THEN ? ELSE expires END
                WHERE id=? AND attempt=? AND state IN ('decoding','separating','exporting') AND expires>?""",
                (
                    state,
                    state,
                    progress,
                    error,
                    now + LEASE,
                    state,
                    now + 86400,
                    job["id"],
                    job["attempt"],
                    now,
                ),
            )
            return bool(cur.rowcount)

    def abandon(self, jid):
        with self.connect(True) as db:
            db.execute(
                "UPDATE jobs SET state='expired',expires=0 WHERE id=? AND state='uploading'",
                (jid,),
            )

    def cleanup_rows(self):
        with self.connect(True) as db:
            now = time.time()
            db.execute("UPDATE jobs SET state='expired' WHERE expires<=?", (now,))
            return [
                dict(r)
                for r in db.execute(
                    "SELECT * FROM jobs WHERE state='expired' LIMIT 100"
                )
            ]

    def forget(self, jid):
        with self.connect(True) as db:
            db.execute("DELETE FROM jobs WHERE id=? AND state='expired'", (jid,))
