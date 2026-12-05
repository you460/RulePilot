import json
import sys
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi import HTTPException

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app.api import plugin_batches as api


def test_export_preserves_numbers_and_absent_report(monkeypatch):
    key = uuid4()
    rows = [
        {"plugin_id":"quality","status":"complete","data":{"plugin_version":"v1","metrics":{
            "score":0.12345678901234568,"total":2**53+1,"empty":None}},"worker_exit":0,"errors":[]},
        {"plugin_id":"evidence","status":"error","errors":[{"code":"io_error","detail":"private/path"}],"data":None},
    ]
    monkeypatch.setattr(api,"detail",lambda _: {"batch_id":str(key),"status":"finished_with_errors","results":rows})
    body = api.export_results(key).body
    assert body == api.export_results(key).body
    assert b"private/path" not in body
    first, second = map(json.loads,body.splitlines())
    assert first["metrics"] == rows[0]["data"]["metrics"] and first["worker_exit"] == 0
    assert second["metrics"] is None and second["plugin_version"] is None
    assert second["error_codes"] == ["io_error"]


def test_no_unfinished_export(monkeypatch):
    monkeypatch.setattr(api,"detail",lambda _: {"status":"running","results":[]})
    with pytest.raises(HTTPException) as exc:
        api.export_results(uuid4())
    assert exc.value.status_code == 409
