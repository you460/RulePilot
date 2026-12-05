"""Exercise the released F03 readers via the official CLI on repository-owned images."""
import copy
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.cli import official
from app.protocol.validation import validate_semantics

FIXTURES = ROOT / "tests/fixtures/f03_format/generated"
RULES = {"R013", "R015", "R016", "R017", "R018"}


def test_f03_image_routing(tmp_path):
    inputs, trust, out = [tmp_path / name for name in ("inputs", "trust", "out")]
    for path in (inputs, trust, out):
        path.mkdir()
    truth = {r["audit_unit_id"]: r for r in map(json.loads, (FIXTURES / "test-only/expectations.jsonl").read_bytes().splitlines())}
    tasks = list(map(json.loads, (FIXTURES / "inputs/tasks.jsonl").read_bytes().splitlines()))
    selected, expected = [], []
    for rule in sorted(RULES):
        first = next(t for t in tasks if t["rule_id"] == rule and truth[t["audit_unit_id"]]["expected_label"] == "pass")
        obscured = next(t for t in tasks if t["rule_id"] == rule and truth[t["audit_unit_id"]]["expected_label"] == "ambiguous")
        for t in (first, obscured):
            if rule == "R018":
                t["metadata"]["language_mode"] = "双语"
            selected.append(t)
            expected.append(truth[t["audit_unit_id"]]["expected_label"])

    # Two independently incomplete labels cannot supply opposite ends of one date interval.
    dates = [t for t in tasks if t["rule_id"] == "R017" and
             truth[t["audit_unit_id"]]["rationale"] in ("标签完整可见，仅印启用端", "标签完整可见，仅印截止端")]
    assert len(dates) == 2
    split = copy.deepcopy(dates[0])
    split["audit_unit_id"] = "synthetic-split-dates"
    split["materials"].extend(dates[1]["materials"])
    selected.append(split)
    expected.append("reject")

    for task in selected:
        for material in task["materials"]:
            rel = material["relative_path"]
            dest = inputs / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(FIXTURES / "inputs" / rel, dest)
    task_file = inputs / "tasks.jsonl"
    task_file.write_text("".join(json.dumps(t) + "\n" for t in selected), encoding="utf8")
    rules = official.sources()[official.RULE_FILES["R013"]].splitlines()
    (trust / "rules.jsonl").write_bytes(b"\n".join(row for row in rules if json.loads(row)["rule_id"] in RULES) + b"\n")
    config = trust / "config.json"
    config.write_text("{}", encoding="utf8")
    receipt = trust / "build.json"
    env = dict(os.environ, RULEPILOT_BUILD_RECEIPT=str(receipt), PYTHONDONTWRITEBYTECODE="1")

    def cli(*args):
        proc = subprocess.run([sys.executable, "-B", "-X", "utf8", "-m", "app.cli", *map(str, args)],
                              cwd=ROOT / "backend", env=env, capture_output=True)
        assert proc.returncode == 0, (proc.stdout, proc.stderr)
        return json.loads(proc.stdout)

    artifact = tmp_path / "build"
    result = cli("build", "--rules", trust / "rules.jsonl", "--config", config, "--out", artifact)
    receipt.write_text(json.dumps(result), encoding="utf8")
    prediction = out / "predictions.jsonl"
    job = cli("infer", "--input", task_file, "--artifacts", artifact, "--out", prediction)
    assert (job["predictions"], job["missing"], job["errors"]) == (len(selected), 0, 0)
    trace = json.loads(Path(job["trace"]).read_bytes())
    assert trace["root_sha256"] == result["root_sha256"]
    versions = dict(result["artifact_versions"])
    for t, label, line, record in zip(selected, expected, prediction.read_bytes().splitlines(), trace["records"], strict=True):
        row = json.loads(line)
        validate_semantics("output", row, task=t, expected_artifact_version=versions[t["rule_id"] + "/3.0"])
        assert row["label"] == label
        assert row["evidence"] and record["observations"] and row["trace_id"] == record["trace_id"]


def test_language_mode_and_incomplete_pages():
    from app.rules.r018 import BilingualPage, NameField, evaluate
    from app.rules.b001_facts import Source

    source = Source(material_id="photo", page_index=1, bbox=[0.1, 0.2, 0.8, 0.9])
    task = dict(rule_id="R018", rule_version="3.0", materials=[source.model_dump()], metadata={})
    page = BilingualPage(source=source, editions=["双语版"], localized=True, fields=[
        NameField(name="产品名称", state="nonempty", source=source, basis="可见中文名称"),
        NameField(name="Product Name", state="absent", source=source, basis="完整标签内没有英文名称栏"),
    ])
    for mode, expected in [(None, ("ambiguous", "unknown")), ("中文", ("ambiguous", "unknown")),
                           ("双语", ("reject", "applicable"))]:
        task["metadata"] = {"language_mode": mode}
        result = evaluate(task, [page])
        assert (result["label"], result["applicability"]) == expected
    task["metadata"] = {"language_mode": "英文"}
    assert evaluate(task, [])["reason_code"] == "rule_not_applicable"
