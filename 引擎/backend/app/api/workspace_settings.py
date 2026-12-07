"""Small, revisioned UI settings scoped to this deployment."""
from contextlib import closing
import sqlite3
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from app.api.builds import local_workbench
from app.cli.runtime import ROOT

router = APIRouter(prefix="/workspace-settings", dependencies=[Depends(local_workbench)])
Key = Literal["rules", "plugins", "last-build"]

class Setting(BaseModel):
    revision: int = Field(ge=0)
    value: str = Field(min_length=1, max_length=2_000_000)

def connect():
    folder = ROOT / "runtime"
    folder.mkdir(exist_ok=True)
    db = sqlite3.connect(folder / "workspace-settings.sqlite")
    db.execute("CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, revision INTEGER, value TEXT)")
    return db

@router.get("")
def settings():
    with closing(connect()) as db:
        return {key: {"revision": rev, "value": value}
                for key, rev, value in db.execute("SELECT key,revision,value FROM settings")}

@router.put("/{key}")
def save(key: Key, body: Setting):
    with closing(connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT revision,value FROM settings WHERE key=?", (key,)).fetchone()
        if row and row[1] == body.value:
            return {"revision": row[0]}
        if (row[0] if row else 0) != body.revision:
            raise HTTPException(409, "其他窗口已更新此设置，请刷新后再操作。")
        revision = body.revision + 1
        db.execute("INSERT OR REPLACE INTO settings VALUES(?,?,?)", (key,revision,body.value))
        return {"revision": revision}
