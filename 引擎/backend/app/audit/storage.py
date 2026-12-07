"""Local SQLite persistence. Paths are host-owned, never HTTP request parameters."""
from contextlib import contextmanager
from pathlib import Path
import sqlite3

DEFAULT_DATABASE = Path(__file__).resolve().parents[3] / "runtime" / "audits.sqlite3"

SCHEMA = """
CREATE TABLE IF NOT EXISTS audits (
 audit_id TEXT PRIMARY KEY,
 request_key TEXT NOT NULL UNIQUE,
 payload_sha256 TEXT NOT NULL,
 audit_unit_id TEXT NOT NULL,
 rule_id TEXT NOT NULL CHECK(rule_id='B001'),
 rule_version TEXT NOT NULL CHECK(rule_version IN ('3.0','3.1')),
 review_date TEXT NOT NULL,
 input_mode TEXT NOT NULL CHECK(input_mode='manual'),
 created_at TEXT NOT NULL,
 task_json TEXT NOT NULL,
 facts_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS runs (
 run_id TEXT PRIMARY KEY,
 audit_id TEXT NOT NULL REFERENCES audits(audit_id),
 request_key TEXT NOT NULL,
 execution_status TEXT NOT NULL CHECK(execution_status IN ('completed','error')),
 label TEXT,
 artifact_version TEXT NOT NULL,
 created_at TEXT NOT NULL,
 UNIQUE(audit_id,request_key),
 CHECK((execution_status='error' AND label IS NULL) OR
       (execution_status='completed' AND label IN ('pass','reject','ambiguous')))
);
CREATE TABLE IF NOT EXISTS predictions (
 run_id TEXT PRIMARY KEY REFERENCES runs(run_id),
 prediction_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS internal_reports (
 run_id TEXT PRIMARY KEY REFERENCES runs(run_id),
 report_json TEXT NOT NULL
);
"""

class AuditStore:
    def __init__(self, path=DEFAULT_DATABASE):
        # Only trusted composition / tests may select this argument.
        self.path = Path(path)

    @contextmanager
    def connection(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.path, timeout=10, isolation_level=None)
        try:
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys=ON")
            conn.executescript(SCHEMA)
            yield conn
        finally:
            conn.close()

    @contextmanager
    def transaction(self):
        with self.connection() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                yield conn
                conn.commit()
            except BaseException:
                conn.rollback()
                raise

    def insert_result(self, conn, run, prediction_json, report_json):
        conn.execute("INSERT INTO runs VALUES (?,?,?,?,?,?,?)", run)
        conn.execute("INSERT INTO predictions VALUES (?,?)", (run[0], prediction_json))
        conn.execute("INSERT INTO internal_reports VALUES (?,?)", (run[0], report_json))
