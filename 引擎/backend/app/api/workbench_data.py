"""Read deployed rules and persist completed image audits in the local workspace."""
from contextlib import closing
from datetime import datetime, timezone
import json
import sqlite3

from fastapi import APIRouter, Depends, HTTPException
from app.api.builds import local_workbench
from app.audit.storage import AuditStore
from app.cli.runtime import ROOT

router = APIRouter(prefix="/workbench", dependencies=[Depends(local_workbench)])


def connect():
    folder = ROOT / "runtime"
    folder.mkdir(exist_ok=True)
    db = sqlite3.connect(folder / "image-reviews.sqlite3", timeout=15)
    db.row_factory = sqlite3.Row
    db.execute("""CREATE TABLE IF NOT EXISTS reviews (
        id TEXT PRIMARY KEY, created_at TEXT, rule TEXT, title TEXT, label TEXT,
        result TEXT NOT NULL, submission TEXT NOT NULL)""")
    return db


def save_review(result, submission):
    p = result["prediction"]
    task = result["task"]
    created = datetime.now(timezone.utc).isoformat()
    result["created_at"] = created
    meta = task["metadata"]
    title = " ".join(filter(None, [meta.get("category"), meta.get("declared_model")])) or result["rule_title"]
    with closing(connect()) as db, db:
        db.execute("INSERT INTO reviews VALUES (?,?,?,?,?,?,?)", (
            task["audit_unit_id"], created, p["rule_id"], title, p["label"],
            json.dumps(result, ensure_ascii=False), submission.model_dump_json()))
    return result


@router.get("/records")
def records():
    with closing(connect()) as db:
        rows = [dict(row, kind="image") for row in db.execute(
            "SELECT id, created_at, rule, title, label FROM reviews ORDER BY created_at DESC")]
    with AuditStore().connection() as db:
        rows.extend(dict(row, kind="manual") for row in db.execute("""
            SELECT r.run_id id, r.created_at, a.rule_id rule, a.audit_unit_id title, r.label
            FROM runs r JOIN audits a ON a.audit_id=r.audit_id"""))
        rows.extend(dict(row, kind="draft") for row in db.execute("""
            SELECT a.audit_id id, a.created_at, a.rule_id rule, a.audit_unit_id title, NULL label
            FROM audits a WHERE NOT EXISTS (SELECT 1 FROM runs r WHERE r.audit_id=a.audit_id)"""))
    return rows


@router.get("/records/{review_id}")
def record(review_id: str):
    with closing(connect()) as db:
        row = db.execute("SELECT result, submission FROM reviews WHERE id=?", (review_id,)).fetchone()
    if not row:
        raise HTTPException(404, "找不到这条图片审核记录。")
    return {key: json.loads(row[key]) for key in row.keys()}


@router.get("/rules")
def rules():
    root = ROOT / "artifacts/engine"
    rows = []
    for path in sorted(root.glob("*/*/rules/record.json")):
        record = json.loads(path.read_bytes())
        folder = path.parents[1]
        executor = json.loads((folder/"engine/executor.json").read_bytes())
        rows.append(dict(record=record, executor=executor))
    if not rows:
        raise HTTPException(503, "请先完成规则构建。")
    return rows

@router.get("/feedback-replay")
def feedback_replay():
    snapshot = ROOT / "evaluation/comparisons/feedback-regression.json"
    return json.loads(snapshot.read_bytes())["items"] if snapshot.is_file() else []
