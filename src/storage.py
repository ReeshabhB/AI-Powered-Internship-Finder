"""SQLite tracker. Single file, no server."""
import sqlite3
import json
import time
from pathlib import Path
from typing import Optional
from contextlib import contextmanager

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    id              TEXT PRIMARY KEY,         -- canonical hash
    company         TEXT NOT NULL,
    title           TEXT NOT NULL,
    locations       TEXT,                     -- json list
    url             TEXT NOT NULL,
    source          TEXT NOT NULL,            -- simplify | greenhouse | lever | ...
    posted_at       INTEGER,                  -- unix ts, best-effort
    first_seen      INTEGER NOT NULL,
    last_seen       INTEGER NOT NULL,
    jd_body         TEXT,                     -- fetched description
    triage_pass     INTEGER DEFAULT 0,        -- 0/1
    triage_reason   TEXT,
    score           REAL,                     -- 0-10
    score_reason    TEXT,
    resume_path     TEXT,
    cover_path      TEXT,
    applied         INTEGER DEFAULT 0,
    notes           TEXT
);
CREATE INDEX IF NOT EXISTS idx_jobs_score ON jobs(score DESC);
CREATE INDEX IF NOT EXISTS idx_jobs_company ON jobs(company);
"""


class Store:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._conn() as c:
            c.executescript(SCHEMA)

    @contextmanager
    def _conn(self):
        con = sqlite3.connect(self.path)
        con.row_factory = sqlite3.Row
        try:
            yield con
            con.commit()
        finally:
            con.close()

    def upsert_job(self, job: dict) -> bool:
        """Insert or touch last_seen. Returns True if newly inserted."""
        now = int(time.time())
        with self._conn() as c:
            row = c.execute("SELECT id FROM jobs WHERE id=?", (job["id"],)).fetchone()
            if row:
                c.execute("UPDATE jobs SET last_seen=?, url=COALESCE(?,url) WHERE id=?",
                          (now, job.get("url"), job["id"]))
                return False
            c.execute(
                """INSERT INTO jobs
                   (id, company, title, locations, url, source, posted_at, first_seen, last_seen)
                   VALUES (?,?,?,?,?,?,?,?,?)""",
                (job["id"], job["company"], job["title"],
                 json.dumps(job.get("locations", [])), job["url"], job["source"],
                 job.get("posted_at"), now, now),
            )
            return True

    def set_jd(self, job_id: str, body: str) -> None:
        with self._conn() as c:
            c.execute("UPDATE jobs SET jd_body=? WHERE id=?", (body, job_id))

    def set_triage(self, job_id: str, passed: bool, reason: str) -> None:
        with self._conn() as c:
            c.execute("UPDATE jobs SET triage_pass=?, triage_reason=? WHERE id=?",
                      (1 if passed else 0, reason, job_id))

    def set_score(self, job_id: str, score: float, reason: str) -> None:
        with self._conn() as c:
            c.execute("UPDATE jobs SET score=?, score_reason=? WHERE id=?",
                      (score, reason, job_id))

    def set_resume(self, job_id: str, path: str) -> None:
        with self._conn() as c:
            c.execute("UPDATE jobs SET resume_path=? WHERE id=?", (path, job_id))

    def set_cover(self, job_id: str, path: str) -> None:
        with self._conn() as c:
            c.execute("UPDATE jobs SET cover_path=? WHERE id=?", (path, job_id))

    def jobs_needing_triage(self, limit: Optional[int] = None) -> list[dict]:
        q = "SELECT * FROM jobs WHERE triage_pass=0 AND triage_reason IS NULL"
        if limit:
            q += f" LIMIT {int(limit)}"
        with self._conn() as c:
            return [dict(r) for r in c.execute(q).fetchall()]

    def jobs_needing_score(self, limit: Optional[int] = None) -> list[dict]:
        q = "SELECT * FROM jobs WHERE triage_pass=1 AND score IS NULL"
        if limit:
            q += f" LIMIT {int(limit)}"
        with self._conn() as c:
            return [dict(r) for r in c.execute(q).fetchall()]

    def top(self, min_score: float, limit: int = 25) -> list[dict]:
        with self._conn() as c:
            rows = c.execute(
                "SELECT * FROM jobs WHERE score >= ? ORDER BY score DESC LIMIT ?",
                (min_score, limit),
            ).fetchall()
            return [dict(r) for r in rows]

    def all_scored(self) -> list[dict]:
        with self._conn() as c:
            rows = c.execute(
                "SELECT * FROM jobs WHERE score IS NOT NULL ORDER BY score DESC"
            ).fetchall()
            return [dict(r) for r in rows]
