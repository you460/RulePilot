"""Offline R003 acceptance with independently specified printed page numbers."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
from uuid import uuid4

from test_b001_evidence import cli, official_root, validate_semantics
from test_cli_r007 import write_lines
from test_cli_r010 import digest
from app.cli.official import RULE_FILES

# All source PNGs have page_index=1. Names used by infer are opaque UUIDs.
CASES = [
    ("unordered", 3, ["3", "1", "2"], "pass", "pages_complete"),
    ("missing", 3, ["3", "1"], "reject", "page_missing"),
    ("out-of-range", 3, ["1", "4", "covered"], "reject", "page_out_of_range"),
    ("zero", 3, ["0", "1", "3"], "reject", "page_out_of_range"),
    ("covered", 3, ["1", "covered", "3"], "ambiguous", "page_unreadable"),
    ("single", 1, ["solo"], "pass", "pages_complete"),
    ("duplicate-missing", 3, ["1", "1", "3"], "reject", "page_missing"),
    ("duplicate-complete", 3, ["1", "2", "3", "2"], "pass", "pages_complete"),
    ("mixed", 3, ["1", "foreign", "3"], "ambiguous", "document_unconfirmed"),
    ("unbound", 3, ["1", "2", "3"], "ambiguous", "document_unconfirmed"),
    ("unknown-count", None, ["solo"], "ambiguous", "page_count_unknown"),
    ("total-conflict", 1, ["conflict"], "ambiguous", "page_total_conflict"),
]


def run(root):
    root = root.resolve()
    root.mkdir(parents=True)
    inputs, out, trust = (root / name for name in ("inputs", "out", "trust"))
    for folder in (inputs, out, trust):
        folder.mkdir()
    subprocess.run([shutil.which("pwsh"), "-NoProfile", "-File",
                    Path(__file__).with_name("r003_images.ps1"), "-Directory", inputs], check=True)
    tasks = []
    for case, count, images, _, _ in CASES:
        context = {}
        materials = []
        for image in images:
            mid = uuid4().hex
            name = uuid4().hex + ".png"
            shutil.copyfile(inputs / (image + ".png"), inputs / name)
            materials.append(dict(material_id=mid, page_index=1, role="certificate_pages",
                                  relative_path=name, media_type="image/png"))
            if case != "unbound":
                context[mid] = dict(document_id="B" if image == "foreign" else "A")
        meta = dict(material_context=context)
        if count is not None:
            meta["expected_page_count"] = count
        task = dict(audit_unit_id=uuid4().hex, sample_id=uuid4().hex, rule_id="R003", rule_version="3.0",
                    metadata=meta, review_date="2026-01-01", materials=materials)
        validate_semantics("input", task)
        tasks.append(task)
    src = inputs / "tasks.jsonl"
    write_lines(src, tasks)
    rule = next(r for r in map(json.loads, (official_root()/RULE_FILES["R003"]).read_bytes().splitlines())
                if (r["rule_id"],r["version"]) == ("R003","3.0"))
    rules, config = trust/"rule.jsonl", trust/"config.json"
    write_lines(rules, [rule])
    config.write_text("{}", encoding="utf8")
    def invoke(*args, receipt=None):
        with (root/"commands.jsonl").open("a",encoding="utf8") as stream:
            print(json.dumps(list(map(str, args))), file=stream)
        return cli(*args, receipt=receipt)
    artifact = root/"build"
    built = invoke("build","--rules",rules,"--config",config,"--out",artifact)
    receipt = trust/"build.json"
    receipt.write_text(json.dumps(built),encoding="utf8")
    loaded = invoke("load","--artifacts",artifact,"--config",config,"--root-sha256",built["root_sha256"],
                    "--rule-id","R003","--rule-version","3.0")
    (trust/"load.json").write_text(json.dumps(loaded),encoding="utf8")
    assert loaded["executor_id"] == "rulepilot.r003.3.0"
    predictions = out/"predictions.jsonl"
    summary = invoke("infer","--input",src,"--artifacts",artifact,"--out",predictions,receipt=receipt)
    trace_file = Path(summary["trace"])
    trace = json.loads(trace_file.read_bytes())
    assert summary["errors"] == summary["missing"] == 0
    assert trace["root_sha256"] == built["root_sha256"]
    assert {"app.cli.r003","app.rules.r003","app.cli.certificate_pages"} <= trace["loaded_modules"].keys()
    entries = []
    for (case, count, images, label, code), task, row, rec in zip(
            CASES, tasks, map(json.loads,predictions.read_bytes().splitlines()), trace["records"],strict=True):
        validate_semantics("output",row,task=task,expected_artifact_version=loaded["artifact_version"])
        assert row["execution_status"] == "completed" and row["trace_id"] == rec["trace_id"]
        assert (row["label"],row["reason_code"]) == (label,code), (case,row)
        assert row["applicability"] == ("applicable" if count else "unknown")
        assert rec["page_context"]["expected_page_count"] == count
        for image, mat, obs, fact in zip(images, task["materials"],rec["observations"],rec["facts"], strict=True):
            assert mat == obs["material"] and digest((inputs/mat["relative_path"]).read_bytes()) == obs["sha256"]
            ref = fact["source"]
            assert (ref["material_id"], ref["page_index"]) == (mat["material_id"],1)
            number = {"solo":1,"conflict":1,"foreign":2,"covered":None}.get(image)
            if image.isdecimal():
                number = int(image)
            assert fact.get("number") == number, (case, image, fact)
            if number is not None:
                assert "bbox" in ref and obs["page_crop_ocr"]["lines"]
            assert any(all(ev.get(k)==v for k,v in ref.items()) for ev in row["evidence"])
        entries.append(dict(case=case, unit=row["audit_unit_id"], label=label, reason_code=code, trace_id=row["trace_id"]))
    files = [src,rules,config,receipt,trust/"load.json",artifact/"artifact_manifest.json",predictions,trace_file]
    seal = dict(loaded=loaded,run=summary,a1_validated=len(entries),cases=entries,
                hashes={str(p.relative_to(root)):digest(p.read_bytes()) for p in files})
    (out/"seal.json").write_text(json.dumps(seal,ensure_ascii=False,indent=2),encoding="utf8")


def test_printed_pages(tmp_path):
    run(tmp_path/"release")


if __name__ == "__main__":
    run(Path(sys.argv[1]))
