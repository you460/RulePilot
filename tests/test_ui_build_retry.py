import json
from uuid import uuid4
from pathlib import Path
import sys

import pytest
from fastapi import HTTPException

sys.path.insert(0,str(Path(__file__).resolve().parents[1] / "backend"))
from app.api import builds


@pytest.fixture
def failed(tmp_path, monkeypatch):
    monkeypatch.setattr(builds, "ROOT", tmp_path)
    monkeypatch.setattr(builds, "JOBS", tmp_path / "runtime/test/jobs")
    def unavailable():
        raise ValueError("unavailable")
    monkeypatch.setattr(builds.official, "sources", unavailable)
    return builds.start(body(uuid4()))


def body(key, parent=None):
    return builds.BuildInput(rule_id="B001", rule_version="3.0",request_id=key,retry_of=parent)


def test_retry_keeps_parent_and_replays(failed):
    parent = failed["job_id"]
    log = builds.JOBS / parent / "job.json"
    raw = log.read_bytes()
    request = body(failed["retry_id"],parent)
    child = builds.start(request)
    assert child["retry_of"] == parent and child["job_id"] != parent
    assert builds.start(request) == child
    assert len(list(builds.JOBS.iterdir())) == 2 and log.read_bytes() == raw
    with pytest.raises(HTTPException):
        builds.start(body(uuid4(),parent))


@pytest.mark.parametrize("state,exit_code", [("started",None),("failed",None),("complete",0)])
def test_unknown_or_success_cannot_be_retried(failed,state,exit_code):
    folder = builds.JOBS / failed["job_id"]
    path = folder / "job.json"
    log = json.loads(path.read_bytes())
    log.update(status=state,pid=110,exit_code=exit_code)
    builds.save(path,log)
    read = builds.status(failed["job_id"])
    assert "retry_id" not in read
    assert read["status"] == ("started" if exit_code is None else "complete")
    with pytest.raises(HTTPException) as exc:
        builds.start(body(failed["retry_id"],failed["job_id"]))
    assert exc.value.status_code == 409 and len(list(builds.JOBS.iterdir())) == 1


def test_existing_v5_standalone_request_can_be_replayed(failed):
    key = failed["retry_id"]
    legacy = {k:v for k,v in failed.items() if k != "retry_id"}
    legacy["job_id"] = key
    folder = builds.JOBS / key
    folder.mkdir()
    builds.save(folder / "job.json",legacy)
    assert builds.start(body(key))["job_id"] == key
    with pytest.raises(HTTPException) as exc:
        builds.start(body(key,failed["job_id"]))
    assert exc.value.status_code == 409


def test_record_replace_recovers_from_transient_sharing_error(tmp_path,monkeypatch):
    original = Path.replace
    calls = []
    def busy_once(self,target):
        calls.append(target)
        if len(calls) == 1:
            raise PermissionError("sharing violation")
        return original(self,target)
    path = tmp_path / "job.json"
    monkeypatch.setattr(Path,"replace",busy_once)
    builds.save(path,{"status":"started","pid":123})
    assert json.loads(path.read_bytes())["pid"] == 123 and calls == [path,path]


def test_reserved_directory_without_record_stays_unknown(failed):
    child = builds.JOBS / failed["retry_id"]
    child.mkdir()
    with pytest.raises(HTTPException) as exc:
        builds.start(body(failed["retry_id"],failed["job_id"]))
    assert exc.value.status_code == 409 and not list(child.iterdir())
