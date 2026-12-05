import json
from pathlib import Path
import sys
from uuid import UUID, uuid4

import pytest
from fastapi import HTTPException

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app.api import builds, rule_batches as batches


def test_batch_recovery_and_real_build(tmp_path, monkeypatch):
    monkeypatch.setattr(builds, "JOBS", tmp_path / "ui/jobs")
    key = uuid4()
    # Exercise unavailable-member behavior even when the current release covers all 60.
    with monkeypatch.context() as local:
        local.delitem(batches.runtime.ARTIFACT_KEYS, ("R060", "3.0"))
        original = batches.create(key)
    members = {m["rule"]: m for m in original["members"]}
    assert set(members) == {f"R{i:03}" for i in range(1, 61)}
    assert original == batches.create(key)
    first = UUID(members["R005"]["first_job"])
    actual_popen = builds.subprocess.Popen
    with monkeypatch.context() as patch:
        def fail_once(argv, **kwargs):
            return actual_popen([sys.executable, "-c", "raise SystemExit(7)"], **kwargs)
        patch.setattr(builds.subprocess, "Popen", fail_once)
        failed = batches.execute(key, "R005", first)
    assert failed["counts"]["failed"] == 1
    history = next(m["history"] for m in failed["members"] if m["rule"] == "R005")
    assert history[0]["exit_code"] == 7
    retry_id = UUID(history[0]["retry_id"])
    complete = batches.execute(key, "R005", retry_id)
    assert complete["counts"]["complete"] == 1
    assert batches.execute(key, "R005", retry_id) == complete
    assert len(list(builds.JOBS.iterdir())) == 2
    assert batches.list_batches()["items"][0]["id"] == str(key)
    with pytest.raises(HTTPException):
        batches.execute(key, "R010", retry_id)
    with batches.database() as db:
        db.execute("INSERT INTO attempts VALUES(?,?,?,NULL)",
                   (members["R010"]["first_job"], str(key), "R010"))
    recovered = batches.detail(key)
    assert sum(recovered["counts"].values()) == 60
    assert recovered["counts"]["unconfirmed"] == recovered["counts"]["complete"] == 1
    assert batches.execute(key, "R010", UUID(members["R010"]["first_job"])) == recovered
    assert len(list(builds.JOBS.iterdir())) == 2
    unavailable = next(m for m in recovered["members"] if m["status"] == "unavailable")
    with pytest.raises(HTTPException):
        batches.execute(key, unavailable["rule"], UUID(unavailable["first_job"]))
    folder = builds.JOBS / str(retry_id)
    stdout = folder / "stdout.json"
    receipt = stdout.read_bytes()
    stdout.unlink()
    assert batches.detail(key)["counts"]["unconfirmed"] == 2
    stdout.write_bytes(receipt)
    job_file = folder / "job.json"
    previous = job_file.read_bytes()
    job_file.write_bytes(b"[]")
    assert batches.detail(key)["counts"]["unconfirmed"] == 2
    job_file.write_bytes(previous)
    manifest = builds.JOBS / str(retry_id) / "build/artifact_manifest.json"
    manifest.write_bytes(json.dumps({"entries":[]}).encode())
    assert batches.detail(key)["counts"]["unconfirmed"] == 2


def test_release_drift_leaves_pending_member_untouched(tmp_path, monkeypatch):
    monkeypatch.setattr(builds, "JOBS", tmp_path / "ui/jobs")
    key = uuid4()
    batch = batches.create(key)
    m = next(row for row in batch["members"] if row["available"])
    monkeypatch.setattr(batches, "current_release", lambda: "new")
    with pytest.raises(HTTPException) as exc:
        batches.execute(key, m["rule"], UUID(m["first_job"]))
    assert exc.value.status_code == 409
    assert batches.detail(key) == batch

