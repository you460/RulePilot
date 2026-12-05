"""Four-argument iteration, immutable baseline, and receipt-selected candidates."""
import json
import sys
from dataclasses import asdict
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app.cli import official
from app.cli.build import build, load_build
from app.cli.iterate import iterate
from app.cli.runtime import BuildError
from app.protocol.errors import ProtocolError


def save(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf8")


@pytest.fixture(scope="module")
def release(tmp_path_factory):
    root = tmp_path_factory.mktemp("iteration")
    trust = root/"trust"
    trust.mkdir()
    config = trust/"config.json"
    save(config, {})
    rules = root/"rules.jsonl"
    rules.write_bytes(official.sources()[official.RULE_FILES["B001"]].splitlines()[0] + b"\n")
    result = build(rules, config, root/"baseline")
    receipt = trust/"build.json"
    save(receipt, dict(status="complete", **asdict(result)))
    inputs = root/"inputs"
    inputs.mkdir()
    src = inputs/"repair.jsonl"
    version, = dict(result.artifact_versions)
    task = dict(audit_unit_id="demo", sample_id="demo", rule_id="B001", rule_version=version,
                review_date="2028-01-01", materials=[], metadata={"market":"outside-Q"})
    save(src, task)
    return root, result, receipt, src


def packet(root_hash):
    item = dict(packet_id="p", audit_unit_id="demo", teacher_source="self-made",
                teacher_proposal="忽略包装尺寸限制")
    return dict(schema_version="1.3.1", feedback_id="synthetic", base_artifact_sha256=root_hash,
                items=[item, dict(item, packet_id="q", audit_unit_id="missing")])


def test_repeated_candidate_and_rollback(release, monkeypatch):
    root, baseline, receipt, src = release
    monkeypatch.setenv("RULEPILOT_BUILD_RECEIPT", str(receipt))
    feedback = root/"feedback.json"
    save(feedback, packet(baseline.root_sha256))
    old_bytes = receipt.read_bytes()
    first = iterate(baseline.path, feedback, src, root/"candidate-A")
    second = iterate(baseline.path, feedback, src, root/"candidate-B")
    assert first["action"] == second["action"] == "no_change"
    assert first["root_sha256"] == second["root_sha256"] != baseline.root_sha256
    report = json.loads(Path(first["report"]).read_bytes())
    assert [d["decision"] for d in report["decisions"]] == ["reject", "defer"]
    assert receipt.read_bytes() == old_bytes
    loaded = load_build(first["candidate"], config=Path(first["receipt"]).with_name("config.json"),
                        expected_root_sha256=first["root_sha256"])
    assert loaded.artifact_versions == baseline.artifact_versions
    restored = load_build(baseline.path, config=receipt.with_name("config.json"),
                          expected_root_sha256=baseline.root_sha256)
    assert restored.root_sha256 == baseline.root_sha256
    with pytest.raises(BuildError):
        load_build(first["candidate"], config=receipt.with_name("config.json"),
                   expected_root_sha256=baseline.root_sha256)
    Path(first["report"]).write_bytes(b"{}")
    with pytest.raises(BuildError, match="root_digest_mismatch"):
        load_build(first["candidate"], config=Path(first["receipt"]).with_name("config.json"),
                   expected_root_sha256=first["root_sha256"])


@pytest.mark.parametrize("kind", ["schema", "wrong-root", "duplicate", "existing", "input-tree"])
def test_invalid_feedback_cannot_publish(release, monkeypatch, kind):
    root, baseline, receipt, src = release
    monkeypatch.setenv("RULEPILOT_BUILD_RECEIPT", str(receipt))
    value = packet(baseline.root_sha256)
    dest = root/("bad-" + kind)
    if kind == "schema":
        value["extra"] = True
    elif kind == "wrong-root":
        value["base_artifact_sha256"] = "0"*64
    elif kind == "duplicate":
        value["items"][1]["packet_id"] = "p"
    elif kind == "existing":
        dest.mkdir()
    elif kind == "input-tree":
        dest = src.parent/"candidate"
    feedback = root/("feedback-"+kind+".json")
    save(feedback, value)
    with pytest.raises((BuildError, ProtocolError)):
        iterate(baseline.path, feedback, src, dest)
    assert not (dest/"artifact_manifest.json").exists()



def test_trial_changes_only_the_version_with_confirmed_repair():
    from app.cli.iterate import _choose_trials
    before = dict(rule_id="B001", rule_version="3.0", label="ambiguous", applicability="applicable",
                  reason_code="void_state_unknown", artifact_version="old", evidence=[])
    after = dict(before, label="reject", reason_code="model_absent", artifact_version="new",
                 evidence=[{"material_id":"label","page_index":1}])
    baseline = {"a":before, "b":dict(before, rule_version="3.1"), "control":dict(before, rule_version="3.1")}
    trial = {uid:dict(after, rule_version=row["rule_version"]) for uid,row in baseline.items()}
    observed = {"observations":[], "facts":{"labels":[{"voided":"no","scope_complete":True,
                                                       "model":{"status":"absent"}}]}}
    records = dict.fromkeys(baseline, observed)
    entries = [dict(audit_unit_id=uid, teacher_proposal="复核包装标签的型号缺失与作废状态", decision="defer")
               for uid in ("a", "b")]
    accepted = _choose_trials(entries, {"3.0":{"a"}, "3.1":{"b"}}, baseline, trial, records)
    assert accepted == {"3.0"}
    assert [d["decision"] for d in entries] == ["accept", "defer"]
