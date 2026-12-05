import sys
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from starlette.requests import Request

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app.api import builds


@pytest.mark.parametrize("client,host,origin", [
    ("192.0.2.1", "localhost", "http://localhost:5173"),
    ("127.0.0.1", "example.invalid", "http://localhost:5173"),
    ("127.0.0.1", "localhost", "http://example.invalid"),
    ("127.0.0.1", "localhost", "null"),
])
def test_local_only(client, host, origin):
    request = Request({"type": "http", "scheme": "http", "path": "/api/builds",
                       "headers": [(b"host", host.encode()), (b"origin", origin.encode())],
                       "client": (client, 9999), "server": (host, 8000), "query_string": b""})
    with pytest.raises(HTTPException) as exc:
        builds.local_workbench(request)
    assert exc.value.status_code == 403


@pytest.mark.parametrize("change", [{"rule_version": "3.1"}, {"rule_id":"R007"}, {"out":"elsewhere"}, {"command":"other"}])
def test_only_server_owned_inputs(change):
    with pytest.raises(ValidationError):
        builds.BuildInput.model_validate({"rule_id":"B001","rule_version":"3.0","request_id":uuid4(), **change})


def test_replay_returns_same_failed_record_without_restarting(tmp_path, monkeypatch):
    monkeypatch.setattr(builds, "ROOT", tmp_path)
    monkeypatch.setattr(builds, "JOBS", tmp_path / "runtime/work/jobs")
    def missing():
        raise ValueError("official_source_changed")
    monkeypatch.setattr(builds.official, "sources", missing)
    body = builds.BuildInput(rule_id="B001",rule_version="3.0",request_id=uuid4())
    first = builds.start(body)
    assert first["status"] == "failed" and first["pid"] is None
    assert builds.start(body) == first == builds.status(body.request_id)
